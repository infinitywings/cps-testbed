import unittest
from unittest.mock import patch
import signal
from pathlib import Path
from sim.processnet.native_io import NativeIOOwner,ROOT
from setup.probe_native_input_contract import source_spec
from tests import test_native_input_registry as registry_tests


class NativeReceiptTests(unittest.IsolatedAsyncioTestCase):
    def owner(self):
        owner=NativeIOOwner(Path('unused-template'),ROOT/'outputs/unopened_unit_owner',source_spec('unit-model'))
        owner.record=lambda *args,**kw:None
        owner.registry=registry_tests.InputRegistryTests().registry()
        # The unit registry covers one field; physical tests cover three inputs.
        owner.spec['payload']={'pump':{'node':'command','minimum':0.,'maximum':1.}}
        owner.payload_permissions=frozenset(['pump'])
        owner.spec['receipt']={'epoch':'consumed','time':'consumed_time','pump':'applied'}
        owner.transactions={'tx':{'id':'tx','epoch':1,'payload':{'pump':.2},'status':'committed'}}
        owner.snapshot={'time':.2,'consumed':1.,'consumed_time':.1,'applied':.2}
        return owner

    async def test_first_consumed_receipt_is_immutable_and_retry_does_no_io(self):
        owner=self.owner();owner._observe();receipt=owner.receipt('tx')
        owner.snapshot['time']=.3;owner._observe()
        self.assertEqual(owner.receipt('tx'),receipt)
        self.assertEqual(await owner.stage('tx',{'pump':.2}),receipt)
        self.assertEqual((owner.writes,owner.native_requests),(0,0))
        with self.assertRaisesRegex(ValueError,'conflict'):await owner.stage('tx',{'pump':.4})
        with self.assertRaises(PermissionError):await owner.stage('tx',{'pump':.2},permissions=set())

    async def test_receipt_payload_or_consumed_time_cannot_change_at_same_epoch(self):
        for name,value in [('applied',.4),('consumed_time',.2)]:
            owner=self.owner();owner._observe();owner.snapshot[name]=value
            with self.subTest(name=name),self.assertRaisesRegex(RuntimeError,'changed'):owner._observe()

    async def test_wrong_model_payload_does_not_authorize_next_transaction(self):
        owner=self.owner();owner.snapshot['applied']=.4
        with self.assertRaisesRegex(RuntimeError,'differs'):owner._observe()

    async def test_uncertain_commit_is_not_automatically_reissued(self):
        owner=self.owner();owner.transactions['tx']['status']='uncertain'
        self.assertEqual((await owner.commit('tx'))['status'],'uncertain')
        self.assertEqual(owner.writes,0)

    async def test_cleanup_never_requests_another_step_after_an_uncertain_step(self):
        class Process:
            returncode=None
            def poll(self):return self.returncode
            def wait(self,timeout):self.returncode=-15;return -15
        class Client:
            async def disconnect(self):pass
        class Node:
            async def write_value(self,value):raise AssertionError('Cleanup must not issue another physical step')
        owner=self.owner();owner.process=Process();owner.group=99999999;owner.client=Client()
        owner.controls={'terminate':Node(),'step':Node()};owner.transactions={};owner.unresolved_step_request=True
        with patch('sim.processnet.native_io.os.killpg') as kill:
            await owner.close(graceful=True)
        kill.assert_called_once_with(99999999,signal.SIGTERM)


if __name__=='__main__':unittest.main()
