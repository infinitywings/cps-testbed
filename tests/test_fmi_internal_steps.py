"""Protocol counterexamples for callback timing, event ordering and total work."""
from types import SimpleNamespace
import unittest

from sim.processnet.internal_steps import InternalReturn,InternalStepMaster
from sim.processnet.model_exchange import ModelExchange


class Driver:
    def __init__(self,owner,returns):
        self.owner=owner;self.returns=iter(returns);self.calls_total=self.accepted_total=self.resets=0
        self.trace=owner.trace

    def one_step(self,stop):
        self.calls_total+=1;self.trace.append(('native',stop))
        returned=next(self.returns)
        if isinstance(returned,Exception):raise returned
        self.owner.fmu_time=returned.time;self.owner.state=2*returned.time
        self.accepted_total+=returned.accepted_steps
        return returned

    def reset(self,time):
        self.resets+=1;self.trace.append(('reset',time,self.owner.state))


def model(returns,limit=10,next_event=float('inf'),needs=True,step_event_times=(),terminate_times=()):
    owner=ModelExchange.__new__(ModelExchange);owner.integration_mode='internal';owner._failed=False
    owner.time=0.;owner.fmu_time=0.;owner.state=0.;owner.events=0;owner.trace=[]
    owner.next_event_time=next_event
    owner.description=SimpleNamespace(modelExchange=SimpleNamespace(needsCompletedIntegratorStep=needs))
    def completed():
        if owner.fmu_time!=owner.time:raise AssertionError('FMU time was not set before notification')
        owner.trace.append(('completed',owner.time,owner.state))
        return owner.time in step_event_times,owner.time in terminate_times
    def enter():owner.trace.append(('enter_event',owner.time))
    def iterate():
        owner.trace.append(('iterate',owner.time));owner.state+=100
        if abs(owner.time-owner.next_event_time)<1e-12:owner.next_event_time=float('inf')
    owner.fmu=SimpleNamespace(completedIntegratorStep=completed,enterEventMode=enter)
    owner._iterate=iterate;driver=Driver(owner,returns)
    owner.internal_master=InternalStepMaster(owner,driver,limit);owner.internal_driver=driver
    return owner,driver


def point(time,root=False):return InternalReturn(time,root,1,2 if root else 0)


class InternalStepTests(unittest.TestCase):
    def test_each_internal_step_notified_once_with_committed_values(self):
        owner,driver=model([point(.25),point(.5),point(1.)]);owner.step(1.)
        notifications=[r for r in owner.trace if r[0]=='completed']
        self.assertEqual(notifications,[('completed',.25,.5),('completed',.5,1.),('completed',1.,2.)])
        self.assertEqual(driver.calls_total,3);self.assertTrue(owner.internal_master.last_request['completed'])

    def test_localized_root_then_notification_then_event_and_new_state_reset(self):
        owner,driver=model([point(.3,True),point(.6),point(1.)],next_event=.6);owner.step(1.)
        self.assertEqual(owner.trace[:5],[('native',.6),('completed',.3,.6),('enter_event',.3),('iterate',.3),('reset',.3,100.6)])
        self.assertEqual(owner.events,2);self.assertEqual(driver.resets,2)
        self.assertEqual([r[1] for r in owner.trace if r[0]=='native'],[.6,.6,1.])

    def test_budget_does_not_reset_at_events(self):
        owner,driver=model([point(.2,True),point(.4,True),point(1.)],limit=2)
        with self.assertRaisesRegex(RuntimeError,'budget exhausted'):owner.step(1.)
        self.assertEqual(driver.calls_total,2);self.assertEqual(driver.resets,2)
        self.assertEqual(owner.time,.4);self.assertTrue(owner._failed)

    def test_step_event_is_handled_without_a_duplicate_macro_notification(self):
        owner,driver=model([point(.3),point(1.)],step_event_times=(.3,));owner.step(1.)
        self.assertEqual(driver.resets,1);self.assertEqual(owner.events,1)
        self.assertEqual(owner.internal_master.notifications_total,2)

    def test_termination_stops_at_the_notified_step(self):
        owner,driver=model([point(.25),point(1.)],terminate_times=(.25,))
        with self.assertRaisesRegex(RuntimeError,'requested termination'):owner.step(1.)
        self.assertEqual(owner.time,.25);self.assertEqual(driver.calls_total,1)
        self.assertFalse(owner.internal_master.last_request['completed'])

    def test_failed_native_call_has_no_notification(self):
        owner,driver=model([RuntimeError('native failure')])
        with self.assertRaisesRegex(RuntimeError,'native failure'):owner.step(1.)
        self.assertFalse(any(t[0]=='completed' for t in owner.trace));self.assertTrue(owner._failed)

    def test_stop_return_is_not_a_state_event(self):
        owner,driver=model([InternalReturn(1.,False,1,1)]);owner.step(1.)
        self.assertEqual(owner.events,0);self.assertEqual(driver.resets,0)

    def test_time_event_at_current_time_has_no_fake_completed_step(self):
        owner,driver=model([point(1.)],next_event=0.);owner.step(1.)
        self.assertEqual(owner.events,1);self.assertEqual(owner.internal_master.notifications_total,1)

    def test_callback_not_required_by_capability_is_skipped(self):
        owner,driver=model([point(.3,True),point(1.)],needs=False);owner.step(1.)
        self.assertEqual(owner.events,1);self.assertEqual(owner.internal_master.notifications_total,0)

    def test_near_boundary_root_is_not_snapped_past_its_event(self):
        root=1.-5e-13;owner,driver=model([point(root,True),point(1.)]);owner.step(1.)
        self.assertEqual([v[1] for v in owner.trace if v[0]=='completed'],[root,1.])

    def test_no_progress_and_overshoot_are_rejected_before_notification(self):
        for returned in [point(0.),point(1.01)]:
            owner,_=model([returned])
            with self.assertRaises(RuntimeError):owner.step(1.)
            self.assertFalse(any(t[0]=='completed' for t in owner.trace))


if __name__=='__main__':unittest.main()
