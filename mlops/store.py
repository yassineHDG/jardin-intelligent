"""SQLite prediction journal, with delayed feedback and model lineage."""
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

@contextmanager
def database(path):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    connection=sqlite3.connect(path,timeout=10)
    connection.row_factory=sqlite3.Row
    try:
        connection.execute('''CREATE TABLE IF NOT EXISTS predictions (
            id TEXT PRIMARY KEY, created_at TEXT NOT NULL, event_time TEXT NOT NULL, target_at TEXT NOT NULL,
            zone_id TEXT NOT NULL, features TEXT NOT NULL, version TEXT NOT NULL, predicted REAL NOT NULL,
            actual REAL, observed_at TEXT)''')
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()

def record(path, zone_id, event_time, features, version, predicted):
    key=str(uuid4())
    target=event_time+timedelta(hours=24)
    with database(path) as db:
        db.execute('INSERT INTO predictions VALUES (?,?,?,?,?,?,?,?,NULL,NULL)',
            (key,datetime.now(timezone.utc).isoformat(),event_time.isoformat(),target.isoformat(),zone_id,
             json.dumps(features,sort_keys=True),str(version),float(predicted)))
    return key,target

def label(path,key,actual,observed_at):
    with database(path) as db:
        row=db.execute('SELECT target_at,actual FROM predictions WHERE id=?',(key,)).fetchone()
        if row is None:raise KeyError(key)
        target=datetime.fromisoformat(row['target_at'])
        if not target <= observed_at <= target+timedelta(hours=1):
            raise ValueError('Observation must correspond to the 24h target (within one hour)')
        updated=db.execute('UPDATE predictions SET actual=?,observed_at=? WHERE id=? AND actual IS NULL',
            (float(actual),observed_at.isoformat(),key)).rowcount
        if not updated:raise ValueError('Ground truth already recorded')

def quality(path):
    with database(path) as db:
        return [dict(row) for row in db.execute('''SELECT version, count(*) AS predictions,
            count(actual) AS labeled, avg(abs(actual-predicted)) AS mae
            FROM predictions GROUP BY version ORDER BY version''')]
