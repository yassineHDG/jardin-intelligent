import asyncio
import hashlib
import io
import json
import os
import secrets
from contextlib import asynccontextmanager
from datetime import date, datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit
from fastapi import FastAPI, Depends, HTTPException, Request, Response, UploadFile, File
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel, Field, ConfigDict
from sqlalchemy import select, func, delete
from common.db import Session, Document, Audit, Outbox, State, Zone, bootstrap, value, put, now, uid, audit
from common.admin_models import Asset, ChunkAsset, Task, LoginSession, OAuthState
from common.assets import corpus_lock, CorpusBusy, root, safe_path, sync_disk, invalidate_asset, serialize
from common.settings import IDENTITY_SETTINGS, public_settings, save, get, encrypt, decrypt
from common.service_client import rag_search as search_trace, agent_run
from common.status import status
from common.security import can_read,require_asset,has_workspace_access
from common.vector import client
from admin.auth import authenticate, setup, login, password_hash
from admin import jobs

@asynccontextmanager
async def lifespan(app):
    bootstrap()
    with corpus_lock():sync_disk()
    if os.getenv('ADMIN_WORKER','true')=='true':jobs.start()
    yield
    jobs.stop()

app=FastAPI(title='Jardin Studio',version='5.1.0',lifespan=lifespan,docs_url=None,redoc_url=None)
from common.metrics import install_metrics
install_metrics(app)

@app.exception_handler(RequestValidationError)
async def validation_error(request,error):
    from fastapi.responses import JSONResponse
    return JSONResponse(status_code=422,content={'detail':[{'loc':e['loc'],'msg':e['msg']} for e in error.errors()]})

@app.exception_handler(CorpusBusy)
async def busy_handler(request,error):
    from fastapi.responses import JSONResponse
    return JSONResponse(status_code=409,content={'detail':str(error)})

@app.exception_handler(ValueError)
async def value_handler(request,error):
    from fastapi.responses import JSONResponse
    return JSONResponse(status_code=400,content={'detail':str(error)})

@app.exception_handler(Exception)
async def unexpected_error(request,error):
    import logging
    reference=uid()[:10]
    logging.getLogger(__name__).error('admin reference=%s path=%s error=%s',reference,request.url.path,type(error).__name__)
    from fastapi.responses import JSONResponse
    return JSONResponse(status_code=500,content={'detail':'Le serveur n’a pas terminé cette opération. Consultez les journaux avec la référence '+reference})

@app.middleware('http')
async def headers(request,call_next):
    response=await call_next(request)
    if (request.method not in ('GET','HEAD','OPTIONS') or response.status_code>=400) and getattr(request.state,'principal',None):
        # Aucun corps, querystring, nom de document ou secret dans ce journal.
        route=request.scope.get('route')
        with Session.begin() as s:audit(s,'api_operation',{'method':request.method,'route':getattr(route,'path','unknown'),'status':response.status_code},request.state.principal['id'])
    response.headers['X-Content-Type-Options']='nosniff'
    response.headers['Cache-Control']='no-store'
    response.headers['Referrer-Policy']='no-referrer'
    return response

class PasswordBody(BaseModel):
    username:str=Field(default='',max_length=80)
    password:str=Field(min_length=10,max_length=200)

class SettingsBody(BaseModel):
    values:dict

class Metadata(BaseModel):
    model_config=ConfigDict(extra='forbid')
    title:str=Field(min_length=1,max_length=250)
    source:str=Field(min_length=1,max_length=1000)
    plant:str=Field(default='',max_length=120)
    date:str=Field(default_factory=lambda:date.today().isoformat())
    description:str=Field(default='',max_length=12000)
    verified:bool=False

class TaskBody(BaseModel):
    kind:str
    confirmation:str=''

class SearchBody(BaseModel):
    query:str=Field(min_length=2,max_length=2000)
    plant:str=Field(default='',max_length=120)
    asset_id:str=Field(default='',max_length=64)
    limit:int=Field(default=5,ge=1,le=20)

@app.get('/api/health')
def health():return {'ok':True,'version':'4.0.0'}

@app.get('/api/auth/status')
def auth_status():
    with Session() as s:return {'configured':bool(value(s,'admin_account'))}

@app.post('/api/auth/setup')
def auth_setup(body:PasswordBody,response:Response):
    # Valide la presence de la cle de chiffrement avant de creer le compte.
    encrypt({})
    return setup(body.password,response)

