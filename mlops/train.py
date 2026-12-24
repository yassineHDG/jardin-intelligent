"""MLflow tracking and registry; training never changes the serving alias."""
import argparse
import json
import os
from pathlib import Path
import joblib
import mlflow
import mlflow.sklearn
from mlflow.models import infer_signature
from mlflow.tracking import MlflowClient
from mlops.core import load_data, split_data, fit_model, evaluate, sha256_file
from mlops.generate import DATA, FEATURES, HORIZON_HOURS

MODEL='jardin-moisture-24h'
CHAMPION='champion'
PREVIOUS='previous_champion'

def client():
    return MlflowClient(tracking_uri=os.environ.get('MLFLOW_TRACKING_URI','http://localhost:5000'))

def train(path=DATA, trees=100, artifacts=Path('mlops/artifacts')):
    path=Path(path); artifacts=Path(artifacts)
    mlflow.set_tracking_uri(os.environ.get('MLFLOW_TRACKING_URI','http://localhost:5000'))
    mlflow.set_experiment('jardin-moisture-24h')
    train_set,val,test=split_data(load_data(path))
    with mlflow.start_run() as run:
        model=fit_model(train_set,trees)
        results={'validation':evaluate(val,model),'test':evaluate(test,model)}
        digest=sha256_file(path)
        mlflow.log_params({'trees':trees,'horizon_hours':HORIZON_HOURS,'seed':42,
            'dataset_sha256':digest,'source':'synthetic_simulation','train_rows':len(train_set),
            'validation_rows':len(val),'test_rows':len(test)})
        for partition, models in results.items():
            for kind, metrics in models.items():
                mlflow.log_metrics({f'{partition}_{kind}_{k}':v for k,v in metrics.items()})
        mlflow.log_dict(results,'evaluation.json')
        mlflow.sklearn.log_model(model,'model',signature=infer_signature(train_set[FEATURES],model.predict(train_set[FEATURES])))
        version=mlflow.register_model(f'runs:/{run.info.run_id}/model', MODEL, await_registration_for=120)
        c=client()
        for key,val_ in {'validation_mae':results['validation']['model']['mae'],
                         'baseline_mae':results['validation']['persistence']['mae'],
                         'dataset_sha256':digest,'source':'synthetic_simulation'}.items():
            c.set_model_version_tag(MODEL,version.version,key,str(val_))
        artifacts.mkdir(parents=True,exist_ok=True)
        joblib.dump(model,artifacts/'candidate.joblib')
        (artifacts/'evaluation.json').write_text(json.dumps({'model_version':version.version,'dataset_sha256':digest,**results},indent=2))
        train_set[FEATURES].to_csv(artifacts/'reference.csv',index=False)
        mlflow.log_artifact(str(artifacts/'reference.csv'))
        return {'version':version.version,**results}

def promote(version):
    c=client(); candidate=c.get_model_version(MODEL,str(version))
    tags=candidate.tags
    score=float(tags['validation_mae']); baseline=float(tags['baseline_mae'])
    if candidate.status!='READY' or not score < baseline:
        raise ValueError('Promotion denied: candidate not ready or fails validation baseline')
    old_version=c.get_registered_model(MODEL).aliases.get(CHAMPION)
    if old_version == candidate.version:
        return candidate.version
    if old_version:
        c.set_registered_model_alias(MODEL,PREVIOUS,old_version)
    c.set_registered_model_alias(MODEL,CHAMPION,candidate.version)
    return candidate.version

def rollback():
    c=client()
    old=c.get_model_version_by_alias(MODEL,PREVIOUS)
    current=c.get_model_version_by_alias(MODEL,CHAMPION)
    c.set_registered_model_alias(MODEL,CHAMPION,old.version)
    c.set_registered_model_alias(MODEL,PREVIOUS,current.version)
    return old.version

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    sub=parser.add_subparsers(dest='command',required=True)
    t=sub.add_parser('train');t.add_argument('--data',type=Path,default=DATA);t.add_argument('--trees',type=int,default=100)
    p=sub.add_parser('promote');p.add_argument('version')
    sub.add_parser('rollback')
    args=parser.parse_args()
    print(train(args.data,args.trees) if args.command=='train' else promote(args.version) if args.command=='promote' else rollback())
