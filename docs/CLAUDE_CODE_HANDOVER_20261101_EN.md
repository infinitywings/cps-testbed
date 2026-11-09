# CPS testbed — handover to Claude Code

**Checkpoint: 1 November 2026, America/New_York.** Prepared from the current
working trees, RKA mission, Codex Goal and the actual local demo API. This is a
continuation of the existing project, not a request to rebuild it from scratch.

## 1. Read this first

The research objective is a **physically plausible, causally connected whole
factory**. A useful presentation app now exists, but it does not complete that
research objective. Keep three evidence scopes distinct:

| Scope | What is established | What it does not establish |
|---|---|---|
| Native prepared-inlet commissioning | Two original bodies/lids complete fill, closure, weighing, UR10/Q502 handling and supported GOOD export at 502.8 simulated seconds | Complete upstream production, sustained factory capacity, full fault recovery or external PLC/ROS2 control |
| New finite-source/native wet backend | Source control passes 20 s; preparation idle equivalence passes; connected source-to-line has a qualified 2.5 s prefix | A completed active line, thermal/recipe campaign or complete whole-factory loop |
| CPS Observatory live web demo | Online operations reach the actual legacy OpenModelica factory model and return real state through a private relay | Live Isaac Sim robot integration, the newer wet/native chain, or whole-factory qualification |

The PI's repeated priorities are physical continuity, justified process roles,
adequate complexity, replaceable modules, independent configurable attacker
**observations / actions / knowledge**, fair budgets, retained failures, and
English reports/demos. Internal products must never appear by spawning replacement
actors, reconstructing identities or resetting poses to manufacture a handoff.
Attack demonstrations eventually need the intervention surface and its causal
propagation path, not only an alarm or a final damage number.

**Defer new detector training and Random/GA/Qwen comparisons until the new whole
testbed passes its G0–G7 gates.** Earlier benchmark results remain historical,
backend-specific evidence.

## 2. First-session checklist

1. Work in `C:/Users/missi/OneDrive/Desktop/workspace/CPS`.
2. Read this file, `CLAUDE.md`, `README.md`, and
   `docs/GOAL_TESTBED_CLOSED_LOOP_V1_EN.md`.
3. Inspect both Git repositories and preserve all uncommitted work below.
4. Connect the local **RKA stdio MCP** and read the exact project/mission below.
   Do not infer an active project or create a replacement project.
5. Check actual services/jobs before starting anything. A connected web relay
   is not proof that the physics process is still running.
6. Review the latest numerical diagnostic evidence before choosing the next
   bounded research experiment. Presentation work interrupted that diagnosis;
   it did not resolve the coupled wet-backend startup problem.

Do not reinstall working runtimes, launch a large experiment matrix, restart all
WSL distributions, or clean/reset the working tree as an onboarding step.

## 3. Tools and MCPs Claude Code needs

Codex tools and plugin names mentioned in old conversation history are **not
automatically available to Claude Code**. Discover your actual tool inventory.
Most project work needs filesystem/shell access plus RKA; it does not need a
large collection of GUI or simulator MCP servers.

### Required: local RKA MCP

Verified on this machine:

- MCP executable: `C:/Users/missi/Code/rka-runtime/bin/rka.exe`
- Transport/arguments: **stdio**, `mcp`
- Service URL: `http://127.0.0.1:9712`
- Existing RKA source checkout: `C:/Users/missi/Code/rka-core`
- The Codex RKA connection was successfully queried during this handover.

At this checkpoint the repository `.mcp.json` contains **Blender only**. The
inspected Windows Claude configuration had no RKA MCP entry. Claude's actual
session/tool inventory is the final authority; it may use another configuration
scope. `claude` was not on this PowerShell process's PATH, which does not prove
it is absent from the user's own terminal or WSL environment.

Merge the `rka` entry from `docs/claude-code.mcp.example.json` into the relevant
Claude Code project MCP configuration, preserving the existing `blender` entry.
Enable/trust the project server through Claude Code's normal MCP workflow and
verify that RKA tools appear. No credential is included in the example. Reuse
the existing local RKA authentication rather than pasting tokens into prompts.
Do not replace this with the old ChatGPT Web Connector or the former LAN RKA.

