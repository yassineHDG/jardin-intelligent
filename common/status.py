from sqlalchemy import select
from common.db import Session, Zone, Run, now, value

def status():
    with Session() as s:
        clock = value(s, 'clock', {})
        last = s.scalar(select(Run).order_by(Run.created.desc()))
        return {'simulation': True, 'sim_days': round(clock.get('sim_seconds', 0)/86400, 2),
                'simulator_alive': now()-clock.get('heartbeat', 0) < 120,
                'tank_litres': round(value(s, 'tank', 0), 2),
                'zones': [{'id': z.id, 'name': z.name, 'plant': z.plant,
                           'image_version':__import__('common.zone_images',fromlist=['image_version']).image_version(z.id),
                           'enabled': z.enabled, 'moisture': round(z.moisture, 2), 'threshold': z.threshold,
                           'valve': z.valve, 'last_measure': z.last_measure}
                          for z in s.scalars(select(Zone).where(Zone.enabled.is_(True)).order_by(Zone.id))],
                'last_run': {'id': last.id, 'zone': last.zone, 'status': last.status} if last else None}
