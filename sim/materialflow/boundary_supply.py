"""D4 boundary supply actors (Goal 2 M1, workstream W2): external suppliers at the testbed boundary.

Declared in docs/scenarios/S1_PREREQUISITES_DECLARATION_20261203_EN.md (D4); design and profile in
docs/scenarios/S1_W2_BOUNDARY_SUPPLY_20261203_EN.md.

- **Container ingress.** An external supplier places one new empty body, with a new identity continuing the lane's
  sequence, on the lane's infeed staging zone (the most upstream staging zone of `dry_chain.topology`) when that zone
  is physically free, from a counted external stock, no faster than a declared minimum interval.
- **Lid magazine refill.** When a lane's magazine holds no more than a declared low count and the capper is idle, an
  external refill tops it up to the capper plan's `lids_per_lane` with new lids with new identities.

Both actors sit outside every controller: no controller reads or commands them. They judge only the trusted native
state (body poses and contacts, belt drive speeds, the capper's native mechanism and lid states), log every act with
tick, count and identity, and never move an item already inside the testbed: they hand in only parts of their own
pool, which exist from reset as inactive parts parked on external stock racks beyond the boundary (simulation off,
invisible), the boundary sink's parked bodies in reverse.

This module holds the decision logic and the thin Isaac-facing activation helper; it imports no Isaac module, so it is
unit-tested with stub views (tests/test_materialflow_boundary_supply.py).
"""
from __future__ import annotations

import copy
import json
import math
from pathlib import Path

SUPPLIER = 'EXTERNAL_SUPPLY'
TICKS_PER_SECOND = 600


def _positive(value, label, *, allow_zero=False):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0 or (value == 0 and not allow_zero):
        raise ValueError(f'Boundary supply profile: {label} must be a finite {"non-negative" if allow_zero else "positive"} number')
    return value


def _count(value, label):
    if type(value) is not int or value < 0:
        raise ValueError(f'Boundary supply profile: {label} must be a non-negative integer')
    return value


def load_profile(source, lanes=('A', 'B')):
    """Read and check a boundary-supply profile (a path or an already-parsed dict)."""
    profile = json.loads(Path(source).read_text(encoding='utf-8')) if not isinstance(source, dict) else copy.deepcopy(source)
    if profile.get('supplier') != SUPPLIER:
        raise ValueError('Boundary supply profile must name the supplier ' + SUPPLIER)
    body = profile.get('container_ingress')
    lid = profile.get('lid_refill')
    if not isinstance(body, dict) or not isinstance(lid, dict):
        raise ValueError('Boundary supply profile needs container_ingress and lid_refill sections')
    for L in lanes:
        _count(body['external_stock_per_lane'][L], 'container_ingress.external_stock_per_lane.' + L)
        _count(lid['pool_per_lane'][L], 'lid_refill.pool_per_lane.' + L)
    _positive(body['minimum_interval_s'], 'container_ingress.minimum_interval_s')
    _positive(body['free_clearance_m'], 'container_ingress.free_clearance_m', allow_zero=True)
    _positive(body['confirm_timeout_s'], 'container_ingress.confirm_timeout_s')
    if type(body['require_belt_stopped']) is not bool:
        raise ValueError('Boundary supply profile: container_ingress.require_belt_stopped must be boolean')
    _positive(body['pool_rack']['spacing_m'], 'container_ingress.pool_rack.spacing_m')
    _positive(body['pool_rack']['first_x_cell_m'], 'container_ingress.pool_rack.first_x_cell_m')
    _count(lid['low_count'], 'lid_refill.low_count')
    _positive(lid['minimum_interval_s'], 'lid_refill.minimum_interval_s')
    _positive(lid['slot_clearance_m'], 'lid_refill.slot_clearance_m', allow_zero=True)
    _positive(lid['pool_rack']['first_s_beyond_outer_m'], 'lid_refill.pool_rack.first_s_beyond_outer_m')
    _positive(lid['pool_rack']['pitch_m'], 'lid_refill.pool_rack.pitch_m')
    if type(profile.get('pool_simulation_disabled')) is not bool:
        raise ValueError('Boundary supply profile: pool_simulation_disabled must be boolean')
    return profile


def infeed_zone_id(bodies_per_lane, lane):
    """The lane's infeed staging zone: the most upstream staging zone of dry_chain.topology()."""
    if type(bodies_per_lane) is not int or not 1 <= bodies_per_lane <= 12:
        raise ValueError('Commissioning fixture requires 1..12 bodies per lane')
    return f'STAGE{bodies_per_lane - 1:02d}_{lane}' if bodies_per_lane > 1 else 'EXT_' + lane


def body_pool_ids(lane, bodies_per_lane, stock):
    """New identities continuing the lane's sequence after the pre-placed bodies (A000..A008 -> A009, A010, ...)."""
    last = bodies_per_lane + stock - 1
    if last > 998:  # cell_plc.item_code refuses index 999
        raise ValueError('Body identities beyond 998 are not representable')
    return [f'{lane}{bodies_per_lane + k:03d}' for k in range(stock)]


