"""Même rapport structuré pour Gmail manuel/automatique et aperçu local."""
import base64
import html
from datetime import datetime
from email.message import EmailMessage
from pathlib import Path
from zoneinfo import ZoneInfo
from sqlalchemy import select
from common.db import Session, Run, Zone, Audit, Measurement, Proposal, value, now
from common.settings import get as setting
from common.presentation import RUN_LABELS

ROBOT=Path(__file__).resolve().parents[1]/'static/robot-jardinier.png'
E=lambda x:html.escape(str(x),quote=True)


def local_date(timestamp):
    return datetime.fromtimestamp(timestamp,ZoneInfo(setting('TZ','Africa/Casablanca'))).strftime('%d/%m/%Y à %H:%M')


def report_data(weather=None):
    end=now();since=end-7*86400
    with Session() as s:
        runs=list(s.scalars(select(Run).where(Run.created>=since).order_by(Run.created)))
        zones=[]
        for z in s.scalars(select(Zone).order_by(Zone.id)):
            vals=list(s.scalars(select(Measurement.moisture).where(Measurement.zone==z.id,Measurement.at>=since)))
            zones.append({'name':z.name,'plant':z.plant,'enabled':z.enabled,'moisture':z.moisture,'threshold':z.threshold,
                          'valve':z.valve,'age':max(0,int(end-z.last_measure)) if z.last_measure else None,
                          'litres':sum(r.litres for r in runs if r.zone==z.id),'min':min(vals) if vals else None,
                          'max':max(vals) if vals else None,'low':sum(v<z.threshold for v in vals)})
        names={z.id:z.name for z in s.scalars(select(Zone))}
        activity=[{'zone':names.get(r.zone,r.zone),'date':local_date(r.started or r.created),'requested':r.duration,
                   'elapsed':r.elapsed,'litres':r.litres,'status':RUN_LABELS.get(r.status,r.status),'reason':r.error or ''} for r in runs]
        proposals=[{'zone':names.get(p.zone,p.zone),'date':local_date(p.created),'status':RUN_LABELS.get(p.status,p.status),
                    'reason':p.reason} for p in s.scalars(select(Proposal).where(Proposal.created>=since,
                    Proposal.status.in_(['rejected','expired','blocked'])).order_by(Proposal.created))]
        alerts=[{'date':local_date(a.at),'label':a.event.replace('_',' ')} for a in s.scalars(select(Audit).where(Audit.at>=since,
                    Audit.event.in_(['hypothese_photo','execution_refusee','incident_reprise','action_bloquee'])).limit(50))]
        for z in zones:
            if z['enabled'] and (z['age'] is None or z['age']>1800):alerts.append({'date':local_date(end),'label':z['name']+' : mesure absente ou ancienne'})
        tank=value(s,'tank',0);days=value(s,'clock',{}).get('sim_seconds',0)/86400
    if weather is None:
        try:
            from common.weather import forecast
            weather=forecast()
        except Exception:weather={}
    return {'from':local_date(since),'to':local_date(end),'timezone':setting('TZ','Africa/Casablanca'),
            'days':days,'tank':tank,'zones':zones,'runs':activity,'proposals':proposals,'alerts':alerts,
            'total':sum(r['litres'] for r in activity),'weather':weather}


