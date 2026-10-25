"""Evidence-overlay safeguards, using the preserved qualified native recordings."""
import copy
import json
from pathlib import Path
import tempfile
import unittest

from setup.make_native_attack_path_media import checked_frame, prepare_case, render_frame
from setup.render_native_segment import Evidence, ROOT


SUITE = ROOT / "outputs/native_video_suite_v3_20261024"


@unittest.skipUnless((SUITE / "normal/independent_native_audit.json").exists(), "Local native artifacts required")
class NativeAttackPathEvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.clean = Evidence(SUITE / "normal")
        cls.photo, cls.proof = prepare_case(SUITE / "photoeye_A_event_interception", cls.clean, "Photoeye interception")

    def test_no_future_evidence_or_capture_is_presented_as_observed(self):
        for time, expected in ((34.2, []), (35., [1, 2]), (37., [1, 2, 3]), (120., [1, 2, 3, 4]), (240.2, [1, 2, 3, 4, 5])):
            _, record = render_frame(self.photo, self.clean, self.proof, time, 1.)
            self.assertLessEqual(record["source_requested_local_s"], time)
            self.assertEqual(record["visible_milestones"], expected)

    def test_process_link_is_an_actual_step_with_false_release_permission(self):
        node = self.proof["milestones"][3]
        lines = (self.photo.run / node["file"]).read_text().splitlines()
        transaction = json.loads(lines[node["row"]-1])
        self.assertEqual(transaction["request"]["operation"], "step")
        self.assertIs(transaction["request"]["payload"]["fill_permits"]["A"], False)
        line = next(l for l in transaction["response"]["snapshot"]["lines"] if l["name"] == "A")
        self.assertEqual(line["states"]["c"], "RELEASE")

    def test_drop_event_and_matched_window_are_not_successful_recovery(self):
        self.assertEqual(self.proof["event"]["operation"], "drop")
        self.assertIs(self.proof["event"]["original"]["value"], True)
        self.assertIs(self.proof["event"]["delivered"]["value"], False)
        self.assertEqual(self.proof["counts_at_240_s"], {"clean": 2, "attack": 1})
        self.assertIsNone(self.proof["A_delivery_delay_s"])

    def test_frame_tampering_is_rejected(self):
        with tempfile.TemporaryDirectory(dir=ROOT / "outputs") as folder:
            path = Path(folder) / "altered.png"
            path.write_bytes(b"altered native image")
            with self.assertRaisesRegex(ValueError, "frame bytes changed"):
                checked_frame(str(path), "0"*64)

    def test_matched_control_mismatch_is_rejected(self):
        clean = copy.copy(self.clean)
        clean.config = {**clean.config, "plant_seed": 201}
        with self.assertRaisesRegex(ValueError, "Unmatched clean/native"):
            prepare_case(self.photo.run, clean, "mismatch")


if __name__ == "__main__":
    unittest.main()
