import json
from pathlib import Path
import unittest
from sim.materialflow.filling import Contents,FillerControl,FillerReading,body_properties,protect_feed
from sim.materialflow.dry_chain import DryChainController,ZoneReading,ZoneSpec


PLAN=json.loads((Path(__file__).resolve().parents[1]/'configs/design/filling_commissioning_v1.json').read_text())


class FillingTests(unittest.TestCase):
    def test_shell_and_liquid_mass_properties_match_physical_cavity(self):
        empty=body_properties([.16,.12,.08],.002,.09,0)
        full=body_properties([.16,.12,.08],.002,.09,1)
        self.assertAlmostEqual(empty[0],.09);self.assertAlmostEqual(full[0],1.09)
        self.assertTrue(-.038<full[1][2]<.04)
        self.assertTrue(all(full[2][j]>empty[2][j]>0 for j in (0,4,8)))
        self.assertAlmostEqual(.156*.116*.078*1000,PLAN['actual_geometric_capacity_kg'])
        with self.assertRaises(ValueError):body_properties([.16,.12,.08],.002,.09,1.5)

    def test_absent_receiver_routes_to_finite_tray_then_floor(self):
        ledger=Contents(['A000'],1.411488,tray_capacity_kg=.1)
        ledger.receive('p',[.2,1.2e-7,25000],None,60)
        self.assertEqual(ledger.items['A000'],[0.,0.,0.])
        self.assertAlmostEqual(ledger.tray[0],.1);self.assertAlmostEqual(ledger.floor[0],.1)
        self.assertEqual(ledger.totals(),[.2,1.2e-7,25000.])

    def test_body_overflow_preserves_species_and_energy(self):
        ledger=Contents(['A000'],.1)
        ledger.receive('p',[.2,2e-7,20000],'A000',60)
        self.assertEqual(ledger.items['A000'],[.1,1e-7,10000.])
        self.assertEqual(ledger.tray,[.1,1e-7,10000.])
        ledger.receive('p',[.2,2e-7,20000],'A000',60)
        self.assertEqual(ledger.totals(),[.2,2e-7,20000.])
        with self.assertRaises(ValueError):ledger.receive('p',[.2,2e-7,20000],None,60)

    def test_tiny_signed_counter_roundoff_is_not_physical_flow(self):
        ledger=Contents(['A000'],1.4,numerical_packet_limits=[1e-9,1e-14,1e-5],numerical_total_limits=[1e-7,1e-12,.2])
        raw=[-5.7e-13,-6.8e-19,-7.1e-8]
        self.assertEqual(ledger.receive('p',raw,'A000',60),'numerical')
        self.assertEqual(ledger.items['A000'],[0.,0.,0.]);self.assertEqual(ledger.tray,[0.,0.,0.])
        self.assertEqual(ledger.totals(),raw)
        with self.assertRaises(ValueError):ledger.receive('large',[-1e-5,-1e-11,-1.2],None,120)

    def test_control_cannot_open_before_actual_limit_sequence(self):
        c=FillerControl(PLAN)
        r=FillerReading('A000',True,True)
        self.assertEqual(c.step(60,r)['valve'],0)
        self.assertEqual(c.state,'CLAMP')
        r=FillerReading('A000',True,True,clamp_closed=True,clamp_open=False)
        self.assertEqual(c.step(120,r)['valve'],0);self.assertEqual(c.state,'CLAMP')
        moving=FillerReading('A000',True,False,clamp_closed=True,clamp_open=False)
        c.step(180,moving);self.assertEqual(c.state,'CLAMP')
        c.step(240,r);self.assertEqual(c.state,'CLAMP')
        c.step(420,r);self.assertEqual(c.state,'LOWER')
        r=FillerReading('A000',True,True,True,False,True,False)
        self.assertEqual(c.step(480,r)['valve'],1);self.assertFalse(c.completed)

    def test_independent_presence_protection_has_no_custody_oracle(self):
        self.assertEqual(protect_feed(1,FillerReading()),0.)
        admitted=FillerReading('forged-tag',True,True,True,False,True,False,load_kg=.5)
        self.assertEqual(protect_feed(1,admitted),1.)
        self.assertEqual(protect_feed(1,FillerReading('A',True,True,True,False,True,False,1.11)),0.)

    def test_presence_loss_stops_control_valve_without_moving_inventory(self):
        c=FillerControl(PLAN);c.step(60,FillerReading('A000',True,True))
        self.assertEqual(c.step(120,FillerReading())['valve'],0)
        self.assertEqual(c.state,'FAULT');self.assertFalse(c.completed)

    def test_station_permit_holds_the_existing_transport_source(self):
        zones=[ZoneSpec('FILL_A','A',1.,.5,.75,0,.12,.24,.04),ZoneSpec('CAP_A','A',.5,0,.25,0,.12,.24,.04)]
        c=DryChainController(zones,{'A':['FILL_A','CAP_A']});c.locations['A000']='FILL_A'
        images={'FILL_A':ZoneReading(('A000',),('A000',),(),('A000',),('A000',)),'CAP_A':ZoneReading()}
        self.assertEqual(c.step(60,images,{'FILL_A':False}),{'FILL_A':0.,'CAP_A':0.})
        self.assertFalse(c.active);self.assertEqual(c.blocked['FILL_A'],'station_operation_pending')
        c.step(120,images,{'FILL_A':True});self.assertTrue(c.active)


if __name__=='__main__':unittest.main()
