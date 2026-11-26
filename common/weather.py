from common.settings import get as setting
"""Prevision reelle. Une panne meteo interdit toute nouvelle action."""
import os
import threading
import time
from datetime import datetime, timezone
import httpx

_cache = None
_lock = threading.Lock()

def forecast():
    global _cache
    coordinates=(setting('LATITUDE','33.5731'),setting('LONGITUDE','-7.5898'))
    with _lock:
        if _cache and _cache.get('coordinates')==coordinates and time.time() - _cache['fetched_at'] < 600:
            return dict(_cache)
        r = httpx.get('https://api.open-meteo.com/v1/forecast', params={
            'latitude': float(setting('LATITUDE', '33.5731')),
            'longitude': float(setting('LONGITUDE', '-7.5898')),
            'hourly': 'precipitation,temperature_2m',
            'forecast_days': 3, 'timezone': 'UTC',
        }, timeout=15)
        r.raise_for_status()
        data = r.json()['hourly']
        hours = [datetime.fromisoformat(t).replace(tzinfo=timezone.utc).timestamp() for t in data['time']]
        current = time.time()
        selected = [(p, t) for h, p, t in zip(hours, data['precipitation'], data['temperature_2m'])
                    if current <= h < current + 86400]
        if len(selected) < 23 or any(p is None or t is None for p, t in selected):
            raise ValueError('Prevision incomplete : arrosage bloque')
        _cache = {'rain_24h_mm': round(sum(p for p, _ in selected), 2),
                  'temperature_c': round(sum(t for _, t in selected) / len(selected), 1),
                  'coordinates': coordinates, 'fetched_at': current, 'source': 'https://open-meteo.com/', 'real_time': True}
        return dict(_cache)
