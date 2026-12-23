from common.settings import get as setting
import asyncio
import functools
import io
import json
import logging
import os
import re
from datetime import datetime
from zoneinfo import ZoneInfo
from sqlalchemy import select
from telegram import (InlineKeyboardButton, InlineKeyboardMarkup, Update, ReplyKeyboardMarkup,
                      BotCommand, BotCommandScopeChat, MenuButtonCommands)
from contextlib import asynccontextmanager, suppress
from common.presentation import telegram_chunks, plain_text, escape_md, age_label, zone_label, RUN_LABELS
from telegram.ext import Application, CommandHandler, MessageHandler, CallbackQueryHandler, ContextTypes, filters
from common.db import Session, Zone, Outbox, State, Run, bootstrap, now, uid, audit, value, put
from app.tools import call
from common.service_client import agent_run
import os
if not os.getenv("AGENT_SERVICE_URL"):
    from app.agent import graph
from app.llm import transcribe, synthesize, ModelUnavailable, stream_sink, record_metric

log = logging.getLogger(__name__)

def owner_only(fn):
    @functools.wraps(fn)
    async def wrapper(update, context):
        if not update.effective_user or str(update.effective_user.id) != setting('TELEGRAM_OWNER_ID', '0'):
            return
        if update.effective_chat.type != 'private':
            return
        try:
            return await fn(update, context)
        except ModelUnavailable as e:
            await update.effective_message.reply_text('⏳ '+e.operation.capitalize()+' indisponible. '+e.user_message)
        except Exception as e:
            log.error('Operation refusee/indisponible : %s', type(e).__name__)
            await update.effective_message.reply_text('Operation indisponible ('+type(e).__name__+'). '
                                                      'Vérifiez /etat avant de réessayer. Une proposition confirmée conserve son statut.')
    return wrapper

MAIN_KEYBOARD=ReplyKeyboardMarkup([
    ['📊 État du jardin','🌱 Mes plantes'],['💧 Arrosage','📅 Ma semaine'],
    ['📧 Mon rapport','🔊 Voix'],['🔎 Recherche','🧭 Orchestration'],['❓ Aide']],resize_keyboard=True,is_persistent=True)

@asynccontextmanager
async def progress(update,context):
    async def pulse():
        elapsed=0
        while True:
            with suppress(Exception):await context.bot.send_chat_action(chat_id=update.effective_chat.id,action='typing')
            if elapsed==16:
                with suppress(Exception):await update.effective_message.reply_text('🌿 Je poursuis la recherche et la préparation de votre réponse…')
            await asyncio.sleep(4);elapsed+=4
    task=asyncio.create_task(pulse())
    try:yield
    finally:
        task.cancel()
        with suppress(asyncio.CancelledError):await task

async def reply(update,context,text,keyboard=None):
    import time
    started=time.perf_counter()
    for i,part in enumerate(telegram_chunks(text)):
        await update.effective_message.reply_text(part,parse_mode='HTML',
            reply_markup=keyboard if i==0 else None,disable_web_page_preview=True)
    record_metric('telegram_send_text','reply',started,'ok',1,'telegram')
    with Session() as s:voice=value(s,'voice_'+str(update.effective_user.id),False)
    if voice and setting('ENABLE_TTS','true')=='true':
        try:
            wav=await synthesize(plain_text(text))
            proc=await asyncio.create_subprocess_exec('ffmpeg','-loglevel','error','-i','pipe:0',
                '-c:a','libopus','-f','ogg','pipe:1',stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,stderr=asyncio.subprocess.PIPE)
            try:ogg,err=await asyncio.wait_for(proc.communicate(wav),timeout=25)
            except TimeoutError:
                proc.kill();await proc.wait();raise
            if proc.returncode:raise RuntimeError('Conversion audio')
            await update.effective_message.reply_voice(voice=io.BytesIO(ogg))
        except Exception as error:
            detail=error.user_message if isinstance(error,ModelUnavailable) else 'La conversion audio n’a pas abouti.'
            await update.effective_message.reply_text('🔇 Synthèse vocale indisponible. '+detail)