@app.post('/api/auth/login')
def auth_login(body:PasswordBody,request:Request,response:Response):return login(body.password,request,response,body.username)

@app.get('/api/auth/session')
def auth_session(auth=Depends(authenticate)):return {'authenticated':True,'csrf':auth['csrf'],'principal':auth['principal']}

@app.post('/api/auth/logout')
def logout(response:Response,auth=Depends(authenticate)):
    with Session.begin() as s:s.execute(delete(LoginSession).where(LoginSession.id==auth['id']))
    response.delete_cookie('jardin_session',path='/')
    return {'ok':True}

@app.get('/api/settings')
def settings(auth=Depends(authenticate)):
    return public_settings(include_identity=auth['principal']['role'] == 'admin')

@app.put('/api/settings')
def settings_save(body:SettingsBody,auth=Depends(authenticate)):
    is_admin = auth['principal']['role'] == 'admin'
    if not is_admin and IDENTITY_SETTINGS.intersection(body.values):
        raise HTTPException(403, 'La gestion des identités et connexions exige le rôle administrateur')
    with corpus_lock():
        save(body.values)
        return public_settings(include_identity=is_admin)

@app.get('/api/overview')
def overview(auth=Depends(authenticate)):
    with Session() as s:
        assets=[a for a in s.scalars(select(Asset).where(Asset.active.is_(True))) if can_read(a,auth['principal'])]
        manifest=value(s,'index_manifest',{})
        tasks=list(s.scalars(select(Task).order_by(Task.created.desc()).limit(8)))
        events=list(s.scalars(select(Audit).order_by(Audit.at.desc()).limit(8)))
        return {'files':len(assets),'verified_files':sum(a.verified for a in assets),
            'bytes':sum(a.size for a in assets),'chunks':sum(1 for _ in s.scalars(select(ChunkAsset).where(ChunkAsset.asset_id.in_([a.id for a in assets])))),
            'images':sum(a.kind=='image' for a in assets),'manifest':manifest if has_workspace_access(auth['principal']) else {},
            'garden':status(),'ml_enabled':bool(os.getenv('JARDIN_ML_URL') and os.getenv('JARDIN_ML_API_KEY')) and has_workspace_access(auth['principal']),'tasks':[task_json(t) for t in tasks] if has_workspace_access(auth['principal']) else [],
            'events':[{'at':a.at,'event':a.event,'actor':a.actor} for a in events] if has_workspace_access(auth['principal']) else [],
            'setup':{'gemini':bool(get('GEMINI_API_KEY')) or get('LLM_PROVIDER')=='ollama',
                     'telegram':bool(get('TELEGRAM_BOT_TOKEN')) and get('TELEGRAM_OWNER_ID','0')!='0',
                     'corpus':any(a.verified for a in assets),'index':bool(manifest.get('generation'))}}

class MLForecastBody(BaseModel):
    zone_id: str = Field(min_length=1,max_length=64)
    temperature_c: float = Field(ge=-20,le=60,allow_inf_nan=False)

@app.post('/api/ml/forecast')
def ml_forecast(body: MLForecastBody, auth=Depends(authenticate)):
    """Read-only forecast from current virtual garden state."""
    if not has_workspace_access(auth['principal']):
        raise HTTPException(403,'Accès au jardin requis')
    url=os.getenv('JARDIN_ML_URL','')
    key=os.getenv('JARDIN_ML_API_KEY','')
    if not url or not key:
        raise HTTPException(503,'Module MLOps non configuré')
    with Session() as db:
        zone=db.get(Zone,body.zone_id)
        if not zone or not zone.enabled:
            raise HTTPException(404,'Zone active introuvable')
        clock=value(db,'clock',{})
        event_time=datetime.fromtimestamp(clock['start']+clock['sim_seconds'],timezone.utc).isoformat()
        payload={'zone_id':zone.id,'moisture_pct':zone.moisture,'dry_rate':zone.dry_rate,
                 'threshold':zone.threshold,'temperature_c':body.temperature_c,'event_time':event_time}
    import httpx
    try:
        result=httpx.post(url.rstrip('/')+'/predict',json=payload,headers={'X-API-Key':key},timeout=30)
        result.raise_for_status()
        return result.json()
    except (httpx.HTTPError,ValueError):
        raise HTTPException(503,'Prévision indisponible : vérifier le modèle champion et le service MLOps')

