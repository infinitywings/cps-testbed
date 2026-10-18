# ROS2 / Isaac 机械臂上下料：工程验收

2026-10-18。本机实际执行；固定单工件原型，不能外推到实体机器人、真实加工质量、攻击难度或大规模吞吐。配置和接口见 [场景合同](ROBOTCELL_SPEC.md)，运行命令见 [README](../../sim/robotcell/README.md)。

## 环境与冻结方法

Windows 11、RTX 3090 24 GiB / driver 616.92；隔离目录 `C:/cps-envs/robot-platform`。
Python 3.12.15，Isaac Sim 6.2.0.0，torch 2.11.0+cu128，ROS2 Jazzy，controller_manager 4.49.0，
joint_trajectory_controller / joint_state_broadcaster 4.43.0，topic_based_ros2_control 0.3.0，rmw_zenoh_cpp 0.2.11。
Pixi lock 和141个pip overlay包版本已记录；运行时清单有287个Python distribution。

本轮正式目录为 `outputs/robotcell_qualification_v1`。执行前冻结 `plan.json`：同一源码/配置/运行时，
三次正常 fresh-process 运行和 `no_grip`、`pose_offset`、`infeed_stopped` 各一次。
逐次重新装载实际 Isaac 场景、ROS2 client 和标准外部 ros2_control；不是 mock transport。
每次有源码快照/哈希、环境清单、USD layer 哈希、真实关节/工件轨迹、ROS2/原生日志及渲染。

在线任务判断和真实工件 oracle 分开；`setup/qualify_robotcell.py` 再从原始轨迹重算输送位移、
物理保持、抬升、工位驻留、输出稳定、顺序和退出状态。负对照通过表示它**正确失败并恢复**，
不表示交付成功。离线审核不是独立物理引擎验证，20 Hz工件日志不能排除所有瞬态接触。

## 冻结验收结果

**3/3正常任务交付，3/3负对照按预期失败并恢复；六次均通过离线审核。**
原始判据、逐项结果分别在 `plan.json`、`audit.json`，未因结果改变通过阈值。

| 运行 | 输送位移 m | 最大抬升 m | 检测驻留 s | 最终放置误差 mm | 判定 |
|---|---:|---:|---:|---:|---|
| nominal_01 | 0.445098 | 0.358505 | 3.0 | 14.04 | 交付并稳定11.25 s |
| nominal_02 | 0.445096 | 0.436867 | 3.0 | 13.77 | 交付并稳定11.38 s |
| nominal_03 | 0.445096 | 0.358483 | 3.0 | 14.68 | 交付并稳定11.38 s |
| no_grip | 0.445098 | ≈0 | 0 | 未交付 | `grasp_not_established`，回撤完成 |
| pose_offset (+80 mm) | 0.445096 | ≈0 | 0 | 未交付 | `grasp_not_established`，回撤完成 |
| infeed_stopped | 0 | ≈0 | 0 | 未交付 | `input_not_ready`，回home完成 |

正常任务在首次home完成后约60.05–60.12 s结束；这不包括启动且只有一个工件，不能当成稳态生产产能。
正常输出最终速度为0.000186–0.000215 m/s。每次空夹具启动均拒绝；三个负对照没有真实保持物、
没有检测执行和交付。所有任务client退出符合预期（正常0、负对照2），控制supervisor与模拟器均exit0。

附加回归：核心环境73项通过；可选GDN类因缺torch未在核心环境执行，再在原有GDN环境单独运行两项实际checkpoint检查并通过，合计75项。
Python编译和PowerShell bootstrap语法检查通过。未重跑Qwen搜索或更改历史比较。

正式六次运行后，代码审核发现通用launcher异常分支可能保留R1 client的`passed=True`。
增加一行强制失败，并用“client成功、simulator清理异常”的独立故障注入测试确认退出码1、结果false；
总计76项回归通过。第一次该测试因Windows sandbox临时目录ACL未执行成功，日志保留，改在确认位于workspace的临时目录执行后通过。
这项修复不改变plant、控制、任务、验收判据或既有运行结果；正式run的源码快照保持原样，归档manifest明确记录其与最终launcher的这一处差异。

### 后验轨迹诊断

