"""Autorisations côté serveur communes au frontend, au RAG et au MCP."""
import hashlib
import hmac
import json
from sqlalchemy import select
from fastapi import HTTPException
from common.db import Session,now
from common.admin_models import Account,ApiCredential

ROLES=('admin','operator','reader')
ADMIN={'id':'legacy-admin','role':'admin','collections':['*']}

def token_principal(token):
    if not 32<=len(token)<=256:return None
    digest=hashlib.sha256(token.encode()).hexdigest()
    with Session() as s:
        row=s.scalar(select(ApiCredential).where(ApiCredential.digest==digest))
        if not row or not row.active or row.expires<=now():return None
        return {'id':'client:'+row.id,'role':row.role,'collections':json.loads(row.collections)}


def account_principal(account_id):
    if account_id=='legacy-admin':return dict(ADMIN)
    with Session() as s:
        a=s.get(Account,account_id)
        if a and a.active:return {'id':a.id,'role':a.role,'collections':json.loads(a.collections)}
    return None


def can_read(asset,principal=None):
    p=principal if principal is not None else ADMIN
    if p.get('role')=='admin':return True
    collections=p.get('collections',[])
    return (asset.collection in collections or '*' in collections) and p.get('role') in json.loads(asset.access_roles)


def authorize(principal,method,path):
    role=principal['role']
    if role=='admin':return
    if path.startswith(('/api/security','/api/settings','/api/vector','/api/google','/api/connections','/api/diagnostics','/api/privacy/admin','/api/reports')):
        raise HTTPException(403,'Cette fonction exige le rôle administrateur')
    if method in ('GET','HEAD','OPTIONS'):return
    allowed=('/api/search','/api/agent/test','/api/auth/logout','/api/privacy/request')
    if path in allowed or path=='/api/search/image':return
    if role=='operator' and (path.startswith('/api/zones') or path.startswith('/api/irrigation') or path=='/api/tank'):return
    raise HTTPException(403,'Votre rôle ne permet pas cette opération')


def require_asset(asset,principal):
    if not asset or not asset.active or not can_read(asset,principal):
        raise HTTPException(404,'Document introuvable ou non autorisé')
