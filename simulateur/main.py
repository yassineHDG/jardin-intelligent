from common.settings import get as setting
"""Jardin virtuel persistant. Aucune interface pour commander du materiel reel."""
import json
import logging
import os
import random
import time
from sqlalchemy import select
from common.db import Session, Zone, Run, Proposal, Measurement, Outbox, bootstrap, value, put, now, audit
from common.policy import MAX_DURATION, reason_to_wait
from common.weather import forecast

log = logging.getLogger(__name__)

def recover():
    with Session.begin() as s:
        for z in s.scalars(select(Zone).with_for_update()):
            z.valve = False
        for r in s.scalars(select(Run).where(Run.status == 'running').with_for_update()):
            r.status, r.ended, r.error = 'interrupted', now(), 'Redemarrage : fermeture de securite'
            r.after = s.get(Zone, r.zone).moisture
            audit(s, 'incident_reprise', {'run': r.id, 'litres': r.litres})


def tick(seconds, weather=None, mqtt=None):
    """Un pas physique simule. Verrou global puis zones, dans cet ordre."""
    messages = []
    with Session.begin() as s:
        # Meme ordre des verrous que confirm : zone(s), reservoir, horloge.
        zones = list(s.scalars(select(Zone).order_by(Zone.id).with_for_update()))
        tank = value(s, 'tank', 0, lock=True)
        clock = value(s, 'clock', {}, lock=True)
        clock['sim_seconds'] += seconds
        clock['heartbeat'] = now()
        climate = weather or {'temperature_c': 20, 'rain_24h_mm': 0}
        temp_factor = max(0.2, climate['temperature_c']/20)
        # La pluie prevue ne devient PAS une pluie observee dans le sol.
        for z in zones:
            if not z.enabled:continue
            z.moisture = max(0, z.moisture-z.dry_rate*temp_factor*seconds/3600)
        runs = list(s.scalars(select(Run).where(Run.status.in_(['queued', 'running'])).order_by(Run.created)))
        for r in runs:
            z = next(z for z in zones if z.id == r.zone)
            p = s.get(Proposal, r.id)
            if r.status == 'queued':
                error = None
                if not z.enabled:
                    error = 'Zone désactivée'
                elif not p or p.status != 'approved' or p.zone != r.zone or p.duration != r.duration:
                    error = 'Absence de validation correspondante'
                elif not 1 <= r.duration <= MAX_DURATION:
                    error = 'Plafond absolu de 30 minutes depasse'
                elif now()-r.created > 120:
                    error = 'Ordre trop ancien : nouvelle validation necessaire'
                elif tank < r.duration*z.flow:
                    error = 'Reservoir insuffisant'
                else:
                    error = reason_to_wait(z,weather,tank,clock,check_mode=True)
                if error:
                    r.status, r.error, r.ended = 'refused', error, now()
                    audit(s, 'execution_refusee', {'run': r.id, 'reason': error})
                    continue
                r.status, r.started, r.before = 'running', now(), z.moisture
                z.valve = True
                s.add(Outbox(id='calendar-'+r.id, kind='calendar', payload=json.dumps({'run_id': r.id})))
                audit(s, 'debut_arrosage', {'run': r.id, 'zone': z.id, 'duration': r.duration})
            remaining = max(0, min(MAX_DURATION, r.duration)-r.elapsed)
            minutes = min(seconds/60, remaining)
            litres = min(tank, minutes*z.flow)
            actual = litres/z.flow if z.flow > 0 else 0
            tank -= litres
            z.moisture = min(100, z.moisture+litres*z.gain)
            r.elapsed += actual
            r.litres += litres
            r.after = z.moisture
            if r.elapsed >= r.duration-1e-6 or tank <= 1e-6:
                r.status = 'completed' if r.elapsed >= r.duration-1e-6 else 'interrupted'
                r.error = None if r.status == 'completed' else 'Reservoir vide'
                r.ended, z.valve = now(), False
                audit(s, 'fin_arrosage', {'run': r.id, 'status': r.status,
                                         'before': r.before, 'after': r.after, 'litres': r.litres})
        for z in zones:
            if not z.enabled:continue
            if clock['sim_seconds']-value(s, 'last_sample_'+z.id, -1800) >= 900:
                measured = max(0, min(100, z.moisture+random.uniform(-0.25, 0.25)))
                s.add(Measurement(zone=z.id, at=now(), simulated_at=clock['start']+clock['sim_seconds'],
                                  moisture=measured, tank=tank))
                z.last_measure = now()
                put(s, 'last_sample_'+z.id, clock['sim_seconds'])
                messages.append((f'jardin/{z.id}/humidite', json.dumps({
                    'moisture': measured, 'at': z.last_measure, 'simulation': True})))
            messages.append((f'jardin/{z.id}/vanne', 'ouverte' if z.valve else 'fermee'))
        put(s, 'tank', tank)
        put(s, 'clock', clock)
    if mqtt:
        for topic, payload in messages:
            mqtt.publish(topic, payload, qos=1, retain=True)


def main():
    import paho.mqtt.client as mq
    logging.basicConfig(level=logging.INFO)
    bootstrap()
    recover()
    client = mq.Client(mq.CallbackAPIVersion.VERSION2)
    # MQTT transporte un signal d'ordre. La ligne SQL validee reste l'autorite ;
    # un payload MQTT fabrique ne peut jamais creer un Run.
    client.on_connect = lambda c, u, f, rc, props: c.subscribe('jardin/commandes', qos=1)
    client.on_message = lambda c, u, m: log.info('Signal MQTT recu ; controle du journal au prochain pas')
    client.connect_async(setting('MQTT_HOST', 'mosquitto'), 1883)
    client.loop_start()
    step = max(1, float(setting('SIM_TICK_SECONDS', '5')))
    speed = max(1, min(288, float(setting('SIM_SPEED', '48'))))
    last = time.monotonic()
    weather, refresh = None, 0
    try:
        while True:
            if now() > refresh:
                try:
                    weather = forecast()
                except Exception as e:
                    log.warning('Meteo indisponible : sechage nominal seulement (%s)', type(e).__name__)
                refresh = now()+600
            step=max(1,float(setting('SIM_TICK_SECONDS','5')))
            speed=max(1,min(288,float(setting('SIM_SPEED','48'))))
            current = time.monotonic()
            elapsed, last = min(30, current-last), current
            tick(elapsed*speed, weather, client)
            time.sleep(step)
    finally:
        recover()
        client.loop_stop()

if __name__ == '__main__':
    main()
