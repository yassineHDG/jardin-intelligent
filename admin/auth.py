import base64
import binascii
import hashlib
import hmac
import json
import os
import secrets
import threading
import jwt
from fastapi import HTTPException, Request, Response
from sqlalchemy import text, delete
from common.db import Session, engine, value, put, now, audit
from common.admin_models import LoginSession

_lock=threading.Lock()
_attempts={}

def password_hash(password,salt=None):
    if not isinstance(password,str) or not 10<=len(password)<=200:
        raise HTTPException(400,'Le mot de passe doit contenir entre 10 et 200 caracteres')
    salt=salt or secrets.token_hex(16)
    key=hashlib.scrypt(password.encode(),salt=bytes.fromhex(salt),n=32768,r=8,p=1,maxmem=128*1024*1024).hex()
    return {'salt':salt,'hash':key}

SESSION_SECONDS = 8 * 3600
JWT_ISSUER = 'jardin-studio'
JWT_AUDIENCE = 'jardin-studio-web'


def session_signing_key():
    # Derive an independent signing key from the installation's existing secret.
    try:
        root = base64.b64decode(os.environ['SETTINGS_KEY'], altchars=b'-_', validate=True)
    except (KeyError, ValueError, binascii.Error) as error:
        raise HTTPException(503, 'Clé de session indisponible') from error
    if len(root) != 32:
        raise HTTPException(503, 'Clé de session indisponible')
    return hmac.digest(root, b'jardin-studio/web-session-jwt/v1', 'sha256')


def encode_session(subject, session_id, issued_at):
    return jwt.encode({
        'sub': subject, 'jti': session_id, 'iat': issued_at,
        'exp': issued_at + SESSION_SECONDS, 'iss': JWT_ISSUER, 'aud': JWT_AUDIENCE,
    }, session_signing_key(), algorithm='HS256')


def decode_session(token):
    if not token or len(token) > 2048:
        raise HTTPException(401, 'Connectez-vous à Jardin Studio')
    try:
        return jwt.decode(
            token, session_signing_key(), algorithms=['HS256'],
            issuer=JWT_ISSUER, audience=JWT_AUDIENCE,
            options={'require': ['sub', 'jti', 'iat', 'exp', 'iss', 'aud']},
        )
    except jwt.InvalidTokenError as error:
        raise HTTPException(401, 'Session invalide ou expirée') from error


def establish(response, principal='legacy-admin'):
    from common.security import account_principal

    account = account_principal(principal)
    if not account:
        raise HTTPException(401, 'Compte désactivé')
    issued_at = int(now())
    session_id = secrets.token_urlsafe(32)
    token = encode_session(principal, session_id, issued_at)
    csrf = secrets.token_urlsafe(32)
    with Session.begin() as s:
        s.execute(delete(LoginSession).where(LoginSession.expires <= issued_at))
        s.add(LoginSession(id=session_id, principal=principal, csrf=csrf,
                           expires=issued_at + SESSION_SECONDS))
    response.set_cookie('jardin_session', token, httponly=True, samesite='strict',
                        max_age=SESSION_SECONDS, secure=os.getenv('ADMIN_SECURE_COOKIE', 'false') == 'true',
                        path='/')
    return {'authenticated': True, 'csrf': csrf, 'principal': account}


def authenticate(request:Request):
    from common.security import token_principal,account_principal,authorize
    header=request.headers.get('authorization','')
    if header:
        if not header.startswith('Bearer '):raise HTTPException(401,'Authentification invalide')
        principal=token_principal(header[7:])
        if not principal:raise HTTPException(401,'Accès expiré ou révoqué')
        csrf='';sid=principal['id']
    else:
        claims = decode_session(request.cookies.get('jardin_session', ''))
        with Session() as s:
            row = s.get(LoginSession, claims['jti'])
            if not row or row.expires <= now() or row.principal != claims['sub']:
                raise HTTPException(401, 'Session expirée ou révoquée')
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