@app.get('/api/files')
def files(auth=Depends(authenticate)):
    with Session() as s:return [serialize(a) for a in s.scalars(select(Asset).where(Asset.active.is_(True)).order_by(Asset.created.desc())) if can_read(a,auth['principal'])]

@app.post('/api/files')
async def upload(file:UploadFile=File(...),auth=Depends(authenticate)):
    suffix=Path(file.filename or '').suffix.lower()
    if suffix not in ('.pdf','.jpg','.jpeg','.png','.webp'):
        raise HTTPException(400,'Formats acceptes : PDF, JPG, PNG et WebP')
    # Lit au maximum 50 Mo et ne fait jamais confiance au nom ni au type MIME client.
    content=bytearray()
    while block:=await file.read(1024*1024):
        content.extend(block)
        if len(content)>50*1024*1024:raise HTTPException(413,'Fichier limite a 50 Mo')
    if not content:raise HTTPException(400,'Fichier vide')
    try:
        if suffix=='.pdf':
            from pypdf import PdfReader
            reader=PdfReader(io.BytesIO(content))
            if reader.is_encrypted:raise ValueError('PDF chiffre')
            if len(reader.pages)>1500:raise ValueError('PDF limite a 1500 pages')
        else:
            from PIL import Image
            with Image.open(io.BytesIO(content)) as image:
                if image.width*image.height>40_000_000:raise ValueError('Image trop grande')
                if image.format not in ('JPEG','PNG','WEBP'):raise ValueError('Format image invalide')
                image.verify()
    except Exception as error:
        raise HTTPException(400,str(error) if isinstance(error,ValueError) else 'Fichier illisible ou format invalide')
    sha=hashlib.sha256(content).hexdigest()
    name=Path((file.filename or 'document').replace('\\','/')).name[:200]
    with corpus_lock(),Session.begin() as s:
        duplicate=s.scalar(select(Asset).where(Asset.sha256==sha,Asset.active.is_(True)))
        if duplicate:
            require_asset(duplicate,auth['principal'])
            return {'duplicate':True,'asset':serialize(duplicate)}
        aid=uid();relative=('docs/' if suffix=='.pdf' else 'images/')+aid+suffix
        path=safe_path(relative);path.parent.mkdir(parents=True,exist_ok=True)
        meta=Metadata(title=Path(name).stem or 'Document',source=name).model_dump()
        path.write_bytes(content)
        path.with_suffix(suffix+'.json').write_text(json.dumps(meta,ensure_ascii=False),encoding='utf-8')
        a=Asset(id=aid,path=relative,name=name,kind='document' if suffix=='.pdf' else 'image',
                sha256=sha,size=len(content),meta=json.dumps(meta,ensure_ascii=False),verified=False)
        s.add(a);s.flush();audit(s,'document_importe',{'id':aid,'name':name},'admin')
        return {'duplicate':False,'asset':serialize(a)}

@app.patch('/api/files/{asset_id}')
def metadata(asset_id:str,body:Metadata,auth=Depends(authenticate)):
    try:date.fromisoformat(body.date)
    except ValueError:raise HTTPException(400,'Date au format AAAA-MM-JJ requise')
    if any(ord(c)<32 for c in body.title+body.source):raise HTTPException(400,'Metadonnees invalides')
    with corpus_lock(),Session.begin() as s:
        a=s.get(Asset,asset_id)
        require_asset(a,auth['principal'])
        was_indexed=bool(a.indexed_hash)
        data=body.model_dump();a.meta=json.dumps(data,ensure_ascii=False);a.verified=body.verified;a.updated=now();a.indexed_hash=None
        invalidate_asset(s,a.id)
        path=safe_path(a.path)
        path.with_suffix(path.suffix+'.json').write_text(a.meta,encoding='utf-8')
        if was_indexed and (value(s,'index_manifest',{}).get('vector') or value(s,'index_previous',{}).get('vector')):
            s.add(Task(kind='purge_asset',result=json.dumps({'asset_id':a.id})))
        audit(s,'document_modifie',{'id':a.id,'verified':a.verified},'admin')
        return serialize(a)

