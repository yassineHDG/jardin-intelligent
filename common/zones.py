"""Gestion des paramètres des zones, réservée à l'administration web."""
from sqlalchemy import select
from common.db import Session, Zone, Run, Proposal, audit, uid, irrigation_lock

FIELDS = ('name','plant','threshold','duration','flow','dry_rate','gain','enabled')


def serialize_zone(z):
    from common.zone_images import image_version
    return {**{k:getattr(z,k) for k in ('id',*FIELDS,'revision','moisture','valve','last_measure','source')},'image_version':image_version(z.id)}


def list_zones():
    with Session() as s:
        zones=[]
        for z in s.scalars(select(Zone).order_by(Zone.id)):
            runs=list(s.scalars(select(Run).where(Run.zone==z.id).order_by(Run.created.desc())))
            zones.append({**serialize_zone(z),'busy':any(r.status in ('queued','running') for r in runs),
                          'run_count':len(runs),'litres_total':round(sum(r.litres for r in runs),2),
                          'history':[{'status':r.status,'at':r.started or r.created,'duration':r.duration,
                                      'elapsed':r.elapsed,'litres':r.litres,'error':r.error} for r in runs[:20]]})
        return zones


def create_zone(data):
    with Session.begin() as s:
        z=Zone(id='zone_'+uid()[:12],moisture=data.pop('initial_moisture'),last_measure=0,
               source='Configuration frontend (paramètres de simulation)',**data)
        s.add(z);s.flush();audit(s,'zone_creee',{'zone':z.id,'configuration':data},'admin')
        return serialize_zone(z)


class ZoneConflict(ValueError): pass


def update_zone(zone_id,data,revision):
    with Session.begin() as s:
        irrigation_lock(s)
        z=s.scalar(select(Zone).where(Zone.id==zone_id).with_for_update())
        if not z:raise LookupError('Zone introuvable')
        if revision!=z.revision:raise ZoneConflict('Cette zone a été modifiée. Actualisez avant de réessayer.')
        if z.valve or s.scalar(select(Run).where(Run.zone==zone_id,Run.status.in_(['queued','running']))):
            raise ZoneConflict('Un arrosage est en attente ou en cours. Attendez sa fin avant de modifier cette zone.')
        for key in FIELDS:setattr(z,key,data[key])
        z.revision+=1
        # Toute ancienne proposition doit être recréée avec les nouveaux paramètres.
        for p in s.scalars(select(Proposal).where(Proposal.zone==zone_id,Proposal.status=='pending').with_for_update()):
            p.status='blocked'
        audit(s,'zone_modifiee',{'zone':z.id,'configuration':data},'admin')
        return serialize_zone(z)