async def invoke_agent(update,context,state,config):
    import time
    started=time.perf_counter()
    preview = None
    preview_task = None
    last_update = float('-inf')

    async def send_preview(text):
        nonlocal preview
        content = '🌿 Réponse en cours — provisoire\n\n' + plain_text(text)[:3000]
        try:
            async with asyncio.timeout(3):
                if preview:
                    await preview.edit_text(content)
                else:
                    preview = await update.effective_message.reply_text(content)
        except Exception as error:
            log.debug('Aperçu Telegram indisponible : %s', type(error).__name__)

    async def queue_preview(text):
        nonlocal preview_task, last_update
        # Un seul envoi en vol. Gemini continue à lire ses fragments.
        if preview_task and not preview_task.done():
            return
        clock = asyncio.get_running_loop().time()
        if clock - last_update < 1.8:
            return
        last_update = clock
        preview_task = asyncio.create_task(send_preview(text))

    token = stream_sink.set(queue_preview)
    try:
        result=await agent_run(state, config=config, preview=queue_preview) if os.getenv("AGENT_SERVICE_URL") else await graph.ainvoke(state,config=config)
        if isinstance(result,dict):record_metric('telegram_agent','request',started,result.get('generation_outcome','ok') if result.get('trace') or not os.getenv('AGENT_SERVICE_URL') else 'unavailable',1,'telegram')
        log.info('telegram agent elapsed_ms=%d',round((time.perf_counter()-started)*1000))
        return result
    finally:
        stream_sink.reset(token)
        if preview_task:
            preview_task.cancel()
            with suppress(asyncio.CancelledError):
                await preview_task
        if preview:
            try:
                async with asyncio.timeout(1):
                    await preview.delete()
            except Exception as error:
                log.debug('Nettoyage de l’aperçu Telegram indisponible : %s', type(error).__name__)


@owner_only
async def start(update, context):
    await reply(update,context,'🌿 **Bienvenue dans votre jardin**\n\n'
        'Choisissez une action avec les boutons ci-dessous ou le bouton **Menu** de Telegram.\n\n'
        '📊 État et mesures · 🌱 Mes plantes\n💧 Proposition d’arrosage · 📅 Ma semaine\n'
        '📧 Rapport Gmail · 🔊 Réponses vocales\n\n'
        '🔎 /recherche question : passages et scores sans génération IA.\n'
        '🧭 /agent question : réponse et trace de l’orchestration.\n\n'
        'Questions, photos et vocaux sont acceptés. Chaque arrosage exige le bouton **Oui** '
        'de sa proposition. La création et les réglages des zones se font dans Jardin Studio.\n\n'
        '🧪 Jardin entièrement simulé.',MAIN_KEYBOARD)

@owner_only
async def etat(update, context):
    data=await call('get_soil_moisture')
    lines=['🌿 **État de votre jardin**',f'🧪 Simulation · Jour **{data["sim_days"]}**',
        '🟢 Simulateur actif' if data['simulator_alive'] else '⚠️ Simulateur injoignable','']
    for z in data['zones']:
        level='sous le seuil configuré' if z['moisture']<z['threshold'] else 'au-dessus du seuil configuré'
        lines.extend(['🌱 **'+escape_md(zone_label(z))+'**',
            f'💧 Humidité simulée : **{z["moisture"]:.1f} %** — {level}',
            '🚰 Vanne : **'+('ouverte' if z['valve'] else 'fermée')+'**',
            '🕒 '+age_label(now()-z['last_measure'] if z['last_measure'] else None),''])
    lines.append(f'🛢 **Réservoir : {data["tank_litres"]} L / 100 L**')
    try:
        w=await call('get_weather_forecast')
        lines.append(f'🌦 Pluie prévue sur 24 h : **{w["rain_24h_mm"]} mm** · Open-Meteo')
    except Exception:lines.append('⚠️ Météo indisponible : nouvelles actions bloquées')
    days=max(7,float(setting('OBSERVATION_DAYS',7)))
    lines.append(f'🔒 Observation : **{data["sim_days"]} / {days:g} jours simulés**')
    lines.append('💧 Validations '+('activées' if setting('ALLOW_IRRIGATION','false')=='true' else 'désactivées'))
    with Session() as s:pending=list(s.scalars(select(Outbox).where(Outbox.status!='done')))
    lines.append(f'📬 Google : **{len(pending)} tâche(s) non terminée(s)**')
    last=data['last_run']
    if last:lines.append('Dernier arrosage : '+escape_md(last['zone'])+' · '+RUN_LABELS.get(last['status'],last['status']))
    lines.append('\nLes seuils sont des paramètres de simulation, pas un diagnostic de santé.')
    await reply(update,context,'\n'.join(lines))

