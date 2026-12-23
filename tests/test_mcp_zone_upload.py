import asyncio
import base64
import io
from types import SimpleNamespace
from unittest.mock import AsyncMock
import httpx
import pytest
from PIL import Image
from fastapi.testclient import TestClient
from admin.api import app
from common.db import Session
from common.zone_images import ZoneImage,MAX_BYTES
from muse_gateway import server as gateway

@pytest.fixture
def scenario(monkeypatch):
    with TestClient(app) as owner:
        result=owner.post('/api/auth/setup',json={'password':'test-mcp-zone-image-pass'})
        assert result.status_code==200
        owner.headers['X-CSRF-Token']=result.json()['csrf']
        key='test-zone-mcp-'+'a'*40
        assert owner.post('/api/security/clients',json={'name':'ImageTest','token':key,'role':'operator'}).status_code==200
        zone=owner.get('/api/zones').json()[0]['id']
        monkeypatch.setattr(gateway,'auth_header',lambda:'Bearer '+key)
        original=httpx.AsyncClient
        monkeypatch.setattr(gateway.httpx,'AsyncClient',lambda **kw:original(transport=httpx.ASGITransport(app=app),**kw))
        ctx=SimpleNamespace(elicit=AsyncMock())
        yield owner,zone,ctx

def payload():
    stream=io.BytesIO();Image.new('RGB',(40,30),'green').save(stream,format='JPEG')
    return {'filename':'menthe.jpg','mime_type':'image/jpeg','content_base64':base64.b64encode(stream.getvalue()).decode()}

def upload(zone,p,ctx):
    return asyncio.run(gateway.manage_platform.fn('upload_zone_image',p,ctx,zone))

def test_mcp_upload_zone_image_jpeg(scenario):
    owner,zone,ctx=scenario
    result=upload(zone,payload(),ctx)
    assert result['executed'] is True
    assert result['result']['zone_id']==zone
    version=result['result']['image_version']
    assert len(version)==64
    assert next(z for z in owner.get('/api/zones').json() if z['id']==zone)['image_version']==version
    with Session() as s:assert s.get(ZoneImage,zone).sha256==version
    assert owner.get('/api/zones/'+zone+'/image').headers['content-type']=='image/webp'
    ctx.elicit.assert_not_awaited()

def test_mcp_upload_unknown_zone(scenario):
    _,_,ctx=scenario
    with pytest.raises(ValueError,match='Zone introuvable'):upload('unknown-zone',payload(),ctx)

def test_mcp_upload_refused_mime(scenario):
    _,zone,ctx=scenario;p=payload();p['mime_type']='image/svg+xml'
    with pytest.raises(ValueError,match='MIME refus'):upload(zone,p,ctx)

def test_mcp_upload_invalid_base64(scenario):
    _,zone,ctx=scenario;p=payload();p['content_base64']='invalid!@#'
    with pytest.raises(ValueError,match='Base64 invalide'):upload(zone,p,ctx)

def test_mcp_upload_size_limit(scenario):
    _,zone,ctx=scenario;p=payload();p['content_base64']=base64.b64encode(b'x'*(MAX_BYTES+1)).decode()
    with pytest.raises(ValueError,match='5 Mo'):upload(zone,p,ctx)

def test_mcp_upload_capabilities(scenario):
    result=asyncio.run(gateway.capabilities.fn())
    assert result['write']['upload_zone_image']==('POST','/zones/{id}/image')
    assert 'upload_zone_image' not in result['sensitive']