def lid_pool_ids(lane, lids_per_lane, pool):
    last = lids_per_lane + pool - 1
    if last > 998:
        raise ValueError('Lid identities beyond 998 are not representable')
    return [f'L{lane}{lids_per_lane + k:03d}' for k in range(pool)]


def body_parking_cell(profile, zone_y, k, root_z):
    """Cell-frame parking pose of pool body k: on the external stock rack, in line with the lane, beyond the boundary."""
    rack = profile['container_ingress']['pool_rack']
    return [rack['first_x_cell_m'] + k * rack['spacing_m'], zone_y, root_z]


def lid_parking_s(profile, capper_plan, k):
    """Magazine-axis coordinate s of pool lid k: on the external rack in line with the source rails, beyond their end."""
    rack = profile['lid_refill']['pool_rack']
    return capper_plan['source_outer_s_m'] + rack['first_s_beyond_outer_m'] + k * rack['pitch_m']


def lid_slots_s(capper_plan):
    """The magazine's declared lid positions (the capper plan's initial lid placement, native_capping.CapperScene)."""
    return [capper_plan['source_first_s_m'] + i * capper_plan['source_pitch_m'] for i in range(capper_plan['lids_per_lane'])]


def zone_footprint_free(zone, rows, clearance, *, height=0.5):
    """True when no body's native AABB intersects the zone footprint, widened by `clearance` (cell frame).

    `zone` has inlet_x, outlet_x, y, width, deck_z; each row has aabb_min_cell_m / aabb_max_cell_m. Returns
    (free, blocking ids)."""
    x0, x1 = zone['outlet_x'] - clearance, zone['inlet_x'] + clearance
    y0, y1 = zone['y'] - zone['width'] / 2 - clearance, zone['y'] + zone['width'] / 2 + clearance
    z0, z1 = zone['deck_z'] - clearance, zone['deck_z'] + height
    blocking = []
    for uid, row in rows.items():
        lo, hi = row['aabb_min_cell_m'], row['aabb_max_cell_m']
        if hi[0] > x0 and lo[0] < x1 and hi[1] > y0 and lo[1] < y1 and hi[2] > z0 and lo[2] < z1:
            blocking.append(uid)
    return not blocking, sorted(blocking)


def placement_inside(zone, row, *, margin=0.0, deck_tolerance=0.005):
    """A native row fully inside the zone footprint and on its deck (cell frame)."""
    lo, hi = row['aabb_min_cell_m'], row['aabb_max_cell_m']
    return (hi[0] < zone['inlet_x'] - margin and lo[0] > zone['outlet_x'] + margin
            and lo[1] >= zone['y'] - zone['width'] / 2 and hi[1] <= zone['y'] + zone['width'] / 2
            and abs(lo[2] - zone['deck_z']) < deck_tolerance)


def free_lid_slots(slots, magazine_s, lid_length, clearance):
    """Indices of magazine slots that no magazine lid (centre coordinate s) overlaps."""
    return [i for i, s in enumerate(slots) if all(abs(s - m) >= lid_length + clearance for m in magazine_s)]


def capper_idle_native(image, lids_in_transit):
    """Idle per the native capper state: pusher home and up, head up, fingers in, source stop up, no lid in transit.

    `image` is the capper's instrument image computed from its native raw state (CapperScene.instruments); no
    controller state is read."""
    return bool(image.pusher_home and image.pusher_up and image.head_up and image.fingers_in and image.source_stop_up
                and not lids_in_transit)


class BodySupplier:
    """External container supplier of one lane: a counted stock of new bodies, one placement at a time."""

    def __init__(self, lane, zone_id, pool_ids, minimum_interval_s, *, require_belt_stopped=True):
        self.lane, self.zone_id = lane, zone_id
        self.pool = list(pool_ids)
        self.stock_declared = len(self.pool)
        self.interval_ticks = round(minimum_interval_s * TICKS_PER_SECOND)
        self.require_belt_stopped = require_belt_stopped
        self.last_tick = None
        self.supplied = []
        self.events = []
        self.exhausted_logged = False

    @property
    def remaining(self):
        return len(self.pool)

    def step(self, tick, *, free, belt_speed_m_s, blocking=()):
        """Decide one placement at `tick` from the native free judgement. Returns the new identity or None."""
        if type(tick) is not int or tick < 0 or (self.last_tick is not None and tick < self.last_tick):
            raise ValueError('Invalid supplier clock')
        if not self.pool:
            if not self.exhausted_logged:
                self.exhausted_logged = True
                self.events.append({'event': 'body_stock_exhausted', 'tick': tick, 'lane': self.lane,
                                    'supplied_count': len(self.supplied), 'stock_declared': self.stock_declared})
            return None
        if self.last_tick is not None and tick - self.last_tick < self.interval_ticks:
            return None
        if not free or (self.require_belt_stopped and belt_speed_m_s != 0.):
            return None
        uid = self.pool.pop(0)
        self.last_tick = tick
        self.supplied.append(uid)
        self.events.append({'event': 'body_supplied', 'tick': tick, 'lane': self.lane, 'item_id': uid,
                            'sender': SUPPLIER, 'zone': self.zone_id, 'supplied_count': len(self.supplied),
                            'stock_remaining': len(self.pool), 'infeed_free': True, 'blocking': list(blocking),
                            'belt_speed_m_s': belt_speed_m_s})
        return uid

    def summary(self):
        return {'lane': self.lane, 'zone': self.zone_id, 'stock_declared': self.stock_declared,
                'stock_remaining': len(self.pool), 'supplied': list(self.supplied),
                'minimum_interval_ticks': self.interval_ticks, 'last_tick': self.last_tick}


