import hashlib
import hmac
import json
import os
import secrets
import threading
from fastapi import HTTPException, Request, Response
from sqlalchemy import text, delete
from common.db import Session, State, engine, value, put, now, audit
from common.admin_models import LoginSession

_lock=threading.Lock()
_attempts={}

def password_hash(password,salt=None):
    if not isinstance(password,str) or not 10<=len(password)<=200:
        raise HTTPException(400,'Le mot de passe doit contenir entre 10 et 200 caracteres')
    salt=salt or secrets.token_hex(16)
    key=hashlib.scrypt(password.encode(),salt=bytes.fromhex(salt),n=32768,r=8,p=1,maxmem=128*1024*1024).hex()
    return {'salt':salt,'hash':key}

def establish(response,principal='legacy-admin'):
    token=secrets.token_urlsafe(40)
    csrf=secrets.token_urlsafe(32)
    with Session.begin() as s:
        s.execute(delete(LoginSession).where(LoginSession.expires<now()))
        s.add(LoginSession(id=hashlib.sha256(token.encode()).hexdigest(),principal=principal,csrf=csrf,expires=now()+8*3600))
    response.set_cookie('jardin_session',token,httponly=True,samesite='strict',max_age=8*3600,
                        secure=os.getenv('ADMIN_SECURE_COOKIE','false')=='true',path='/')
    from common.security import account_principal
    return {'authenticated':True,'csrf':csrf,'principal':account_principal(principal)}

def authenticate(request:Request):
    from common.security import token_principal,account_principal,authorize
    header=request.headers.get('authorization','')
    if header:
        if not header.startswith('Bearer '):raise HTTPException(401,'Authentification invalide')
        principal=token_principal(header[7:])
        if not principal:raise HTTPException(401,'Accès expiré ou révoqué')
        csrf='';sid=principal['id']
    else:
        token=request.cookies.get('jardin_session','')
        with Session() as s:
            row=s.get(LoginSession,hashlib.sha256(token.encode()).hexdigest()) if token else None
            if not row or row.expires<now():raise HTTPException(401,'Connectez-vous à votre espace administrateur')
            principal=account_principal(row.principal);csrf=row.csrf;sid=row.id
        if not principal:raise HTTPException(401,'Compte désactivé')
        if request.method not in ('GET','HEAD','OPTIONS') and not hmac.compare_digest(request.headers.get('x-csrf-token',''),csrf):
            raise HTTPException(403,'Session de formulaire invalide. Rechargez la page.')
    request.state.principal=principal
    authorize(principal,request.method,request.url.path)
    return {'id':sid,'csrf':csrf,'principal':principal}

def setup(password,response):
    hashed=password_hash(password)
    with _lock,Session.begin() as s:
        if engine.dialect.name=='postgresql':
            s.execute(text('SELECT pg_advisory_xact_lock(727117)'))
        if value(s,'admin_account'):
            raise HTTPException(409,'Un compte administrateur existe deja')
        put(s,'admin_account',hashed)
        audit(s,'compte_admin_cree',{},'admin')
    return establish(response)

def login(password,request,response,username=''):
    address=request.client.host if request.client else 'local'
    with _lock:
        recent=[t for t in _attempts.get(address,[]) if t>now()-300]
        if len(recent)>=8:
            raise HTTPException(429,'Trop de tentatives. Reessayez dans cinq minutes.')
        _attempts[address]=recent+[now()]
    with Session() as s:
        stored=value(s,'admin_account');principal='legacy-admin'
        if username:
            from sqlalchemy import select
            from common.admin_models import Account
            row=s.scalar(select(Account).where(Account.username==username,Account.active.is_(True)))
            stored=json.loads(row.password) if row else None
            principal=row.id if row else ''
    valid=False
    if stored and isinstance(password,str) and 10<=len(password)<=200:
        valid=hmac.compare_digest(password_hash(password,stored['salt'])['hash'],stored['hash'])
    if not valid:
        raise HTTPException(401,'Mot de passe incorrect')
    with _lock:
        _attempts.pop(address,None)
    return establish(response,principal)
