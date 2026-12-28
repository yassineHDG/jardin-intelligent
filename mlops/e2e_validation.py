"""Real HTTP request to the promoted MLflow model; isolated SQLite proof."""
import json
import os
import secrets
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from datetime import timedelta

import httpx
from mlops.train import client, MODEL, CHAMPION
from mlops.core import load_data, split_data
from mlops.generate import DATA, FEATURES, TARGET

def main():
    registry = client()
    version = registry.get_model_version_by_alias(MODEL, CHAMPION)
    run = registry.get_run(version.run_id)
    print("PROMOTED_MODEL", json.dumps({"version": str(version.version), "run_id": run.info.run_id,
          "run_status": run.info.status, "metrics": run.data.metrics}, sort_keys=True), flush=True)
    # Existing held-out simulated observation. No generated response or mocked model.
    _, _, test = split_data(load_data(DATA))
    row = test.iloc[0].to_dict()
    body = {key: row[key] for key in FEATURES + ['zone_id', 'threshold']}
    body['event_time'] = row['event_time'].isoformat()
    with tempfile.TemporaryDirectory(prefix='jardin-ml-e2e-') as tmp:
        db = Path(tmp) / 'predictions.db'
        key = secrets.token_hex(32)
        env = dict(os.environ, JARDIN_ML_API_KEY=key, JARDIN_ML_DB=str(db))
        with socket.socket() as sock:
            sock.bind(('127.0.0.1',0))
            port = sock.getsockname()[1]
        proc = subprocess.Popen([sys.executable,'-m','uvicorn','mlops.api:app',
                                 '--host','127.0.0.1','--port',str(port)], env=env)
        try:
            with httpx.Client(base_url=f'http://127.0.0.1:{port}',timeout=60) as http:
                deadline = time.monotonic() + 60
                while time.monotonic() < deadline:
                    if proc.poll() is not None:
                        raise RuntimeError(f'Uvicorn exited: {proc.returncode}')
                    try:
                        if http.get('/health',timeout=2).status_code == 200:
                            break
                    except httpx.ConnectError:
                        pass
                    time.sleep(1)
                else:
                    raise RuntimeError('Uvicorn readiness timeout')
                denied = http.post('/predict',json=body)
                assert denied.status_code == 401, denied.text
                headers={'X-API-Key':key}
                response=http.post('/predict',json=body,headers=headers)
                print('HTTP_PREDICT',response.status_code,response.text,flush=True)
                response.raise_for_status()
                result=response.json()
                assert str(result['model_version'])==str(version.version)
                assert result['simulation'] and not result['irrigation_control']
                feedback=http.post('/predictions/'+result['prediction_id']+'/feedback',headers=headers,json={
                    'actual_moisture_pct':float(row[TARGET]),
                    'observed_at':(row['event_time']+timedelta(hours=24)).isoformat(),
                    'no_irrigation_confirmed':True})
                print('HTTP_FEEDBACK',feedback.status_code,feedback.text,flush=True)
                feedback.raise_for_status()
                quality=http.get('/quality',headers=headers)
                quality.raise_for_status()
                print('HTTP_QUALITY',quality.status_code,quality.text,flush=True)
                with sqlite3.connect(db) as connection:
                    connection.row_factory=sqlite3.Row
                    saved=connection.execute('SELECT id,version,zone_id,predicted,actual,event_time,target_at,observed_at FROM predictions WHERE id=?',(result['prediction_id'],)).fetchone()
                    assert saved is not None and saved['version']==str(version.version)
                    assert abs(saved['predicted']-result['moisture_24h_pct'])<0.001
                    assert saved['actual']==float(row[TARGET])
                    print('SQLITE_ROW',json.dumps(dict(saved),sort_keys=True),flush=True)
                assert quality.json()[0]['labeled']==1
        finally:
            proc.terminate()
            try:
                proc.wait(15)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()

if __name__=='__main__':
    main()
