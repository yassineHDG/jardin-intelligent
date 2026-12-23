import asyncio
import hashlib
import io
import json
from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock
import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import select,event
from admin.api import app
from common.db import Session,Audit,Document,Zone,Run,now,engine
from common.admin_models import Asset,Metric,ApiCredential
from common.zone_images import ZoneImage

@pytest.fixture
def owner():
    with TestClient(app) as c:
        response=c.post('/api/auth/setup',json={'password':'v5-test-owner-password'})
        assert response.status_code==200
        c.headers['X-CSRF-Token']=response.json()['csrf']
        yield c


def seed_pages():
    with Session.begin() as s:
        for i in range(107):
            s.add(Asset(id=f'v5-{i:03}',path=f'docs/v5-{i:03}.md',name=f'page-v5-{i:03}.md',kind='document',sha256='0'*64,size=1,meta='{}',verified=True,created=1000+i))
            s.add(Audit(actor='v5-page-test',event='muse_operation',detail='{}',at=1000+i))
            s.add(Metric(operation='recherche',reference=f'v5-page-{i:03}',elapsed_ms=1,outcome='ok',model='local',at=1000+i))

@pytest.mark.parametrize('path,key,query',[('/security/documents','items','page-v5-'),('/security/events','items','v5-page-test'),('/diagnostics','samples','v5-page-')])
def test_pagination_sql_bounded_filters_and_disjoint_pages(owner,path,key,query):
    seed_pages();seen=[];statements=[]
    def capture(conn,cursor,statement,params,context,many):statements.append(statement)
    event.listen(engine,'before_cursor_execute',capture)
    try:
        for page,size in [(1,50),(2,50),(3,7)]:
            r=owner.get('/api'+path,params={'page':page,'q':query});assert r.status_code==200,r.text
            data=r.json();assert data['total']==107;assert data['page_size']==50;assert len(data[key])==size
            seen.extend(row['id'] for row in data[key])
    finally:event.remove(engine,'before_cursor_execute',capture)
    assert len(set(seen))==107
    assert any('LIMIT' in statement and 'OFFSET' in statement for statement in statements)
    assert owner.get('/api'+path,params={'page':0}).status_code==422
    assert owner.get('/api'+path,params={'page':999,'q':query}).json()[key]==[]
    assert owner.get('/api'+path,params={'q':'%_not-a-wildcard'}).json()['total']==0

@pytest.mark.parametrize('path',['/security/documents','/security/events','/diagnostics'])
def test_paginated_lists_are_admin_only(owner,path):
    key='reader-v5-'+'a'*40
    assert owner.post('/api/security/clients',json={'name':'Reader','token':key,'role':'reader'}).status_code==200
    assert owner.get('/api'+path,headers={'Authorization':'Bearer '+key}).status_code==403

def photo(fmt='PNG'):
    buffer=io.BytesIO();Image.new('RGB',(32,24),'green').save(buffer,format=fmt);return buffer.getvalue()

@pytest.mark.parametrize('extension,fmt',[('jpg','JPEG'),('png','PNG'),('webp','WEBP')])
def test_zone_image_roundtrip_independent_of_corpus_and_irrigation(owner,extension,fmt):
    before=owner.get('/api/zones').json()[0];zone=before['id']
    with Session() as s:docs_before=list(s.scalars(select(Document.id)))
    path='/api/zones/'+zone+'/image'
    assert owner.get(path).status_code==404
    r=owner.post(path,files={'file':('plant.'+extension,photo(fmt),'image/'+extension)});assert r.status_code==200,r.text
    first=r.json()['image_version'];r=owner.get(path);assert r.status_code==200
    assert r.headers['content-type']=='image/webp';Image.open(io.BytesIO(r.content)).verify()
    after=next(z for z in owner.get('/api/zones').json() if z['id']==zone)
    assert after['image_version']==first
    assert {k:v for k,v in after.items() if k!='image_version'}=={k:v for k,v in before.items() if k!='image_version'}
    assert next(z for z in owner.get('/api/overview').json()['garden']['zones'] if z['id']==zone)['image_version']==first
    with Session() as s:assert list(s.scalars(select(Document.id)))==docs_before
    assert owner.delete(path).status_code==200;assert owner.get(path).status_code==404
    assert owner.delete(path).status_code==200