@app.delete('/api/files/{asset_id}')
def remove_file(asset_id:str,auth=Depends(authenticate)):
    with corpus_lock(),Session.begin() as s:
        a=s.get(Asset,asset_id)
        require_asset(a,auth['principal'])
        if value(s,'index_manifest',{}).get('vector') or value(s,'index_previous',{}).get('vector'):
            s.add(Task(kind='purge_asset',result=json.dumps({'asset_id':a.id})))
        invalidate_asset(s,a.id);a.active=False;a.updated=now()
        path=safe_path(a.path)
        path.unlink(missing_ok=True);path.with_suffix(path.suffix+'.json').unlink(missing_ok=True)
        audit(s,'document_supprime',{'id':a.id,'name':a.name},'admin')
    return {'deleted':True,'vectors_excluded_from_search':True,'vector_cleanup_queued':True}

@app.get('/api/files/{asset_id}/content')
def content(asset_id:str,auth=Depends(authenticate)):
    with Session() as s:a=s.get(Asset,asset_id)
    require_asset(a,auth['principal'])
    path=safe_path(a.path)
    if not path.is_file():raise HTTPException(404,'Fichier absent du disque')
    return FileResponse(path,filename=a.name,content_disposition_type='inline')

@app.post('/api/search')
def search_test(body:SearchBody,auth=Depends(authenticate)):
    return search_trace(body.query,limit=body.limit,plant=body.plant,asset_id=body.asset_id,principal=auth['principal'])

@app.get('/api/jobs')
def tasks(auth=Depends(authenticate)):
    if not has_workspace_access(auth['principal']):return []
    with Session() as s:return [task_json(t) for t in s.scalars(select(Task).order_by(Task.created.desc()).limit(50))]

def task_json(t):
    return {'id':t.id,'kind':t.kind,'status':t.status,'progress':t.progress,'message':t.message,
            'error':t.error,'created':t.created,'started':t.started,'ended':t.ended,'result':json.loads(t.result or '{}')}

@app.post('/api/jobs')
def task_create(body:TaskBody,auth=Depends(authenticate)):
    if body.kind=='clear_index' and body.confirmation!='VIDER':
        raise HTTPException(400,'Confirmez avec VIDER pour vider les index')
    return {'id':jobs.enqueue(body.kind)}

@app.get('/api/vector')
def vector_status(auth=Depends(authenticate)):
    with Session() as s:manifest=value(s,'index_manifest',{})
    try:
        q=client();collections=[]
        for row in q.get_collections().collections:
            if not row.name.startswith('jardin_'):continue
            info=q.get_collection(row.name)
            vectors=info.config.params.vectors
            collections.append({'name':row.name,'points':info.points_count or 0,'status':str(info.status.value),
                'dimensions':getattr(vectors,'size',None),'active':row.name in (manifest.get('text_collection'),manifest.get('image_collection')),
                'snapshots':[{'name':p.name,'size':p.size} for p in q.list_snapshots(row.name)]})
        return {'connected':True,'collections':collections,'manifest':manifest,'endpoint':get('QDRANT_URL')}
    except Exception:
        return {'connected':False,'collections':[],'manifest':manifest,'endpoint':get('QDRANT_URL'),
                'error':'Qdrant inaccessible. Verifiez son adresse et sa cle API.'}

@app.delete('/api/vector/collections/{name}')
def delete_collection(name:str,auth=Depends(authenticate)):
    if not (name.startswith(('jardin_text_','jardin_images_')) or name in ('jardin_text','jardin_images')) or not all(c.isalnum() or c=='_' for c in name):
        raise HTTPException(400,'Seules les collections versionnees de ce projet sont gerables')
    with corpus_lock(),Session() as s:
        manifest=value(s,'index_manifest',{})
        if name in (manifest.get('text_collection'),manifest.get('image_collection')):
            raise HTTPException(409,'Collection active : utilisez Vider les index ou publiez un nouvel index')
        try:client().delete_collection(name)
        except Exception:raise HTTPException(502,'Suppression refusee ou serveur inaccessible')
    return {'deleted':True}

