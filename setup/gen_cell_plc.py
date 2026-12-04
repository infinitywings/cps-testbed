"""Generate plc/robot_cell/RobotCellControl.st from its template and the frozen cell plans (sub-phase R2).

The plans come from one run manifest (robot_transfer_plan, unload_plan, q502_proof_plan, order_count). Every derived
constant is computed here with the same Python float arithmetic the controllers use (e.g. round((d + extra) * 600)),
so the PLC compares against identical doubles and tick counts. Writes the program, plan_constants.json (with the plan
hashes) and refuses any placeholder left unresolved. The run adapter refuses a run whose plans differ from these.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from sim.materialflow import cell_plc  # noqa: E402

TEMPLATE = ROOT / 'plc/robot_cell/RobotCellControl.st.in'
PROGRAM = ROOT / 'plc/robot_cell/RobotCellControl.st'
CONSTANTS = ROOT / 'plc/robot_cell/plan_constants.json'


def st_real(x):
    r = repr(float(x))
    if r in ('inf', '-inf', 'nan'):
        raise ValueError('nonfinite plan constant')
    if 'e' in r:
        mant, exp = r.split('e')
        if '.' not in mant:
            mant += '.0'
        return f'{mant}E{int(exp)}'
    return r if '.' in r else r + '.0'


def plan_hash(plan):
    return hashlib.sha256(json.dumps(plan, sort_keys=True).encode()).hexdigest()


def constants(transfer, unload, proof, order_count):
    t = lambda s: round(s * 600)
    c = {}
    durations, extra = transfer['motion_durations_s'], transfer['motion_timeout_extra_s']
    for s in ('HOME', 'PICK_HOVER', 'PICK_LOW', 'CLOSE', 'PICK_CONTACT', 'PICK_CLEAR', 'Q_HOVER', 'Q_LOW', 'SOFT_Q',
              'OPEN_Q', 'Q_RETRACT'):
        c['lt_' + s] = t(durations.get(s, 2.) + extra)
    c['lt_default'] = t(2. + extra)
    c['lt_Q_SAFE'] = t(durations['Q_SAFE'] + extra)
    ud, ux = unload['motion_durations_s'], unload['motion_timeout_extra_s']
    for s in ('U_Q_HOVER', 'U_Q_LOW', 'U_CLOSE', 'U_BIND', 'U_COMMIT', 'U_Q_CONTACT', 'U_Q_CLEAR', 'U_DEPART',
              'U_OUT_HOVER', 'U_OUT_LOW', 'U_SOFT', 'U_OPEN', 'U_OUT_RETRACT', 'U_OUT_CLEAR', 'U_OUT_SAFE'):
        c['ut_' + s] = t(ud.get(s, unload['binding_timeout_s']) + ux)
    c['ut_U_WAIT_RECEIPT'] = t(unload['receipt_timeout_s'])
    c['ut_default'] = t(unload['binding_timeout_s'] + ux)
    c.update(
        target_body_code=cell_plc.item_code(transfer['target_body_id']),
        close_hold_ticks=t(transfer['close_hold_s']),
        grip_load_min_weight_fraction=st_real(transfer['grip_load_min_weight_fraction']),
        source_clear_stability_ticks=t(transfer['source_clear_stability_s']),
        q502_support_min_weight_fraction=st_real(transfer['q502_support_min_weight_fraction']),
        q502_unloaded_grip_max_weight_fraction=st_real(transfer['q502_unloaded_grip_max_weight_fraction']),
        q502_support_stability_ticks=t(transfer['q502_support_stability_s']),
        u_close_hold_ticks=t(unload['close_hold_s']),
        u_receiver_supported_fraction=st_real(unload['receiver_supported_fraction']),
        u_q502_unloaded_fraction=st_real(unload['q502_unloaded_fraction']),
        u_grip_load_min_fraction=st_real(unload['grip_load_min_fraction']),
        u_source_clear_stability_ticks=t(unload['source_clear_stability_s']),
        u_released_grip_fraction=st_real(unload['released_grip_fraction']),
        u_receiver_support_stability_ticks=t(unload['receiver_support_stability_s']),
        u_has_out_clear='TRUE' if 'U_OUT_CLEAR' in ud else 'FALSE',
        # S1 W1: unloading.py S0-1N dock_full hold (opt-in by dock_full_retry_s; 0 ticks when absent)
        u_dock_full_retry='TRUE' if unload.get('dock_full_retry_s') is not None else 'FALSE',
        u_dock_full_retry_ticks=t(unload.get('dock_full_retry_s') or 0.),
        u_dock_full_max_hold_ticks=t(unload.get('dock_full_max_hold_s') or 0.),
        initial_dock_target=st_real(-proof['gantry_home_y_offset_m']),
        reject_recovery='TRUE' if proof.get('reject_recovery') else 'FALSE',
        minimum_gross_kg=st_real(proof['minimum_gross_kg']),
        initial_lid_gap_tolerance_m=st_real(proof['initial_lid_gap_tolerance_m']),
        scrap_capacity_lids=int(proof['scrap_capacity_lids']),
        clamp_contact_min_N=st_real(proof['clamp_contact_min_N']),
        maximum_body_speed_m_s=st_real(proof['maximum_body_speed_m_s']),
        clamp_stable_ticks=t(proof['clamp_stable_s']),
        use_public_tag_alignment='TRUE' if proof.get('use_public_tag_alignment', False) else 'FALSE',
        alignment_reference_lid='TRUE' if proof.get('alignment_reference', 'body') == 'lid' else 'FALSE',
        maximum_lid_body_tag_offset_y_m=st_real(proof.get('maximum_lid_body_tag_offset_y_m', 0.)),
        # S1 W1: Q502 v9 recoverable (loose-lid) domain, opt-in by maximum_recoverable_lid_offset_y_m
        lid_recoverable='TRUE' if proof.get('maximum_recoverable_lid_offset_y_m') is not None else 'FALSE',
        maximum_recoverable_lid_offset_y_m=st_real(proof.get('maximum_recoverable_lid_offset_y_m') or 0.),
        gantry_home_world_y_m=st_real(proof.get('gantry_home_world_y_m', 0.)),
        gantry_home_y_offset_m=st_real(proof['gantry_home_y_offset_m']),
        gantry_alignment_limit_plus_m=st_real(proof.get('gantry_alignment_limit_m', 0.) + 1e-10),
        eps=st_real(proof['axis_position_tolerance_m']),
        lower_target_m=st_real(proof['probe_lower_z_m'] - proof['probe_home_z_m']),
        hook_stroke_m=st_real(proof['hook_open_y_m'] - proof['hook_closed_y_m']),
        fine_contact_N=st_real(proof['fine_contact_N']),
        maximum_body_displacement_m=st_real(proof['maximum_body_displacement_m']),
        minimum_deck_weight_fraction=st_real(proof['minimum_deck_weight_fraction']),
        maximum_relative_displacement_m=st_real(proof['maximum_relative_displacement_m']),
        fine_hardstop_m=st_real(proof['fine_stroke_m'] - proof['fine_hardstop_margin_m']),
        proof_force_N=st_real(proof['proof_force_N']),
        proof_force_tolerance_N=st_real(proof['proof_force_tolerance_N']),
        proof_hold_ticks=t(proof['proof_hold_s']),
        fine_position_tolerance_m=st_real(proof['fine_position_tolerance_m']),
        scrap_release_coarse_z_m=st_real(proof.get('scrap_release_coarse_z_m', 0.)),
        scrap_settle_ticks=t(proof.get('scrap_settle_s', 0.)),
        seek_timeout_ticks=t(proof['seek_timeout_s']),
        proof_timeout_ticks=t(proof['proof_timeout_s']),
        phase_timeout_ticks=t(proof['phase_timeout_s']),
        pull_ramp_N_s=st_real(proof['pull_ramp_N_s']),
        scan_ticks=t(transfer['control_period_s']),
        order_count=int(order_count))
    if abs(proof['control_period_s'] - transfer['control_period_s']) > 1e-12:
        raise ValueError('Cell and fixture scans must coincide')
    if (unload.get('dock_full_retry_s') is None) != (unload.get('dock_full_max_hold_s') is None):
        raise ValueError('dock_full_retry_s and dock_full_max_hold_s are declared together')
    if proof.get('maximum_recoverable_lid_offset_y_m') is not None and (
            proof.get('alignment_reference', 'body') != 'lid'
            or not proof['maximum_recoverable_lid_offset_y_m'] > proof.get('maximum_lid_body_tag_offset_y_m', 0.)):
        raise ValueError('The recoverable lid domain extends a lid-referenced seated domain')
    return c


def render(c):
    text = TEMPLATE.read_text(encoding='utf-8')
    text = re.sub(r'\bPS#([A-Z_]+)', lambda m: str(cell_plc.code(cell_plc.PROOF_STATES, m.group(1))), text)
    text = re.sub(r'\bS#([A-Z_]+)', lambda m: str(cell_plc.code(cell_plc.STATES, m.group(1))), text)
    text = re.sub(r'\$([a-zA-Z0-9_]+)\$', lambda m: str(c[m.group(1)]), text)
    left = re.findall(r'\$[a-zA-Z0-9_]+\$|\bP?S#[A-Z_]+', text)
    if left:
        raise ValueError(f'unresolved placeholders: {left[:5]}')
    return text


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--manifest', type=Path, required=True)
    p.add_argument('--check', action='store_true', help='only verify the committed program matches')
    a = p.parse_args()
    m = json.loads(a.manifest.read_text())
    transfer, unload, proof = m['robot_transfer_plan'], m['unload_plan'], m['q502_proof_plan']
    c = constants(transfer, unload, proof, m['order_count'])
    text = render(c)
    record = {'template_sha256': hashlib.sha256(TEMPLATE.read_bytes()).hexdigest(),
              'generator_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
              'program_sha256': hashlib.sha256(text.encode()).hexdigest(),
              'plan_sha256': {'robot_transfer_plan': plan_hash(transfer), 'unload_plan': plan_hash(unload),
                              'q502_proof_plan': plan_hash(proof)},
              'order_count': m['order_count'], 'source_manifest': str(a.manifest), 'constants': c}
    if a.check:
        ok = PROGRAM.read_text(encoding='utf-8') == text
        print(json.dumps({'program_matches': ok}))
        raise SystemExit(0 if ok else 1)
    PROGRAM.write_text(text, encoding='utf-8', newline='\n')
    CONSTANTS.write_text(json.dumps(record, indent=2), encoding='utf-8')
    print(json.dumps({k: v for k, v in record.items() if k != 'constants'}, indent=2))


if __name__ == '__main__':
    main()
