"""Training primitives. No tracking or serving side effects here."""
import hashlib
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error
from mlops.generate import FEATURES, TARGET, HORIZON_HOURS

def schema():
    import pandera as pa
    return pa.DataFrameSchema({
        'event_time': pa.Column(str),
        'zone_id': pa.Column(str),
        'moisture_pct': pa.Column(float, pa.Check.in_range(0,100), coerce=True),
        'temperature_c': pa.Column(float, pa.Check.in_range(-20,60), coerce=True),
        'dry_rate': pa.Column(float, pa.Check.in_range(0,10), coerce=True),
        'threshold': pa.Column(float, pa.Check.in_range(0,100), coerce=True),
        TARGET: pa.Column(float,pa.Check.in_range(0,100),coerce=True),
        'source': pa.Column(str,pa.Check.isin(['synthetic_simulation'])),
    }, strict=True, unique=['event_time','zone_id'])

def load_data(path):
    data = schema().validate(pd.read_csv(path), lazy=True)
    data['event_time'] = pd.to_datetime(data['event_time'],utc=True,errors='raise')
    if data[['event_time','zone_id']].duplicated().any():
        raise ValueError('Duplicate event timestamp and zone')
    if not np.isfinite(data[FEATURES+[TARGET]].to_numpy()).all():
        raise ValueError('Non-finite values')
    return data.sort_values(['event_time','zone_id']).reset_index(drop=True)

def split_data(data):
    # Group by timestamps; prevent a future target at t+24h crossing partitions.
    times = sorted(data.event_time.unique())
    if len(times)<15:
        raise ValueError('Need at least 15 distinct times')
    val_start, test_start = times[int(len(times)*.6)],times[int(len(times)*.8)]
    gap = pd.Timedelta(hours=HORIZON_HOURS)
    train = data[data.event_time+gap < val_start]
    val = data[(data.event_time>=val_start)&(data.event_time+gap < test_start)]
    test = data[data.event_time>=test_start]
    if min(len(train),len(val),len(test))==0:
        raise ValueError('Empty partition after embargo')
    return train,val,test

def fit_model(train, trees=100):
    return RandomForestRegressor(n_estimators=trees,min_samples_leaf=3,random_state=42,n_jobs=1).fit(train[FEATURES],train[TARGET])

def scores(frame, predictions):
    pred=np.clip(np.asarray(predictions,dtype=float),0,100)
    return {'mae':float(mean_absolute_error(frame[TARGET],pred)),
            'rmse':float(mean_squared_error(frame[TARGET],pred)**.5)}

def evaluate(frame, model):
    return {'model':scores(frame,model.predict(frame[FEATURES])),
            'persistence':scores(frame,frame['moisture_pct']),
            'physics':scores(frame,(frame['moisture_pct']-frame['dry_rate']*np.maximum(.2,frame['temperature_c']/20)*HORIZON_HOURS))}

def sha256_file(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