@pytest.mark.parametrize('filename,data,status',[('bad.svg',b'<svg/>',400),('fake.png',b'<script>alert(1)</script>',400),('large.jpg',b'a'*5000001,413)])
def test_invalid_zone_uploads_rejected(owner,filename,data,status):
    zone=owner.get('/api/zones').json()[0]['id']
    assert owner.post('/api/zones/'+zone+'/image',files={'file':(filename,data)}).status_code==status
    with Session() as s:assert s.get(ZoneImage,zone) is None

def test_image_permissions_and_unknown_zone(owner):
    zone=owner.get('/api/zones').json()[0]['id'];path='/api/zones/'+zone+'/image'
    key='readonly-images-'+'a'*40
    owner.post('/api/security/clients',json={'name':'Reader','token':key,'role':'reader'})
    headers={'Authorization':'Bearer '+key}
    assert owner.post(path,files={'file':('plant.png',photo())},headers=headers).status_code==403
    assert owner.delete(path,headers=headers).status_code==403
    assert owner.post('/api/zones/unknown/image',files={'file':('plant.png',photo())}).status_code==404
    assert owner.post(path,files={'file':('plant.png',photo())}).status_code==200
    assert owner.get(path,headers=headers).status_code==200
    owner.cookies.clear();assert owner.get(path).status_code==401


def telegram_update(user=123456,chat='private'):
    return SimpleNamespace(effective_user=SimpleNamespace(id=user),effective_chat=SimpleNamespace(id=user,type=chat),effective_message=SimpleNamespace(reply_text=AsyncMock(),reply_document=AsyncMock()))

@asynccontextmanager
async def no_progress(*args):yield

def test_telegram_lab_without_llm_exposes_scores_and_filters(monkeypatch):
    import app.bot as bot
    import common.retrieval
    observed={}
    def search(query,**kwargs):
        observed.update(query=query,**kwargs)
        return {'results':[{'title':'Guide tomate','plant':'tomate','text':'# Eau\n\n- Apport','file':'guide.pdf','page':7,'asset_id':'abc','fusion_score':0.016,'vector_score':0.8,'rerank_score':0.9}], 'elapsed_ms':12,'warnings':[]}
    monkeypatch.setattr(common.retrieval,'search_trace',search)
    monkeypatch.setattr(bot,'progress',no_progress);reply=AsyncMock();monkeypatch.setattr(bot,'reply',reply)
    forbidden=AsyncMock(side_effect=AssertionError('Le laboratoire ne doit pas appeler le LLM'));monkeypatch.setattr(bot,'invoke_agent',forbidden)
    asyncio.run(bot.recherche(telegram_update(),SimpleNamespace(args=['eau','--plante=tomate','--document=abc'])))
    assert observed['plant']=='tomate' and observed['asset_id']=='abc' and observed['principal']['role']=='admin'
    content=' '.join(c.args[2] for c in reply.call_args_list)
    assert all(x in content for x in ('Similarité','Rerank','RRF','page 7'))
    assert reply.call_args_list[-1].args[3].inline_keyboard[0][0].callback_data=='source:abc'
    forbidden.assert_not_awaited()

@pytest.mark.parametrize('user,chat',[(77,'private'),(123456,'group')])
def test_telegram_new_commands_reject_non_owner_or_group(monkeypatch,user,chat):
    import app.bot as bot
    reply=AsyncMock();monkeypatch.setattr(bot,'reply',reply)
    for handler in (bot.recherche,bot.orchestration):asyncio.run(handler(telegram_update(user,chat),SimpleNamespace(args=[])))
    reply.assert_not_awaited()

