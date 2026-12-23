import json
import hashlib
from typing import Literal
from fastapi import APIRouter,Depends,HTTPException,Query
from pydantic import BaseModel,Field,ConfigDict
from sqlalchemy import select,delete,func,or_
from admin.auth import authenticate,password_hash
from common.db import Session,now,audit,value,put,Conversation,Audit
from common.admin_models import Account,ApiCredential,Asset,Metric,LoginSession
router=APIRouter(prefix='/api')

class AccessBody(BaseModel):
    model_config=ConfigDict(extra='forbid')
    role:Literal['admin','operator','reader']='reader'
    collections:list[str]=Field(default_factory=lambda:['general'],max_length=100)
    active:bool=True

class AccountAccessBody(AccessBody):
    role: Literal['admin', 'user', 'operator', 'reader'] = 'user'

class AccountBody(AccountAccessBody):
    username:str=Field(min_length=2,max_length=80,pattern=r'^[a-zA-Z0-9_.-]+$')
    password:str=Field(min_length=10,max_length=200)

class CredentialBody(AccessBody):
    name:str=Field(min_length=1,max_length=100)
    token:str=Field(min_length=32,max_length=256)
    days:int=Field(default=90,ge=1,le=365)

class DocumentAccess(BaseModel):
    collection:str=Field(min_length=1,max_length=80,pattern=r'^[a-zA-Z0-9_-]+$')
    roles:list[Literal['admin','operator','reader']]=Field(min_length=1,max_length=3)

@router.get('/security')
def inventory(include_events:bool=True,auth=Depends(authenticate)):
    is_admin = auth['principal']['role'] == 'admin'
    with Session() as s:
        return {'accounts':[{'id':a.id,'username':a.username,'role':a.role,'collections':json.loads(a.collections),'active':a.active} for a in s.scalars(select(Account))] if is_admin else [],
                'clients':[{'id':c.id,'name':c.name,'role':c.role,'collections':json.loads(c.collections),'active':c.active,'expires':c.expires} for c in s.scalars(select(ApiCredential))] if is_admin else [],
                'events':[{'id':a.id,'at':a.at,'actor':a.actor,'event':a.event,'detail':json.loads(a.detail)} for a in s.scalars(select(Audit).where(Audit.event.in_(['api_operation','access_changed','document_access','credential_created','credential_revoked','muse_operation','privacy_request','zone_image_changed','zone_image_deleted'])).order_by(Audit.at.desc(),Audit.id.desc()).limit(50))] if include_events else [],
                'privacy_requests':value(s,'privacy_requests',[]),
                'last_muse_operation':s.scalar(select(Audit.at).where(Audit.event=='muse_operation').order_by(Audit.at.desc()).limit(1)),
                'retention_days':int(__import__('common.settings',fromlist=['get']).get('RETENTION_DAYS',30))}

@router.post('/security/accounts')
def add_account(body:AccountBody,auth=Depends(authenticate)):
    with Session.begin() as s:
        if s.scalar(select(Account).where(Account.username==body.username)):raise HTTPException(409,'Identifiant déjà utilisé')
        row=Account(username=body.username,password=json.dumps(password_hash(body.password)),role=body.role,collections=json.dumps(body.collections),active=body.active)
        s.add(row);s.flush();audit(s,'access_changed',{'target':row.id,'role':row.role},auth['principal']['id'])
        return {'id':row.id}

@router.put('/security/accounts/{account_id}')
def edit_account(account_id:str,body:AccountAccessBody,auth=Depends(authenticate)):
    with Session.begin() as s:
        row=s.get(Account,account_id)
        if not row:raise HTTPException(404,'Compte introuvable')
        row.role=body.role;row.active=body.active;row.collections=json.dumps(body.collections)
        if not body.active:
            s.execute(delete(LoginSession).where(LoginSession.principal == row.id))
        audit(s,'access_changed',{'target':row.id,'role':row.role,'active':row.active},auth['principal']['id'])
    return {'updated':True}

@router.post('/security/clients')
def add_client(body:CredentialBody,auth=Depends(authenticate)):
    digest=hashlib.sha256(body.token.encode()).hexdigest()
    with Session.begin() as s:
        if s.scalar(select(ApiCredential).where(ApiCredential.digest==digest)):raise HTTPException(409,'Ce justificatif est déjà enregistré')
        row=ApiCredential(name=body.name,digest=digest,role=body.role,collections=json.dumps(body.collections),active=body.active,expires=now()+body.days*86400)
        s.add(row);s.flush();audit(s,'credential_created',{'target':row.id,'role':row.role},auth['principal']['id'])
        return {'id':row.id,'name':row.name,'expires':row.expires}

@router.delete('/security/clients/{client_id}')
def revoke_client(client_id:str,auth=Depends(authenticate)):
    with Session.begin() as s:
        row=s.get(ApiCredential,client_id)
        if not row:raise HTTPException(404,'Accès introuvable')
        row.active=False;audit(s,'credential_revoked',{'target':row.id},auth['principal']['id'])
    return {'revoked':True}

@router.put('/security/documents/{asset_id}')
def document_access(asset_id:str,body:DocumentAccess,auth=Depends(authenticate)):
    from common.assets import corpus_lock
    with corpus_lock(),Session.begin() as s:
        row=s.get(Asset,asset_id)
        if not row or not row.active:raise HTTPException(404,'Document introuvable')
        row.collection=body.collection;row.access_roles=json.dumps(body.roles)
        audit(s,'document_access',{'target':row.id,'collection':body.collection,'roles':body.roles},auth['principal']['id'])
    return {'updated':True,'effective_immediately':True}

