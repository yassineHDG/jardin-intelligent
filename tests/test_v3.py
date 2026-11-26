import asyncio
import json
from email import policy
from email.parser import BytesParser
from types import SimpleNamespace
from unittest.mock import AsyncMock
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select,text
from admin.api import app
from common.db import Session,Zone,Run,Proposal,Outbox,engine,bootstrap,value,now
from common.zones import update_zone,serialize_zone
from common.policy import propose,confirm
from common.status import status
from common.presentation import telegram_html,telegram_chunks,plain_text
from common.report import report_data,render_report,build_report_message
from simulateur.main import tick

OWNER='123456'
ZONE={'name':'Potager sud','plant':'Tomates et basilic','threshold':35,'duration':8,'flow':0.6,'dry_rate':0.3,'gain':0.9,'enabled':True,'initial_moisture':42}

def client():
    c=TestClient(app);c.__enter__()
    r=c.post('/api/auth/setup',json={'password':'mot-de-passe-v3-test'});c.headers['X-CSRF-Token']=r.json()['csrf']
    return c


def test_zone_api_auth_validation_persistence_and_visibility(weather):
    with TestClient(app) as c:
        assert c.post('/api/zones',json=ZONE).status_code==401
    c=client()
    try:
        r=c.post('/api/zones',json=ZONE);assert r.status_code==200,r.text
        z=r.json();assert z['id'].startswith('zone_');assert z['last_measure']==0
        assert any(a['id']==z['id'] for a in status()['zones'])
        assert propose(OWNER,z['id'],weather)['proposed'] is False
        tick(900,weather)
        with Session() as s:assert s.get(Zone,z['id']).last_measure>0
        assert c.post('/api/zones',json={**ZONE,'duration':31}).status_code==422
        assert c.post('/api/zones',json={**ZONE,'flow':0}).status_code==422
        assert c.post('/api/zones',json={**ZONE,'initial_moisture':101}).status_code==422
        assert c.post('/api/zones',json={**ZONE,'name':'  '}).status_code==422
        c.headers.pop('X-CSRF-Token')
        assert c.post('/api/zones',json=ZONE).status_code==403
    finally:c.__exit__(None,None,None)


def test_zone_disable_keeps_history_invalidates_proposal_and_stops_simulation(weather):
    p=propose(OWNER,'zone1',weather)
    with Session.begin() as s:
        z=s.get(Zone,'zone1');data=serialize_zone(z);revision=z.revision;before=z.moisture
        s.add(Run(id='historique',zone=z.id,duration=5,status='completed',litres=2.5))
    updates={k:data[k] for k in ('name','plant','threshold','duration','flow','dry_rate','gain','enabled')};updates['enabled']=False
    update_zone('zone1',updates,revision)
    tick(900,weather)
    with Session() as s:
        assert s.get(Zone,'zone1').moisture==before
        assert s.get(Run,'historique').litres==2.5
        assert s.get(Proposal,p['id']).status=='blocked'
    assert confirm(OWNER,p['id'],True,weather)['status']=='blocked'
    assert propose(OWNER,'zone1',weather)['proposed'] is False
    assert all(z['id']!='zone1' for z in status()['zones'])
    updates['enabled']=True;update_zone('zone1',updates,revision+1)
    assert any(z['id']=='zone1' for z in status()['zones'])


def test_zone_busy_and_stale_revision_conflicts(weather):
    c=client()
    try:
        z=c.get('/api/zones').json()[0]
        fields={k:z[k] for k in ('name','plant','threshold','duration','flow','dry_rate','gain','enabled','revision')}
        p=propose(OWNER,z['id'],weather);confirm(OWNER,p['id'],True,weather)
        assert c.put('/api/zones/'+z['id'],json={**fields,'enabled':False}).status_code==409
        tick(600,weather)
        assert c.put('/api/zones/'+z['id'],json=fields).status_code==200
        assert c.put('/api/zones/'+z['id'],json=fields).status_code==409
    finally:c.__exit__(None,None,None)


