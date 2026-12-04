# Wet-line design drawing set (CPS-WL-DWG)

Current revision: **rev B** (3 December 2026), for the G0 review package
([#9](https://github.com/infinitywings/plantarena/issues/9)). Rev A
(2 November 2026) is kept unchanged beside it.

| Revision | PDF | Sheet previews | Manifest |
|---|---|---|---|
| B | [`CPS-WL-DWG_revB.pdf`](CPS-WL-DWG_revB.pdf) | `CPS-WL-DWG_revB_sheet01.png` … `sheet09.png` | [`CPS-WL-DWG_revB.manifest.json`](CPS-WL-DWG_revB.manifest.json) |
| A | [`CPS-WL-DWG_revA.pdf`](CPS-WL-DWG_revA.pdf) | `CPS-WL-DWG_sheet01.png` … `sheet09.png` | [`CPS-WL-DWG_revA.manifest.json`](CPS-WL-DWG_revA.manifest.json) |

Each revision is nine A3 sheets. The PNG files are previews of the same sheets.
Items that changed in rev B carry a red triangle marked B.

## Rev B sheets

| Sheet | Content |
|---|---|
| 01 | Index, status legend, basis, model build and source identities |
| 02 | Whole-testbed block flow diagram and status: two wet lines with HF1/HF2, coupled dry chain to the boundary sink, Q502 scrap tray and drop tray |
| 03 | P&ID of line[1] (line[2] is identical): supplies, mix1/mix2 with HF1 and HF2, reactor, buffer, receiver, filling heads A/B, CIP drain |
| 04 | P&ID: hot/cold utility skids and the jacket branches to the reactors of both lines |
| 05 | General arrangement of both lines: plan and elevation at 1:30 |
| 06 | Equipment and piping schedule (both lines, isolating valve, filling heads) |
| 07 | Control I/O list, instruments, interlock matrix I-1 to I-11 and controller set points |
| 08 | Control and simulation architecture |
| 09 | Dry cell plan at 1:40: lanes A/B, UR10, Q502, scrap and drop trays, outbound routes, export plane and boundary sink |

## Changes from rev A to rev B

| # | Change | Sheets | Source |
|---|---|---|---|
| 1 | Plant changed from one line (`geometry_production_single.json`) to two (`CPSWetHFix.DualFillingLineInputSLT`, `nLines=2`); line[2] equals line[1] in every geometry and valve parameter, which the generator asserts | 01–07 | `models/wetplant/geometry_hfix_dual.json`; build `outputs/rq_hfix_20261130/dual_build_v1` (manifest and init XML) |
| 2 | HF1: mix-low switch reads the mean of the mix1 and mix2 levels, latched below 0.015 m and released above 0.040 m; it closes the transfer to the reactor (I-4) | 03, 07 | `models/materialflow/CPSNativeLine.mo` (`mixLowHysteresis`); flag set in `CPSWetHFix.mo`; gate: `docs/scenarios/WET_HFIX_DECLARATION_20261130_EN.md` |
| 3 | HF2: isolating valve XV-5i (`recirculationIsolation`, τ 0.05 s, check valve, leakage opening 0.001) in the circulation line to mix2, on the recirculation command | 03, 06, 07 | `models/materialflow/CPSWetProduction.mo` (`IsolatingValve recirculationIsolation`); parameters from the init XML |
| 4 | HF2: inlet-high latch above 0.85 m in either mix tank, released when both are below 0.80 m; it closes both inlets and recirculation (I-1) | 03, 07 | `CPSNativeLine.mo` (`inletHighHysteresis`); flag set in `CPSWetHFix.mo` |
| 5 | Filling heads A/B (`fillA`, `fillB`; 0.02 kg/s nominal, 0.6 m drop, check valve) from the receiver, with the receiver-low stop I-11 | 02, 03, 06, 07 | `models/materialflow/CPSWetThermal.mo` (`FillingLine`) |
| 6 | Utility jacket branches drawn to both reactors | 04 | `CPSWetThermal.mo`; `sim/materialflow/line_channels.py` (`UTILITY_FIELDS`) |
| 7 | I/O list rebuilt from the dual-line contract (28 commands, 388 read channels, 18 public channels) | 07 | `sim/materialflow/line_channels.py` (`thermal_line_spec(2, cip=True, filling=True, steady_local='SLT-HFIX')`) |
| 8 | Packaging is now the coupled dry chain, not "legacy, not coupled": fill → cap → weigh → accumulate → pick → Q502 → UR10 → outbound dock (1 export receiver + 4 storage zones of 0.6 m per route) → boundary sink | 02, 08, 09 | `configs/design/material_chain_v2.json`, `robot_transfer_v2.json`, `q502_retention_v9.json`, `outbound_receiving_v4.json`, `robot_unloading_v3.json`; `sim/materialflow/receiving.py` |
| 9 | Q502 scrap tray (3 lids) and drop tray under the pick → Q502 corridor added | 02, 09 | `configs/design/q502_retention_v9.json`, `drop_recovery_v2.json` |
| 10 | Gripper, hold lock, capping, package and commissioning stock tabulated | 09 | `configs/design/body_gripper_v4.json`, `grip_hold_lock_v2.json`, `capping_commissioning_v3.json`, `reference_package_v3.json`, `robot_packaging_commissioning_v3.json`, `robot_packaging_native_line_dual_v1.json` |
| 11 | Status colours updated to 3 December 2026 (HF0–HF2, RQ-HFIX, S0-1N, S0-2N, S0-6P, Gate C) | 01, 02, 08 | `ROADMAP.md`; `docs/scenarios/WET_HFIX_REQUALIFY_20261130_EN.md`, `S0_1_BOUNDARY_SINK_20261201_EN.md`, `S0_2_FILLED_GRIP_20261203_EN.md`, `S0_6_PLC_RECONCILIATION_20261203_EN.md` |
| 12 | General arrangement redrawn for two lines at 1:30 (rev A: one line at 1:25) | 05 | `outputs/wetplant_visual_20261203/build_hfix_dual_v1/layout.json` from `models/wetplant/build.py` |

The generator checks the model text it depends on: 24 snippets from the
`.mo` files must be present verbatim. If the model changes, the generator stops
rather than drawing stale values. It also checks that the hashes of all 15 model
sources in the build manifest match the repository.

## How the sheets are made

Every sheet is generated by
[`setup/make_design_drawings.py`](../../setup/make_design_drawings.py). Its
inputs are:
- the geometry read from the compiled model;
- the 3D layout produced from that geometry by `models/wetplant/build.py`;
- the I/O contract (`sim/materialflow/line_channels.py`);
- the controller constants (`sim/materialflow/recipe_plc.py`).

Rev B additionally reads the model build manifest, the init XML, the `.mo`
sources and the dry-cell design configurations listed above. The manifest
records the hash of every input. The layout file and the model build live in
the ignored `outputs/` tree; to reproduce them, run the Blender build and the
model build on the same sources.

matplotlib is not in the project `.venv`. Both revisions were made with the
`C:\cps-envs\gdn` environment (Python 3.12, matplotlib 3.11.2).

```bash
# rev B
C:/cps-envs/gdn/Scripts/python.exe setup/make_design_drawings.py --rev B \
  --geometry models/wetplant/geometry_hfix_dual.json \
  --layout outputs/wetplant_visual_20261203/build_hfix_dual_v1/layout.json \
  --output docs/drawings --date 2026-12-03
# rev A
C:/cps-envs/gdn/Scripts/python.exe setup/make_design_drawings.py --rev A \
  --geometry models/wetplant/geometry_production_single.json \
  --layout outputs/wetplant_visual_20261102/build_production_single_v1/layout.json \
  --output docs/drawings --date 2026-11-02
```

The rev B output is deterministic: the PDF carries no creation date, and two
runs give byte-identical PDF and PNG files. Rerunning rev A reproduces sheets
02–09 byte for byte. Sheet 01 differs only because it prints the generator
hash. Do not regenerate rev A in place.

## Limitations

- The P&ID sheets are schematic. Sheets 05 and 09 are to scale.
- Values are model parameters. They are not vendor data or as-built data.
- Supports, platforms and access are not designed.
- Rev B draws the H-fix wet plant and the dry chain as one process. No run has
  coupled them yet. RQ-HFIX qualified the wet lines on their own. S0-1N and
  S0-2N ran the dry chain on finite prepared fluid under Python cell control.
  Wet-to-dry coupling has run only in Gate C, on the SLM-2b plant, before
  HF1/HF2 and without the boundary sink and drop tray. Sheets 02 and 09 state
  this.
- The wet layout (sheet 05) and the dry cell (sheet 09) use different frames.
  The wet heights are a display choice; the dry cell is in the Isaac Sim cell
  frame. They are not one arranged floor plan.
- The isolating valve XV-5i has no element in the 3D layout; its position on
  sheet 03 is schematic.
- The outbound staging zones extend beyond the drawn area of sheet 09. UR10
  reach is not drawn because no design configuration declares it.
