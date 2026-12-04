"""S0-1N v4 revision: 6-lid capper source, Q502 scrap-tray exchange, REJECT-route lid-on-body reader rule."""
import json
from pathlib import Path
import unittest


ROOT=Path(__file__).resolve().parents[1]
load=lambda name:json.loads((ROOT/name).read_text())
source=lambda name:(ROOT/name).read_text(encoding='utf-8')


class LidStock(unittest.TestCase):
    def test_capper_v3_changes_only_the_stock_and_rail_length(self):
        v2=load('configs/design/capping_commissioning_v2.json');v3=load('configs/design/capping_commissioning_v3.json')
        changed={k for k in set(v2)|set(v3) if v2.get(k)!=v3.get(k)}
        self.assertEqual(changed,{'id','lids_per_lane','source_outer_s_m','lid_stock_revision'})
        self.assertEqual(v3['lids_per_lane'],6)

    def test_sixth_lid_lies_on_the_extended_rail(self):
        v3=load('configs/design/capping_commissioning_v3.json');pkg=load(v3['package_profile'])
        trailing=v3['source_first_s_m']+(v3['lids_per_lane']-1)*v3['source_pitch_m']+pkg['lid_size_m'][1]/2
        self.assertLessEqual(trailing,v3['source_outer_s_m'])
        old=load('configs/design/capping_commissioning_v2.json')
        self.assertGreater(old['source_first_s_m']+3*old['source_pitch_m']+pkg['lid_size_m'][1]/2,old['source_outer_s_m'])

    def test_twelve_orders_fit_the_lid_stock(self):
        # Acceptance asks 6 per route; weak_closure sends lane A to REJECT and lane B to GOOD, one lid per body.
        self.assertGreaterEqual(load('configs/design/capping_commissioning_v3.json')['lids_per_lane'],12//2)
        self.assertLess(load('configs/design/capping_commissioning_v2.json')['lids_per_lane'],12//2)

    def test_robot_plan_v3_changes_only_the_capper_pointers(self):
        v2=load('configs/design/robot_packaging_commissioning_v2.json');v3=load('configs/design/robot_packaging_commissioning_v3.json')
        changed={k for k in set(v2)|set(v3) if v2.get(k)!=v3.get(k)}
        self.assertEqual(changed,{'id','capper_plan','capper_validation','revision_v3'})
        self.assertEqual(v3['capper_plan'],'configs/design/capping_commissioning_v3.json')


class ScrapExchange(unittest.TestCase):
    def test_capacity_is_reached_by_six_rejects(self):
        self.assertLess(load('configs/design/q502_retention_v9.json')['scrap_capacity_lids'],6)

    def test_cycle_exchange_is_opt_in_and_gated(self):
        s=source('sim/materialflow/native_robot_cycle.py')
        self.assertIn("'--scrap-tray-exchange',action='store_true'",s)
        self.assertIn("if scrap_exchange and not args.robot_path_preflight and proof_control.state=='IDLE' and proof_control.item is None and parked",s)
        self.assertIn("and proof_raw['robot_clear'] and len(proof_raw['scrap_lid_ids'])>=proof_plan['scrap_capacity_lids']",s)
        self.assertIn("if args.scrap_tray_exchange:manifest['scrap_tray_exchange']=True",s)

    def test_rest_is_judged_by_displacement_over_one_second(self):
        # smoke_v4: a stacked scrapped lid reported ~0.02 m/s solver velocity while staying within 0.1 mm for seconds.
        s=source('sim/materialflow/native_robot_cycle.py')
        self.assertIn("scrap_rest_history=collections.deque(maxlen=round(1./transfer_plan['control_period_s'])+1)",s)
        self.assertIn("if max(rest.values())>=5e-4:return 'wait'",s)
        self.assertNotIn('lid_not_at_rest',s)
        self.assertIn("checks['exchanged_lids_at_rest_for_1s']",source('setup/audit_cycle_q502.py'))

    def test_tray_custody_is_geometric_and_unfinished_jobs_are_json_safe(self):
        # smoke_v4b: the load-cell count dipped for 2.3 s while a fresh lid settled; every lid stayed inside the tray volume.
        q=source('setup/audit_cycle_q502.py')
        self.assertIn("checks['scrap_lids_stay_in_tray_until_exchange'] &= in_tray_volume(raw['lid_states'][lid_id],plan,package,center[0],center[1])",q)
        self.assertIn("if not math.isfinite(job['minimum_lid_z_after_verdict_m']):job['minimum_lid_z_after_verdict_m']=None",q)

    def test_readers_gate_on_the_manifest_flag(self):
        self.assertIn("exchanges=load(folder/'scrap_tray_exchanges.json') if m.get('scrap_tray_exchange') else None",source('setup/audit_cycle_q502.py'))
        self.assertIn("if robot_cycle and m.get('scrap_tray_exchange'):",source('setup/audit_native_packaging.py'))


class IdleReaderLidCensus(unittest.TestCase):
    def test_idle_reader_counts_lids_from_the_capper_plan(self):
        # Launch v4 stopped at the admission gate: the idle reader expected a literal 6 lid contact rows.
        s=source('setup/audit_q502_idle.py')
        self.assertIn("lid_count=manifest['capper_plan']['lids_per_lane']*len(manifest['plan']['lanes'])",s)
        self.assertNotIn("len(raw['lid_normal_forces_N'])==6",s)


class EndpointAndShipments(unittest.TestCase):
    def test_endpoint_counts_exchanged_rejected_lids(self):
        # acceptance_v4b: after the exchange at 1886.6 s the in-tray condition could never hold again.
        s=source('sim/materialflow/native_robot_cycle.py')
        self.assertIn("and (lidid in proof_raw['scrap_lid_ids'] or any(l['lid_id']==lidid for e in scrap_exchanges for l in e['lids'])))",s)

    def test_same_tick_shipments_are_each_checked(self):
        # acceptance_v4b: B000 and A000 shipped at tick 923430; a tick -> item map lost B000.
        s=source('setup/audit_boundary_sink.py')
        self.assertIn("ship_ticks.setdefault(s['shipped_tick'], []).append(s['item_id'])",s)
        self.assertIn("for uid in ship_ticks[t]:",s)


class RejectLidRule(unittest.TestCase):
    def test_every_reject_route_body_under_v9_uses_the_on_body_rule(self):
        s=source('setup/audit_robot_cycle.py')
        # S0-2N (d57c50d) narrowed the set to handled bodies and added loose REJECT bodies; the v9 rule is unchanged.
        self.assertIn("on_body_rule={uid for uid in handled if recoverable is not None and route_of[uid]=='REJECT'}|{uid for uid in loose if route_of.get(uid)=='REJECT'}",s)
        self.assertIn("if uid in on_body_rule else seated(pose_now,lid,m['package'],m['capper_plan']))",s)
        # A REJECT body must still have its weak retainer broken; GOOD bodies keep the seated rule.
        self.assertIn("checks['same_original_lid_through_export'] &= record['body_id']==uid and record['broken'] is True",s)


if __name__=='__main__':
    unittest.main()
