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

def test_garden_metrics_use_simulated_state():
    from common.garden_exporter import app
    from common.db import Session, put
    with Session.begin() as db:
        put(db, 'tank', 42.5)
    with TestClient(app) as client:
        response = client.get('/metrics')
        assert response.status_code == 200
        assert 'jardin_tank_litres 42.5' in response.text
        assert 'jardin_simulator_alive 1.0' in response.text
        assert 'jardin_zone_moisture_percent{zone=' in response.text
