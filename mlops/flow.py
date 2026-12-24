"""Prefect flow with observable tasks; explicit manual promotion remains separate."""
from pathlib import Path
from prefect import flow,task
from mlops.generate import DATA,generate
from mlops.core import load_data
from mlops.train import train
from mlops.drift import compare

@task(retries=1,retry_delay_seconds=2)
def prepare():
    return str(generate(DATA))

@task
def validate(path):
    return len(load_data(path))

@task
def fit(path):
    return train(Path(path))

@task
def stress_test():
    drift=generate(Path('mlops/artifacts/drift_input.csv'),days=60,seed=84,drift=True)
    return compare('mlops/artifacts/reference.csv',drift,'mlops/artifacts/drift')

@flow(name='jardin-mlops-training',log_prints=True)
def pipeline():
    path=prepare()
    print('Validated rows:',validate(path))
    result=fit(path)
    print('Candidate:',result)
    print('Simulated drift:',stress_test())
    return result

if __name__=='__main__':
    pipeline()
