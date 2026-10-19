# Native robot trajectory and pickup diagnosis

2026-10-19. These are development observations, separate from frozen whole-plant qualification.
The original 0.2 kg single-part baseline and every failed intervention remain under `outputs/`.

| Trial | Intervention | Observed outcome |
|---|---|---|
| `plant_robot_diagnosis_baseline_v1` | Original JTC initialization and 15 mm pickup gap, newly instrumented | Task succeeded; sampled reference itself exceeded the machine re-pick endpoint envelope by 0.238099 rad |
| `plant_robot_diagnosis_anchor_v1` | 1 ms measured-position/zero-velocity initial point | Payload lost on re-pick lift; recovery completed |
| `plant_robot_diagnosis_desired_v1` | `interpolate_from_desired_state=true`, original 15 mm gap | Payload lost on re-pick lift |
| `plant_robot_diagnosis_clearance_v1` | Desired-state interpolation and 26.5 mm gap | First acquisition failed; adding the 11.5 mm asset-frame difference directly to the gap was not supported |
| `plant_robot_diagnosis_contact_v1` | Desired-state interpolation and 3 mm gap | Full tending succeeded; 13 complete motions, sampled envelope excess 2.44e-15 rad and peak reference speed 0.59827 rad/s |

All cases retain the 30 N coaxial/shear limits and 20 mm acquisition ray. The successful pickup test
lifted 0.28780 m, ended about 5.06 mm from the output target, and had final speed 8.56e-5 m/s.
The coupled plant uses the same 3 mm gap with a larger closed-package proxy and slower loaded motion;
it has its own qualification rather than inheriting this result.

The diagnostic separates the controller's reference, hardware command and physical feedback. The
original overshoot was present in the reference, so it cannot be explained solely by the collision
solver. The [official Jazzy JTC parameter documentation](https://control.ros.org/jazzy/doc/ros2_controllers/joint_trajectory_controller/doc/parameters.html)
describes desired-state interpolation; the local installed parameter header also contains the option.
Measured command initialization is provided by the folded commissioning posture.

The gap effect is consistent with reducing the displacement/velocity transient at native D6 constraint
acquisition. This is a hypothesis, not an identified real suction-seal mechanism. The failed 26.5 mm
experiment refutes treating the two asset frames' offset as a directly additive pickup correction.
No force-cap increase was used to hide the failures. Future static-load/step/trajectory sweeps and a
matched independent engine are needed for a stronger physical assessment.

`setup/audit_robot_reference.py` audits saved controller states, pairing start/completion events and
using the previous commanded endpoint as the intended start. It excludes 0.15 s at the start and 0.3 s
at the completion boundary for message/settling margins. It reports incomplete movements separately;
sampled reference bounds do not establish continuous-time hard bounds on physical joint velocity,
deterministic replay, collision safety, or calibrated contact force.
