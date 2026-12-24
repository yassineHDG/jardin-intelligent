"""Deterministic scenario data, NOT real measurements. Horizon = 24 simulated hours."""
import argparse
import csv
import json
import math
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'mlops/dataset/moisture.csv'
HORIZON_HOURS = 24
FEATURES = ['moisture_pct', 'temperature_c', 'dry_rate']
TARGET = 'moisture_24h_pct'

def generate(path=DATA, days=365, seed=42, drift=False):
    if days < 15:
        raise ValueError('At least 15 days are required')
    zones = json.loads((ROOT/'data/zones.json').read_text(encoding='utf-8'))
    rng = random.Random(seed)
    start = datetime(2024, 1, 1, tzinfo=timezone.utc)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('w', encoding='utf-8', newline='') as stream:
        fields = ['event_time', 'zone_id', *FEATURES, 'threshold', TARGET, 'source']
        writer = csv.DictWriter(stream, fieldnames=fields, lineterminator='\n')
        writer.writeheader()
        for day in range(days):
            timestamp = (start + timedelta(days=day)).isoformat()
            for zone in zones:
                temp = max(5, min(50, 22 + 8*math.sin(day/365*2*math.pi) + rng.uniform(-5,5) + (12 if drift else 0)))
                moisture = rng.uniform(15,85)
                rate = float(zone['dry_rate'])
                # Counterfactual no-irrigation scenario following simulator drying logic,
                # with small independent scenario noise: no reconstruction of real labels.
                future = max(0, min(100, moisture - rate*max(.2,temp/20)*HORIZON_HOURS + rng.gauss(0,.6)))
                writer.writerow(dict(event_time=timestamp, zone_id=zone['id'], moisture_pct=f'{moisture:.4f}',
                    temperature_c=f'{temp:.4f}', dry_rate=f'{rate:.4f}', threshold=zone['threshold'],
                    moisture_24h_pct=f'{future:.4f}', source='synthetic_simulation'))
    return path

if __name__ == '__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, default=DATA)
    parser.add_argument('--days', type=int, default=365)
    parser.add_argument('--seed', type=int, default=42)
    parser.add_argument('--drift', action='store_true')
    args=parser.parse_args()
    print(generate(args.output,args.days,args.seed,args.drift))
