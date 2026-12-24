"""Create Feast offline source from known-at-event features; no future label."""
from pathlib import Path
import pandas as pd
root=Path(__file__).resolve().parents[2]
repo=Path(__file__).resolve().parent
data=pd.read_csv(root/'mlops/dataset/moisture.csv')
data['event_timestamp']=pd.to_datetime(data['event_time'],utc=True)
(repo/'data').mkdir(exist_ok=True)
data[['zone_id','event_timestamp','moisture_pct','temperature_c','dry_rate']].to_parquet(repo/'data/zone_features.parquet',index=False)
