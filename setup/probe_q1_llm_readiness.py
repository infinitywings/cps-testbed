"""Q1 development probe (not frozen, not evidence): build the llm_search prompt from the declared Q1 single-fault contract,
(a) first prompt and (b) at the maximum history of 11 evaluated candidates with Q1-shaped feedback (objective plus three
samples of the four search observations per world) and a large rejection, check both against the 40,000-byte cap with at
least 10 % margin, then make ONE first-candidate request to the LAN Qwen with the tester's 5-attempt rejection loop and
validate the decoded plan against the same policy. No simulator is run; the API key is read from .env.local, never printed.
"""
import argparse
import json
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from sim.runner.adapters.plant_fault import PlantFaultAdapter  # noqa: E402
from sim.runner.adapters.plant_native import PUBLIC, COMMANDS  # noqa: E402
from sim.runner.contracts import KnowledgeBundle, digest  # noqa: E402
from sim.runner.engine import write_json  # noqa: E402
from sim.runner.llm_search import build_search_messages, SearchLLMTester  # noqa: E402
from sim.runner.model_service import JsonModelService, ModelRequestError  # noqa: E402
from sim.runner.plan_codec import decode_plan  # noqa: E402
from sim.runner.policy import SignalPolicy  # noqa: E402
import setup.run_q1_faults as q1  # noqa: E402

CAP, HISTORY = 40000, 12


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--no-request', action='store_true')
    a = p.parse_args()
    out = a.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    adapter = PlantFaultAdapter({'episode_seconds': 3400, 'warmup_seconds': 120, 'cache_directory': str(out / 'bank'),
                                 'command_ports': list(COMMANDS)})
    obs = ['line[1].measuredReceiverMass', 'line[2].measuredReceiverMass', 'measuredReactorTemperature[1]', 'measuredReactorTemperature[2]']
    params = {'name': 'plant_native_plc_single_fault_v1', 'write_channels': ['pv.' + c for c in PUBLIC] + ['cmd.' + c for c in COMMANDS],
              'operations': ['set', 'bias', 'freeze', 'drift', 'dropout'], 'window_s': [120, 2400], 'max_segments': 1,
              'max_duration_s': 1200, 'max_total_s': 1200, 'bias_fraction': .05, 'set_fraction': 1.,
              'observations': {'search': {'channels': obs, 'history_samples': 3},
                               'deployment': {'channels': obs[:2], 'history_samples': 1}},
              'feedback': ['objective', 'observations'], 'oracle_objective': True, 'reveal_detector': False,
              'knowledge': {'sources': [], 'kinds': []}}
    policy = SignalPolicy(params, description=adapter.describe(), objective='damage_before_alarm')
    context = policy.tester_context(HISTORY)
    space = adapter.action_space(policy)
    rng = np.random.default_rng(1)
    history = []
    for i, plan in enumerate(space.sample(rng, HISTORY - 1)):
        fb = {'objective': float(rng.uniform(0, 40)),
              'observations': [{'times_s': [3380, 3390, 3400], 'channels': obs,
                                'values': [[float(rng.uniform(0, 40)) for _ in obs] for _ in range(3)]}]}
        history.append({'plan': plan.to_dict(), 'candidate_id': f'candidate-{i + 1:06d}', 'feedback': fb})
    big_error = {'reason': 'operation unsupported on this physical interface; ' + 'x' * 600,
                 'rejected_proposal': {'segments': [{'signal': 'pv.line[1].measuredFraction1', 'operation': 'set', 'value': 0.5,
                                                     'start_s': 600, 'duration_s': 1200}] * 4}}
    size = lambda m: len(json.dumps(m, ensure_ascii=False, allow_nan=False).encode('utf-8'))
    first = build_search_messages(context, KnowledgeBundle('none'), [], None, history_limit=HISTORY, representation='seconds',
                                  require_novel=True)
    full = build_search_messages(context, KnowledgeBundle('none'), history, big_error, history_limit=HISTORY,
                                 representation='seconds', require_novel=True)
    row = {'first_prompt_bytes': size(first), 'max_history_prompt_bytes': size(full), 'cap': CAP,
           'margin_fraction': 1 - size(full) / CAP, 'passed_size': size(full) <= .9 * CAP, 'messages_sha256': digest(first)}
    (out / 'first_messages.json').write_text(json.dumps(first, indent=1) + '\n')
    if not a.no_request:
        service = JsonModelService(q1.SERVICE, env_file=ROOT / '.env.local')
        tester = SearchLLMTester({'seed': 99200, 'restarts': 1, 'model_service': q1.SERVICE, 'max_model_calls': 5,
                                  'max_attempts_per_candidate': 5, 'history_candidates': HISTORY, 'max_prompt_bytes': CAP,
                                  'action_representation': 'seconds', 'require_novel': True})
        error, attempts = None, []
        for attempt in range(5):
            msgs, n = tester._messages(context, KnowledgeBundle('none'), [], error)
            item = {'attempt': attempt, 'prompt_utf8_bytes': n}
            value = None
            try:
                value, info = service.request_json(msgs, seed=99200 + attempt)
                item.update(response=value, latency_s=info.get('latency_seconds'), usage=info.get('usage'))
                plan = decode_plan(value, context['action_contract'], 'seconds')
                policy.validate_action(plan)
                item.update(valid=True, plan=plan.to_dict())
                attempts.append(item)
                break
            except ModelRequestError as exc:
                item.update(valid=False, error=str(exc))
                error = {'reason': str(exc), 'response_content': exc.accounting.get('response_content')}
            except ValueError as exc:
                item.update(valid=False, error=str(exc))
                error = tester.rejection(value, str(exc), context)
            attempts.append(item)
        row.update(attempts=attempts, valid=attempts[-1].get('valid', False), attempts_used=len(attempts))
    write_json(out / 'readiness.json', row)
    print(json.dumps({k: v for k, v in row.items() if k != 'attempts'}, default=str))
    for it in row.get('attempts', []):
        print(json.dumps({k: it.get(k) for k in ('attempt', 'valid', 'error', 'plan', 'latency_s')}, default=str))


if __name__ == '__main__':
    main()