def test_additive_migration_preserves_v2_state():
    with engine.begin() as conn:
        conn.execute(text('ALTER TABLE zones DROP COLUMN enabled'))
        conn.execute(text('ALTER TABLE zones DROP COLUMN revision'))
    bootstrap();bootstrap()
    with Session() as s:
        assert s.get(Zone,'zone1').enabled is True
        assert s.get(Zone,'zone1').revision==1
        assert value(s,'tank')==100
        assert value(s,'clock')['sim_seconds']==7*86400


def test_email_mime_html_inline_image_and_escaped_data(weather):
    with Session.begin() as s:s.get(Zone,'zone1').name='<script>danger</script>'
    data=report_data(weather);text_body,markup=render_report(data)
    assert 'jours simulés' in markup and 'PÉRIODE RÉELLE' in markup
    assert '<script>danger</script>' not in markup
    assert '&lt;script&gt;' in markup
    mail=build_report_message('recipient@example.com','sender@example.com','test-1',data)
    parsed=BytesParser(policy=policy.default).parsebytes(mail.as_bytes())
    assert parsed.get_body(preferencelist=('plain',)).get_content().startswith('JARDIN')
    assert 'cid:robot-jardinier' in parsed.get_body(preferencelist=('html',)).get_content()
    image=next(p for p in parsed.walk() if p.get_content_type()=='image/png')
    assert image['Content-ID']=='<robot-jardinier>'
    assert image.get_filename()=='robot-jardinier.png'
    assert image.get_content_disposition()=='inline'


@pytest.mark.parametrize('markdown,expected',[
    ('# Titre\n\n**Gras** et *italique*','<b>Gras</b>'),
    ('[Lien](https://example.com?a=1&b=2)','href="https://example.com?a=1&amp;b=2"'),
    ('```python\nx < 3\n```','<pre>x &lt; 3</pre>'),
    ('| Zone | Eau |\n|---|---|\n| Sud | 5 L |','<b>Zone</b> : Sud'),
    ('<script>alert(1)</script>','&lt;script&gt;')])
def test_telegram_markdown(markdown,expected):
    assert expected in telegram_html(markdown)


def test_telegram_long_messages_keep_balanced_tags_and_all_content():
    from xml.etree import ElementTree
    content='**'+('🌱 Humidité < 30 % & mesure. '*600)+'**'
    chunks=telegram_chunks(content)
    assert len(chunks)>2
    for part in chunks:
        assert len(part.encode('utf-16-le'))//2<=3500
        ElementTree.fromstring('<root>'+part+'</root>')
    assert ''.join(plain_text_part(c) for c in chunks)==plain_text(content)


def plain_text_part(content):
    from html.parser import HTMLParser
    class P(HTMLParser):
        def __init__(self):super().__init__();self.parts=[]
        def handle_data(self,data):self.parts.append(data)
    p=P();p.feed(content);return ''.join(p.parts)


def test_rerank_rejects_irrelevant_passage(monkeypatch):
    from common.db import Document
    import common.retrieval as r
    with Session.begin() as s:s.add(Document(id='bad',title='Simulation',source='simulation.md',page=1,text='eau irrigation simulation',verified=True))
    monkeypatch.setenv('RERANK_ENABLED','true')
    monkeypatch.setattr(r,'rerank_model',lambda _:SimpleNamespace(predict=lambda pairs:[-6.89]*len(pairs)))
    result=r.search_trace('eau tomate')
    assert result['results']==[];assert result['filtered']==1;assert 'rerank_ms' in result['timings']


def test_text_diagnostic_clarifies_without_model_or_retrieval(monkeypatch):
    import app.agent as agent
    monkeypatch.setattr(agent,'search_trace',lambda *a:pytest.fail('recherche inutile'))
    result=asyncio.run(agent.graph.ainvoke({'question':'Ma plante va mal. Quelle maladie a-t-elle ?','owner':OWNER}))
    assert 'Quelle est son espèce' in result['answer']