@owner_only
async def plantes(update, context):
    with Session() as s:
        text = '\n\n'.join('🌱 **'+escape_md(z.name)+'**\n'+escape_md(z.plant)+'\nIdentifiant : `'+z.id+'`' for z in s.scalars(select(Zone).where(Zone.enabled.is_(True)).order_by(Zone.id)))
    await reply(update, context, '🌱 **Mes plantes et zones actives**\n\n'+(text or 'Aucune zone active. Ajoutez-en une dans Jardin Studio.'))

async def proposal_message(update, context, zone):
    p = await call('propose_irrigation', actor=str(update.effective_user.id), zone=zone)
    if not p['proposed']:
        await reply(update, context, 'Aucun arrosage propose : '+p['reason'])
        return
    keyboard = InlineKeyboardMarkup([[InlineKeyboardButton('Oui, valider', callback_data='yes:'+p['id']),
                                      InlineKeyboardButton('Non', callback_data='no:'+p['id'])]])
    with Session() as s:z=s.get(Zone,p['zone']);name=z.name if z else p['zone']
    await reply(update,context,'💧 **Proposition d’arrosage**\n\n🌱 '+escape_md(name)+f'\n⏱ **{p["duration"]} minutes simulées**\n\n'+escape_md(p['reason'])+'\n\n⌛ Valable 10 minutes réelles. Sans validation : aucune action.',keyboard)

@owner_only
async def arroser(update, context):
    if len(context.args) != 1:
        await choose_zone(update,context)
        return
    await proposal_message(update, context, context.args[0].lower())

async def choose_zone(update,context):
    with Session() as s:zones=list(s.scalars(select(Zone).where(Zone.enabled.is_(True)).order_by(Zone.id)))
    if not zones:
        await reply(update,context,'🌱 Aucune zone active. Ajoutez une zone dans le frontend.');return
    keyboard=InlineKeyboardMarkup([[InlineKeyboardButton('💧 '+z.name,callback_data='pick:'+z.id)] for z in zones]+[[InlineKeyboardButton('↩ Menu principal',callback_data='menu')]])
    await reply(update,context,'💧 **Quelle zone souhaitez-vous arroser ?**\n\nUne proposition sera préparée avant toute validation.',keyboard)

async def voice_menu(update,context):
    with Session() as s:on=value(s,'voice_'+str(update.effective_user.id),False)
    keys=InlineKeyboardMarkup([[InlineKeyboardButton('🔊 Activer',callback_data='voice:on'),InlineKeyboardButton('🔇 Désactiver',callback_data='voice:off')]])
    await reply(update,context,'🔊 **Réponses vocales**\n\nActuellement : **'+('activées' if on else 'désactivées')+'**',keys)

