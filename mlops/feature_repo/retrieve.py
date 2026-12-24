"""Feast complementary demo: matching feature definitions online and offline."""
from pathlib import Path
import pandas as pd
from feast import FeatureStore
store=FeatureStore(repo_path=str(Path(__file__).resolve().parent))
features=['zone_conditions:moisture_pct','zone_conditions:temperature_c','zone_conditions:dry_rate']
entities=pd.DataFrame({'zone_id':['zone1'],'event_timestamp':pd.to_datetime(['2024-06-01T00:00:00Z'])})
print('Point-in-time offline features:')
print(store.get_historical_features(entity_df=entities,features=features).to_df())
print('Latest online features (after materialization):')
print(store.get_online_features(entity_rows=[{'zone_id':'zone1'}],features=features).to_dict())
