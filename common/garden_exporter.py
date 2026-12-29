"""Read-only metrics exporter for the virtual garden (no physical controls)."""
from fastapi import FastAPI, Response
from prometheus_client import CollectorRegistry, generate_latest, CONTENT_TYPE_LATEST
from prometheus_client.core import GaugeMetricFamily
from sqlalchemy import select
from common.db import Session, Zone, now, value

class GardenCollector:
    def collect(self):
        with Session() as db:
            clock = value(db, 'clock', {})
            tank = float(value(db, 'tank', 0))
            zones = list(db.scalars(select(Zone).where(Zone.enabled.is_(True))))
            moisture = GaugeMetricFamily('jardin_zone_moisture_percent', 'Simulated soil moisture (%)', labels=['zone'])
            threshold = GaugeMetricFamily('jardin_zone_threshold_percent', 'Configured moisture threshold (%)', labels=['zone'])
            valve = GaugeMetricFamily('jardin_zone_valve_open', 'Simulated valve open (1/0)', labels=['zone'])
            for zone in zones:
                moisture.add_metric([zone.id], zone.moisture)
                threshold.add_metric([zone.id], zone.threshold)
                valve.add_metric([zone.id], int(zone.valve))
        heartbeat = float(clock.get('heartbeat', 0))
        yield GaugeMetricFamily('jardin_tank_litres', 'Simulated tank water (litres)', value=tank)
        yield GaugeMetricFamily('jardin_simulator_alive', 'Recent simulator heartbeat (1/0)', value=int(now()-heartbeat < 120))
        yield GaugeMetricFamily('jardin_simulator_heartbeat_age_seconds', 'Age of simulator heartbeat (seconds)', value=max(0,now()-heartbeat))
        yield GaugeMetricFamily('jardin_simulated_days', 'Simulated elapsed days', value=clock.get('sim_seconds',0)/86400)
        yield moisture
        yield threshold
        yield valve

registry = CollectorRegistry()
registry.register(GardenCollector())
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

@app.get('/health')
def health():
    return {'ok': True}

@app.get('/metrics')
def metrics():
    # Do not return healthy-looking zero metrics if the database is unavailable.
    return Response(generate_latest(registry), media_type=CONTENT_TYPE_LATEST)