@owner_only
async def callback(update,context):
    q=update.callback_query;await q.answer();data=q.data or ''
    if data.startswith('source:'):
        from common.assets import safe_path
        from common.admin_models import Asset
        from common.security import require_asset,ADMIN
        aid=data.split(':',1)[1]
        if not re.fullmatch(r'[A-Za-z0-9_-]{1,48}',aid):return
        with Session() as s:
            asset=s.get(Asset,aid);require_asset(asset,ADMIN);path=safe_path(asset.path);name=asset.name
            if not asset.verified:await reply(update,context,'Source non vérifiée.');return
        if not path.is_file() or path.stat().st_size>49_000_000:
            await reply(update,context,'Source indisponible ou trop volumineuse pour Telegram. Consultez Jardin Studio.');return
        with path.open('rb') as stream:await update.effective_message.reply_document(document=stream,filename=name)
        return
    if data=='menu':await start(update,context);return
    if re.fullmatch(r'pick:[A-Za-z0-9_-]{1,48}',data):
        await proposal_message(update,context,data.split(':',1)[1]);return
    if data in ('voice:on','voice:off'):
        context.args=[data.split(':')[1]];await voix(update,context);return
    if not re.fullmatch(r'(yes|no):[a-f0-9]{32}',data):return
    decision,proposal_id=data.split(':')
    result=await call('start_irrigation',actor=str(update.effective_user.id),proposal_id=proposal_id,approved=decision=='yes')
    await q.edit_message_reply_markup(reply_markup=None)
    status=result['status']
    labels={'rejected':'✅ **Proposition refusée**\nAucun arrosage ne sera lancé.',
        'expired':'⌛ **Proposition expirée**\nDemandez une nouvelle proposition. Aucune action lancée.',
        'queued':'💧 **Validation enregistrée**\nArrosage en attente du simulateur. Vous recevrez le résultat à la fin.',
        'approved':'✅ **Proposition déjà validée**\nAucun nouvel ordre ajouté.',
        'blocked':'🔒 **Arrosage bloqué**\n'+escape_md(result.get('reason','Les paramètres ou conditions ont changé. Demandez une nouvelle proposition.'))}
    await reply(update,context,labels.get(status,'État de la proposition : '+RUN_LABELS.get(status,status)))

@owner_only
async def reservoir(update, context):
    if len(context.args) != 1:
        await reply(update, context, 'Usage : /reservoir 100 (litres simules, entre 0 et 100)')
        return
    result = await call('refill_simulated_tank', actor=str(update.effective_user.id), litres=float(context.args[0]))
    await reply(update, context, 'Reservoir simule : '+str(result['litres'])+' L')

@owner_only
async def voix(update, context):
    on = context.args == ['on']
    if context.args not in (['on'], ['off']):
        await voice_menu(update,context)
        return
    with Session.begin() as s:
        put(s, 'voice_'+str(update.effective_user.id), on)
    await reply(update, context, 'Reponses vocales '+('activees' if on else 'desactivees'))

@owner_only
async def rapport(update, context):
    if setting('GOOGLE_ENABLED', 'false').lower() != 'true':
        await reply(update, context, 'Google desactive. Configurez OAuth puis GOOGLE_ENABLED=true. Aucun mail envoye.')
        return
    job_id = 'manual-'+uid()
    with Session.begin() as s:
        s.add(Outbox(id=job_id, kind='report', payload='{}'))
        audit(s, 'rapport_demande', {'job': job_id}, update.effective_user.id)
    result = await call('dispatch', google=True, job_id=job_id)
    await reply(update, context, '📧 **Rapport Gmail**\n'+('Votre rapport HTML avec le robot jardinier a été envoyé.' if result['status']=='done' else 'Statut : '+RUN_LABELS.get(result['status'],result['status'])))

@owner_only
async def semaine(update, context):
    with Session() as s:plants=', '.join(z.name+' : '+z.plant for z in s.scalars(select(Zone).where(Zone.enabled.is_(True))))
    async with progress(update,context):
        result = await invoke_agent(update,context,{'question': 'Quelles taches de jardinage cette semaine pour les plantes de mes zones ? '
                                 'Zones actives : '+plants+'. Date locale : '+datetime.now(ZoneInfo(setting('TZ', 'Africa/Casablanca'))).isoformat(),
                                 'owner': str(update.effective_user.id)}, config={'recursion_limit':int(setting('AGENT_RECURSION_LIMIT',10))})
    await reply(update, context, result['answer'])

