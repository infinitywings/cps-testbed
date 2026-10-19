import unittest
from sim.plantwide.job_protocol import JobProtocol


class JobProtocolTests(unittest.TestCase):
    def test_retry_does_not_repeat_custody_commit(self):
        calls=[]
        p=JobProtocol(lambda identity: calls.append(identity) or {'accepted':True,'committed':identity})
        req={'sequence':1,'job_id':'job-1','operation':'complete_and_next'}
        first=p.handle(req);self.assertEqual(p.handle(req),first);self.assertEqual(calls,['job-1'])
        conflict=p.handle({**req,'job_id':'job-2'})
        self.assertFalse(conflict['accepted']);self.assertEqual(calls,['job-1'])
        out_of_order=p.handle({**req,'sequence':3})
        self.assertFalse(out_of_order['accepted']);self.assertEqual(calls,['job-1'])

    def test_invalid_envelope_never_reaches_physical_commit(self):
        calls=[];p=JobProtocol(lambda x:calls.append(x))
        for request in (None,{}, {'sequence':True,'job_id':'x','operation':'complete_and_next'}, {'sequence':1,'job_id':'x','operation':'teleport'}):
            self.assertFalse(p.handle(request)['accepted'])
        self.assertEqual(calls,[])

    def test_denied_completion_retry_cannot_become_a_late_commit(self):
        # A delayed retry must preserve the original denial even if the physical
        # state has subsequently become ready. A fresh sequence is required.
        ready=[False];calls=[]
        def commit(identity):
            calls.append(identity)
            return {'accepted':ready[0]}
        p=JobProtocol(commit);request={'sequence':1,'job_id':'job-1','operation':'complete_and_next'}
        self.assertFalse(p.handle(request)['accepted']);ready[0]=True
        self.assertFalse(p.handle(request)['accepted']);self.assertEqual(calls,['job-1'])
        self.assertTrue(p.handle({**request,'sequence':2})['accepted'])
        self.assertEqual(calls,['job-1','job-1'])


if __name__=='__main__':unittest.main()
