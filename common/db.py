"""Postgres en Docker ; SQLite uniquement pour tests et demo hors ligne."""
import json
import os
import time
import uuid
from datetime import datetime, timezone
from sqlalchemy import create_engine, Column, String, Float, Integer, Text, Boolean, select
from sqlalchemy.orm import declarative_base, sessionmaker

Base = declarative_base()
engine = create_engine(os.getenv('DATABASE_URL', 'sqlite:///jardin.db'), pool_pre_ping=True)
Session = sessionmaker(bind=engine, expire_on_commit=False)

def now():
    return time.time()

def uid():
    return uuid.uuid4().hex

def iso(ts):
    return datetime.fromtimestamp(ts, timezone.utc).isoformat()

class State(Base):
    __tablename__ = 'state'
    key = Column(String, primary_key=True)
    value = Column(Text, nullable=False)

class Zone(Base):
    __tablename__ = 'zones'
    id = Column(String, primary_key=True)
    name = Column(String, nullable=False)
    enabled = Column(Boolean, default=True, nullable=False, server_default='true')
    revision = Column(Integer, default=1, nullable=False, server_default='1')
    plant = Column(String, nullable=False)
    moisture = Column(Float, nullable=False)
    threshold = Column(Float, default=30)
    duration = Column(Integer, default=10)
    flow = Column(Float, default=0.5)  # litres / minute simulee
    dry_rate = Column(Float, default=0.4)  # points / heure simulee
    gain = Column(Float, default=0.8)  # points / litre
    valve = Column(Boolean, default=False)
    last_measure = Column(Float, default=0)
    source = Column(String, default='data/zones.json (parametres de simulation)')

class Measurement(Base):
    __tablename__ = 'measurements'
    id = Column(String, primary_key=True, default=uid)
    zone = Column(String, nullable=False, index=True)
    at = Column(Float, nullable=False, index=True)
    simulated_at = Column(Float, nullable=False)
    moisture = Column(Float, nullable=False)
    tank = Column(Float, nullable=False)

class Proposal(Base):
    __tablename__ = 'proposals'
    id = Column(String, primary_key=True, default=uid)
    owner = Column(String, nullable=False)
    zone = Column(String, nullable=False)
    duration = Column(Integer, nullable=False)
    created = Column(Float, default=now)
    expires = Column(Float, nullable=False)
    status = Column(String, default='pending')
    reason = Column(Text, nullable=False)
    validated_at = Column(Float)

class Run(Base):
    __tablename__ = 'runs'
    id = Column(String, primary_key=True)  # meme ID que proposition : unicite durable
    zone = Column(String, nullable=False)
    duration = Column(Integer, nullable=False)
    status = Column(String, default='queued')
    created = Column(Float, default=now)
    started = Column(Float)
    ended = Column(Float)
    elapsed = Column(Float, default=0)  # minutes simulees
    litres = Column(Float, default=0)
    before = Column(Float)
    after = Column(Float)
    error = Column(Text)

class Audit(Base):
    __tablename__ = 'audit'
    id = Column(String, primary_key=True, default=uid)
    at = Column(Float, default=now, index=True)
    actor = Column(String, nullable=False)
    event = Column(String, nullable=False)
    detail = Column(Text, nullable=False)

class Outbox(Base):
    __tablename__ = 'outbox'
    id = Column(String, primary_key=True)
    kind = Column(String, nullable=False)
    payload = Column(Text, nullable=False)
    status = Column(String, default='pending')
    error = Column(Text)
    created = Column(Float, default=now)
    attempts = Column(Integer, default=0)
    retry_at = Column(Float, default=0)

class Document(Base):
    __tablename__ = 'documents'
    id = Column(String, primary_key=True)
    title = Column(String, nullable=False)
    source = Column(String, nullable=False)
    page = Column(Integer, default=1)
    text = Column(Text, nullable=False)
    verified = Column(Boolean, default=False)

class Conversation(Base):
    __tablename__ = 'conversations'
    id = Column(String, primary_key=True, default=uid)
    owner = Column(String, nullable=False, index=True)
    at = Column(Float, default=now)
    question = Column(Text, nullable=False)
    answer = Column(Text, nullable=False)


def irrigation_lock(s):
    # Même verrou avant les lignes proposition/zone pour confirmer et reconfigurer.
    # Empêche une inversion de verrous entre le clic Telegram et une modification web.
    if engine.dialect.name == 'postgresql':
        from sqlalchemy import text
        s.execute(text('SELECT pg_advisory_xact_lock(727120)'))


def audit(s, event, detail, actor='system'):
    s.add(Audit(actor=str(actor), event=event, detail=json.dumps(detail, ensure_ascii=False)))


def value(s, key, default=None, lock=False):
    q = select(State).where(State.key == key)
    row = s.scalar(q.with_for_update() if lock else q)
    return json.loads(row.value) if row else default


def put(s, key, val):
    row = s.get(State, key)
    if row is None:
        s.add(State(key=key, value=json.dumps(val, ensure_ascii=False)))
    else:
        row.value = json.dumps(val, ensure_ascii=False)


def bootstrap():
    from common import admin_models, zone_images  # enregistre les tables additives
    # Un seul initialiseur en production, verrou transactionnel Postgres.
    from pathlib import Path
    from sqlalchemy import text
    with engine.begin() as conn:
        if engine.dialect.name == 'postgresql':
            conn.execute(text('SELECT pg_advisory_xact_lock(727113)'))
        Base.metadata.create_all(conn)
        # Migration additive V2 → V3, sous le verrou de démarrage partagé.
        from sqlalchemy import inspect
        columns = {c['name'] for c in inspect(conn).get_columns('zones')}
        if 'enabled' not in columns:
            conn.execute(text('ALTER TABLE zones ADD COLUMN enabled BOOLEAN NOT NULL DEFAULT TRUE'))
        if 'revision' not in columns:
            conn.execute(text('ALTER TABLE zones ADD COLUMN revision INTEGER NOT NULL DEFAULT 1'))
        migrations={'admin_sessions':{'principal':"VARCHAR NOT NULL DEFAULT 'legacy-admin'"},
                    'kb_assets':{'collection':"VARCHAR NOT NULL DEFAULT 'general'",
                                 'access_roles':"TEXT NOT NULL DEFAULT '[\"admin\",\"operator\",\"reader\"]'"}}
        for table, additions in migrations.items():
            present={c['name'] for c in inspect(conn).get_columns(table)}
            for col,definition in additions.items():
                if col not in present:conn.execute(text(f'ALTER TABLE {table} ADD COLUMN {col} {definition}'))
    with Session.begin() as s:
        if engine.dialect.name == 'postgresql':
            s.execute(text('SELECT pg_advisory_xact_lock(727114)'))
        if not s.get(State, 'clock'):
            put(s, 'clock', {'sim_seconds': 0, 'start': now(), 'heartbeat': 0})
            put(s, 'tank', 100.0)
            path = Path(os.getenv('DATA_DIR', 'data')) / 'zones.json'
            for z in json.loads(path.read_text(encoding='utf-8')):
                s.add(Zone(**z))
            audit(s, 'initialisation', {'mode': 'simulation seulement'})
