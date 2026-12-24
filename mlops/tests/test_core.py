import pandas as pd
import pytest
from mlops.generate import generate,FEATURES,TARGET
from mlops.core import load_data,split_data,fit_model,evaluate

def test_split_and_validation(tmp_path):
    p=generate(tmp_path/'data.csv',days=100)
    data=load_data(p);train,val,test=split_data(data)
    assert (train.event_time.max()+pd.Timedelta(hours=24)) < val.event_time.min()
    assert (val.event_time.max()+pd.Timedelta(hours=24)) < test.event_time.min()
    assert TARGET not in FEATURES
    assert not set(train.index)&set(test.index)
    result=evaluate(val,fit_model(train,trees=30))
    assert result['model']['mae'] < result['persistence']['mae']

def test_reject_invalid_data(tmp_path):
    p=generate(tmp_path/'data.csv',days=20)
    d=pd.read_csv(p);d.loc[0,'moisture_pct']=200;d.to_csv(p,index=False)
    with pytest.raises(Exception):load_data(p)
