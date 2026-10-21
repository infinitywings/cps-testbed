import unittest
from copy import deepcopy
from setup.factory_batch_coverage import onset_batch,delivered_lineage


class BatchCoverage(unittest.TestCase):
    def test_next_mixer_batch_does_not_replace_reactor_batch(self):
        transitions=[{'time_s':t,'machine':m,'to':s} for t,m,s in
            [(0,'a','DOSE'),(10,'b','RECEIVE'),(20,'b','HEAT'),(30,'a','DOSE'),(40,'b','COOL')]]
        self.assertEqual(onset_batch(transitions,'A',50)['batch_id'],'A-000001')
        transitions.append({'time_s':60,'machine':'b','to':'CLEAN'})
        self.assertIsNone(onset_batch(transitions,'A',65))

    def test_old_inventory_delivery_is_not_target_batch_recovery(self):
        items=[{'id':'old','queued_at':1,'good':True,'custody':'shipped','batch_lineage_kg':{'A-000001':.5}},
               {'id':'mixed','queued_at':20,'good':True,'custody':'shipped','batch_lineage_kg':{'A-000001':.1,'A-000002':.4}},
               {'id':'waiting','queued_at':25,'good':True,'custody':'queue','batch_lineage_kg':{'A-000002':.5}}]
        jobs=[{'id':'j1','items':['old'],'completed_at':15,'delivered':True},
              {'id':'j2','items':['mixed'],'completed_at':30,'delivered':True}]
        r=delivered_lineage(items,jobs,'A-000002')
        self.assertEqual(r['first_delivery_s'],30)
        self.assertAlmostEqual(r['delivered_batch_mass_kg'],.4)
        self.assertIsNone(delivered_lineage(items,jobs,'B-000002')['first_delivery_s'])
        bad=deepcopy(jobs);bad.append({**jobs[1],'id':'duplicate'})
        with self.assertRaises(ValueError):delivered_lineage(items,bad,'A-000002')


if __name__=='__main__':unittest.main()
