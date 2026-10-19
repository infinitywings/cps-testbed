"""Boundary permission and failed-cycle custody regression checks."""
import copy
import unittest
import numpy as np
from sim.processnet.factory import RecoverableCIP
from sim.processnet.factory_run import validate
from sim.plantwide.cip import CIPPlant


class FactoryContractTests(unittest.TestCase):
    def test_attacker_cannot_reset_or_write_ungranted_cip_port(self):
        for target in ('reset.cip','command.waterValves[4]'):
            config={'changes':[{'target':target,'kind':'attack','start':0.,'end':1.,'value':1.}]}
            with self.assertRaises(PermissionError):validate(config)
        validate({'changes':[{'target':'reset.cip','kind':'operator','start':0.,'end':1.,'value':1.}]})

    def test_overlapping_reset_and_nonfinite_values_are_rejected(self):
        change={'target':'reset.cip','start':0.,'end':1.,'value':1.}
        with self.assertRaises(ValueError):validate({'changes':[change,change]})
        with self.assertRaises(ValueError):validate({'changes':[{**change,'value':float('nan')}]})

    def test_retry_keeps_failed_evidence_and_film_without_releasing_lease(self):
        plant=CIPPlant();plant.physical={'waterLevel':1.}
        old=plant.cip
        plant.cip=RecoverableCIP(plant,old.spec,old.options)
        cip=plant.cip;line=plant.lines[0]
        cip.request(line,'a','failed-cycle');cip.start_next()
        cip.films[('A','a')][1]=.01
        cip._finish(False)
        record=copy.deepcopy(cip.cycles[0]);film=cip.films[('A','a')].copy()
        self.assertEqual(cip.retry_failed(),['failed-cycle'])
        self.assertEqual(cip.retry_failed(),[])
        self.assertEqual(cip.cycles[0],record)
        np.testing.assert_array_equal(cip.films[('A','a')],film)
        self.assertNotIn('failed-cycle',cip.done)
        self.assertIn('failed-cycle',cip.failed)
        self.assertEqual(cip.queue[0]['phase'],'RECOVERY_DRAIN')
        self.assertEqual(cip.queue[0]['attempt'],2)

    def test_full_waste_prevents_retry(self):
        plant=CIPPlant();plant.physical={'waterLevel':1.}
        plant.cip=RecoverableCIP(plant,plant.cip.spec,{})
        cip=plant.cip;cip.request(plant.lines[0],'a','failed-cycle');cip.start_next();cip._finish(False)
        cip.waste[:]=plant.packet(cip.spec['waste_capacity_kg'],0.,25.)
        self.assertEqual(cip.retry_failed(),[])
        self.assertFalse(cip.queue)


if __name__=='__main__':unittest.main()