The example also includes the currently observed Blender entry so it is not
lost during setup. It is an example, not an instruction to overwrite a later
configuration containing additional servers. No MCP configuration was changed
by this handover.

These paths/configuration target **Windows-host Claude Code**. If Claude Code
runs inside WSL, use `/mnt/c/Users/missi/OneDrive/Desktop/workspace/CPS` for the
workspace and verify Windows interop, environment propagation, authentication
and access to the Windows RKA loopback separately. A Windows stdio executable
path is not a drop-in Linux MCP configuration. Do not change global networking
or install Claude into the isolated physics distro merely to force it to work.

Expected tool functions are `rka_describe`, `rka_query`, `rka_execute`,
`rka_list_skills`, and `rka_read_skill`; generated MCP namespace prefixes may
differ. Use `rka_describe` before an unfamiliar operation. Load the server's
`executor` skill for implementation/evidence work and `brain` when recording a
research decision. These reads are available through `rka_read_skill`; a Codex
plugin installation is not required to read the RKA server's own skills.

Example initial reads, using the tool names exposed in your session:

```python
rka_read_skill(name="executor")
rka_query(args={"operation": "status",
                "project_id": "prj_01M5315F5HGSWTYBAS18P17E7C"})
rka_query(args={"operation": "mission",
                "project_id": "prj_01M5315F5HGSWTYBAS18P17E7C",
                "id": "mis_01M5XGBV9AJH7JVK43CM7YFPW8"})
rka_query(args={"operation": "context",
                "project_id": "prj_01M5315F5HGSWTYBAS18P17E7C",
                "query": "native Jacobian diagnostic nominal floor online live handover"})
```

If the MCP is unavailable, first check this executable and the existing service.
Do not start another RKA database/server on a guessed port. Local files/evidence
still allow useful inspection; explicitly record pending RKA writes and reconnect
before claiming knowledge-base synchronization.

### Task-dependent / optional integrations

| Tool | Needed for | Existing entry or fallback |
|---|---|---|
| Shell + filesystem | Code, scripts, audit readers, service inspection | Core requirement; use explicit runtime paths below |
| Git/Git Credential Manager | Root research repository and separate Site source | Git CLI is sufficient; GitHub MCP is optional |
| OpenModelica | New wet physics and existing FMU demo | WSL CLI/runtime; no OpenModelica MCP is required |
| Isaac Sim + ROS2 | Actual robot/contact/transport experiments | Existing isolated Pixi runtime and project scripts; no Isaac MCP is required |
| Blender MCP | Optional interactive scene inspection | Existing `.mcp.json`; deterministic builds/renders usually use headless Blender CLI |
| PLC-Lab skill/MQTT | Historical PLC-Lab station tasks only | `.claude/skills/plclab3d/SKILL.md`; not a prerequisite for all current CPS work |
| Browser automation | Verify the private live page and capture actual screenshots | Use a browser tool genuinely available in Claude Code; Codex `cua_repl` is not inherited |
| Sites publishing | Change hosted Worker, D1 schema, secrets or deployment | Requires a supported Sites connector/publishing capability; see below |
| Slide editing | Edit the cloud presentation | Requires a compatible connected presentation tool; local notes do not grant tool access |

Blender's existing MCP command is
`C:/Users/missi/AppData/Local/Microsoft/WinGet/Links/uvx.exe mcp-for-blender`, with
`BLENDER_MCP_DISABLE_TELEMETRY=1`. It also requires the Blender-side add-on/server
when used interactively. Prefer the already scripted scene builders for repeatable
work. Do not make an unavailable GUI MCP a blocker for numerical/code work.

The old PLC-Lab trial dates were 29–30 October; their current license status was
not revalidated. Current architecture is OpenModelica + Isaac Sim + replaceable
open-source PLC/control + ROS2. Do not reintroduce a PLC-Lab/Factory I/O dependency
or treat an Isaac Lab kit-less task as the native Isaac Sim factory.

