"""Tables additives : aucune suppression des donnees de l'installation existante."""
from sqlalchemy import Column, String, Text, Float, Integer, Boolean
from common.db import Base, now, uid

class Asset(Base):
    __tablename__ = 'kb_assets'
    id = Column(String, primary_key=True, default=uid)
    collection = Column(String, nullable=False, default='general', server_default='general')
    access_roles = Column(Text, nullable=False, default='["admin","operator","reader"]', server_default='["admin","operator","reader"]')
    path = Column(String, nullable=False, unique=True)
    name = Column(String, nullable=False)
    kind = Column(String, nullable=False)
    sha256 = Column(String, nullable=False)
    size = Column(Integer, nullable=False)
    meta = Column(Text, nullable=False)
    verified = Column(Boolean, default=False)
    active = Column(Boolean, default=True)
    indexed_hash = Column(String)
    created = Column(Float, default=now)
    updated = Column(Float, default=now)

class ChunkAsset(Base):
    __tablename__ = 'kb_chunk_assets'
    chunk_id = Column(String, primary_key=True)
    asset_id = Column(String, nullable=False, index=True)

class Task(Base):
    __tablename__ = 'admin_tasks'
    id = Column(String, primary_key=True, default=uid)
    kind = Column(String, nullable=False)
    status = Column(String, default='queued', index=True)
    progress = Column(Integer, default=0)
    message = Column(Text, default='En attente')
    error = Column(Text)
    created = Column(Float, default=now)
    started = Column(Float)
    ended = Column(Float)
    result = Column(Text, default='{}')

class LoginSession(Base):
    __tablename__ = 'admin_sessions'
    id = Column(String, primary_key=True)
    principal = Column(String, nullable=False, default='legacy-admin', server_default='legacy-admin')
    csrf = Column(String, nullable=False)
    expires = Column(Float, nullable=False)

class OAuthState(Base):
    __tablename__ = 'admin_oauth_states'
    id = Column(String, primary_key=True)
    payload = Column(Text, nullable=False)
    expires = Column(Float, nullable=False)

class Account(Base):
    __tablename__='security_accounts'
    id=Column(String,primary_key=True,default=uid)
    username=Column(String,unique=True,nullable=False)
    password=Column(Text,nullable=False)
    role=Column(String,nullable=False,default='reader')
    collections=Column(Text,nullable=False,default='["general"]')
    active=Column(Boolean,nullable=False,default=True)

class ApiCredential(Base):
    __tablename__='security_credentials'
    id=Column(String,primary_key=True,default=uid)
    name=Column(String,nullable=False)
    digest=Column(String,unique=True,nullable=False)
    role=Column(String,nullable=False)
    collections=Column(Text,nullable=False,default='["general"]')
    expires=Column(Float,nullable=False)
    active=Column(Boolean,nullable=False,default=True)
    created=Column(Float,default=now)

class ActionConfirmation(Base):
    __tablename__='security_confirmations'
    id=Column(String,primary_key=True)
    subject=Column(String,nullable=False)
    fingerprint=Column(String,nullable=False)
    expires=Column(Float,nullable=False)
    used=Column(Boolean,default=False,nullable=False)

class Metric(Base):
    __tablename__='service_metrics'
    id=Column(String,primary_key=True,default=uid)
    at=Column(Float,default=now,index=True)
    operation=Column(String,nullable=False)
    reference=Column(String,nullable=False)
    elapsed_ms=Column(Float,nullable=False)
    outcome=Column(String,nullable=False)
    attempts=Column(Integer,default=1)
    model=Column(String,default='')
