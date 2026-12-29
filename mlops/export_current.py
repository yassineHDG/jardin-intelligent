"""Read prediction features from the local SQLite journal for ongoing drift checks."""
import argparse,json
import pandas as pd
from mlops.generate import FEATURES
from mlops.store import database
def export(path,output):
    with database(path) as db:
        rows=[json.loads(r['features']) for r in db.execute('SELECT features FROM predictions ORDER BY created_at DESC LIMIT 500')]
    if len(rows)<20:raise ValueError('Need at least 20 real API predictions for operational drift comparison')
    pd.DataFrame(rows,columns=FEATURES).to_csv(output,index=False)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('database');p.add_argument('output');a=p.parse_args();export(a.database,a.output)