### Verified runtime paths

| Purpose | Runtime / location |
|---|---|
| Windows scientific scripts and demo server | `C:/cps-envs/gdn/Scripts/python.exe` |
| Native OpenModelica compiler/solver | WSL distro `CPS-OpenModelica-1.27.1`; `/opt/cps-modelica/venv/bin/python` |
| Native OPC UA qualification client | Same distro; `/opt/cps-modelica/opcua-client-2.1.0/bin/python` |
| Pinned Modelica environment | `configs/modelica/runtime.json`; OMC 1.27.1, MSL 4.1.0; Buildings 14 profiles are pinned in the new wet backend |
| Robot runtime | `C:/cps-envs/robot-platform/tools/pixi.exe`, with `C:/cps-envs/robot-platform/pixi.toml` and its lockfile |
| Robot entry points | `setup/run_robotcell.py`, `sim/materialflow/native_robot_cycle.py`; read the matching report/gates first |
| Node.js | `C:/Users/missi/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node.exe` (24.22.1 used for the Site build) |
| Git | `C:/Users/missi/.cache/codex-runtimes/codex-primary-runtime/dependencies/native/git/cmd/git.exe` |
| Blender | `C:/Users/missi/AppData/Local/Programs/Blender/Blender 5.2/blender.exe` |

These are existing local binaries and can be called from Claude Code's shell;
their locations under `.codex` do not imply that Claude has Codex's MCP tools.
Do not replace them with an incompatible global Node/Python. In particular, the
initial Site dependency install inherited Node 20.2 and failed; prepending the
bundled Node directory fixed it. Avoid global PATH/configuration edits.

Example WSL command shape from the Windows workspace:

```powershell
wsl -d CPS-OpenModelica-1.27.1 `
  --cd /mnt/c/Users/missi/OneDrive/Desktop/workspace/CPS -- `
  /opt/cps-modelica/venv/bin/python -m <reviewed.module> <reviewed-arguments>
```

The robot runtime provides ROS2 Jazzy/Zenoh and actual Isaac Sim integration.
Run only one native Isaac/controller instance at a time. Identify live owners,
listeners and parent/child relationships first; never kill every Python/WSL
process. A Windows venv launcher and its base-Python child may both appear for
one service. Historical PIDs and Codex execution-cell IDs are not live handles.

## 4. Repositories and unfinished local changes

### Main research repository

- Path: `C:/Users/missi/OneDrive/Desktop/workspace/CPS`
- Private GitHub: `https://github.com/infinitywings/cps-testbed`
- Current branch: **`codex/native-factory-loop`**
- HEAD: **`337264feebb706565e1562923beb0ace7e33ffaa`**
- Local `main` is older (`3c1de6c`); the last fetched `origin/main` and
  `origin/codex/native-factory-loop` are `337264f`. These are local ref observations,
  not a fresh remote fetch. Do not switch to local `main` assuming it is current.

Existing changes before this handover:

```text
M  setup/build_native_input_bridge.py
M  sim/processnet/native_input_bridge.c
M  sim/processnet/native_io.py
?? setup/analyze_native_jacobians.py
?? setup/probe_native_jacobians.py
?? docs/evidence/live-web-demo-20261029/
?? sites/
```

The three modified files and two untracked Python scripts contain unfinished
Jacobian diagnostics and an opt-in numerical candidate. Inspect their diff and
frozen run-source copies. Do not discard, silently promote, or mix them into an
unrelated commit. This handover adds its own documentation files on top.

### Separate Site repository

- Path: `sites/cps-observatory/` — **an independent nested Git repository**.
- HEAD: **`d83fc3f0a4ad83c9fa72bd359de2ee5d5a915005`**, clean at inspection.
- It is backed by the Sites source repository, not the research GitHub remote.
- Do not accidentally add it to the root repository as an unconfigured gitlink,
  flatten its `.git`, or assume a root commit backs up its files/history.