def test_telegram_agent_trace_uses_existing_graph_and_no_irrigation(monkeypatch):
    import app.bot as bot
    invoke=AsyncMock(return_value={'answer':'Réponse sourcée','timings':{'generation_ms':32},'docs':[]})
    monkeypatch.setattr(bot,'invoke_agent',invoke);monkeypatch.setattr(bot,'progress',no_progress)
    reply=AsyncMock();monkeypatch.setattr(bot,'reply',reply)
    forbidden=AsyncMock(side_effect=AssertionError('Aucun outil d’arrosage'));monkeypatch.setattr(bot,'call',forbidden)
    asyncio.run(bot.orchestration(telegram_update(),SimpleNamespace(args=['besoins','tomate'])))
    invoke.assert_awaited_once();assert 'generation' in reply.call_args_list[-1].args[2]
    forbidden.assert_not_awaited()

def test_additive_v5_bootstrap_preserves_78_documents_and_muse(owner):
    from common.db import bootstrap,put,value
    from common.admin_models import ChunkAsset
    from common.security import token_principal
    key='migration-key-'+'b'*40
    credential=owner.post('/api/security/clients',json={'name':'Muse','token':key,'role':'admin'}).json()['id']
    with Session.begin() as s:
        for i in range(78):
            s.add(Asset(id=f'keep-{i}',path=f'docs/keep-{i}.md',name=f'keep-{i}.md',kind='document',sha256='a'*64,size=1,meta='{}',verified=True,indexed_hash='retain-indexed-hash'))
            s.add(Document(id=f'chunk-{i}',title='Tomate',source='guide.md',page=1,text='# Irrigation\n\n- Source existante',verified=True))
            s.add(ChunkAsset(chunk_id=f'chunk-{i}',asset_id=f'keep-{i}'))
        put(s,'index_manifest',{'generation':'unchanged','text_collection':'jardin_text_existing','vector':True})
        put(s,'setting_MUSE_STANDING_APPROVAL',True)
    ZoneImage.__table__.drop(engine)
    bootstrap();bootstrap()
    with Session() as s:
        assert len(list(s.scalars(select(Asset).where(Asset.id.like('keep-%'),Asset.verified.is_(True)))))==78
        assert len(list(s.scalars(select(Document).where(Document.id.like('chunk-%')))))==78
        assert value(s,'index_manifest')['text_collection']=='jardin_text_existing'
        assert s.get(ApiCredential,credential).active
        assert list(s.scalars(select(ZoneImage)))==[]
    assert token_principal(key)['role']=='admin'


def test_telegram_source_callback_checks_asset_state_before_download(monkeypatch):
    import app.bot as bot
    from common.assets import root
    path=root()/'docs'/'v5-source.md';path.write_text('# Eau\n\nSource vérifiée',encoding='utf-8')
    with Session.begin() as s:s.add(Asset(id='source-test',path='docs/v5-source.md',name='v5-source.md',kind='document',sha256='a'*64,size=path.stat().st_size,meta='{}',verified=True))
    update=telegram_update();update.callback_query=SimpleNamespace(answer=AsyncMock(),data='source:source-test')
    asyncio.run(bot.callback(update,SimpleNamespace(args=[])))
    update.effective_message.reply_document.assert_awaited_once()
    with Session.begin() as s:s.get(Asset,'source-test').active=False
    update.effective_message.reply_document.reset_mock()
    asyncio.run(bot.callback(update,SimpleNamespace(args=[])))
    update.effective_message.reply_document.assert_not_awaited()
    update.effective_message.reply_text.assert_awaited()


