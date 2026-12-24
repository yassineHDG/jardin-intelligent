from types import SimpleNamespace
import numpy as np
from fastapi.testclient import TestClient
from mlops import api

def test_api_auth_and_model_version(monkeypatch,tmp_path):
    monkeypatch.setenv('JARDIN_ML_API_KEY','test-only-key')
    monkeypatch.setenv('JARDIN_ML_DB',str(tmp_path/'predictions.db'))
    monkeypatch.setattr(api,'client',lambda:SimpleNamespace(get_model_version_by_alias=lambda *a:SimpleNamespace(version='3')))
    monkeypatch.setattr(api,'load_version',lambda version:SimpleNamespace(predict=lambda frame:np.array([25.])))
    body={'zone_id':'zone1','moisture_pct':40,'temperature_c':23,'dry_rate':.4,'threshold':30}
    with TestClient(api.app) as client:
        assert client.post('/predict',json=body).status_code==401
        response=client.post('/predict',json=body,headers={'X-API-Key':'test-only-key'})
        assert response.status_code==200
        assert response.json()['model_version']=='3'
        assert response.json()['risk_below_threshold'] is True
        assert response.json()['irrigation_control'] is False
