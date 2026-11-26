from common.settings import get as setting
"""Regles deterministes : le modele de langage ne valide jamais d'action."""
import os
import math
import secrets
from sqlalchemy import select
from common.db import Zone, Proposal, Run, State, Session, audit, now, value, uid, put, irrigation_lock

MAX_DURATION = 30  # plafond absolu egalement applique par le simulateur
PROPOSAL_TTL = 600

def authenticate(token):
    expected = setting('MCP_AUTH_TOKEN') or setting('INTERNAL_TOKEN', '')
    if len(expected) < 32 or not secrets.compare_digest(expected, token):
        raise PermissionError('Acces interne refuse')

def owner_check(owner):
    allowed = setting('TELEGRAM_OWNER_ID', '0')
    if allowed == '0' or str(owner) != allowed:
        raise PermissionError('Seul le proprietaire Telegram peut valider')

def reason_to_wait(z, weather, tank, clock, *, check_mode=False):
    if not z.enabled:
        return 'Zone désactivée depuis le frontend'
    if not weather or not math.isfinite(weather.get('rain_24h_mm', float('nan'))):
        return 'Meteo indisponible'
    if now() - weather.get('fetched_at', 0) > 1800:
        return 'Prevision meteo trop ancienne'
    if weather['rain_24h_mm'] >= float(setting('RAIN_THRESHOLD_MM', '5')):
        return 'Pluie significative prevue dans les prochaines 24 heures'
    if now() - z.last_measure > 1800 or z.last_measure == 0:
        return 'Mesure de sol trop ancienne'
    if z.moisture >= z.threshold:
        return 'Sol suffisamment humide'
    if tank < z.duration * z.flow:
        return 'Reservoir insuffisant'
    if z.valve:
        return 'Un arrosage est deja en cours sur cette zone'
    if now() - clock.get('heartbeat', 0) > 120:
        return 'Simulateur injoignable'
    if check_mode:
        if setting('ALLOW_IRRIGATION', 'false').lower() != 'true':
            return 'Mode observation : ALLOW_IRRIGATION=false'
        # Jamais moins d'une semaine d'observation, meme si .env est mal regle.
        days = max(7, float(setting('OBSERVATION_DAYS', '7')))
        if clock.get('sim_seconds', 0) < days * 86400:
            return 'Une semaine simulee d observation est requise'
    return None

def propose(owner, zone_id, weather):
    owner_check(owner)
    with Session.begin() as s:
        irrigation_lock(s)
        z = s.scalar(select(Zone).where(Zone.id == zone_id).with_for_update())
        if not z:
            raise ValueError('Zone inconnue')
        clock = value(s, 'clock', {})
        reason = reason_to_wait(z, weather, value(s, 'tank', 0), clock)
        if reason:
            audit(s, 'proposition_refusee', {'zone': zone_id, 'reason': reason}, owner)
            return {'proposed': False, 'reason': reason}
        existing = s.scalar(select(Proposal).where(Proposal.zone == zone_id,
                            Proposal.status == 'pending', Proposal.expires > now()))
        if existing:
            return {'proposed': True, 'id': existing.id, 'zone': z.id,
                    'duration': existing.duration, 'reason': existing.reason}
        if s.scalar(select(Run).where(Run.zone == zone_id, Run.status.in_(['queued', 'running']))):
            return {'proposed': False, 'reason': 'Ordre deja en attente ou en cours'}
        duration = min(MAX_DURATION, max(1, int(z.duration)))
        reason = (f'Humidite {z.moisture:.1f}% < seuil {z.threshold:.1f}%; '
                  f'pluie prevue {weather["rain_24h_mm"]} mm/24h. '
                  f'Source : {z.source}; meteo : {weather["source"]}. '
                  'Seuils de simulation a calibrer, pas une prescription agronomique.')
        p = Proposal(id=uid(), owner=str(owner), zone=z.id, duration=duration,
                     expires=now()+PROPOSAL_TTL, reason=reason)
        s.add(p)
        audit(s, 'proposition', {'id': p.id, 'zone': z.id, 'duration': duration,
                                'reason': reason, 'weather': weather}, owner)
        return {'proposed': True, 'id': p.id, 'zone': z.id, 'duration': duration, 'reason': reason}

def confirm(owner, proposal_id, approved, weather):
    owner_check(owner)
    with Session.begin() as s:
        irrigation_lock(s)
        p = s.scalar(select(Proposal).where(Proposal.id == proposal_id).with_for_update())
        if not p or p.owner != str(owner):
            raise PermissionError('Proposition introuvable pour ce proprietaire')
        if p.status != 'pending':
            return {'status': p.status, 'id': p.id, 'duplicate': True}
        if not approved:
            p.status = 'rejected'
            audit(s, 'refus_humain', {'id': p.id}, owner)
            return {'status': p.status, 'id': p.id}
        if now() > p.expires:
            p.status = 'expired'
            audit(s, 'expiration', {'id': p.id}, owner)
            return {'status': p.status, 'id': p.id}
        z = s.scalar(select(Zone).where(Zone.id == p.zone).with_for_update())
        # Serialise les validations de toutes les zones et la consommation du reservoir.
        tank = value(s, 'tank', 0, lock=True)
        reason = reason_to_wait(z, weather, tank, value(s, 'clock', {}), check_mode=True)
        reserved = s.scalars(select(Run).where(Run.status.in_(['queued', 'running']))).all()
        reserved_litres = sum(max(0, r.duration*s.get(Zone, r.zone).flow-r.litres) for r in reserved)
        if tank - reserved_litres < p.duration * z.flow:
            reason = 'Reservoir insuffisant apres reservation des autres ordres'
        if not 1 <= p.duration <= MAX_DURATION:
            reason = 'Duree hors plafond'
        if reason:
            p.status = 'blocked'
            audit(s, 'action_bloquee', {'id': p.id, 'reason': reason}, owner)
            return {'status': 'blocked', 'reason': reason, 'id': p.id}
        p.status = 'approved'
        p.validated_at = now()
        s.add(Run(id=p.id, zone=p.zone, duration=p.duration, status='queued'))
        audit(s, 'validation_humaine', {'id': p.id, 'zone': p.zone, 'duration': p.duration}, owner)
        return {'status': 'queued', 'id': p.id}