def test_generation_failure_never_displays_treatments(monkeypatch):
    import app.agent as agent
    from app.llm import ModelUnavailable
    async def fail(*args):raise ModelUnavailable('texte','temporary','ref-test')
    monkeypatch.setattr(agent,'generate',fail)
    result=asyncio.run(agent.answer({'question':'Quels sont les besoins en eau ?','docs':[{'title':'Tomate','page':9,'text':'Traitement Propamocarbe HCl','source':'tomate.pdf'}]}))
    assert 'Propamocarbe' not in result['answer'];assert 'ref-test' in result['answer']
    assert 'Sources utilisées' not in result['answer']


def test_photo_failure_does_not_search_tomatoes(monkeypatch):
    import app.agent as agent
    from app.llm import ModelUnavailable
    async def fail(*args):raise ModelUnavailable('photo','temporary','photo-ref')
    monkeypatch.setattr(agent,'generate',fail)
    monkeypatch.setattr(agent,'search_trace',lambda *a:pytest.fail('ne pas rechercher après échec photo'))
    result=asyncio.run(agent.graph.ainvoke({'question':'Que voyez-vous ?','image':b'fake','owner':OWNER}))
    assert 'Analyse photo non aboutie' in result['answer'];assert result['docs']==[]


def test_photo_carrots_excludes_tomato_references(monkeypatch):
    import app.agent as agent
    async def observe(*args):return json.dumps({'observation':'Carottes récoltées.','plant':'carotte','uncertainty':'Variété inconnue.'})
    monkeypatch.setattr(agent,'generate',observe)
    monkeypatch.setattr(agent,'search_trace',lambda *args:{'results':[{'title':'Tomate','plant':'tomate','text':'Maladie de tomate','page':9,'source':'tomate.pdf'}],'elapsed_ms':1})
    result=asyncio.run(agent.graph.ainvoke({'question':'Que voyez-vous ?','image':b'fake','owner':OWNER}))
    assert 'Carottes récoltées' in result['answer'];assert 'Aucune référence' in result['answer'];assert result['docs']==[]


def test_only_used_valid_citations_are_shown():
    from app.agent import cited_answer
    docs=[{'title':'Tomate','page':7,'source':'tomate.pdf'},{'title':'Simulation','page':1,'source':'simulation.md'}]
    result=cited_answer('Réponse [1] et référence inexistante [9].',docs)
    assert '[9]' not in result;assert 'simulation.md' not in result;assert 'tomate.pdf' in result


def test_llm_retries_transient_errors_without_logging_secrets(monkeypatch,caplog):
    from app.llm import bounded,ModelUnavailable
    from google.genai.errors import ServerError,ClientError
    calls=[]
    async def request():
        calls.append(1)
        if len(calls)<2:raise ServerError(503,{'error':{'message':'secret-private-prompt'}})
        return 'ok'
    async def no_wait(_):return None
    monkeypatch.setattr('app.llm.asyncio.sleep',no_wait)
    assert asyncio.run(bounded('texte','fake-model',request))=='ok';assert len(calls)==2
    assert 'secret-private-prompt' not in caplog.text
    async def invalid():raise ClientError(403,{'error':{'message':'secret-key'}})
    with pytest.raises(ModelUnavailable) as e:asyncio.run(bounded('texte','fake-model',invalid))
    assert e.value.reason=='credentials';assert 'secret-key' not in caplog.text


def test_llm_deadline_is_enforced(monkeypatch):
    import app.llm as llm
    from app.llm import ModelUnavailable
    async def hangs():raise TimeoutError('private-data')
    monkeypatch.setenv('LLM_RETRIES','0')
    with pytest.raises(ModelUnavailable) as e:asyncio.run(llm.bounded('transcription','test',hangs))
    assert e.value.reason=='timeout' and e.value.operation=='transcription'