def page_result(s,model,conditions,order,page,serialize,key='items'):
    total=s.scalar(select(func.count()).select_from(model).where(*conditions))
    rows=s.scalars(select(model).where(*conditions).order_by(*order).offset((page-1)*50).limit(50))
    return {key:[serialize(row) for row in rows],'total':total,'page':page,'page_size':50}

@router.get('/security/documents')
def documents_page(page:int=Query(1,ge=1,le=1000000),q:str=Query('',max_length=200),auth=Depends(authenticate)):
    from common.assets import serialize
    conditions=[Asset.active.is_(True)]
    if q.strip():conditions.append(or_(Asset.name.icontains(q.strip(),autoescape=True),Asset.collection.icontains(q.strip(),autoescape=True),Asset.meta.icontains(q.strip(),autoescape=True)))
    with Session() as s:return page_result(s,Asset,conditions,[Asset.created.desc(),Asset.id.desc()],page,serialize)

@router.get('/security/events')
def events_page(page:int=Query(1,ge=1,le=1000000),q:str=Query('',max_length=200),auth=Depends(authenticate)):
    conditions=[Audit.event.in_(['api_operation','access_changed','document_access','credential_created','credential_revoked','muse_operation','privacy_request','zone_image_changed','zone_image_deleted'])]
    if q.strip():conditions.append(or_(Audit.event.icontains(q.strip(),autoescape=True),Audit.actor.icontains(q.strip(),autoescape=True)))
    with Session() as s:return page_result(s,Audit,conditions,[Audit.at.desc(),Audit.id.desc()],page,
        lambda a:{'id':a.id,'at':a.at,'actor':a.actor,'event':a.event,'detail':json.loads(a.detail)})

@router.get('/diagnostics')
def diagnostics(page:int=Query(1,ge=1,le=1000000),q:str=Query('',max_length=200),auth=Depends(authenticate)):
    conditions=[]
    if q.strip():conditions.append(Metric.reference.icontains(q.strip(),autoescape=True))
    with Session() as s:
        result=page_result(s,Metric,conditions,[Metric.at.desc(),Metric.id.desc()],page,
            lambda m:{'id':m.id,'at':m.at,'operation':m.operation,'reference':m.reference,'elapsed_ms':m.elapsed_ms,'outcome':m.outcome,'attempts':m.attempts,'model':m.model},key='samples')
    return {**result,'note':'Mesures locales sans contenu des requêtes. Filtrage et pagination côté serveur.'}

@router.get('/privacy/export')
def export_own(auth=Depends(authenticate)):
    subject=auth['principal']['id']
    with Session() as s:return {'subject':subject,'conversations':[{'at':c.at,'question':c.question,'answer':c.answer if auth['principal']['role']=='admin' else 'Réponse historique masquée : les permissions documentaires peuvent avoir changé.'} for c in s.scalars(select(Conversation).where(Conversation.owner==subject))]}

class PrivacyBody(BaseModel):
    kind:Literal['delete_conversations','unsubscribe']

@router.post('/privacy/request')
def privacy_request(body:PrivacyBody,auth=Depends(authenticate)):
    subject=auth['principal']['id']
    with Session.begin() as s:
        if body.kind=='delete_conversations':s.execute(delete(Conversation).where(Conversation.owner==subject))
        elif subject=='legacy-admin':
            from common.unsubscribe import stop_automatic_reports
            stop_automatic_reports(s)
        else:raise HTTPException(403,'Seul le propriétaire des rapports peut les désactiver')
        audit(s,'privacy_request',{'kind':body.kind},subject)
    return {'done':True}

@router.post('/diagnostics/probe')
async def probe(auth=Depends(authenticate)):
    import time
    from app.llm import generate,ModelUnavailable
    started=time.perf_counter()
    try:
        result=await generate('Réponds uniquement : OK. Aucun outil nécessaire.')
        return {'ok':True,'elapsed_ms':round((time.perf_counter()-started)*1000),'characters':len(result),'message':'Génération courte réussie, sans recherche RAG.'}
    except ModelUnavailable as error:
        return {'ok':False,'elapsed_ms':round((time.perf_counter()-started)*1000),'message':error.user_message}

@router.post('/security/prune')
def prune(auth=Depends(authenticate)):
    from common.maintenance import prune_private_history
    with Session.begin() as s:put(s,'last_retention',0)
    prune_private_history()
    return {'done':True}

@router.get('/security/muse-status')
async def muse_status(auth=Depends(authenticate)):
    """Contrôle borné du service Docker, sans transmettre ni afficher de credential."""
    import httpx
    try:
        async with httpx.AsyncClient(timeout=3,trust_env=False,follow_redirects=False) as client:
            response=await client.get('http://mcp-admin:8000/mcp',headers={'Accept':'application/json, text/event-stream'})
        expected=response.status_code==401
        return {'reachable':True,'authentication_required':expected,'http_status':response.status_code,
                'message':'MCP joignable dans Docker ; authentification requise.' if expected else 'Le MCP répond avec un statut inattendu ; vérifier sa configuration.',
                'tailscale_serve':'À vérifier sur le PC avec tailscale serve status ; ce contrôle interne ne teste pas le réseau privé de Muse.'}
    except httpx.HTTPError:
        return {'reachable':False,'authentication_required':None,'message':'MCP non joignable dans Docker. Vérifier le service mcp-admin et le profil muse.',
                'tailscale_serve':'État Tailscale Serve non vérifié depuis le conteneur.'}
