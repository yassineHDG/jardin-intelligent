"""Use held-out synthetic observations as delayed feedback, never real garden actions."""
import os
from datetime import timedelta
import httpx
from mlops.core import load_data,split_data
from mlops.generate import DATA,FEATURES,TARGET

def demo():
    key=os.environ['JARDIN_ML_API_KEY'];url=os.getenv('JARDIN_ML_URL','http://localhost:8092')
    _,_,test=split_data(load_data(DATA))
    with httpx.Client(base_url=url,headers={'X-API-Key':key},timeout=30) as client:
        for row in test.head(10).to_dict('records'):
            body={k:row[k] for k in FEATURES+['zone_id','threshold']}
            body['event_time']=row['event_time'].isoformat()
            response=client.post('/predict',json=body);response.raise_for_status()
            result=response.json()
            response=client.post('/predictions/'+result['prediction_id']+'/feedback',json={
                'actual_moisture_pct':row[TARGET],
                'observed_at':(row['event_time']+timedelta(hours=24)).isoformat(),
                'no_irrigation_confirmed':True})
            response.raise_for_status()
        result=client.get('/quality');result.raise_for_status();print(result.json())
if __name__=='__main__':demo()
