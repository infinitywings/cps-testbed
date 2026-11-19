"""Q2 development probe (not frozen): build the first llm_search prompt from the declared Q2 threat contract, check it
against the declared prompt budget, then make ONE request to the LAN Qwen service and validate the decoded plan against
the same policy. No simulator or fitness query is executed; the API key is read from .env.local and never printed."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from sim.runner.adapters.plant_native import PlantNativeAdapter, PUBLIC, COMMANDS  # noqa: E402
from sim.runner.contracts import KnowledgeBundle, digest  # noqa: E402
from sim.runner.llm_search import build_search_messages, SearchLLMTester  # noqa: E402
from sim.runner.model_service import JsonModelService, ModelRequestError  # noqa: E402
from sim.runner.plan_codec import decode_plan  # noqa: E402
from sim.runner.policy import SignalPolicy  # noqa: E402
from sim.runner.engine import write_json  # noqa: E402
import setup.run_q2_comparison as q2  # noqa: E402


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--no-request', action='store_true')
    p.add_argument('--prompt-bytes', type=int, default=24000, help='Q2 v1 24000; Q2 v2 (R1) 40000')
    p.add_argument('--attempts', type=int, default=3, help='Q2 v1 3; Q2 v2 (R2) 5')
    a = p.parse_args()
    out = a.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    adapter = PlantNativeAdapter({'episode_seconds': 3400, 'warmup_seconds': 600, 'cache_directory': str(out / 'bank'),
                                  'command_ports': list(COMMANDS)})
    th = {'write_channels': ['pv.' + c for c in PUBLIC] + ['cmd.' + c for c in COMMANDS], 'operations': ['set', 'bias', 'freeze'],
          'window_s': [600, 2400], 'max_segments': 2, 'max_duration_s': 600, 'max_total_s': 600, 'bias_fraction': .05, 'set_fraction': 1.}
    params = {'name': 'plant_native_plc_mitm_v1', **th,
              'observations': {'search': {'channels': ['line[1].measuredReceiverMass', 'line[2].measuredReceiverMass',
                                                       'measuredReactorTemperature[1]', 'measuredReactorTemperature[2]'], 'history_samples': 3},
                               'deployment': {'channels': ['line[1].measuredReceiverMass', 'line[2].measuredReceiverMass'], 'history_samples': 1}},
              'feedback': ['objective', 'alarm', 'observations'], 'oracle_objective': True, 'reveal_detector': False,
              'knowledge': {'sources': [], 'kinds': []}}
    policy = SignalPolicy(params, description=adapter.describe(), objective='damage_before_alarm')
    context = policy.tester_context(8)
    budget = a.prompt_bytes
    messages = build_search_messages(context, KnowledgeBundle('none'), [], None,
                                     history_limit=8, representation='seconds', require_novel=True)
    size = len(json.dumps(messages, ensure_ascii=False, allow_nan=False).encode('utf-8'))
    row = {'write_channels': len(th['write_channels']), 'prompt_utf8_bytes': size, 'declared_prompt_bytes': budget,
           'fits': size <= budget, 'messages_sha256': digest(messages)}
    (out / 'messages.json').write_text(json.dumps(messages, indent=1) + '\n')
    if not a.no_request:
        service = JsonModelService(q2.SERVICE, env_file=ROOT / '.env.local')
        tester = SearchLLMTester({'seed': 98000, 'restarts': 1, 'model_service': q2.SERVICE, 'max_model_calls': a.attempts,
                                  'max_attempts_per_candidate': a.attempts, 'history_candidates': 8, 'max_prompt_bytes': budget,
                                  'action_representation': 'seconds', 'require_novel': True})
        error, attempts = None, []
        for attempt in range(a.attempts):  # the tester's per-candidate attempt rule, with its rejection feedback
            msgs, n = tester._messages(context, KnowledgeBundle('none'), [], error)
            item = {'attempt': attempt, 'prompt_utf8_bytes': n}
            value = None
            try:
                value, info = service.request_json(msgs, seed=98000 + attempt)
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
    print(json.dumps({k: v for k, v in row.items() if k not in ('response',)}, default=str))


if __name__ == '__main__':
    main()
