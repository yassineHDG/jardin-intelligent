import io
import json
import pytest
from fastapi.testclient import TestClient
from PIL import Image
from pypdf import PdfWriter
from sqlalchemy import select
from common.db import Session, State, Document, value, now
from common.admin_models import Asset, Task
from common.settings import get, invalidate
from common.assets import sync_disk
from ingestion.pipeline import rebuild
from admin.api import app

@pytest.fixture
def web():
    with TestClient(app) as c:
        yield c

def login(c):
    r=c.post('/api/auth/setup',json={'password':'une-cle-pour-mon-jardin'})
    assert r.status_code==200,r.text
    c.headers['x-csrf-token']=r.json()['csrf']
    return c

def image_bytes():
    data=io.BytesIO();Image.new('RGB',(12,12),(25,80,40)).save(data,format='PNG');return data.getvalue()

def test_admin_authentication_and_csrf(web):
    assert web.get('/api/settings').status_code==401
    login(web)
    web.headers.pop('x-csrf-token')
    assert web.put('/api/settings',json={'values':{'TOP_K':3}}).status_code==403
    assert web.get('/api/settings').status_code==200

def test_secret_encrypted_and_never_returned(web):
    login(web)
    secret='cle-gemini-privee-test'
    r=web.put('/api/settings',json={'values':{'GEMINI_API_KEY':secret,'TOP_K':3}})
    assert r.status_code==200,r.text
    assert secret not in r.text
    assert r.json()['secrets']['GEMINI_API_KEY'] is True
    with Session() as s:
        assert secret not in s.get(State,'runtime_settings').value
    assert get('GEMINI_API_KEY')==secret
    assert get('TOP_K')=='3'

def test_invalid_settings_do_not_change_config(web):
    login(web)
    assert web.put('/api/settings',json={'values':{'CHUNK_SIZE':200,'CHUNK_OVERLAP':300}}).status_code==400
    assert web.put('/api/settings',json={'values':{'DATABASE_URL':'attacker'}}).status_code==400
    assert web.put('/api/settings',json={'values':{'OBSERVATION_DAYS':1}}).status_code==400
    assert web.put('/api/settings',json={'values':{'QDRANT_URL':'file:///etc/passwd'}}).status_code==400

def test_image_upload_duplicate_metadata_delete(web):
    login(web)
    content=image_bytes()
    r=web.post('/api/files',files={'file':('../../photo.png',content,'image/png')})
    assert r.status_code==200,r.text
    file=r.json()['asset'];assert file['name']=='photo.png';assert file['verified'] is False
    assert '..' not in file['path']
    r=web.post('/api/files',files={'file':('duplicate.png',content,'image/png')})
    assert r.json()['duplicate'] is True
    meta={'title':'Reference basilic','source':'Photo personnelle','date':'2026-11-11','plant':'basilic','description':'Feuilles vertes','verified':True}
    assert web.patch('/api/files/'+file['id'],json=meta).status_code==200
    assert web.get('/api/files/'+file['id']+'/content').status_code==200
    assert web.delete('/api/files/'+file['id']).status_code==200
    assert web.get('/api/files/'+file['id']+'/content').status_code==404
    assert not any(a['id']==file['id'] for a in web.get('/api/files').json())

def test_upload_rejects_fake_image_and_svg(web):
    login(web)
    assert web.post('/api/files',files={'file':('fake.png',b'not an image','image/png')}).status_code==400
    assert web.post('/api/files',files={'file':('x.svg',b'<svg/>','image/svg+xml')}).status_code==400

def test_settings_saved_applied_in_lexical_pipeline(web):
    login(web)
    assert web.put('/api/settings',json={'values':{'CHUNK_SIZE':300,'CHUNK_OVERLAP':30,'TOP_K':2}}).status_code==200
    result=rebuild(vector_override=False)
    assert result['chunk_size']==300
    response=web.post('/api/search',json={'query':'reservoir arrosage simule','limit':2})
    assert response.status_code==200,response.text
    assert 0<len(response.json()['results'])<=2
    assert response.json()['results'][0]['asset_id']

def test_failed_rebuild_keeps_previous_index(web,monkeypatch):
    login(web)
    first=rebuild(vector_override=False)
    import ingestion.pipeline as pipeline
    def fail(*args,**kwargs):raise ValueError('Extraction echouee')
    monkeypatch.setattr(pipeline,'extract',fail)
    with pytest.raises(ValueError):rebuild(vector_override=False)
    with Session() as s:
        assert value(s,'index_manifest')['generation']==first['generation']
        assert s.scalars(select(Document)).first() is not None

def test_unverify_excludes_document_immediately(web):
    login(web);rebuild(vector_override=False)
    asset=next(a for a in web.get('/api/files').json() if a['verified'])
    meta={**asset['meta'],'verified':False,'description':asset['meta'].get('description','')}
    assert web.patch('/api/files/'+asset['id'],json=meta).status_code==200
    assert web.post('/api/search',json={'query':'reservoir'}).json()['results']==[]

def test_jobs_persist_and_dangerous_clear_requires_confirmation(web):
    login(web)
    assert web.post('/api/jobs',json={'kind':'clear_index'}).status_code==400
    r=web.post('/api/jobs',json={'kind':'index_lexical'})
    assert r.status_code==200,r.text
    assert web.get('/api/jobs').json()[0]['status']=='queued'
    assert web.post('/api/jobs',json={'kind':'index_vector'}).status_code==409
    from admin.jobs import run
    run(r.json()['id'])
    assert web.get('/api/jobs').json()[0]['status']=='done'

def test_login_logout_and_password_check(web):
    login(web)
    assert web.post('/api/auth/setup',json={'password':'une-autre-cle-de-test'}).status_code==409
    assert web.post('/api/auth/logout').status_code==200
    assert web.get('/api/settings').status_code==401
    assert web.post('/api/auth/login',json={'password':'mauvais-mot-de-passe'}).status_code==401
    assert web.post('/api/auth/login',json={'password':'une-cle-pour-mon-jardin'}).status_code==200

def test_connection_test_without_token_does_not_send_message(web):
    login(web)
    r=web.post('/api/connections/test/telegram')
    assert r.json()['ok'] is False
    assert web.get('/api/google/status').json()['authorized'] is False

def test_google_json_rejects_non_google_endpoint(web):
    login(web)
    payload={'installed':{'client_id':'id','client_secret':'secret','token_uri':'https://evil.example/token','auth_uri':'https://accounts.google.com/o/oauth2/auth'}}
    assert web.post('/api/google/credentials',files={'file':('client.json',json.dumps(payload),'application/json')}).status_code==400

def test_pdf_upload_is_ready_for_indexing_from_ui(web):
    from pathlib import Path
    login(web)
    source=Path(__file__).resolve().parents[1]/'docs/plan-jardin-intelligent.pdf'
    r=web.post('/api/files',files={'file':('guide.pdf',source.read_bytes(),'application/pdf')})
    assert r.status_code==200,r.text
    asset=r.json()['asset']
    meta={**asset['meta'],'verified':True,'description':'Plan fourni'}
    assert web.patch('/api/files/'+asset['id'],json=meta).status_code==200
    result=rebuild(vector_override=False)
    assert result['chunks']>1
    found=web.post('/api/search',json={'query':'LangGraph Telegram','asset_id':asset['id']}).json()
    assert found['results']
    assert all(r['asset_id']==asset['id'] for r in found['results'])
