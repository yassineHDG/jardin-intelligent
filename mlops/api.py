"""Protected, advisory-only forecasting API. Neither calls nor controls irrigation."""
import hmac
import json
from pathlib import Path
import os
from datetime import datetime, timezone
from functools import lru_cache
import mlflow.pyfunc
import pandas as pd
from fastapi import FastAPI, Depends, HTTPException, Security
from fastapi.security import APIKeyHeader
from pydantic import BaseModel, Field, AwareDatetime, ConfigDict
from prometheus_client import Counter, Histogram, make_asgi_app, REGISTRY
from prometheus_client.core import GaugeMetricFamily
from mlops.generate import FEATURES
from mlops.train import MODEL,CHAMPION,client
from mlops import store

app=FastAPI(title='Jardin ML | simulation 24h',version='1.0.0')
app.mount('/metrics',make_asgi_app())
PREDICTIONS=Counter('jardin_ml_predictions_total','ML forecasts completed',['outcome'])
LATENCY=Histogram('jardin_ml_prediction_duration_seconds','ML forecast latency')
FEEDBACK=Counter('jardin_ml_feedback_total','Delayed labels received',['outcome'])
KEY=APIKeyHeader(name='X-API-Key',auto_error=False)

def protect(key=Security(KEY)):
    secret=os.getenv('JARDIN_ML_API_KEY','')
    if not secret or not key or not hmac.compare_digest(key,secret):
        raise HTTPException(401,'Invalid API key')

def db_path():
    return os.getenv('JARDIN_ML_DB','mlops/artifacts/predictions.db')

class Input(BaseModel):
    model_config=ConfigDict(extra='forbid')
    zone_id:str=Field(min_length=1,max_length=64)
    event_time:AwareDatetime=Field(default_factory=lambda:datetime.now(timezone.utc))
    moisture_pct:float=Field(ge=0,le=100,allow_inf_nan=False)
    temperature_c:float=Field(ge=-20,le=60,allow_inf_nan=False)
    dry_rate:float=Field(ge=0,le=10,allow_inf_nan=False)
    threshold:float=Field(ge=0,le=100,allow_inf_nan=False)

class Feedback(BaseModel):
    model_config=ConfigDict(extra='forbid')
    actual_moisture_pct:float=Field(ge=0,le=100,allow_inf_nan=False)
    observed_at:AwareDatetime
    no_irrigation_confirmed:bool

@lru_cache(maxsize=2)
def load_version(version):
    return mlflow.pyfunc.load_model(f'models:/{MODEL}/{version}')

@app.get('/health')
def health():
    return {'ok':True,'simulation':True}

@app.post('/predict',dependencies=[Depends(protect)])
def predict(body:Input):
    features=body.model_dump(include=set(FEATURES))
    with LATENCY.time():
        try:
            mlflow.set_tracking_uri(os.getenv('MLFLOW_TRACKING_URI','http://localhost:5000'))
            version=str(client().get_model_version_by_alias(MODEL,CHAMPION).version)
            prediction=float(load_version(version).predict(pd.DataFrame([features],columns=FEATURES))[0])
            prediction=max(0,min(100,prediction))
            key,target=store.record(db_path(),body.zone_id,body.event_time,features,version,prediction)
        except Exception:
            PREDICTIONS.labels('error').inc()
            raise HTTPException(503,'Forecast unavailable: check MLflow, champion alias and journal')
        PREDICTIONS.labels('ok').inc()
        return {'prediction_id':key,'zone_id':body.zone_id,'model_version':version,
                'target_at':target,'moisture_24h_pct':round(prediction,3),
                'risk_below_threshold':prediction<body.threshold,'simulation':True,'irrigation_control':False}

@app.post('/predictions/{prediction_id}/feedback',dependencies=[Depends(protect)])
def feedback(prediction_id:str,body:Feedback):
    if not body.no_irrigation_confirmed:
        raise HTTPException(422,'Feedback requires the no-irrigation scenario to have been observed')
    try:
        store.label(db_path(),prediction_id,body.actual_moisture_pct,body.observed_at)
    except KeyError:
        FEEDBACK.labels('rejected').inc();raise HTTPException(404,'Prediction not found')
    except ValueError as exc:
        FEEDBACK.labels('rejected').inc();raise HTTPException(409,str(exc))
    FEEDBACK.labels('ok').inc()
    return {'recorded':True}

@app.get('/quality',dependencies=[Depends(protect)])
def quality():
    return store.quality(db_path())


class QualityCollector:
    def describe(self):
        return []

    def collect(self):
        labeled=GaugeMetricFamily('jardin_ml_labeled_predictions','Predictions with observed ground truth',labels=['version'])
        mae=GaugeMetricFamily('jardin_ml_labeled_mae','MAE on delayed ground truth, percentage points',labels=['version'])
        drift=GaugeMetricFamily('jardin_ml_drift_detected','Custom drift threshold crossed (1/0) per feature',labels=['feature'])
        for row in store.quality(db_path()):
            labeled.add_metric([row['version']],row['labeled'])
            if row['mae'] is not None:
                mae.add_metric([row['version']],row['mae'])
        report=Path(os.getenv('JARDIN_ML_DRIFT_REPORT','mlops/artifacts/drift/statistics.json'))
        if report.is_file():
            for feature, stats in json.loads(report.read_text()).items():
                if feature in FEATURES:
                    drift.add_metric([feature],int(stats['alert']))
        yield labeled;yield mae;yield drift

REGISTRY.register(QualityCollector())
