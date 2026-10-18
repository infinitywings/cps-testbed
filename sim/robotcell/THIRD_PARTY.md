# Third-party provenance

The clock graph and Controller Manager bootstrap in `isaac_server.py` are adapted from
NVIDIA Isaac Sim v6.2.0's Apache-2.0 licensed
[`ros2_control_smoke_test.py`](https://github.com/isaac-sim/IsaacSim/blob/v6.2.0/source/standalone_examples/api/isaacsim.ros2.control/ros2_control_smoke_test.py).
Original copyright (c) 2026 NVIDIA CORPORATION & AFFILIATES. A license copy is in
`THIRD_PARTY_LICENSES/Apache-2.0.txt`.

The industrial robot USD is loaded from NVIDIA's versioned Isaac assets. It is not redistributed in this
repository. Its availability and material/software license are separate from the code license. The runtime
pins Isaac Sim 6.2.0.0 and records the resolved asset URL in each successful server startup record.

The ROS environment manifest is based on the dependency names and Windows activation procedure in the
official IsaacSim-ros_workspaces release `IsaacSim-6.2.0`, reduced to the control-integration dependencies.
The native conda environment is locked by `configs/robot/runtime/pixi.lock`; Isaac Sim pip packages are
separately pinned and their final inventory must be recorded after installation.

The external controller uses PickNik's installed `topic_based_ros2_control` package 0.3.0,
following its [original parameter documentation](https://github.com/PickNikRobotics/topic_based_ros2_control/blob/main/doc/user.md).
No plugin source is copied into this repository. The local URDF export, native surface-gripper
attachment schema and PhysX conveyor API were inspected in the installed NVIDIA 6.2 source.
The generated cell layer references the vendor asset; it is not a flattened asset redistribution.
