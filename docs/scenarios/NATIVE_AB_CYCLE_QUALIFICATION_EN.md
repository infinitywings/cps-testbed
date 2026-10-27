# Original A/B fill-to-export cycle — native qualification

27 October 2026. **The finite prepared-inlet, two-order GOOD-route commissioning
cycle passes its frozen independent physics and recording audits at 502.8
simulated seconds.** This is a component milestone within the whole-factory
goal; sustained production, the reject/recovery path and full wet-plant/control
integration remain unqualified. All whole-testbed G0–G7 gates remain incomplete.

## Actual recording

[English-narrated native recording](../evidence/original-body-cycle-20261027/native_AB_cycle_EN.mp4)
and [English transcript](../evidence/original-body-cycle-20261027/narration_en.md).
The video contains all 2514 original 1280×720 native PNGs at 5× playback, then an
explicitly labelled 18.08 s final-frame freeze. Duration is 118.64 s. English
narration uses the local Microsoft Zira voice. No attack was applied; the video
contains no generated scene, reconstructed product trajectory or simulator replay.

![Actual robot loading the original assembly](../evidence/original-body-cycle-20261027/actual_robot_loading.png)

One shared UR10 serves both physical lines. Each line supplies its original empty
bodies and finite lids, fills with conservative OpenModelica dosing, closes and
weighs the assembly, then conveys it to PICK. The robot grips the body through
actual contact, loads Q502 for a distinct lid-retention test, retrieves the same
assembly and releases it onto the supported GOOD route. Actual full trailing-edge
crossing and external support establish export; a reported receipt alone does not.

The shared arm and Q502 create real scheduling and queue constraints. This run
does not establish a sustained robot service rate or the proposed 40/50 kg/h
demand. Other filled and dry bodies remain finite work in progress when the
predeclared two-order commissioning objective ends.

## Reconstructed physical sequence

![Event-derived handoff timeline](../evidence/original-body-cycle-20261027/original_body_timeline.png)

Black marks indicate the actual one-second retention holds. Q502 occupancy also
includes locating, approach, cleanup and re-pick; it is not solely force-hold time.

| Actual event | A000 / LA000 | B000 / LB000 |
|---|---:|---:|
| PICK departure | 191.050 s | 335.300 s |
| First stable robot receipt | 196.233 s | 340.483 s |
| Supported Q502 receipt | 212.550 s | 356.800 s |
| Retention hold | 242.300–243.300 s | 386.650–387.650 s |
| Q502 departure | 275.392 s | 419.742 s |
| Second stable robot receipt | 280.583 s | 424.933 s |
| Supported outbound entry | 302.200 s | 446.550 s |
| Supported external export | 357.450 s | 501.783 s |

Both original body/lid pairs retain their identities through export. Actors are
not retired at the boundary. Continuous trajectories, actual grips/lifts/releases,
receiver reservations, support/clearance measurements and all four robot handoffs
per body are independently reconstructed from primary physics streams.

## Measurements and limits

| Quantity | Independently observed result |
|---|---:|
| Physics samples / reconstructed encoder differences | 60,336 / 60,335 |
| Encoder-rate reconstruction discrepancy | 0 rad/s |
| A retention-force range, 121 samples | 1.85266–2.02460 N |
| B retention-force range, 121 samples | 1.90211–2.02340 N |
| Maximum process mass residual | 6.365e−10 kg |
| Maximum passive-tracer residual | 4.175e−16 kg |
| Maximum declared process-energy residual | 0.001070 J |
| Reconstructed robot FK discrepancy | 9.695 µm / 25.708 µrad |
| Recorded falls / body overlaps | 0 / 0 |

The unchanged proof criterion is 2.0 ± 0.15 N for one continuous second, with
independent support, under-skirt contact geometry, lid displacement and original
identity checks. This is a rigid reference-package retention test, not commercial
seal, leak, sterility or deformable-package validation. FK discrepancy measures
agreement with the saved kinematic model; it is not empirical robot accuracy.
The liquid model is lumped; declared process energy excludes robot electrical and
contact-mechanical energy. These values do not qualify slosh, jets or spills.

The live controller used direct native motor actions. External PLC/ROS2 control
was not used, even though ROS2 extensions were loaded. The wet inlet was finite
prepared liquid, not the newly prototyped upstream feed/recipe system. The
separate finite-feed studies cannot be pooled with this native episode.

## Retained failure and correction

The original normal episode remains failed at 347.5 s with B PICK_CLEAR timeout.
Its raw records, original reader error, later incomplete-cycle readbacks and
[English failure video](../evidence/robot-settling-20261027/native_failed_normal_EN.mp4)
are preserved. The diagnosis distinguishes SDK-reported velocities from
consecutive actual joint positions; it does not establish an internal SDK bug.

The fresh cycle explicitly selects the encoder-derived settling instrument,
with the same 0.02 rad/s limit, 0.3 s continuous dwell and physical motor/contact/
solver/wet settings. It first passes fresh source-matched empty-path and idle
admissions. The new successful episode does not relabel the original failure.

## Evidence and remaining work

[Full cycle readback](../evidence/original-body-cycle-20261027/cycle_readback.json)
and [immutable-reader receipt](../evidence/original-body-cycle-20261027/cycle_frozen_receipt.json)
retain the bounded verdict; the source snapshot stayed unchanged. The
[recording audit](../evidence/original-body-cycle-20261027/recording_readback.json)
independently verifies every PNG, frame window and clock/physics-step relation.

![Actual last indexed native frame at 502.7 s](../evidence/original-body-cycle-20261027/actual_final_frame.png)

Next required work includes finite upstream blending/treatment/cooling and
shared utilities, B302→S102 stock recovery, CIP/waste/repeat, actual PLC/ROS2 and
independent protection/restart, sustained dual-line campaigns/capacity, supported
reject handling and controlled fault recovery. The entry-scanner margin/config
gap still needs a new matched interface admission. No new detector training or
Random/GA/Qwen comparison is qualified by these two deliveries.

The complete closed native record, 2514 PNGs, raw physics, frozen readers,
exact wet FMU and English media are preserved in a 1,618,319,815-byte archive,
SHA-256 `09283bfcb9e0f038b50c4cf1ad0cfbeaca91d4f3a0151e977c28c55de2704c1b`.
RKA reassembly manifest `src_01M5ZRQM2VABCMFP08FSABZ5SE` identifies all 39
required parts. Reassembly from actual managed stored bytes and all 3366 member
hashes were verified. The failed 347.5 s episode remains in its separate archive.
