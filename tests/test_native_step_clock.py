import unittest
import os
import socket
import sys
from sim.processnet.native_clock import NativeStepClock


class NativeClockTests(unittest.IsolatedAsyncioTestCase):
    @unittest.skipUnless(sys.platform=='linux','Listener ownership uses the native Linux process namespace')
    async def test_local_listener_is_bound_to_the_owned_process(self):
        from setup.probe_native_opcua import owns_listener
        with socket.socket() as listener:
            listener.bind(('127.0.0.1',0));listener.listen()
            port=listener.getsockname()[1]
            self.assertTrue(owns_listener(os.getpid(),port))
            self.assertFalse(owns_listener(99999999,port))

    async def test_declared_event_phase_and_idempotent_epoch_retry(self):
        rows=iter([{'time':.1,'value':'pre'},{'time':.1+2e-14,'value':'post'}]);calls=[]
        async def step(target,phase):calls.append((target,phase));return next(rows)
        clock=NativeStepClock({'time':0.},scheduled_events=[.1])
        row=await clock.advance_to(.1,step)
        self.assertEqual(row['value'],'post');self.assertEqual(len(calls),2)
        self.assertEqual(await clock.advance_to(.1,step),row);self.assertEqual(len(calls),2)

    async def test_unexpected_future_step_is_not_relabelled_or_repaired(self):
        async def step(target,phase):return {'time':.2}
        clock=NativeStepClock({'time':0.})
        with self.assertRaisesRegex(RuntimeError,'boundary'):await clock.advance_to(.1,step)
        self.assertEqual(clock.snapshot['time'],0.)

    async def test_declared_extra_phase_must_not_advance_to_next_epoch(self):
        rows=iter([{'time':.1},{'time':.2}])
        async def step(target,phase):return next(rows)
        clock=NativeStepClock({'time':0.},scheduled_events=[.1])
        with self.assertRaises(RuntimeError):await clock.advance_to(.1,step)
        self.assertEqual(clock.snapshot['time'],.1)

    async def test_zero_time_events_have_a_total_request_budget(self):
        async def step(target,phase):return {'time':0.}
        clock=NativeStepClock({'time':0.},max_requests=3)
        with self.assertRaisesRegex(RuntimeError,'budget'):await clock.advance_to(.1,step)
        self.assertEqual(clock.total_requests,3)


if __name__=='__main__':unittest.main()
