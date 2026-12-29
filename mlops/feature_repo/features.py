from datetime import timedelta
from feast import Entity, FeatureView, Field, FileSource
from feast.types import Float64

zone=Entity(name='zone',join_keys=['zone_id'])
source=FileSource(path='data/zone_features.parquet',timestamp_field='event_timestamp')
zone_conditions=FeatureView(name='zone_conditions',entities=[zone],ttl=timedelta(days=2),schema=[
    Field(name='moisture_pct',dtype=Float64),
    Field(name='temperature_c',dtype=Float64),
    Field(name='dry_rate',dtype=Float64),
],source=source,online=True)
