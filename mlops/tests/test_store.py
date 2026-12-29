from datetime import datetime,timedelta,timezone
import pytest
from mlops.store import record,label,quality

def test_feedback_and_version(tmp_path):
    path=tmp_path/'journal.db';now=datetime.now(timezone.utc)
    key,target=record(path,'zone1',now-timedelta(days=2),{'moisture_pct':40},'7',30)
    assert quality(path)==[{'version':'7','predictions':1,'labeled':0,'mae':None}]
    with pytest.raises(ValueError):label(path,key,28,target-timedelta(seconds=1))
    label(path,key,28,target)
    assert quality(path)==[{'version':'7','predictions':1,'labeled':1,'mae':2.0}]
    with pytest.raises(ValueError):label(path,key,28,target)
