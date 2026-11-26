import pytest
from sqlalchemy import select, func
from common.db import Session, Run, Zone, Proposal, Audit, value, put, now
from common.policy import propose, confirm, authenticate
from simulateur.main import tick, recover

OWNER='123456'

def create(weather):
    return propose(OWNER, 'zone1', weather)

def test_no_action_without_confirmation(weather):
    create(weather)
    tick(600, weather)
    with Session() as s:
        assert s.scalar(select(func.count()).select_from(Run)) == 0
        assert not s.get(Zone, 'zone1').valve

def test_confirm_and_duplicate_only_one_execution(weather):
    p = create(weather)
    assert confirm(OWNER, p['id'], True, weather)['status'] == 'queued'
    assert confirm(OWNER, p['id'], True, weather)['duplicate'] is True
    tick(300, weather)
    with Session() as s:
        assert s.get(Run, p['id']).status == 'running'
        assert s.get(Zone, 'zone1').valve
    tick(300, weather)
    with Session() as s:
        r = s.get(Run, p['id'])
        assert r.status == 'completed'
        assert r.litres == pytest.approx(5)
        assert r.after > r.before
        assert not s.get(Zone, 'zone1').valve
        assert value(s, 'tank') == pytest.approx(95)
        assert s.scalar(select(func.count()).select_from(Run)) == 1

def test_rain_blocks_proposal(weather):
    weather['rain_24h_mm'] = 5
    assert create(weather)['proposed'] is False

def test_new_rain_blocks_confirmation(weather):
    p = create(weather)
    weather['rain_24h_mm'] = 10
    assert confirm(OWNER, p['id'], True, weather)['status'] == 'blocked'

def test_empty_tank(weather):
    with Session.begin() as s:
        put(s, 'tank', 0)
    assert create(weather)['proposed'] is False

def test_other_user_cannot_validate(weather):
    p = create(weather)
    with pytest.raises(PermissionError):
        confirm('654321', p['id'], True, weather)

def test_expired_proposal(weather):
    p = create(weather)
    with Session.begin() as s:
        s.get(Proposal, p['id']).expires = now()-1
    assert confirm(OWNER, p['id'], True, weather)['status'] == 'expired'

def test_observation_enforced(weather, monkeypatch):
    p = create(weather)
    monkeypatch.setenv('ALLOW_IRRIGATION', 'false')
    assert confirm(OWNER, p['id'], True, weather)['status'] == 'blocked'

def test_minimum_seven_days_cannot_be_lowered(weather, monkeypatch):
    p = create(weather)
    monkeypatch.setenv('OBSERVATION_DAYS', '0')
    with Session.begin() as s:
        put(s, 'clock', {'sim_seconds': 86400, 'heartbeat': now()})
    assert confirm(OWNER, p['id'], True, weather)['status'] == 'blocked'

def test_restart_closes_valves(weather):
    p = create(weather)
    confirm(OWNER, p['id'], True, weather)
    tick(60, weather)
    recover()
    with Session() as s:
        assert not s.get(Zone, 'zone1').valve
        assert s.get(Run, p['id']).status == 'interrupted'

def test_forged_execution_without_approval_refused(weather):
    with Session.begin() as s:
        s.add(Run(id='f'*32, zone='zone1', duration=5, status='queued'))
    tick(60, weather)
    with Session() as s:
        assert s.get(Run, 'f'*32).status == 'refused'
        assert value(s, 'tank') == 100

def test_absolute_simulator_duration_cap(weather):
    p = create(weather)
    confirm(OWNER, p['id'], True, weather)
    with Session.begin() as s:
        s.get(Run, p['id']).duration = 31
        s.get(Proposal, p['id']).duration = 31
    tick(600, weather)
    with Session() as s:
        assert s.get(Run, p['id']).status == 'refused'
        assert value(s, 'tank') == 100

def test_reject_is_final(weather):
    p = create(weather)
    assert confirm(OWNER, p['id'], False, None)['status'] == 'rejected'
    assert confirm(OWNER, p['id'], True, weather)['status'] == 'rejected'

def test_stale_weather_blocks(weather):
    weather['fetched_at'] = now()-1801
    assert create(weather)['proposed'] is False

def test_moist_soil_blocks(weather):
    with Session.begin() as s:
        s.get(Zone, 'zone1').moisture = 90
    assert create(weather)['proposed'] is False

def test_stale_measure_blocks(weather):
    with Session.begin() as s:
        s.get(Zone, 'zone1').last_measure = now()-1801
    assert create(weather)['proposed'] is False

def test_secret_required():
    with pytest.raises(PermissionError):
        authenticate('wrong')

def test_reject_no_weather_needed(weather):
    p = create(weather)
    assert confirm(OWNER, p['id'], False, None)['status'] == 'rejected'