@owner_only
async def recherche(update, context):
    """Laboratoire local : même moteur et mêmes ACL que le web, sans LLM."""
    import shlex
    from common.service_client import rag_search as search_trace
    from common.security import ADMIN
    try:
        parts=shlex.split(' '.join(context.args));query=[];plant='';asset=''
        for part in parts:
            if part.startswith('--plante='):plant=part.split('=',1)[1]
            elif part.startswith('--document='):asset=part.split('=',1)[1]
            else:query.append(part)
        question=' '.join(query)
        if not 2<=len(question)<=2000:raise ValueError()
    except ValueError:
        await reply(update,context,'🔎 **Laboratoire de recherche**\nUsage : /recherche besoins en eau tomate\n' 
                    'Filtres facultatifs : --plante=tomate --document=identifiant\n'
                    'Recherche dans vos sources vérifiées, sans génération IA.');return
    async with progress(update,context):
        result=await asyncio.wait_for(asyncio.to_thread(search_trace,question,limit=5,plant=plant,asset_id=asset,principal=dict(ADMIN)),timeout=90)
    await reply(update,context,f'🔎 **Laboratoire** · {len(result["results"])} passage(s) · {result["elapsed_ms"]} ms')
    for warning in result.get('warnings',[]):await reply(update,context,escape_md(warning))
    for i,hit in enumerate(result['results'],1):
        scores=[]
        for key,label in [('lexical_score','BM25'),('vector_score','Similarité'),('rerank_score','Rerank'),('fusion_score','RRF')]:
            if hit.get(key) is not None:scores.append(f'{label} {hit[key]:.4f}')
        body=f'**{i}. '+escape_md(hit['title'])+'**\n'+escape_md(hit.get('plant',''))+'\n'+' · '.join(scores)+'\n\n'+hit['text'][:2400]
        body+='\n\nSource : '+escape_md(hit.get('file',''))+f' · page {hit.get("page",1)}'
        aid=hit.get('asset_id');keyboard=None
        if aid:keyboard=InlineKeyboardMarkup([[InlineKeyboardButton('Consulter la source',callback_data='source:'+aid)]])
        await reply(update,context,body,keyboard)
    if not result['results']:await reply(update,context,'Aucun passage retrouvé. Essayez une autre formulation ou vérifiez les filtres.')

@owner_only
async def orchestration(update, context):
    if not context.args:
        await reply(update,context,'🧭 **Orchestration LangGraph**\nchercher → repondre_ou_clarifier → memoriser\n'
                    'Messages libres, photos, vocaux et /semaine utilisent déjà cet agent.\n'
                    '/agent question : réponse avec trace des étapes et durées.\n'
                    '/recherche question : passages et scores, sans génération IA.\n'
                    'Les réglages administratifs restent dans Jardin Studio. Aucun arrosage n’est confirmé ici.');return
    question=' '.join(context.args)[:8000]
    from common.security import ADMIN
    async with progress(update,context):
        result=await invoke_agent(update,context,{'question':question,'image':None,'owner':str(update.effective_user.id),'principal':dict(ADMIN)},config={'recursion_limit':int(setting('AGENT_RECURSION_LIMIT',10))})
    await reply(update,context,result['answer'])
    timings=result.get('timings',{})
    await reply(update,context,'🧭 **Trace LangGraph**\nchercher → repondre_ou_clarifier → memoriser\n'+
                '\n'.join(escape_md(k)+f' : {v} ms' for k,v in timings.items())+
                f'\nPassages retrouvés : {len(result.get("docs",[]))}\nAucune action d’arrosage déclenchée.')