@app.post('/api/connections/test/{service}')
async def connection_test(service:str,auth=Depends(authenticate)):
    try:
        if service in ('garden','google'):
            from fastmcp import Client
            url=get('MCP_URL') if service=='garden' else get('MCP_GOOGLE_URL')
            async with Client(url,timeout=float(get('MCP_TIMEOUT',40))) as c:
                names=[t.name for t in await c.list_tools()]
            return {'ok':True,'level':'discovery','message':f'{len(names)} outils MCP découverts. Authentification et exécution non testées.','tools':names}
        if service=='telegram':
            import httpx
            token=get('TELEGRAM_BOT_TOKEN')
            if not token:return {'ok':False,'message':'Renseignez le token Telegram puis enregistrez'}
            async with httpx.AsyncClient(timeout=15) as c:
                r=await c.get('https://api.telegram.org/bot'+token+'/getMe')
                result=r.json()
            return {'ok':bool(result.get('ok')),'level':'credentials','message':('Identité du bot vérifiée : @'+result['result']['username']) if result.get('ok') else 'Token refuse par Telegram'}
        if service=='gemini':
            from app.llm import client as gemini_client
            c=gemini_client()
            try:
                models=await c.aio.models.list(config={'page_size':5})
                names=[]
                async for model in models:
                    names.append(model.name)
                    if len(names)>=5:break
                return {'ok':True,'level':'credentials','message':'Clé acceptée et modèles listés. Génération à vérifier dans Orchestration.','models':names}
            finally:await c.aio.aclose()
        if service=='ollama':
            import httpx
            async with httpx.AsyncClient(timeout=15) as c:
                r=await c.get(get('OLLAMA_URL')+'/api/tags');r.raise_for_status()
            return {'ok':True,'level':'reachable','message':'Ollama joignable. Génération non testée.','models':[m['name'] for m in r.json().get('models',[])]}
        if service=='qdrant':
            result=await asyncio.to_thread(lambda:client().get_collections())
            return {'ok':True,'message':f'{len(result.collections)} collections accessibles'}
        raise HTTPException(404,'Connexion inconnue')
    except HTTPException:raise
    except Exception as error:return {'ok':False,'message':type(error).__name__+' : connexion ou identifiants a verifier'}

@app.get('/api/google/status')
def google_status(auth=Depends(authenticate)):
    directory=Path(os.getenv('TOKENS_DIR','/tokens'))
    return {'credentials':(directory/'credentials.json').is_file(),'authorized':(directory/'token.json').is_file(),
            'enabled':get('GOOGLE_ENABLED','false')=='true'}

@app.post('/api/google/credentials')
async def google_credentials(file:UploadFile=File(...),auth=Depends(authenticate)):
    raw=await file.read(100001)
    if len(raw)>100000:raise HTTPException(413,'JSON OAuth trop volumineux')
    try:
        data=json.loads(raw);config=data.get('installed') or data.get('web')
        if not config or not config.get('client_id') or not config.get('client_secret'):raise ValueError()
        if config.get('token_uri')!='https://oauth2.googleapis.com/token':raise ValueError()
        if urlsplit(config.get('auth_uri','')).hostname!='accounts.google.com':raise ValueError()
    except Exception:raise HTTPException(400,'Client OAuth Google Bureau ou Web valide requis')
    directory=Path(os.getenv('TOKENS_DIR','/tokens'));directory.mkdir(exist_ok=True,parents=True)
    path=directory/'credentials.json';path.write_text(json.dumps(data));path.chmod(0o600)
    return {'saved':True}

@app.post('/api/google/authorize')
def google_authorize(auth=Depends(authenticate)):
    from google_auth_oauthlib.flow import Flow
    directory=Path(os.getenv('TOKENS_DIR','/tokens'))
    try:data=json.loads((directory/'credentials.json').read_text())
    except Exception:raise HTTPException(400,'Importez d abord votre client OAuth Google')
    redirect=os.getenv('ADMIN_PUBLIC_URL','http://localhost:8088').rstrip('/')+'/api/google/callback'
    flow=Flow.from_client_config(data,scopes=['https://www.googleapis.com/auth/calendar.events.owned','https://www.googleapis.com/auth/gmail.send'],
                                 redirect_uri=redirect,autogenerate_code_verifier=True)
    url,state=flow.authorization_url(access_type='offline',prompt='consent')
    with Session.begin() as s:
        s.add(OAuthState(id=hashlib.sha256(state.encode()).hexdigest(),payload=encrypt({'verifier':flow.code_verifier,'redirect':redirect}),expires=now()+600))
    return {'url':url,'redirect_uri':redirect}

