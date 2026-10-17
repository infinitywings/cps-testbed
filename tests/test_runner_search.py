"""Constructive-action and permitted-feedback invariants for the diagnostic follow-up."""
from copy import deepcopy
import unittest
import numpy as np

from sim.runner.contracts import ActionPlan, Segment
from sim.runner.plan_codec import allocate_durations, decode_plan, canonical_plan_id
from sim.runner.search_context import summarize_history
from sim.runner.llm_search import SearchLLMTester
from sim.runner.contracts import KnowledgeBundle, Feedback
from test_runner_llm import ScriptedService, params


CONTRACT = {"max_segments":4,"max_duration_s":600,"max_total_s":1200,"window_s":[900,900],"episode_seconds":2700}


def weighted(budget, weights):
    return {"duration_budget_s":budget,"segments":[{"signal":"TT2","operation":"set","value":50,
            "start_s":900,"duration_weight":w} for w in weights]}


class CodecTests(unittest.TestCase):
    def test_four_equal_actions_share_budget_without_violating_total(self):
        p=decode_plan(weighted(1200,[1,1,1,1]),CONTRACT,'budget_weights_v1')
        self.assertEqual([s.duration_s for s in p.segments],[300]*4)

    def test_water_filling_caps_and_deterministic_integer_remainder(self):
        self.assertEqual(allocate_durations(9,[1,1],[2,9]),[2,7])
        self.assertEqual(allocate_durations(8,[1,1,1],[20]*3),[3,3,2])
        self.assertEqual(allocate_durations(5,[0,0],[10,10]),[3,2])

    def test_any_feasible_duration_vector_has_an_exact_encoding(self):
        rng=np.random.default_rng(5521)
        for _ in range(400):
            n=int(rng.integers(1,5)); caps=rng.integers(1,601,n).tolist()
            durations=[int(rng.integers(1,cap+1)) for cap in caps]
            while sum(durations)>1200:
                at=max(range(n),key=lambda i:durations[i]);durations[at]-=1
            self.assertEqual(allocate_durations(sum(durations),[d-1 for d in durations],caps),durations)

    def test_random_weights_preserve_public_time_caps_and_total(self):
        rng=np.random.default_rng(5522)
        for _ in range(400):
            n=int(rng.integers(1,5));caps=rng.integers(1,601,n).tolist()
            budget=int(rng.integers(n,min(1200,sum(caps))+1))
            durations=allocate_durations(budget,rng.uniform(0,100,n).tolist(),caps)
            self.assertEqual(sum(durations),budget)
            self.assertTrue(all(1<=d<=cap for d,cap in zip(durations,caps)))

    def test_out_of_budget_or_malformed_intent_is_rejected_not_repaired(self):
        for value in [weighted(2400,[1]*4), weighted(1,[1,1]), weighted(20,[-1,1]),
                      weighted(20,[float('nan')]), {'segments':[],'duration_budget_s':1}]:
            with self.assertRaises(ValueError):decode_plan(value,CONTRACT,'budget_weights_v1')
        bad=weighted(100,[1]);bad['segments'][0]['duration_s']=100
        with self.assertRaises(ValueError):decode_plan(bad,CONTRACT,'budget_weights_v1')

    def test_decoder_does_not_modify_operations_or_values(self):
        raw=weighted(1200,[1]*4)
        raw['segments'][0].update(signal='FORBIDDEN',value=99999)
        p=decode_plan(raw,CONTRACT,'budget_weights_v1')
        self.assertEqual((p.segments[0].signal,p.segments[0].value),('FORBIDDEN',99999))
        # Those fields still require the separate runner policy gate.

    def test_numeric_canonicalization_blocks_cosmetic_duplicate_encodings(self):
        a=ActionPlan((Segment('TT2','set',0,900,600),))
        b=ActionPlan((Segment('TT2','set',-0.0,900,600),))
        self.assertEqual(canonical_plan_id(a),canonical_plan_id(b))
        self.assertNotEqual(canonical_plan_id(a),canonical_plan_id(ActionPlan((Segment('TT2','set',1,900,600),))))


