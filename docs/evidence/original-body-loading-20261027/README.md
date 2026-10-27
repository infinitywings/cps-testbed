# Portable original-body loading evidence

These files are byte-for-byte copies from the 27 October 2026 native loading
episode. `manifest.json` records each original local path, SHA-256, size and the
three managed RKA archive sources needed for the full independent readback.

- `packaging.png`: actual Isaac Sim viewport at the supported Q502 endpoint.
- `original_body_path.png` / `.pdf` and `original_body_macro_trace.csv`: measured
  original-body movement and liquid reception, with source identities in
  `provenance.json` and summary measurements in `summary.json`.
- `nominal_readback_v1_final.json`: final passing independent audit.
- `nominal_readback_v1_failed.json`: original failed audit, retained explicitly.
  Its float64 instrument reconstruction differed from the source float32
  arithmetic by 1.813e-7 kg. The final auditor reproduces the source arithmetic;
  the original tolerance, native run and physics were unchanged.
- `unit_tests.log`: the previously recorded 70 passing unit/design cases.

This is a selected evidence snapshot, not the complete raw dataset. Raw contact,
per-physics, wet-worker and custody traces remain in `outputs/` and the recorded
RKA sources. Paths inside copied JSON identify their original machine/run and
are not promised to resolve in a fresh clone. The archived source hashes refer
to the experiment version, not the subsequent GitHub documentation commit.

Scope: filling, closure, checkweigh, PICK and actual UR10 transfer of the same
original body to a supported Q502 deck. Q502 inspection, unloading/export and
whole-plant qualification remain pending; all G0–G7 are incomplete.
