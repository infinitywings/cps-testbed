"""Reproducible, explicitly low-order prefix for a live physical integration window."""
from sim.batchline.physics import R, BUF
from .cip import CIPPlant


def prepare_plant(config):
    plant=CIPPlant(config['plant_seed'])
    while plant.time<config['warmup_max_s']:
        plant.step()
        if plant.downstream.active is not None or not plant.downstream.full or len(plant.cip.done)<2:
            continue
        if config.get('require_active_cip',False) and plant.cip.active is None:
            continue
        eligible=[]
        for line in plant.lines:
            deficit=line.inv.x[R,0]+line.inv.x[BUF,0]-(line.p['buffer_capacity']-.25)
            c=line.controller
            mismatch=bool(c.recipe_buffer and c.recipe_b and c.recipe_buffer['id']!=c.recipe_b['id'])
            if c.b=='READY' and (deficit>=0 or mismatch):
                eligible.append({'line':line.name,'receiver_deficit_kg':float(deficit),'reason':'recipe_incompatible' if mismatch else 'capacity'})
        if eligible or config.get('require_active_cip',False):
            prefix={'plant_time_s':plant.time,'event_service_jobs':len(plant.downstream.completed),'event_service_shipped_kg':float(plant.downstream.shipped[0]),'eligible_receivers':eligible}
            if config.get('require_active_cip',False):
                prefix.update(handoff_reason='full product queue during active CIP; upstream receiver waiting is not required',active_cip_at_handoff=plant.cip.telemetry())
            plant.options['backend']='external-robot'
            plant.downstream.service_remaining=0.0
            plant.event('robot_backend_handoff',plant.time,**{k:v for k,v in prefix.items() if k!='plant_time_s'},new_backend='isaac-ros2')
            return plant,prefix
    raise RuntimeError('No admissible physical-robot handoff state before warmup limit')