class LidRefill:
    """External lid refill of one lane's magazine: tops it up to `capacity` with new lids from its pool."""

    def __init__(self, lane, pool_ids, capacity, low_count, minimum_interval_s):
        if type(capacity) is not int or capacity < 1 or type(low_count) is not int or not 0 <= low_count < capacity:
            raise ValueError('Lid refill needs 0 <= low_count < capacity')
        self.lane = lane
        self.pool = list(pool_ids)
        self.pool_declared = len(self.pool)
        self.capacity, self.low_count = capacity, low_count
        self.interval_ticks = round(minimum_interval_s * TICKS_PER_SECOND)
        self.last_tick = None
        self.supplied = []
        self.events = []
        self.exhausted_logged = False

    @property
    def remaining(self):
        return len(self.pool)

    def step(self, tick, *, magazine_count, capper_idle, free_slots):
        """Decide a refill at `tick`. Returns [(lid_id, slot index), ...], possibly empty."""
        if type(tick) is not int or tick < 0 or (self.last_tick is not None and tick < self.last_tick):
            raise ValueError('Invalid refill clock')
        if type(magazine_count) is not int or magazine_count < 0:
            raise ValueError('Invalid magazine count')
        if magazine_count > self.low_count or not capper_idle:
            return []
        if self.last_tick is not None and tick - self.last_tick < self.interval_ticks:
            return []
        if not self.pool:
            if not self.exhausted_logged:
                self.exhausted_logged = True
                self.events.append({'event': 'lid_pool_exhausted', 'tick': tick, 'lane': self.lane,
                                    'supplied_count': len(self.supplied), 'pool_declared': self.pool_declared})
            return []
        wanted = min(self.capacity - magazine_count, len(free_slots), len(self.pool))
        if wanted <= 0:
            return []
        placed = []
        for slot in sorted(free_slots)[:wanted]:
            placed.append((self.pool.pop(0), slot))
        self.last_tick = tick
        self.supplied += [lid for lid, _ in placed]
        self.events.append({'event': 'lid_refill', 'tick': tick, 'lane': self.lane, 'sender': SUPPLIER,
                            'lids': [{'lid_id': lid, 'slot': slot} for lid, slot in placed],
                            'magazine_count_before': magazine_count, 'magazine_count_after': magazine_count + len(placed),
                            'capper_idle': True, 'free_slots': sorted(free_slots), 'supplied_count': len(self.supplied),
                            'pool_remaining': len(self.pool)})
        return placed

    def summary(self):
        return {'lane': self.lane, 'pool_declared': self.pool_declared, 'pool_remaining': len(self.pool),
                'supplied': list(self.supplied), 'capacity': self.capacity, 'low_count': self.low_count,
                'minimum_interval_ticks': self.interval_ticks, 'last_tick': self.last_tick}


# ---- thin Isaac-facing helpers (views are isaacsim RigidPrim objects, or stubs in the tests) -----------------------
def deactivate(view, indices, set_invisible, *, disable=True):
    """Park pool parts: zero velocity, simulation off (when declared) and invisible. Called once after start."""
    import numpy as np
    if not indices:
        return
    view.set_velocities(np.zeros((len(indices), 3)), np.zeros((len(indices), 3)), indices=list(indices))
    if disable:
        view.set_enabled_rigid_bodies([False] * len(indices), indices=list(indices))
    for i in indices:
        set_invisible(i)


def activate(view, index, position, orientation, set_visible, *, enable=True):
    """The supplier's act at the boundary: one pool part onto its free placement pose, at rest, simulated and visible.

    Enable first, then pose and velocity, all between physics steps: no step ever runs with the part enabled on its
    rack, and no item already inside the testbed is touched."""
    import numpy as np
    if enable:
        view.set_enabled_rigid_bodies([True], indices=[index])
    view.set_world_poses(positions=np.array([position], dtype=float), orientations=np.array([orientation], dtype=float), indices=[index])
    view.set_velocities(np.zeros((1, 3)), np.zeros((1, 3)), indices=[index])
    set_visible(index)
