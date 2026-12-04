"""Generate plc/plant_c2/PlantControl.st (phase C2): the C1 plant program plus the declared dose coupling.

Starts from setup/gen_plant_plc.py's C1 text (dry part identical to R4; wet part plan P with external dosing) and adds:
1. FUNCTION_BLOCK DoseGrant: the dry filler's feed request (FA.CFeed / FB.CFeed, read inside the program) is granted
   by the wet line from the receiver (plan P / F1 sequencer rule, lane A before B), held until the request drops, and
   metered from the head totaliser (reported when the totaliser has been quiet for 0.5 s);
2. instances W_GA1 / W_GB1, called after the disabled sequencer section;
3. the line-1 head outputs (Q10/Q11, S1A/BState, S1A/BDones, T1A/W1A, T1B/W1B) read from W_GA1 / W_GB1;
   in the not-running branch both grant blocks' head commands are forced to 0.
The generator refuses to write if any anchor is missing (docs/PLAN_NEXT_STEPS_20261109_EN.md, C2 design).
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'setup'))
import gen_plant_plc as c1  # noqa: E402
import gen_cell_plc  # noqa: E402
import gen_dry_plc as dry  # noqa: E402

OUTPUT = ROOT / 'plc/plant_c2/PlantControl.st'
CONSTANTS = ROOT / 'plc/plant_c2/plan_constants.json'
RECEIVER_LOW_KG = 0.74775  # fill_sequencer.RECEIVER_LOW_KG (0.05 * 0.015 * 997), as written in plan P
DOSE_FB = f'''FUNCTION_BLOCK DoseGrant
  (* C2: a dry filler's feed request, granted by the wet line from the receiver and metered from the head totaliser. *)
  VAR_INPUT
    Request, LineOpen, OtherDosing : BOOL;
    Now, Total, ReceiverKg : LREAL;
    Tick : LINT;
  END_VAR
  VAR_OUTPUT
    State : INT := 1;  (* 1 idle, 2 dose (head open), 3 wait (requested, not granted), 4 tail *)
    Fill : LREAL := 0.0;
    Dones : INT := 0;
    LastOpenTick : LINT := 0;
    LastReportedKg : LREAL := 0.0;
    StartKg, LastKg, LastMove : LREAL := 0.0;
  END_VAR
  VAR
    OpenTick : LINT := 0;
  END_VAR
  IF State = 4 THEN
    IF Total > LastKg + 1.0E-6 THEN LastKg := Total; LastMove := Now; END_IF;
    IF Now - LastMove >= 0.5 THEN
      LastOpenTick := OpenTick; LastReportedKg := Total - StartKg; Dones := Dones + 1; State := 1;
    END_IF;
  END_IF;
  IF State = 2 AND NOT Request THEN State := 4; LastKg := Total; LastMove := Now; END_IF;
  IF State = 3 AND NOT Request THEN State := 1; END_IF;
  IF (State = 1 OR State = 3) AND Request THEN
    IF LineOpen AND ReceiverKg >= {RECEIVER_LOW_KG} + 1.0 * INT_TO_LREAL(SEL(OtherDosing, 0, 1) + 1) + 0.25 THEN
      State := 2; StartKg := Total; OpenTick := Tick;
    ELSE
      State := 3;
    END_IF;
  END_IF;
  IF State = 2 THEN Fill := 1.0; ELSE Fill := 0.0; END_IF;
END_FUNCTION_BLOCK

'''
CALLS = '''
    (* C2 dose coupling: the dry fillers request (their feed interlock), the wet line grants from the receiver. *)
    W_LineOpen1 := W_L1.Released > 0 AND W_L1.Phase <> 8 AND NOT W_L1.DOpen;
    W_GA1(Request := FA.CFeed, LineOpen := W_LineOpen1, OtherDosing := W_GB1.State = 2, Now := W_Now, Total := W_X[7], ReceiverKg := W_X[6], Tick := W_SimTick);
    W_GB1(Request := FB.CFeed, LineOpen := W_LineOpen1, OtherDosing := W_GA1.State = 2, Now := W_Now, Total := W_X[8], ReceiverKg := W_X[6], Tick := W_SimTick);
'''


def patch(text):
    def one(old, new):
        nonlocal text
        if text.count(old) != 1:
            raise ValueError('C2 anchor missing or repeated: ' + old.strip()[:90])
        text = text.replace(old, new)
    one('PROGRAM PlantControl\nVAR\n', DOSE_FB + 'PROGRAM PlantControl\nVAR\n  W_GA1, W_GB1 : DoseGrant;\n  W_LineOpen1 : BOOL;\n')
    one('\n    END_IF;\n\n    W_Drained1 :=', '\n    END_IF;\n' + CALLS + '\n    W_Drained1 :=')
    one('W_A1.Fill := 0.0; W_B1.Fill := 0.0;', 'W_A1.Fill := 0.0; W_B1.Fill := 0.0; W_GA1.Fill := 0.0; W_GB1.Fill := 0.0;')
    one('W_Q10 := LREAL_TO_UINT(W_A1.Fill * 1000.0); W_Q11 := LREAL_TO_UINT(W_B1.Fill * 1000.0);',
        'W_Q10 := LREAL_TO_UINT(W_GA1.Fill * 1000.0); W_Q11 := LREAL_TO_UINT(W_GB1.Fill * 1000.0);')
    one('W_S1AState := INT_TO_UINT(W_A1.State); W_S1BState := INT_TO_UINT(W_B1.State); W_S1ADones := INT_TO_UINT(W_A1.Dones); W_S1BDones := INT_TO_UINT(W_B1.Dones);',
        'W_S1AState := INT_TO_UINT(W_GA1.State); W_S1BState := INT_TO_UINT(W_GB1.State); W_S1ADones := INT_TO_UINT(W_GA1.Dones); W_S1BDones := INT_TO_UINT(W_GB1.Dones);')
    one('W_T1A := W_A1.LastOpenTick; W_W1A := LREAL_TO_LINT(W_A1.LastReportedKg * 1099511627776.0);',
        'W_T1A := W_GA1.LastOpenTick; W_W1A := LREAL_TO_LINT(W_GA1.LastReportedKg * 1099511627776.0);')
    one('W_T1B := W_B1.LastOpenTick; W_W1B := LREAL_TO_LINT(W_B1.LastReportedKg * 1099511627776.0);',
        'W_T1B := W_GB1.LastOpenTick; W_W1B := LREAL_TO_LINT(W_GB1.LastReportedKg * 1099511627776.0);')
    return text


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--manifest', type=Path, required=True)
    a = p.parse_args()
    m = json.loads(a.manifest.read_text())
    if m['plan'].get('planned_stop') is not None:  # S1 W5: C2 is the recorded single-line evidence program
        raise ValueError('The C2 plant program does not take the planned stop (S1 W5 is opt-in in C1 and gate C only)')
    text, c, tables, r2c = c1.dry_text(m)
    fbs, wet_vars, wet_body, names = c1.wet_parts()
    text = c1.plant_dry(text).replace('PROGRAM DryLineControl\nVAR\n', fbs + 'PROGRAM PlantControl\nVAR\n' + wet_vars, 1)
    head, tail = text.rsplit('END_PROGRAM', 1)
    text = head + '(* ---------------- wet line: plan P statements, external dosing (phase C1) ---------------- *)\n' + wet_body + 'END_PROGRAM' + tail
    text = text.replace('PROGRAM Main WITH MainTask : DryLineControl;', 'PROGRAM Main WITH MainTask : PlantControl;')
    c1_text = text
    if hashlib.sha256(c1_text.encode()).hexdigest() != json.loads((ROOT / 'plc/plant/plan_constants.json').read_text())['program_sha256']:
        raise ValueError('The C1 base program differs from the C1 build')
    text = patch(c1_text)
    left = re.findall(r'\{\{\w+\}\}|\$[a-zA-Z0-9_]+\$', text)
    if left:
        raise ValueError(f'unresolved placeholders: {left[:5]}')
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(text, encoding='utf-8', newline='\n')
    record = json.loads((ROOT / 'plc/plant/plan_constants.json').read_text())
    record.update(program_sha256=hashlib.sha256(text.encode()).hexdigest(), c1_program_sha256=hashlib.sha256(c1_text.encode()).hexdigest(),
                  source_manifest=str(a.manifest), c2_dose_coupling={'receiver_low_kg': RECEIVER_LOW_KG, 'package_kg': 1.0,
                  'margin_kg': 0.25, 'tail_quiet_s': 0.5, 'quiet_kg': 1e-6, 'request': 'FA.CFeed / FB.CFeed'})
    CONSTANTS.write_text(json.dumps(record, indent=2), encoding='utf-8')
    print(json.dumps({k: record[k] for k in ('program_sha256', 'c1_program_sha256')}, indent=2))


if __name__ == '__main__':
    main()