Use `git -C sites/cps-observatory ...` for Site source. Keep credentials, runtime
logs, DPAPI blobs, dependency trees and generated outputs out of commits.

## 5. Code map and authority boundaries

| Component | Main locations | Role / current caveat |
|---|---|---|
| New finite wet process | `models/materialflow/`, `sim/materialflow/` | Current whole-material-chain work; source/line startup qualification is incomplete |
| Native process clock/IO | `sim/processnet/native_io.py`, `native_clock.py`, `native_runtime.py`, `native_input_bridge.c` | One native process owner, typed input application and observed receipts; strict qualification owner is not a finished attacker runtime |
| New wet contracts | `configs/design/wet_native_*`, `sim/materialflow/source_channels.py`, `line_channels.py` | Frozen names/types, command/observation roles, input consumption and clock semantics |
| Native dry/robot chain | `sim/materialflow/native_*`, receiving/handling observers | Actual same-body/lid movement, contacts and independently reconstructed custody |
| Legacy factory physics | `sim/processnet/factory.py`, `plant.py`, `concentration.py` | Existing OpenModelica factory backend; used by the live web demo at its own scope |
| Earlier recipe/CIP components | `sim/batchline/`, `sim/plantwide/` | Low-order recipe inventories, finite utilities/cleaning and event-service handling; stage-specific evidence |
| Control/protocol prototypes | `sim/robotcell/`, `sim/native_factory/`, `plc/`, `external/openplc-runtime`, `external/strucpp` | Separate native/ROS2/PLC work; loading an extension does not prove the new chain is externally controlled |
| Benchmark runner | `sim/runner/`, `sim/bench/`, `sim/detectors/` | Random/GA/Qwen and GDN/MinMax already exist for earlier scopes; do not claim them qualified on the new whole factory |
| Evaluation | Audit scripts in `setup/`; observers in `sim/materialflow/` | Reconstruct balances, identities, support/contact, clock and failures independently; must not issue corrective control |
| Web presentation | `sites/cps-observatory/` | Actual legacy-process telemetry and bounded operator commands via private relay; native robot footage remains recorded |

Keep physical plant, sensors, controller, protection, transport, attacker and
evaluator separate. Attacker knowledge is not the same as sensor access or action
authority. Event interception must distinguish intended commands, delivered
commands, forged receipts and independent physical witnesses; a strict validation
mismatch is not automatically a physical attack failure.

## 6. Research checkpoint and numerical work in progress

Read `docs/scenarios/WET_NATIVE_LINE_CONTROL_20261029_EN.md` and the source/input/
transport reports linked from `README.md`. Important established scopes:

- Water and traced-stock native input profiles each complete 20 s, actual input
  consumption, independent balances and all 201 reference times.
- Preparation hardware/controller separation retains 1,927 parameters and 120
  states and passes the original 20 s idle-equivalence check.
- Single/dual source-line wrappers compile with 200/320 states; dual is build-only.
- The connected baseline has 26 accepted rows through **2.5 s**, with actual
  water charging and independent same-run ledger/readback. Full 20 s endpoints
  remain unknown; the matching reference also does not finish its full horizon.
- The namespace initialization race is fixed in its tested scope. It does not
  explain away the remaining coupled startup/integration problem.
- The last scoped Linux numerical/interface check set passed 69 tests. This is
  a historical verification result, not a claim that all current uncommitted
  source has been fully requalified.

### Latest diagnostic delta after the published main commit

Evidence root: `outputs/wet_native_jacobian_20261029/`.

| Case | Recorded result |
|---|---|
| `bridge_probe_v1`, `passive_probe_v1` | Three actual unshifted numerical Jacobians and first 1000 original ODE callbacks; boundary 0.1 s reached in 11.726 s wall time |
| `matrix_analysis_v1/readback.json` | Capture/fingerprint checks pass; adjacent scaled matrix differences about 0.436 and 0.509 despite tiny recorded state changes |
| `rhs_context_analysis_v1/readback.json` | 8 repeated recorded keys, 6 unequal derivative returns; peak difference 0.0012000073 at a pressure-state derivative |
| `bridge_floor_v1`, `floor_probe_v1` | Retained failed compile/rejected run; no physical pass |
| `bridge_floor_v2`, `floor_probe_v2` | `_GNU_SOURCE` repair compiles; opt-in nominal-floor candidate reaches 0.1 s in 12.515 s |
| `floor_matrix_analysis_v2/readback.json` | Matrix differences about 0.440 and 0.514 remain; this does not establish a numerical repair |