`trajectory_diagnostics.json` 是验收后新增的诊断，不是修改原冻结判据。六次计划姿态一致；
正常运行的关节API速度峰值为1.436–1.457 rad/s，按相邻位置/时间重算的峰值为0.726–0.731 rad/s，
均不能支持“实际运动≤0.6 rad/s”的结论。瞬时API速度与区间差分语义还需校验。
第二次工件速度峰值0.825 m/s，第一/三次约0.256 m/s；抬升路径也有差异。
因此本轮只通过固定任务交付和指定故障恢复验收，**路径/速度跟踪与确定性资格未通过验证**。
尚未记录同步command/desired/state链，不能把原因归结为ROS时延、插补或驱动中的某一个。

![正常运行结束后的实际Isaac渲染，工件位于输出托盘](../../outputs/robotcell_qualification_v1/nominal_01/server/cell.png)

## 原始失败与修复历史

全部保留在 `outputs/robot_control_smoke_v1`、`robotcell_integration_v1/v2`、`robot_tending_dev_v1` 至 `v14`。

| 阶段 | 实际观察 | 处理 / 仍然存在的边界 |
|---|---|---|
| R0 官方 smoke | 单关节到0.5 rad并正常退出 | 仅环境与真实控制接口检查 |
| R1 v1 | 四个六关节action完成、非法joint被拒，但shutdown原生heap corruption | 整体判失败，未用动作成功掩盖退出失败 |
| R1 v2 | 显式teardown后四目标通过，最大端点误差2.40e-5 rad，794条JointState / 799条clock，非法joint拒绝，进程exit0 | 仅关节控制资格 |
| tending v1–v8 | 原生启动/类型支持/退出故障；URDF与USD工具坐标错误；初始姿态/稳定判据错误；FastDDS发现失败 | 均保留。使用CUDA12.8、预加载类型支持、同步物理坐标校准；尚未证明原生故障的唯一根因 |
| v9 | 外置控制器缺少joint_state_broadcaster | 在隔离环境补齐并锁定包 |
| v10 | 夹持标志曾为真，但最大抬升仅1.47 mm，工位拒绝启动 | 物理任务失败，说明单看holding/动作完成会误判 |
| v11 | 五次轨迹后抬升35.4 cm；沿用pick高度放置，把附载压向夹具后脱落 | `payload_lost`，完成恢复；未放宽30 N力限 |
| v12 | 独立place高度后完整静态进料上下料通过，最大抬升35.4 cm | 当时尚无输送进料 |
| v13 | 新输送带真实进料，但肩关节目标误差1.149 rad导致action失败 | 新几何侵入底部工作区是解释假设；未记录接触力来识别具体碰撞体 |
| v14 | 输送从单元外侧进入后完整闭环通过，抬升35.9 cm，正常退出 | 进入冻结重复与负对照验收 |

v10–v14外置控制链均未再观察到上述原生崩溃，但这些不是对各项环境修复的因果消融。
受控退出指先deactivate/unload控制器，再由supervisor终止其C++子进程，最后停止Isaac；
supervisor与模拟器exit0，不把被主动终止的C++进程说成自然exit0。

## 限制与接下来要验证的内容

- 同一目标姿态下，中间路径和速度存在重复运行差异。配置的0.6 rad/s是目标轨迹参数，
  **不是实测关节速度硬上限**；端点到位和交付成功不能推出路径跟踪合格。
  后续需记录控制器desired/command/state及同一时钟时间戳，分离插补、桥接时延和驱动物理影响，
  再制定路径/速度标准。这一点阻止目前用该平台给出精细攻击时序或确定性重放结论。
- 机械臂本体/工件/输送接触和有力限吸附实际仿真；吸附不是气路/密封模型，夹具/门和检测仅逻辑联锁与驻留。
- 固定单件、理想到位/TCP/holding感知、教示IK姿态；尚无RGB-D控制、MoveIt碰撞规划、多订单/队列、工件类别或质量模型。
- 研究资格还需正常工况覆盖、pause/reset/旧action清理，以及统一runner的观察/动作/knowledge权限和detector接口。
  三次固定正常运行不能估计部署可靠性，三个诊断故障不是攻击方法比较。
- 现有batchline的0.6/1.2 s事件差异仍未解决；Qwen历史失败与deferred weighted follow-up保持原状态。

SDK、原始机器人资产和现有IsaacLab环境未归档进Git；源码、参数、读过的上游示例、运行日志和失败证据
以研究者归档包写入本机RKA，文件哈希须读回验证。新机器安装脚本已语法检查并锁定依赖，
尚未在第二台机器完整重装验证。