@owner_only
async def message(update, context):
    msg = update.effective_message
    shortcuts={'📊 État du jardin':etat,'🌱 Mes plantes':plantes,'💧 Arrosage':choose_zone,'📅 Ma semaine':semaine,'📧 Mon rapport':rapport,'🔊 Voix':voice_menu,'❓ Aide':start,'🔎 Recherche':recherche,'🧭 Orchestration':orchestration}
    if msg.text in shortcuts:
        await shortcuts[msg.text](update,context);return
    text = msg.text or msg.caption or 'Quels symptomes sont visibles sur cette photo ?'
    image = None
    if msg.voice:
        if msg.voice.duration > 90 or (msg.voice.file_size or 0)>10_000_000:
            await reply(update, context, 'Vocal limite a 90 secondes et 10 Mo.')
            return
        file = await msg.voice.get_file()
        data = bytes(await file.download_as_bytearray())
        async with progress(update,context):transcript = await transcribe(data)
        text = transcript['text']
        await msg.reply_text('Transcription : '+text)
        if transcript['uncertain']:
            await reply(update, context, 'Transcription incertaine. Reformulez en texte ; aucune action declenchee.')
            return
    if msg.photo:
        file = await msg.photo[-1].get_file()
        image = bytes(await file.download_as_bytearray())
        if len(image)>10_000_000:
            await reply(update, context, 'Photo limitee a 10 Mo.')
            return
    if text.strip().lower() in ('oui', 'yes', 'non', 'no', 'نعم', 'ايه', 'لا'):
        await reply(update, context, 'Utilisez le bouton Oui ou Non de la proposition concernee. '
                    'Un texte ou vocal seul ne declenche aucun ordre.')
        return
    # Les requetes libres sont informatives ; seul /arroser cree une proposition.
    async with progress(update,context):
        result = await invoke_agent(update,context,{'question': text[:8000], 'image': image,
                                 'owner': str(update.effective_user.id)}, config={'recursion_limit':int(setting('AGENT_RECURSION_LIMIT',10))})
    await reply(update, context, result['answer'])

def reports_unsubscribed():
    with Session() as s:return value(s,'reports_unsubscribed',False)

async def worker(context):
    owner = setting('TELEGRAM_OWNER_ID', '0')
    tz = ZoneInfo(setting('TZ', 'Africa/Casablanca'))
    current = datetime.now(tz)
    if setting('GOOGLE_ENABLED', 'false').lower() == 'true':
        if setting('REPORTS_AUTOMATIC','true')=='true' and not reports_unsubscribed() and current.weekday() == int(setting('REPORT_WEEKDAY', '6')) and current.hour >= int(setting('REPORT_HOUR', '20')):
            week_id = 'weekly-'+current.strftime('%G-%V')
            with Session.begin() as s:
                if not s.get(Outbox, week_id):
                    s.add(Outbox(id=week_id, kind='report', payload='{}'))
        with Session() as s:
            jobs = list(s.scalars(select(Outbox).where(Outbox.status == 'pending', Outbox.retry_at <= now()).limit(8)))
        for job in jobs:
            try:
                result = await call('dispatch', google=True, job_id=job.id)
                if result['status'] in ('needs_review', 'retry'):
                    await notify_once(context, 'google-'+job.id, 'Connexion Google en echec : '+job.id+'. Voir /etat et journaux.')
            except Exception as e:
                await notify_once(context, 'google-'+job.id, 'Google indisponible : tache conservee '+job.id)
                with Session.begin() as s:
                    row = s.get(Outbox, job.id)
                    if row and row.status == 'pending':
                        row.error, row.retry_at = type(e).__name__, now()+600
    with Session() as s:
        finished=list(s.scalars(select(Run).where(Run.status.in_(['completed','interrupted','refused'])).order_by(Run.ended.desc()).limit(20)))
    for r in finished:
        with Session() as s:
            if value(s,'notified_run_'+r.id,False):continue
            z=s.get(Zone,r.zone);name=z.name if z else r.zone
        body='💧 **Arrosage '+RUN_LABELS.get(r.status,r.status)+'**\n\n🌱 '+escape_md(name)+f'\n⏱ {r.elapsed:.1f} minutes simulées\n🛢 {r.litres:.2f} litres simulés consommés'
        if r.error:body+='\n'+escape_md(r.error)
        for part in telegram_chunks(body):await context.bot.send_message(chat_id=int(owner),text=part,parse_mode='HTML')
        with Session.begin() as s:put(s,'notified_run_'+r.id,True)
    from common.maintenance import prune_private_history
    prune_private_history()
    # Propositions periodiques uniquement. L'alerte ne confirme jamais une action.
    with Session() as s:
        last = value(s, 'last_alert', 0)
    if now()-last > max(3600, float(setting('ALERT_INTERVAL_HOURS', '24'))*3600):
        with Session.begin() as s:
            put(s, 'last_alert', now())
            zones = [z.id for z in s.scalars(select(Zone).where(Zone.enabled.is_(True)))]
        for zone in zones:
            try:
                p = await call('propose_irrigation', actor=owner, zone=zone)
                if p['proposed']:
                    keys = InlineKeyboardMarkup([[InlineKeyboardButton('Oui', callback_data='yes:'+p['id']),
                                                  InlineKeyboardButton('Non', callback_data='no:'+p['id'])]])
                    body=f'💧 **Proposition automatique — {zone}**\n\n{p["duration"]} minutes simulées\n'+escape_md(p['reason'])+'\n\nValidation requise. Expiration : 10 minutes réelles.'
                    for i,part in enumerate(telegram_chunks(body)):
                        await context.bot.send_message(chat_id=int(owner),text=part,parse_mode='HTML',reply_markup=keys if i==0 else None)
            except Exception:
                log.warning('Proposition periodique indisponible pour %s', zone)