def test_muse_launcher_preserves_serve_and_env_secrets(monkeypatch,tmp_path):
    import importlib.util
    from pathlib import Path
    original=Path(__file__).resolve().parents[1]/'scripts/start_muse.py'
    script=tmp_path/'scripts'/'start_muse.py';script.parent.mkdir();script.write_text(original.read_text())
    env=tmp_path/'.env';env.write_text('TAILSCALE_IP=127.0.0.1\nINTERNAL_TOKEN=fixture-not-real\n')
    spec=importlib.util.spec_from_file_location('v5_launcher_test',script);module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    commands=[]
    def run(args,**kwargs):
        commands.append((args,kwargs));return SimpleNamespace(stdout='100.126.179.40\n')
    monkeypatch.setattr(module.subprocess,'run',run);monkeypatch.setattr('sys.argv',[str(script)])
    module.main()
    assert 'TAILSCALE_IP=127.0.0.1' in env.read_text()
    assert 'INTERNAL_TOKEN=fixture-not-real' in env.read_text()
    assert commands[-1][1]['env']['TAILSCALE_IP']=='127.0.0.1'


def test_update_copy_excludes_corpus_secrets_and_env(tmp_path):
    import importlib.util
    from pathlib import Path
    script=Path(__file__).resolve().parents[1]/'scripts/update_v5.py'
    spec=importlib.util.spec_from_file_location('v5_update_test',script);module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    source=tmp_path/'new';target=tmp_path/'old';source.mkdir();target.mkdir()
    for name in ['data','secrets','backups']:
        (source/name).mkdir();(source/name/'new.txt').write_text('must not copy')
        (target/name).mkdir();(target/name/'old.txt').write_text('preserve')
    (source/'.env').write_text('must not copy');(target/'.env').write_text('preserve')
    (source/'VERSION').write_text('5.0.0');module.copy_code(source,target)
    assert (target/'VERSION').read_text()=='5.0.0';assert (target/'.env').read_text()=='preserve'
    for name in ['data','secrets','backups']:assert not (target/name/'new.txt').exists() and (target/name/'old.txt').read_text()=='preserve'


def test_muse_status_checks_internal_mcp_without_credentials(owner,monkeypatch):
    import httpx
    observed=[]
    class Client:
        def __init__(self,**kwargs):assert kwargs['timeout']==3 and not kwargs['trust_env']
        async def __aenter__(self):return self
        async def __aexit__(self,*args):pass
        async def get(self,url,**kwargs):
            observed.append((url,kwargs));return SimpleNamespace(status_code=401)
    monkeypatch.setattr(httpx,'AsyncClient',Client)
    r=owner.get('/api/security/muse-status');assert r.status_code==200
    assert r.json()['reachable'] and r.json()['authentication_required']
    assert observed[0][0]=='http://mcp-admin:8000/mcp'
    assert 'Authorization' not in observed[0][1]['headers']


def test_slow_telegram_preview_does_not_block_gemini_stream(monkeypatch):
    import app.bot as bot
    import app.llm as llm

    async def scenario():
        preview_started = asyncio.Event()
        preview_cancelled = asyncio.Event()

        async def slow_reply(*args, **kwargs):
            preview_started.set()
            try:
                await asyncio.Future()
            finally:
                preview_cancelled.set()

        async def chunks():
            yield SimpleNamespace(text='Première partie. ')
            await preview_started.wait()
            yield SimpleNamespace(text='Réponse complète.')

        async def open_stream(**kwargs):
            return chunks()

        async def fake_agent(state, config):
            return await llm.generate('Question de test')

        fake_client = SimpleNamespace(aio=SimpleNamespace(
            models=SimpleNamespace(generate_content_stream=open_stream),
            aclose=AsyncMock(),
        ))
        monkeypatch.setattr(llm, 'client', lambda: fake_client)
        monkeypatch.setattr(llm, 'setting', lambda key, default=None: default)
        monkeypatch.setattr(llm, 'record_metric', lambda *args: None)
        monkeypatch.setattr(bot.graph, 'ainvoke', fake_agent)
        update = SimpleNamespace(effective_message=SimpleNamespace(reply_text=slow_reply))
        result = await asyncio.wait_for(bot.invoke_agent(update, None, {}, {}), timeout=1)
        assert result == 'Première partie. Réponse complète.'
        assert preview_cancelled.is_set()
        assert llm.stream_sink.get() is None

    asyncio.run(scenario())
