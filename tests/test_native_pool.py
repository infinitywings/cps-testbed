"""Native job pool: port slots, pipelining, failure handling and end-time tokens, with fake commands (no plant)."""
import json
import socket
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from setup.run_native_pool import Pool

FAKE = [sys.executable, '-c', 'import sys,time;print(sys.argv[1:]);time.sleep(float(sys.argv[1]));sys.exit(int(sys.argv[2]))']


def fake(seconds, code=0):
    return FAKE + [str(seconds), str(code)]


def spans(summary, kind):
    t = lambda s: datetime.fromisoformat(s).timestamp()
    return [(s['job'], s['port'], t(s['start_utc']), t(s['end_utc'])) for s in summary['steps'] if s.get('kind') == kind]


class PoolTest(unittest.TestCase):
    def run_pool(self, spec, cwd=None):
        out = Path(tempfile.mkdtemp())
        return Pool(spec, out, cwd=cwd or out, poll_s=.05).run(), out

    def test_native_concurrency_bounded_and_ports_distinct(self):
        jobs = [{'name': f'j{k}', 'native': fake(1.2)} for k in range(5)]
        summary, _ = self.run_pool({'native_slots': 2, 'ports': [47101, 47102], 'jobs': jobs})
        self.assertEqual(summary['peak_concurrent_native'], 2)
        native = spans(summary, 'native')
        self.assertEqual({p for _, p, _, _ in native}, {47101, 47102})
        for a in native:  # two overlapping native steps never share a port
            for b in native:
                if a is not b and a[2] < b[3] and b[2] < a[3]:
                    self.assertNotEqual(a[1], b[1])
        self.assertTrue(all(summary['jobs_completed'].values()))

    def test_port_is_appended_to_native_command(self):
        summary, out = self.run_pool({'native_slots': 1, 'ports': [47111], 'jobs': [{'name': 'a', 'native': fake(0)}]})
        self.assertEqual(summary['steps'][0]['command'][-2:], ['--port', '47111'])
        self.assertIn("'--port', '47111'", (out / 'a_0_native.txt').read_text())

    def test_post_steps_overlap_next_native(self):
        jobs = [{'name': 'a', 'native': fake(.3), 'post': [fake(1.5)]}, {'name': 'b', 'native': fake(1.0)}]
        summary, _ = self.run_pool({'native_slots': 1, 'post_slots': 1, 'ports': [47121], 'jobs': jobs})
        post_a = next(s for s in spans(summary, 'post') if s[0] == 'a')
        native_b = next(s for s in spans(summary, 'native') if s[0] == 'b')
        self.assertLess(native_b[2], post_a[3])  # b's native run started before a's post step ended

    def test_failed_step_skips_rest_of_its_job_only(self):
        jobs = [{'name': 'bad', 'native': fake(0, 3), 'post': [fake(0)]}, {'name': 'good', 'native': fake(0), 'post': [fake(0)]}]
        summary, _ = self.run_pool({'native_slots': 2, 'ports': [47131, 47132], 'jobs': jobs})
        self.assertEqual(summary['jobs_completed'], {'bad': False, 'good': True})
        self.assertTrue(next(s for s in summary['steps'] if s['job'] == 'bad' and s['step'] == 1)['skipped'])

    def test_busy_port_is_not_used(self):
        with socket.socket() as listener:
            listener.bind(('127.0.0.1', 47141))
            listener.listen()
            summary, _ = self.run_pool({'native_slots': 2, 'ports': [47141, 47142], 'jobs': [{'name': 'a', 'native': fake(0)}]})
        self.assertEqual(summary['steps'][0]['port'], 47142)

    def test_end_token_reads_case_end(self):
        root = Path(tempfile.mkdtemp())
        (root / 'case').mkdir()
        (root / 'case' / 'result.json').write_text(json.dumps({'physical_endpoints': {'time_s': 129.94}, 'last_observed_time_s': 1.}))
        job = {'name': 'a', 'native': fake(0), 'post': [[sys.executable, '-c', 'import sys;print(sys.argv[1])', '--seconds={end:case}']]}
        summary, _ = self.run_pool({'native_slots': 1, 'ports': [47151], 'jobs': [job]}, cwd=root)
        self.assertEqual(summary['steps'][1]['command'][-1], '--seconds=130')

    def test_rejects_duplicate_names_and_short_port_list(self):
        with self.assertRaises(ValueError):
            Pool({'jobs': [{'name': 'a', 'native': []}, {'name': 'a', 'native': []}]}, Path('.'))
        with self.assertRaises(ValueError):
            Pool({'native_slots': 2, 'ports': [47161], 'jobs': []}, Path('.'))


if __name__ == '__main__':
    unittest.main()