The passive hook captures `df/dy` before the native caller subtracts `cj I`,
using typed DASSL callbacks and the actual lifecycle. Fingerprints show the
observer did not add state writes or model evaluations. These records include
internal trial points and unfrozen solver context. Computed weakly damped
complex pairs are **not validated physical poles**, and observed repeat variation
is not proof of a unique root cause or universal nondeterminism.

The opt-in `jacobian_nominal_floor` candidate follows a pinned upstream
OpenModelica step-selection rule (`6e59e6f0833db173c2f55717ce9ebbb568ee3618`).
It modifies only a local shadow weight for numerical differencing; actual
DASSL tolerances/weights and physical settings are not changed. It is **off by
default and unpromoted**. Its 0.1 s diagnostic is not complete line admission.
Inspect the actual source/manifest and negative result before extending it.

Earlier FMI/CVODE, Radau/DAE, bypass-preopening and private-OpenBLAS attempts are
retained. They are not a solved startup problem. Do not launch another blind
solver/physics-reduction grid or a long 900 s retry without new evidence.

### Recommended next research sequence

1. Reconcile the dirty diagnostic source with its frozen probes/readers and RKA
   preregistrations. Preserve an explicit source snapshot before editing it.
2. Explain what the matrix/context evidence supports and what remains ambiguous.
   Select one bounded, hypothesis-driven numerical investigation, rather than
   treating the nominal-floor candidate as a fix. No new native BDF2 campaign
   was preregistered/launched by the last diagnostic checkpoint.
3. If a candidate is justified, compare it with the exact baseline and complete
   the source-to-line 20 s input/reference gate at unchanged physical bounds.
   Frozen limits include mass 1e-5 kg, tracer 1e-10 kg, declared energy 5 J,
   pressure 5 Pa and flow 1e-4 kg/s. Preserve unsuccessful and censored endpoints.
4. Then qualify active charge/mix/transfer/heat/hold/cool/release, thermal utility
   and CIP coupling, repeated production and trace-aware native filling.
5. Integrate the new process with the existing same-body/lid native chain,
   external control/protection and a causal clock; complete sustained campaigns,
   capacity, propagation and recovery before detector/search comparisons.

There is no permission to shrink the goal to an isolated source, a web demo or
two exports. Proposed 1 kg packages, 40/50 kg/h demand and a separate R3 filler
were unqualified candidates, not fixed success requirements.

## 7. Web app and current operational state

- Private URL: `https://cps-observatory-2026.ceronfu.chatgpt.site`
- Local API/UI: `http://127.0.0.1:8765`
- Site ID: `appgprj_6ae3906e6604819192a7082bf5979af5`
- Current published version receipt:
  `docs/evidence/live-web-demo-20261029/online_publication.json`
- Site README and reusable tests: `sites/cps-observatory/README.md`,
  `verify_relay.mjs`, `verify_delivery.py`, `verify_live.py`,
  `capture_online_status.py`.

Architecture: actual legacy FMU owner in WSL → loopback Python server → outbound
authenticated agent → private Sites/Vinext/D1 state/command relay → browser.
The Site never substitutes replay/random telemetry. Browser actions are bounded
operator requests, not arbitrary state writes. An acceptance receipt is distinct
from the subsequent physical response.

Commands have expected episode IDs, request IDs, leases and 30 s expiry. Local
deduplication prevents duplicate stepping after an uncertain acknowledgement.
The cloud rejects new operations after 6 s without a bridge heartbeat. Stopping
the agent does not alter physical state. The existing owner-private audience
must be preserved.