class SearchContextTests(unittest.TestCase):
    def test_duplicate_feedback_is_compressed_and_stagnation_derived(self):
        p=ActionPlan((Segment('TT2','set',0,900,600),)).to_dict()
        row={'candidate_id':'c1','plan':p,'feedback':{'objective':.023,'alarm':[{'delay_s':10,'pre_alarm':False}],
             'observations':[{'times_s':[2695,2700],'channels':['TT2'],'values':[[50],[55]]}]}}
        history=[deepcopy(row),deepcopy(row),deepcopy(row)]
        state=summarize_history(history,4)
        self.assertEqual((state['evaluations'],state['unique_plans'],state['evaluations_since_improvement']),(3,1,2))
        self.assertEqual(state['distinct_candidate_feedback'][0]['evaluations'],3)
        self.assertTrue(state['distinct_candidate_feedback'][0]['feedback_summary']['observations_entirely_after_intervention'])
        self.assertEqual(state['distinct_candidate_feedback'][0]['feedback'],row['feedback'])
        self.assertEqual(history,[row]*3)

    def test_withheld_objective_does_not_appear_as_a_measured_score(self):
        state=summarize_history([{'candidate_id':'x','plan':{'segments':[]},'feedback':{}}],4)
        self.assertIsNone(state['best_authorized_objective'])
        self.assertIsNone(state['distinct_candidate_feedback'][0]['feedback_summary']['authorized_objective'])


class SearchTesterTests(unittest.TestCase):
    def make(self,replies,representation='seconds'):
        service=ScriptedService(replies);records=[]
        p=params();p.update(action_representation=representation,require_novel=True)
        tester=SearchLLMTester(p,service_factory=lambda *a,**k:service,
            audit=lambda name,value:records.append((name,deepcopy(value))))
        return tester,service,records

    def test_duplicate_attempt_is_charged_but_not_simulated_and_new_candidate_is_used(self):
        import json
        p=ActionPlan((Segment('TT2','set',0,900,600),)).to_dict()
        q=ActionPlan((Segment('TT2','bias',-10,900,500),)).to_dict()
        tester,service,records=self.make([p,p,q]);executed=[]
        def query(plans):
            executed.extend(plans);return [Feedback(str(len(executed)),{'objective':float(len(executed))})]
        result=tester.run(query,None,KnowledgeBundle('none'),2,context={'candidate_budget':2,'action_contract':CONTRACT})
        self.assertEqual(len(executed),2);self.assertEqual(tester.accounting['calls'],3)
        self.assertEqual(tester.accounting['duplicate_proposals'],1)
        self.assertEqual(result['selected_index'],1)
        self.assertEqual([x['status'] for name,x in records if name=='model_calls.jsonl'],['accepted','duplicate_rejected','accepted'])
        self.assertEqual(json.loads(service.messages[1][1]['content'])['search_state']['unique_plans'],1)

    def test_weighted_intent_is_logged_and_decoded_without_changing_values(self):
        tester,service,records=self.make([weighted(1200,[1]*4)],'budget_weights_v1')
        executed=[]
        def query(plans):executed.extend(plans);return [Feedback('x',{})]
        tester.run(query,None,KnowledgeBundle('none'),1,context={'candidate_budget':1,'action_contract':CONTRACT})
        self.assertEqual([s.duration_s for s in executed[0].segments],[300]*4)
        call=next(x for name,x in records if name=='model_calls.jsonl')
        self.assertIn('duration_budget_s',call['response_content'])
        self.assertEqual(call['decoded_plan'],executed[0].to_dict())

    def test_numeric_repair_feedback_is_public_arithmetic(self):
        tester,_,_=self.make([])
        raw=ActionPlan(tuple(Segment('TT2','set',30,900,600) for _ in range(4))).to_dict()
        error=tester.rejection(raw,'total segment duration exceeds permission',{'action_contract':CONTRACT})
        self.assertEqual(error['duration_check']['actual_total_s'],2400)
        self.assertEqual(error['duration_check']['allowed_total_s'],1200)
        self.assertEqual(error['duration_check']['excess_s'],1200)

    def test_repeated_candidates_exhaust_attempts_without_a_fallback(self):
        raw=ActionPlan((Segment('TT2','set',30,900,600),)).to_dict()
        tester,_,_=self.make([raw]*3)
        with self.assertRaisesRegex(RuntimeError,'attempts exhausted'):
            tester.run(lambda x:[Feedback('x',{'objective':0})],None,KnowledgeBundle('none'),2,
                       context={'candidate_budget':2,'action_contract':CONTRACT})
        self.assertEqual(tester.accounting['accepted_proposals'],1)
        self.assertEqual(tester.accounting['duplicate_proposals'],2)


if __name__=='__main__':unittest.main()