def render_report(data,image_src='cid:robot-jardinier'):
    d=data
    text=['JARDIN INTELLIGENT — RAPPORT DE SIMULATION',f"Période réelle : {d['from']} — {d['to']} ({d['timezone']})",
          f"Avancement : {d['days']:.2f} jours simulés | Réservoir : {d['tank']:.2f} L / 100 L",
          f"Eau consommée sur la période réelle : {d['total']:.2f} litres simulés",'\nZONES']
    cards=[]
    for z in d['zones']:
        label='désactivée' if not z['enabled'] else ('sous le seuil configuré' if z['moisture']<z['threshold'] else 'au-dessus du seuil configuré')
        age='Aucune mesure' if z['age'] is None else f"Mesure il y a {z['age']} secondes réelles"
        line=f"{z['name']} — {z['plant']} : {z['moisture']:.1f}% · {label} · vanne {'ouverte' if z['valve'] else 'fermée'} · {z['litres']:.2f} L"
        evolution=f"Min. {z['min']:.1f}% · Max. {z['max']:.1f}% · {z['low']} mesures sous le seuil" if z['min'] is not None else 'Pas encore d’historique de mesures'
        text.extend([line,age,evolution])
        cards.append(f'''<tr><td style="padding:18px 0;border-bottom:1px solid #e2e8dc"><strong style="font-size:17px;color:#214a38">{E(z['name'])}</strong>
            <span style="color:#738272"> · {E(z['plant'])}</span><p style="font-size:24px;color:#214a38;margin:10px 0">{z['moisture']:.1f}<span style="font-size:14px"> % d’humidité simulée</span></p>
            <p style="margin:4px 0;color:#6b765e">{E(label.capitalize())} · Vanne {'ouverte' if z['valve'] else 'fermée'}</p>
            <p style="margin:4px 0;color:#6b765e">{z['litres']:.2f} L simulés consommés · {E(age)}</p><small style="color:#7c8879">{E(evolution)}</small></td></tr>''')
    def items(rows,empty):
        return ''.join('<p style="padding:12px;background:#f5f7f0;border-radius:8px;margin:8px 0;color:#405a46">'+E(row)+'</p>' for row in rows) or '<p style="color:#76816f">'+empty+'</p>'
    run_lines=[f"{r['date']} · {r['zone']} · {r['status']} · {r['elapsed']:.1f} / {r['requested']} min simulées · {r['litres']:.2f} L. {r['reason']}" for r in d['runs']]
    proposal_lines=[f"{p['date']} · {p['zone']} · proposition {p['status']}. {p['reason']}" for p in d['proposals']]
    alert_lines=[f"{a['date']} · {a['label']}" for a in d['alerts']]
    weather=d['weather']
    forecast_line=(f"Pluie prévue sur les prochaines 24 h : {weather['rain_24h_mm']} mm. Source : {weather.get('source','Open-Meteo')}." if 'rain_24h_mm' in weather else 'Météo indisponible : les nouvelles actions restent bloquées.')
    plan=forecast_line+' Consultez « Ma semaine » pour les tâches documentées. Aucun arrosage futur n’est engagé sans votre validation.'
    text+=['\nARROSAGES']+(run_lines or ['Aucun arrosage sur la période.'])+['\nPROPOSITIONS REFUSÉES, EXPIRÉES OU BLOQUÉES']+(proposal_lines or ['Aucune.'])+['\nALERTES']+(alert_lines or ['Aucun incident enregistré.'])+['\nSEMAINE SUIVANTE',plan,'\nParamètres de démonstration à calibrer ; aucune prescription agronomique.']
    from common.unsubscribe import unsubscribe_url
    unsubscribe=unsubscribe_url()
    markup=f'''<!doctype html><html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="color-scheme" content="light dark"><meta name="supported-color-schemes" content="light dark"><title>Votre jardin en un regard</title>
<style>:root{{color-scheme:light dark;supported-color-schemes:light dark}}@media only screen and (max-width:600px){{.outer{{padding:8px!important}}.content{{padding:20px 16px!important}}.headline{{font-size:28px!important}}.metric{{font-size:27px!important}}}}@media(prefers-color-scheme:dark){{.canvas{{background:#101c18!important}}.sheet{{background:#192b24!important;color:#edf5e7!important}}.muted{{color:#c4d1bc!important}}.hero{{background:#214b39!important;color:#fff!important}}.stat-green{{background:#2b4937!important;color:#eaf7d8!important}}.stat-gold{{background:#4b402c!important;color:#fff1d7!important}}.content h2,.content strong{{color:#e4f0d9!important}}.sheet p,.sheet small{{color:#c4d1bc!important}}}}</style></head>
<body class="canvas" style="margin:0;padding:0;background:#edf2e8;font-family:Arial,Helvetica,sans-serif;color:#244635"><div style="display:none;max-height:0;overflow:hidden">{d['total']:.2f} L consommés · {d['tank']:.2f} L disponibles · Votre rapport de simulation.</div>
<table role="presentation" class="canvas" width="100%" cellspacing="0" cellpadding="0" style="width:100%;background:#edf2e8"><tr><td class="outer" align="center" style="padding:16px 8px">
<table role="presentation" class="sheet" width="680" cellspacing="0" cellpadding="0" style="width:100%;max-width:680px;background:#fff;border-radius:16px;overflow:hidden;color:#244635">
<tr><td class="content" style="padding:20px 24px"><table role="presentation" width="100%" style="width:100%"><tr><td style="font-weight:bold;font-size:16px;letter-spacing:1px">JARDIN<span style="color:#74895a">STUDIO</span></td><td align="right" style="font-size:11px;color:#507340">● SIMULATION</td></tr></table></td></tr>
<tr><td class="hero content" style="padding:24px;background:#214b39;color:#fff"><p style="font-size:11px;letter-spacing:2px;margin:0 0 12px;color:#d5edba">LE JOURNAL DE VOTRE JARDIN</p><h1 class="headline" style="font-size:36px;line-height:1.12;margin:0;letter-spacing:-1px;color:#fff">Votre jardin,<br>en un regard.</h1><p style="font-size:15px;line-height:1.6;margin:12px 0 0;color:#e7f0dc">L’eau, les zones et les décisions de votre semaine.</p></td></tr>
<tr><td style="padding:0"><img src="{E(image_src)}" width="680" alt="Votre compagnon jardinier, un robot vert souriant" style="width:100%;height:auto;display:block;border:0"></td></tr>
<tr><td class="content" style="padding:24px"><p class="muted" style="font-size:12px;color:#687b5c;margin:0 0 18px;line-height:1.6">PÉRIODE RÉELLE · {E(d['timezone'])}<br>{E(d['from'])} → {E(d['to'])}</p>
<table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="width:100%;table-layout:fixed"><tr><td class="stat-green" style="padding:18px 14px;background:#e7f1d7;border-radius:12px 0 0 12px;vertical-align:top;color:#214b39"><small style="font-size:10px;letter-spacing:.5px">EAU CONSOMMÉE</small><p class="metric" style="font-size:34px;line-height:1.2;font-weight:bold;margin:12px 0 8px;color:inherit">{d['total']:.2f} L</p><small style="font-size:12px">litres simulés</small></td><td class="stat-gold" style="padding:18px 14px;background:#fff0d9;border-radius:0 12px 12px 0;vertical-align:top;color:#6a4d23"><small style="font-size:10px;letter-spacing:.5px">RÉSERVOIR DISPONIBLE</small><p class="metric" style="font-size:34px;line-height:1.2;font-weight:bold;margin:12px 0 8px;color:inherit">{d['tank']:.2f} L</p><small style="font-size:12px">sur 100 L simulés</small></td></tr></table>
<p class="muted" style="font-size:12px;line-height:1.7;color:#687b5c;margin:18px 0 24px">Avancement : <strong>{d['days']:.2f} jours simulés</strong>. Ce rapport couvre 7 jours réels. Les durées d’arrosage ci-dessous sont en minutes simulées.</p>
<h2 style="font-size:22px;line-height:1.3;margin:28px 0 8px;color:#244635">Chaque zone, au bon niveau</h2><table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="width:100%">{''.join(cards)}</table>
<h2 style="font-size:22px;margin:28px 0 12px;color:#244635">Les arrosages</h2>{items(run_lines,'Aucun arrosage sur cette période.')}
<h2 style="font-size:22px;margin:28px 0 12px;color:#244635">Les propositions non exécutées</h2>{items(proposal_lines,'Aucune proposition refusée, expirée ou bloquée.')}
<h2 style="font-size:22px;margin:28px 0 12px;color:#244635">À votre attention</h2>{items(alert_lines,'Aucun incident enregistré.')}
<h2 style="font-size:22px;margin:28px 0 12px;color:#244635">Et ensuite ?</h2><p class="muted" style="font-size:14px;line-height:1.8;color:#596d51">{E(plan)}</p></td></tr>
<tr><td class="content hero" style="padding:24px;background:#214b39;color:#e1edda"><strong style="color:#fff;font-size:16px">Votre jardin. Vos décisions.</strong><p style="font-size:12px;line-height:1.8;color:#e1edda;margin:10px 0">Simulation uniquement. Les paramètres doivent être calibrés ; ils ne constituent pas une prescription agronomique.</p><a href="{E(unsubscribe)}" style="display:inline-block;color:#e6f4d2;text-decoration:underline;font-size:12px">Désactiver les rapports automatiques</a><p style="font-size:11px;color:#d1e1c4;margin:14px 0 0">Jardin Studio 4.0 · Accès privé</p></td></tr></table></td></tr></table></body></html>'''
    text+=['\nDésactiver les rapports automatiques : '+unsubscribe]
    return '\n'.join(text),markup


def weekly_report():
    return render_report(report_data())[0]


def build_report_message(recipient,sender,job_id,data=None):
    text,markup=render_report(data or report_data())
    mail=EmailMessage();mail['To']=recipient;mail['From']=sender
    mail['Subject']='🌿 Jardin intelligent — votre rapport de simulation'
    mail['Message-ID']=f'<jardin-{job_id}@jardin.local>'
    mail.set_content(text);mail.add_alternative(markup,subtype='html')
    mail.get_payload()[-1].add_related(ROBOT.read_bytes(),maintype='image',subtype='png',
        cid='<robot-jardinier>',filename='robot-jardinier.png',disposition='inline')
    return mail


def preview_report(data=None):
    image='data:image/png;base64,'+base64.b64encode(ROBOT.read_bytes()).decode()
    return render_report(data or report_data(),image_src=image)[1]