@app.get('/api/google/callback')
def google_callback(state:str='',code:str='',error:str=''):
    from google_auth_oauthlib.flow import Flow
    key=hashlib.sha256(state.encode()).hexdigest()
    with Session.begin() as s:
        row=s.scalar(select(OAuthState).where(OAuthState.id==key).with_for_update())
        if not row or row.expires<now():raise HTTPException(400,'Autorisation expiree. Relancez depuis l interface.')
        payload=decrypt(row.payload);s.delete(row)
    if error or not code:return RedirectResponse('/?google=refused',status_code=303)
    directory=Path(os.getenv('TOKENS_DIR','/tokens'))
    data=json.loads((directory/'credentials.json').read_text())
    flow=Flow.from_client_config(data,scopes=['https://www.googleapis.com/auth/calendar.events.owned','https://www.googleapis.com/auth/gmail.send'],
        redirect_uri=payload['redirect'],code_verifier=payload['verifier'],state=state)
    try:
        flow.fetch_token(code=code)
        path=directory/'token.json';path.write_text(flow.credentials.to_json());path.chmod(0o600)
    except Exception:raise HTTPException(400,'Autorisation Google echouee. Verifiez le client et l URL de redirection.')
    return RedirectResponse('/?google=connected#connections',status_code=303)

@app.post('/api/search/image')
async def image_search(request:Request,file:UploadFile=File(...),auth=Depends(authenticate)):
    form=await request.form()
    body=SearchBody(query=str(form.get('query','')),plant=str(form.get('plant','')),
                    asset_id=str(form.get('asset_id','')),limit=int(form.get('limit',5)))
    data=await file.read(10_000_001)
    if len(data)>10_000_000:raise HTTPException(413,'Image limitee a 10 Mo')
    try:
        from PIL import Image
        with Image.open(io.BytesIO(data)) as image:
            if image.width*image.height>40_000_000:raise ValueError()
            image.verify()
    except Exception:raise HTTPException(400,'Image illisible')
    return await asyncio.to_thread(search_trace,body.query,data,body.limit,body.plant,body.asset_id,auth['principal'])

@app.post('/api/agent/test')
async def agent_test(body:SearchBody,auth=Depends(authenticate)):
    result=await agent_run({'question':body.query,'owner':auth['principal']['id'],'principal':auth['principal']},
                           config={'recursion_limit':int(get('AGENT_RECURSION_LIMIT',10))})
    return {'answer':result['answer'],'trace':result.get('trace',[]),'actions_executed':False}


@app.post('/api/jobs/{task_id}/retry')
def task_retry(task_id:str,auth=Depends(authenticate)):
    with corpus_lock(),Session.begin() as s:
        task=s.get(Task,task_id)
        if not task or task.status not in ('failed','interrupted'):
            raise HTTPException(400,'Seule une tache en echec ou interrompue peut etre relancee')
        if task.kind=='clear_index':
            raise HTTPException(400,'Confirmez a nouveau le vidage depuis le stockage vectoriel')
        if s.scalar(select(Task).where(Task.status.in_(['queued','running']))):
            raise HTTPException(409,'Une tache est deja en attente ou en cours')
        new=Task(kind=task.kind,result=task.result if task.kind=='purge_asset' else '{}')
        s.add(new);s.flush()
        return {'id':new.id}


class ZoneBody(BaseModel):
    model_config=ConfigDict(extra='forbid',allow_inf_nan=False,str_strip_whitespace=True)
    name:str=Field(min_length=1,max_length=100)
    plant:str=Field(min_length=1,max_length=120)
    threshold:float=Field(ge=0,le=100)
    duration:int=Field(ge=1,le=30,strict=True)
    flow:float=Field(gt=0,le=20)
    dry_rate:float=Field(ge=0,le=20)
    gain:float=Field(gt=0,le=100)
    enabled:bool=True

class NewZoneBody(ZoneBody):
    initial_moisture:float=Field(default=50,ge=0,le=100)

class EditZoneBody(ZoneBody):
    revision:int=Field(ge=1)

@app.get('/api/zones')
def zones_list(auth=Depends(authenticate)):
    from common.zones import list_zones
    return list_zones()

@app.post('/api/zones')
def zones_create(body:NewZoneBody,auth=Depends(authenticate)):
    from common.zones import create_zone
    return create_zone(body.model_dump())

@app.put('/api/zones/{zone_id}')
def zones_update(zone_id:str,body:EditZoneBody,auth=Depends(authenticate)):
    from common.zones import update_zone,ZoneConflict
    data=body.model_dump();revision=data.pop('revision')
    try:return update_zone(zone_id,data,revision)
    except ZoneConflict as error:raise HTTPException(409,str(error))
    except LookupError as error:raise HTTPException(404,str(error))