def test_menu_callbacks_remain_owner_only(monkeypatch):
    import app.bot as bot
    called=AsyncMock();monkeypatch.setattr(bot,'call',called)
    msg=SimpleNamespace(reply_text=AsyncMock())
    update=SimpleNamespace(effective_user=SimpleNamespace(id=999),effective_chat=SimpleNamespace(type='private'),effective_message=msg,
        callback_query=SimpleNamespace(data='yes:'+'a'*32,answer=AsyncMock()))
    asyncio.run(bot.callback(update,SimpleNamespace(args=[])))
    called.assert_not_awaited()


def test_plain_yes_never_calls_action(monkeypatch):
    import app.bot as bot
    called=AsyncMock();monkeypatch.setattr(bot,'call',called)
    msg=SimpleNamespace(text='oui',caption=None,photo=None,voice=None,reply_text=AsyncMock())
    update=SimpleNamespace(effective_user=SimpleNamespace(id=int(OWNER)),effective_chat=SimpleNamespace(type='private'),effective_message=msg)
    asyncio.run(bot.message(update,SimpleNamespace(args=[])))
    called.assert_not_awaited();assert 'bouton' in msg.reply_text.call_args.args[0]


def test_bot_menu_registered_without_zone_configuration():
    from app.bot import post_init
    b=SimpleNamespace(set_my_commands=AsyncMock(),set_chat_menu_button=AsyncMock())
    app=SimpleNamespace(bot=b,job_queue=SimpleNamespace(run_repeating=lambda *a,**kw:None))
    asyncio.run(post_init(app))
    commands=b.set_my_commands.call_args.args[0]
    assert {'etat','plantes','arroser','rapport'}<={c.command for c in commands}
    assert not any('ajouter' in c.command for c in commands)


def test_arrosage_consumption_and_calendar_job_end_to_end(weather):
    p=propose(OWNER,'zone1',weather)
    assert confirm(OWNER,p['id'],True,weather)['status']=='queued'
    tick(600,weather)
    with Session() as s:
        r=s.get(Run,p['id']);assert r.status=='completed';assert r.litres==5
        assert value(s,'tank')==95
        assert s.get(Outbox,'calendar-'+p['id']).kind=='calendar'
        assert s.get(Proposal,p['id']).status=='approved'
    assert confirm(OWNER,p['id'],True,weather)['duplicate'] is True


def test_update_script_copy_preserves_data_secrets_and_configuration(tmp_path):
    import importlib.util
    from pathlib import Path
    spec=importlib.util.spec_from_file_location('update_v3',Path(__file__).resolve().parents[1]/'scripts/update_v3.py')
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    source=tmp_path/'new';target=tmp_path/'existing'
    for root in (source,target):
        for name in ('data','secrets','frontend/node_modules','app'):(root/name).mkdir(parents=True,exist_ok=True)
    for name in ('.env','data/document.pdf','secrets/token.json'):
        (target/name).write_text('valeur-existante');(source/name).write_text('ne-pas-copier')
    (source/'app/bot.py').write_text('code-v3')
    (source/'frontend/node_modules/cache').write_text('cache')
    module.copy_code(source,target)
    for name in ('.env','data/document.pdf','secrets/token.json'):assert (target/name).read_text()=='valeur-existante'
    assert (target/'app/bot.py').read_text()=='code-v3'
    assert not (target/'frontend/node_modules/cache').exists()


def test_agent_stream_none_steps_no_longer_crash_admin(monkeypatch):
    import app.agent as agent
    async def stream(*args,**kwargs):
        yield None
        yield {'chercher':None}
        yield {'repondre_ou_clarifier':{'answer':'Réponse de test'}}
        yield {'memoriser':None}
    monkeypatch.setattr(agent.graph,'astream',stream)
    c=client()
    try:
        result=c.post('/api/agent/test',json={'query':'Question de test'})
        assert result.status_code==200,result.text
        assert result.json()['answer']=='Réponse de test'
        assert result.json()['actions_executed'] is False
    finally:c.__exit__(None,None,None)
