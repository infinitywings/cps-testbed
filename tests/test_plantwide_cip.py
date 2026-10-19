import math
import unittest
import numpy as np
from sim.plantwide.cip import CIPPlant
from sim.batchline.physics import R,MA


class CIPPhysicsTests(unittest.TestCase):
    def test_film_exchange_matches_two_volume_tracer_decay_and_conserves_energy(self):
        p=CIPPlant();line=p.lines[0]
        packet=p.packet(20,1,60)
        line.inv.x[R]+=packet;line.inv.incoming+=packet;p.incoming+=packet
        line.inv.lineage[R]={"test-batch":20}
        initial=p.inventory().copy()
        for _ in range(100):p.cip._exchange(line,'b',.005)
        film=p.cip.films[('A','b')]
        expected=math.exp(-.005*(1/20+1/.03)*100*p.dt)
        self.assertAlmostEqual(line.inv.fraction(R)-film[1]/film[0],expected,places=12)
        np.testing.assert_allclose(p.inventory()[:3],initial[:3],atol=1e-7,rtol=0)
        np.testing.assert_allclose(p.balance()['residual'],0,atol=1e-7,rtol=0)
        self.assertAlmostEqual(sum(line.inv.lineage[R].values()),line.inv.x[R,0],places=10)

    def test_clean_state_waits_for_cip_lease_completion(self):
        p=CIPPlant();line=p.lines[0];c=line.controller
        c.a='CLEAN';y=line.measured.copy();y['LIT201']=0
        commands=c.scan(y,0,'S2')
        self.assertEqual(c.a,'CLEAN');self.assertEqual(commands['DV201'],0)
        self.assertEqual(len(p.cip.known),1)
        p.cip.done.add(c.clean_key('a'))
        c.scan(y,.2,'S2')
        self.assertEqual(c.a,'IDLE')

    def test_full_effluent_tank_physically_blocks_drain(self):
        p=CIPPlant();line=p.lines[0]
        packet=p.packet(1,.5,25);line.inv.x[MA]+=packet;line.inv.incoming+=packet;p.incoming+=packet
        line.inv.lineage[MA]={'test':1}
        filled=p.packet(p.cip.spec['waste_capacity_kg'],0,25);p.cip.waste+=filled;p.incoming+=filled
        moved=line.inv.move(MA,'waste',1)
        self.assertEqual(moved[0],0);self.assertEqual(line.inv.x[MA,0],1)
        np.testing.assert_allclose(p.balance()['residual'],0,atol=1e-7,rtol=0)


if __name__=='__main__':unittest.main()