async def notify_once(context, key, text):
    with Session.begin() as s:
        if value(s, key, False):
            return
        put(s, key, True)
    await context.bot.send_message(chat_id=int(setting('TELEGRAM_OWNER_ID')), text=text)

async def errors(update, context):
    log.error('Erreur du bot : %s', type(context.error).__name__)

async def post_init(app):
    try:
        owner=int(setting('TELEGRAM_OWNER_ID','0'))
        commands=[BotCommand(k,v) for k,v in [('start','Ouvrir le menu'),('etat','État du jardin'),
            ('plantes','Mes plantes et zones'),('arroser','Choisir une zone à arroser'),('semaine','Ma semaine'),
            ('recherche','Laboratoire : passages et scores'),('agent','Agent avec trace des étapes'),('orchestration','Comprendre le parcours de l’agent'),('rapport','Recevoir mon rapport Gmail'),('voix','Activer ou désactiver la voix'),('aide','Aide')]]
        await app.bot.set_my_commands(commands,scope=BotCommandScopeChat(owner))
        await app.bot.set_chat_menu_button(chat_id=owner,menu_button=MenuButtonCommands())
    except Exception as error:log.warning('Menu Telegram error=%s',type(error).__name__)
    app.job_queue.run_repeating(worker, interval=60, first=30, job_kwargs={'max_instances': 1})

def main():
    logging.basicConfig(level=logging.INFO)
    logging.getLogger('httpx').setLevel(logging.WARNING)
    logging.getLogger('httpcore').setLevel(logging.WARNING)
    bootstrap()
    token = setting('TELEGRAM_BOT_TOKEN', '')
    owner = setting('TELEGRAM_OWNER_ID', '0')
    if not token or owner == '0':
        log.warning('Bot non configure : renseigner TELEGRAM_BOT_TOKEN et TELEGRAM_OWNER_ID dans .env')
        # Pas de boucle de crash : les autres services peuvent fonctionner seuls.
        import time
        while True:
            time.sleep(30)
    app = Application.builder().token(token).concurrent_updates(4).post_init(post_init).build()
    for command, fn in {'start': start, 'aide': start, 'etat': etat, 'plantes': plantes, 'arroser': arroser,
                        'semaine': semaine, 'voix': voix, 'rapport': rapport, 'reservoir': reservoir,
                        'recherche': recherche, 'agent': orchestration, 'orchestration': orchestration}.items():
        app.add_handler(CommandHandler(command, fn))
    app.add_handler(CallbackQueryHandler(callback))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND | filters.PHOTO | filters.VOICE, message))
    app.add_error_handler(errors)
    app.run_polling(drop_pending_updates=True)

if __name__ == '__main__':
    main()
