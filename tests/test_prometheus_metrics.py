import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from common.metrics import install_metrics

def test_http_metrics_use_route_template_and_never_raw_identifier():
    app = FastAPI()
    install_metrics(app)
    @app.get('/items/{item_id}')
    def item(item_id: str):
        return {'ok': True}
    with TestClient(app) as client:
        assert client.get('/items/private-value').status_code == 200
        result = client.get('/metrics/').text
        assert 'jardin_http_requests_total' in result
        assert 'route="/items/{item_id}"' in result
        assert 'private-value' not in result
        assert 'jardin_http_request_duration_seconds_bucket' in result

@pytest.mark.parametrize("heartbeat_age,alive", [(30, 1), (180, 0)])
def test_garden_metrics_use_simulated_state(tmp_path, monkeypatch, heartbeat_age, alive):
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from common.db import State, Zone, put, value
    from common import garden_exporter

    # Never use the application's Session; only a disposable SQLite file.
    engine = create_engine(f"sqlite:///{tmp_path / 'exporter-test.db'}")
    sessions = sessionmaker(bind=engine)
    try:
        State.__table__.create(engine)
        Zone.__table__.create(engine)
        fixed_now = 1_800_000_000
        with sessions.begin() as db:
            put(db, 'tank', 42.5)
            put(db, 'clock', {'heartbeat': fixed_now - heartbeat_age, 'sim_seconds': 86400})
            db.add(Zone(id='test-zone', name='Test', plant='Test', moisture=34.5,
                        threshold=30, valve=False, enabled=True))
        monkeypatch.setattr(garden_exporter, 'Session', sessions)
        monkeypatch.setattr(garden_exporter, 'now', lambda: fixed_now)
        with TestClient(garden_exporter.app) as client:
            response = client.get('/metrics')
            assert response.status_code == 200
            assert 'jardin_tank_litres 42.5' in response.text
            assert f'jardin_simulator_alive {alive}.0' in response.text
            assert f'jardin_simulator_heartbeat_age_seconds {heartbeat_age}.0' in response.text
            assert 'jardin_zone_moisture_percent{zone="test-zone"} 34.5' in response.text
        with sessions() as db:
            assert value(db, 'tank') == 42.5
    finally:
        engine.dispose()
