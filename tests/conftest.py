import os
import sys
import tempfile
import shutil
from cryptography.fernet import Fernet
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ['DATABASE_URL'] = 'sqlite:///'+str(Path(tempfile.mkdtemp(prefix='jardin-tests-'))/'tests.db')
os.environ['SETTINGS_KEY']=Fernet.generate_key().decode()
os.environ['ADMIN_WORKER']='false'
os.environ['DATA_DIR'] = str(Path(__file__).resolve().parents[1]/'data')
os.environ['TELEGRAM_OWNER_ID'] = '123456'
os.environ['INTERNAL_TOKEN'] = 'a'*64
os.environ['ENABLE_VECTOR'] = 'false'
import pytest
from common.db import Base, engine, bootstrap, Session, put, Zone, now
from sqlalchemy import select

@pytest.fixture(autouse=True)
def fresh(monkeypatch,tmp_path):
    from common.settings import invalidate
    invalidate()
    shutil.copytree(Path(__file__).resolve().parents[1]/'data',tmp_path/'data')
    monkeypatch.setenv('DATA_DIR',str(tmp_path/'data'))
    Base.metadata.drop_all(engine)
    bootstrap()
    monkeypatch.setenv('ALLOW_IRRIGATION', 'true')
    monkeypatch.setenv('OBSERVATION_DAYS', '7')
    with Session.begin() as s:
        put(s, 'clock', {'start': now(), 'sim_seconds': 7*86400, 'heartbeat': now()})
        for z in s.scalars(select(Zone)):
            z.moisture, z.last_measure = 10, now()
    yield
    invalidate()

@pytest.fixture
def weather():
    return {'rain_24h_mm': 0, 'temperature_c': 20, 'fetched_at': now(), 'source': 'fixture de test'}