**Actual handover inspection:** at `2026-11-02T00:17:11Z` the local API reports
`status=complete`, `settings.running=false`, run `20261029_150220_3c45ad`,
frame 1923, `sim_s=4802.0`, no runtime error. The relay still reports connected
and is publishing this terminal state. Neither live native robot connection nor
whole-testbed qualification is asserted. This is a terminal demo episode, not
active physics and not a newly audited whole-factory campaign.

Known small demo issues, **not repaired during this handover**:

- The documented 4800 s cap can overshoot to 4802 s because the last step batch
  is not clipped to the remaining horizon. Keep the original episode unchanged.
- `Start-LiveDemo.ps1` reuses any responding server with a run ID, including a
  terminal episode. Starting it alone will not reset this completed run.
- Service health/agent timestamps must be interpreted with episode status;
  `connected` alone is not physical liveness.

If a fresh demo is requested, identify the owned service, gracefully stop it and
start a new episode; preserve the old one. Never silently reset an active or
terminal experiment. Normal launch from the Site directory:

```powershell
& ./Start-OnlineDemo.ps1
# Local only: & ./Start-LiveDemo.ps1
# Disconnect remote access only: & ./Stop-OnlineBridge.ps1
# Gracefully save/stop the local service: & ./Stop-LiveDemo.ps1
```

`runtime/online.dpapi` is encrypted for the current Windows user. Do not print,
commit, upload or decrypt it into a report. `CPS_BRIDGE_KEY` is a hosted secret.
Reuse existing setup; if service authentication expires, refresh through the
supported Site capability. Do not expose a public port or relax Site access.

### Sites tools are a separate capability

Claude Code does not inherit `mcp__codex_apps__sites_*`, Codex `open_in_codex`,
Artifact Session or `get_goal`/`update_goal` just because their files exist locally.
Local code/build/test work can continue without them. Publishing/secrets/D1
deployment needs a supported authenticated Sites connector. Do not substitute
an invented Cloudflare account, stale short-lived Git credential or an unrelated
GitHub remote. Native recordings remain byte-identical under `public/assets/`;
the README's one remaining `dist/assets/` reference is historical after migration.

The real-model HTTP verification scripts require a fresh, nonterminal demo
episode and intentionally operate it. They are not read-only service health
checks. `verify_relay.mjs` instead exercises the relay handler against in-memory
SQLite and does not advance the physical runtime.

Official local Sites workflow/skills (if needed for the supported publishing
capability):
`C:/Users/missi/.codex/plugins/cache/openai-curated-remote/sites/1.1.2/`.
Read its skill before publishing; keep the same Site ID, source repository and
private audience. Local builds can use the existing npm/Vinext scripts with
the correct Node runtime. Avoid dependency reinstalls when the lockfile is unchanged.

## 8. RKA, goal state and authoritative references

- **Project:** `prj_01M5315F5HGSWTYBAS18P17E7C`
- **Mission:** `mis_01M5XGBV9AJH7JVK43CM7YFPW8`
- **Phase:** `G0-G3-whole-material-control-realization`
- **Scope decision:** `dec_01M64AEM4ZKNSDYMDKHKYEDXG4`

RKA currently reports the mission **active**, first four tasks in progress and
last four pending. All G0–G7 remain nonterminal. The Codex application Goal is
currently **paused**. These are different records; RKA's older text saying the
application goal is active is stale. This handover did not resume or complete it.
Claude Code should carry forward the acceptance contract in the goal file and
RKA mission, rather than depend on a Codex-only Goal widget.

The top-level RKA summary/context still emphasizes the 29 October main-repository
checkpoint. Read the later journal evidence as well:

