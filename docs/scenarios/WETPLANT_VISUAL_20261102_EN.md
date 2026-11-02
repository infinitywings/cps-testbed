# Wet-plant 3D build and recorded-state replay (plan V1/V2) — 2 November 2026

The PI asked for every process component to be visible, not only the Isaac
packaging chain (RKA `jrn_01M6F097Z5R13MKN2RJS05CQNJ`). This note covers the
first two visualization items. They are visual tools, not qualification
evidence: nothing here feeds back into the simulation.

## V1 — the 3D build is generated from the compiled model

- [`setup/extract_wetplant_geometry.py`](../../setup/extract_wetplant_geometry.py)
  reads the dimensions from a compiled native build's parameter XML and writes
  `models/wetplant/geometry_single.json` and `geometry_dual.json`. Each file
  records the source XML hash. Dimensions extracted:
  - vessel cross-sections and heights;
  - pipe lengths, diameters and rises;
  - pump sizes;
  - supply inventories.
- [`models/wetplant/build.py`](../../models/wetplant/build.py) is a headless
  Blender 5.2 script and the source of truth for the asset. It writes
  `wetplant.blend`, `wetplant.usd` and `layout.json`.
- **Layout derived from the model.** The vessels stand on supports at heights
  set by the model's declared pipe rises:
  - mix tanks at 1.2 m, reactor at 0.8 m, buffer at 0.4 m, receiver on the
    floor;
  - supply tanks on 1.6 m mezzanines;
  - each 0.5 m transfer pipe drops 0.4 m.
- **Every pipe is checked.** Each pipe joins its two ports with exactly its
  declared length and rise. A run shorter than the declared length gets one
  horizontal dog-leg. The build aborts if any pipe cannot meet its length or
  rise.
  - single line: 7 vessels and 14 pipes pass;
  - dual line: 12 vessels and 22 pipes pass. The shared supply header nodes
    must reach all four mix tanks within the 0.3 m horizontal run of a feed
    pipe, so the two lines are mirrored about the supplies.
- **Scale.** This is a compact bench-scale plant, as the model declares it:
  1 m-tall vessels 14–25 cm in diameter, 8 mm transfer lines and 0.2/0.15 m²
  supply tanks.

## V2 — replay of actual recordings

[`setup/render_wetplant_replay.py`](../../setup/render_wetplant_replay.py)
renders one frame per recorded 0.1 s tick from a gate's `line_res.csv`. At
25 fps that is 2.5× real time. It uses Blender's own H.264 encoder.

| Visual | Source in the recording |
|---|---|
| Liquid height in each vessel | level channel when recorded, else mass / (997 kg/m³ · area) |
| Liquid colour | tracer fraction: blue water → amber at the stock fraction 2e-6 |
| Pipe glow and arrow size | \|metered mass flow\| / nominal flow; supply header = sum of its line feeds |
| Valve colour | green open, red closed (effective command); amber = remote command 1 but held at 0 by a local protection switch |
| Pump rotor | display rotation proportional to speed (1 rev per simulated second at full speed) |
| Caption | simulated time, commands issued, protection cuts as they first occur |

**Not shown, or shown only approximately:**
- the free surface is a flat level (no slosh or jets);
- the equalizer and supply bypass flows are not metered, so they are not
  animated;
- pump rotation is a display rate, not the true rpm.

**First replay.** The A1 closing and driven-trip run:
`outputs/wetplant_visual_20261102/replay_closetrip_v1/replay.mp4` (801 frames,
about 3 min to render). It shows:
- the closures turning their valves red;
- the reactor- and buffer-low trips turning reactor → buffer and
  buffer → receiver amber while the controller still commands them open;
- the receiver filling;
- stock tracer colouring the stock path.

## Next (V3 and later phases)

- **Thermal.** The jacket shells and the hot/cold utility skids are already in
  the build script and extractor. They are used once a `CPSWetThermal` build
  exists. They will show jacket heat flow and reservoir temperatures.
- **Isaac Sim.** The same USD goes into the Isaac Sim stage upstream of the
  existing filler, so one scene runs from source to export (Phase F/V3).