@app.get('/api/reports/preview')
def reports_preview(auth=Depends(authenticate)):
    from fastapi.responses import HTMLResponse
    from common.report import preview_report
    return HTMLResponse(preview_report())

from admin.security_api import router as security_router
app.include_router(security_router)

class ProposeBody(BaseModel):
    zone:str=Field(min_length=1,max_length=60)

class ConfirmBody(BaseModel):
    proposal_id:str=Field(pattern=r'^[a-f0-9]{32}$')
    approved:bool

class TankBody(BaseModel):
    litres:float=Field(ge=0,le=100,allow_inf_nan=False)

@app.post('/api/irrigation/propose')
async def irrigation_propose(body:ProposeBody,auth=Depends(authenticate)):
    from common.policy import propose
    from common.weather import forecast
    return await asyncio.to_thread(propose,get('TELEGRAM_OWNER_ID','0'),body.zone,await asyncio.to_thread(forecast))

@app.post('/api/irrigation/confirm')
async def irrigation_confirm(body:ConfirmBody,auth=Depends(authenticate)):
    from common.policy import confirm
    from common.weather import forecast
    weather=await asyncio.to_thread(forecast) if body.approved else None
    return await asyncio.to_thread(confirm,get('TELEGRAM_OWNER_ID','0'),body.proposal_id,body.approved,weather)

@app.post('/api/tank')
def tank_level(body:TankBody,auth=Depends(authenticate)):
    with Session.begin() as s:
        value(s,'tank',lock=True);put(s,'tank',body.litres)
    return {'litres':body.litres}

@app.post('/api/reports/send')
async def report_send(auth=Depends(authenticate)):
    if get('GOOGLE_ENABLED','false')!='true':raise HTTPException(409,'Google est désactivé')
    from app.tools import call
    job='manual-'+uid()
    with Session.begin() as s:s.add(Outbox(id=job,kind='report',payload='{}'))
    return await call('dispatch',google=True,job_id=job)

@app.get('/api/reports/unsubscribe')
def unsubscribe_page(expires:int,signature:str):
    from common.unsubscribe import valid_unsubscribe
    from fastapi.responses import HTMLResponse
    if not valid_unsubscribe(expires,signature):raise HTTPException(400,'Lien expiré ou invalide. Utilisez Données et confidentialité dans Jardin Studio.')
    return HTMLResponse('<!doctype html><html lang="fr"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Rapports Jardin Studio</title><body style="font-family:Arial;padding:30px;max-width:600px;margin:auto"><h1>Désactiver les rapports automatiques ?</h1><p>Les rapports manuels resteront disponibles.</p><form method="post"><input type="hidden" name="expires" value="'+str(expires)+'"><input type="hidden" name="signature" value="'+signature+'"><button style="padding:14px">Confirmer la désactivation</button></form></body></html>')

@app.post('/api/reports/unsubscribe')
async def unsubscribe_confirm(request:Request):
    from common.unsubscribe import valid_unsubscribe
    from fastapi.responses import HTMLResponse
    form=await request.form()
    if not valid_unsubscribe(form.get('expires'),form.get('signature','')):raise HTTPException(400,'Lien expiré ou invalide')
    from common.unsubscribe import stop_automatic_reports
    with Session.begin() as s:stop_automatic_reports(s);audit(s,'rapport_desabonnement',{})
    return HTMLResponse('<!doctype html><html lang="fr"><meta charset="utf-8"><body style="font-family:Arial;padding:30px"><h1>Rapports automatiques désactivés.</h1><p>Vous pourrez les réactiver dans Jardin Studio.</p></body></html>')

@app.get('/api/mcp/catalog')
def mcp_catalog(auth=Depends(authenticate)):
    schema=app.openapi()
    return {'schemas':schema.get('components',{}).get('schemas',{}),
            'requests':{path:{verb:{'requestBody':details.get('requestBody'),'parameters':details.get('parameters',[])} for verb,details in operations.items()} for path,operations in schema['paths'].items() if path.startswith('/api/') and path not in ('/api/google/callback','/api/mcp/catalog')}}

from common.zone_images import router as zone_images_router
app.include_router(zone_images_router)
