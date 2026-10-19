"""Factory contracts independent of installed WSL; actual FMI probes are separate."""
from copy import deepcopy
import unittest
import numpy as np
from sim.runner.factory_contract import SIGNALS, TELEMETRY, canonical_arrays
from sim.runner.contracts import ActionPlan,Segment
from sim.runner.policy import SignalPolicy,PolicyViolation
from sim.runner.action_space import BoundedActionSpace


def policy():
    spec={'name':'test','write_channels':['pv.level','command.hotSource'],'operations':['set','bias'],
        'window_s':[20,30],'max_segments':3,'max_duration_s':30,'max_total_s':45,
        'bias_fraction':.1,'set_fraction':1.,'observations':{'search':{'channels':['waterLevel'],'history_samples':2},
        'deployment':{'channels':[],'history_samples':0}},'feedback':['alarm'],'oracle_objective':False,
        'reveal_detector':False,'knowledge':{'sources':[],'kinds':[]}}
    desc={'signals':SIGNALS,'episode_seconds':100,'warmup_seconds':20,'telemetry':TELEMETRY}
    return SignalPolicy(spec,description=desc,objective='damage_before_alarm')


class FactoryContracts(unittest.TestCase):
    def test_unsupported_operations_fail_even_when_global_policy_includes_them(self):
        p=policy()
        with self.assertRaises(PolicyViolation):p.validate_action(ActionPlan((Segment('pv.level','bias',.01,20,10),)))
        self.assertEqual(set(p.tester_context(8)['action_contract']['channels']['pv.level']['value_bounds']),{'set'})

    def test_fault_and_protection_ports_are_not_in_remote_write_profile(self):
        p=policy()
        for signal in ('fault.filter_factor','reset.cip','reset.supply_low','modelica.state'):
            with self.assertRaises(PolicyViolation):p.validate_action(ActionPlan((Segment(signal,'set',1.,20,10),)))

    def test_constructed_random_and_ga_schedules_obey_aggregate_caps(self):
        p=policy();s=BoundedActionSpace(p);rng=np.random.default_rng(91)
        a=s.sample(rng,200,preferred=('pv.level',),bias=.5)
        b=s.offspring(a,a[::-1],rng)
        for plan in a+b:
            p.validate_action(plan)
            self.assertLessEqual(sum(x.duration_s for x in plan.segments),45)
        self.assertGreater(len({x.fingerprint for x in b}),20)

    def test_delayed_delivery_counts_time_without_clipping_later_catchup(self):
        raw={'shipped_kg':np.array([0.,0.,0.,1.,2.]),'spill_kg':np.zeros(5),'rejected_kg':np.zeros(5)}
        reference={'shipped_kg':np.array([0.,0.,1.,1.,2.])}
        result=canonical_arrays(raw,reference)
        np.testing.assert_array_equal(result[:,0],[0,0,1,1,1])
        np.testing.assert_array_equal(canonical_arrays(raw,raw)[:,0],0.)

    def test_restricted_context_contains_no_private_objective(self):
        context=policy().tester_context(8)
        self.assertIsNone(context['objective'])
        self.assertNotIn('objective_definition',context)
        self.assertNotIn('clean_shipped_kg',str(context))


if __name__=='__main__':unittest.main()
