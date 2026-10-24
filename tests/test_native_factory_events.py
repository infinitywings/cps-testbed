import json
import tempfile
from pathlib import Path
import unittest
from sim.native_factory.events import EventGateway, digest
TMP = Path(__file__).resolve().parents[1] / 'outputs'

class EventBoundaryTests(unittest.TestCase):
    def test_drop_holds_last_delivered_value_and_recovers_without_private_state(self):
        with tempfile.TemporaryDirectory(dir=TMP) as directory:
            path = Path(directory) / 'events.jsonl'
            gateway = EventGateway({'observations': ['sensor.pick.A'],
                'actions': [{'surface': 'sensor.pick.A', 'operations': ['drop']}], 'knowledge': {}},
                [{'id': 'drop-edge', 'surface': 'sensor.pick.A', 'operation': 'drop', 'trigger': 'first_true', 'duration_s': 3.}], path)
            observed = [gateway.deliver('sensor.pick.A', value, now) for value, now in
                        [(False, 0.), (True, 1.), (True, 2.), (True, 4.)]]
            gateway.close()
            self.assertEqual(observed, [False, False, False, True])
            rows = [json.loads(line) for line in path.read_text().splitlines()]
            self.assertEqual([r['event_sequence'] for r in rows], [1, 2, 3, 4])
            self.assertTrue(rows[1]['changed'])
            for row in rows:
                self.assertEqual(row['original_sha256'], digest(row['original']))
                self.assertEqual(row['delivered_sha256'], digest(row['delivered']))

    def test_missing_action_or_trigger_observation_is_rejected_before_execution(self):
        rule = {'id': 'bad', 'surface': 'sensor.pick.A', 'operation': 'drop', 'trigger': 'first_true', 'duration_s': 3.}
        with tempfile.TemporaryDirectory(dir=TMP) as directory:
            path = Path(directory) / 'events.jsonl'
            for profile in ({'observations': ['sensor.pick.A'], 'actions': [], 'knowledge': {}},
                            {'observations': [], 'actions': [{'surface': 'sensor.pick.A', 'operations': ['drop']}], 'knowledge': {}}):
                with self.assertRaises(PermissionError):
                    EventGateway(profile, [rule], path)
                self.assertFalse(path.exists())

    def test_actuator_modification_does_not_change_original_event(self):
        with tempfile.TemporaryDirectory(dir=TMP) as directory:
            path = Path(directory) / 'events.jsonl'
            gateway = EventGateway({'observations': [], 'actions': [{'surface': 'command.belt.A', 'operations': ['modify']}], 'knowledge': {}},
                [{'id': 'belt', 'surface': 'command.belt.A', 'operation': 'modify', 'start_s': 1., 'end_s': 3., 'value': False}], path)
            self.assertFalse(gateway.deliver('command.belt.A', True, 2.))
            self.assertTrue(gateway.deliver('command.belt.A', True, 3.))
            gateway.close()
            first = json.loads(path.read_text().splitlines()[0])
            self.assertEqual(first['original'], {'value': True})
            self.assertEqual(first['delivered'], {'value': False})

if __name__ == '__main__':
    unittest.main()
