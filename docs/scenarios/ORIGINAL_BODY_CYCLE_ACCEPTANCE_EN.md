# Original-body cycle: frozen commissioning acceptance

27 October 2026. These criteria precede the first full loaded export episode of
`native_robot_cycle.py`. They qualify a necessary finite increment of the full
factory. Every G0–G7 requirement, including upstream recipes, shared utilities,
CIP, actual PLC/ROS2 control, repeated campaigns/capacity and fault recovery,
remains required for the whole goal.

The candidate uses the existing finite prepared-liquid inlet, 18 original empty
bodies, six original lids, actual UR10 contacts and Q502 hardware, and contiguous
GOOD/REJECT conveyors with finite supported external storage. The first normal
episode requests two completed receiving orders, covering A and B, followed by
actual full-body export. The default 900 s simulation / 10,800 s wall bounds
censor unfinished work; they do not turn a timeout into success.

## Evidence and criteria

| Obligation | Independent acceptance |
|---|---|
| New scene admission | Complete unloaded A/B loading and GOOD/REJECT motor/contact sweep plus initial idle audit; all new decks, stands and floor included; all source bytes match the loaded producer. |
| Wet/closure prefix | Reconstruct all original wet packets, finite stocks, species/declared energy, actual mass/COM/inertia, lid ingress, compression-driven reference closure and scale claims. Existing tolerances remain unchanged. |
| Persistent custody | Admit each original body once at reset; replay all chronological transfers from declared external staging to final finite storage. No extra robot job, shortcut, body replacement or actor retirement. |
| Four robot handoffs per body | PICK→ROBOT→Q502→ROBOT→GOOD entry, with departure/arrival witnesses matched to same-frame primary body poses, contact forces and gripper state. At least 0.1 m actual lift, required ledge load and source unloading, and 0.5 s continuous stable robot receipts. |
| Actual Q502 task | A separate retained proof/history for each original body: 2.0 ± 0.15 N actual pull for at least one continuous second; lid/rim relative displacement ≤0.5 mm, body displacement ≤1 mm, continuing deck support, actual under-skirt hook geometry and safe cleanup. |
| Complete motion | Original body census throughout; source-matched URDF/FK and actual flange/tool mount; per-physics body pose/velocity residual <2 mm; no missing body rows during handled or outgoing custody; original lid remains seated through actual export. |
| Supported export | Every outgoing stage is traversed; original body's trailing edge lies beyond Y=2.55 m, fully inside and supported on the actual external dock. Front-edge passage, receiver claims and reported order counts cannot qualify export. |
| Control separation | Sequenced destination reservation/commit precedes Q departure; in-flight obligations survive readiness expiry; no entry conveyor motion while reserved or robot-obstructed. Compare these claims with separate physical custody. |
| Contacts and clock | Unintended robot/fixture contact ≤0.1 N in the complete scene; 120 Hz physics and canonical 600 Hz ticks; full primary stream horizons; render/capture adds zero physics steps. |
| Recording | Exact native PNG hashes, complete PNG chunks/CRCs, consistent resolution and capture window, increasing canonical timestamps and matching physics-step deltas. Recording provenance alone does not establish physical correctness. |

`setup/audit_robot_cycle.py` evaluates the complete original streams, with
`setup/audit_cycle_q502.py` reconstructing per-body proofs. The cycle explicitly
extends the saved-byte filling/packaging audit; its old defaults remain unchanged.
It does not fabricate shortened result files or relabel a single-body run as a
multi-body episode. `setup/audit_native_recording.py` separately checks media
bytes and clock consistency.

## Outcome interpretation and controls

Support for this engineering increment requires every scoped independent check
to pass. This does not promote a research claim or satisfy the whole goal.
A valid run with a failed physical criterion remains failed. Environment,
implementation or capture failures are inconclusive for physical feasibility and
are retained with source/error bytes; incomplete recovery remains censored.
Never revise a threshold after observing a failure without a separate documented
revision and fresh admission where affected.

Raw positive control `nominal_v9` passes the new per-body proof reader. Raw negative
control `nominal_v8` still fails under-skirt geometry. Synthetic counterexamples
reject a falling body, a still-loaded Q deck, an unreleased gripper, unsupported
or straddling export, a changed PNG, a missing capture tail and an extra physics
step hidden behind a render-only flag. These tests validate the audit's refusal
of specific counterexamples, not actual factory operation.