| Journal / source | Purpose |
|---|---|
| `jrn_01M64BSENB5MD9YKV7FYFB77VY` | Passive actual-Jacobian preregistration |
| `jrn_01M64C8472H9F45EHFP3QM5WPG` | Opt-in nominal-floor diagnostic preregistration |
| `jrn_01M64H2BTNK95BNG0TYAJCS13A` | PI request and actual online-control/relay verification |
| `jrn_01M64H5YP57Q193AYNB7GNSEPR` | Final private live Site deployment and scope |
| `src_01M64APXKYHWDENJKT47N2K630` | Hash-verified main-repository checkpoint raw archive, all three parts required |
| `src_01M64BBX5MH5WN9RZ0JR32HJBA` | Published research Git history archive |

The old remote project `prj_01KPVB7NHJ0N33C024TD0E6CZ6` and LAN RKA at
`192.168.86.26` were abandoned for this continuation. Do not ingest into them.
Every project-scoped RKA call must name the exact current project ID. Use
`record_note`/decision provenance and stable request IDs; a successful demo or
handover is not grounds to complete the research mission.

Other important local references:

- `docs/scenarios/CURRENT_DESIGN_AND_MEDIA_EN.md`
- `docs/scenarios/NATIVE_AB_CYCLE_QUALIFICATION_EN.md`
- `docs/scenarios/ROBOT_SETTLING_DIAGNOSIS_EN.md`
- `docs/scenarios/WET_NATIVE_LINE_CONTROL_20261029_EN.md`
- `docs/scenarios/WET_NATIVE_INPUTS_20261029_EN.md`
- `docs/scenarios/WET_NATIVE_TRANSPORT_20261029_EN.md`
- `configs/design/material_chain_v2.json`
- `configs/design/wet_production_realization_v1.json`
- `docs/evidence/live-web-demo-20261029/`

The seven-slide English overview is a cloud artifact, Page
`page_8da06b8a029081918c716a7028183308`, titled **CPS Testbed — System Overview &
Demo**. It contains conceptual editable diagrams and native images, not a claim
of full physical qualification. It is not a local PPTX; Claude needs a compatible
connected presentation tool to edit that cloud artifact.

## 9. Experiment and reporting discipline

- Freeze the hypothesis, source/config identities, budgets and acceptance bounds
  before a new qualification run. Use fresh output directories.
- Preserve original failed/partial runs, null effects, censored recovery and raw
  records. Do not repair an incomplete native CSV row or relabel solver failure
  as an attack with no physical effect.
- Reconstruct mass/tracer/declared energy, dry-part custody, support/contact and
  timing independently. Declare energy exclusions and numerical/property domains.
- The tested strict IO owner is a qualification tool. Do not expose its private
  audit namespace to an attacker or let the evaluator issue corrective actions.
- Do not replace installed Modelica libraries or global WSL/network settings.
  Use the isolated distro and explicit opt-in numerical variants.
- Use actual native frames for evidence; clearly label diagrams, recorded video
  and live telemetry. No new attack-effect video was produced by the web demo.
- Q502's native proof is a contact/lid-retention test, not a seal/leak or sterility
  test. No full fluid CFD, liquid sloshing or empirical plant calibration is claimed.
- Preserve separate service/native/version scopes. Large `outputs/` data are
  intentionally excluded from Git; use existing RKA verified-archive workflows
  when needed rather than assuming a Git commit backs them up.
- The original Qwen endpoint/model, if later required, is
  `http://192.168.86.250:8000/v1` /
  `Qwen3.8-Flash-Next-oQ4e-mtp`. Availability was not rechecked for this handover;
  credentials stay in existing local setup. It is not needed for the current
  physical qualification. Never unload the shared LAN model.
- When literature/novelty analysis resumes, read the original full texts and
  artifacts rather than judging novelty from abstracts. Keep the broad modular
  benchmark goal; prior work can be reused rather than forcing an artificial
  scope reduction. Start with the project's existing literature reports and `docs/lit/`.

The PI has already authorized RKA work and the existing private GitHub/Sites
destinations. Preserve those scopes; do not repeatedly seek permission for
ordinary reversible engineering already covered by the task. Ask only for a
genuinely missing decision or an action beyond the established authorization.
No new experiment, deployment or service restart was performed to write this
handover. Use `docs/CLAUDE_CODE_START_PROMPT.txt` as the initial Claude prompt.
