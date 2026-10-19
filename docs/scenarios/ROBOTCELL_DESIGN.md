# 工业机械臂实验平台：ROS 2 / Isaac

2026-10-19：本方案现在作为多流程ICS的P5组件保留，主系统见 [PLANTWIDE_ICS_DESIGN.md](PLANTWIDE_ICS_DESIGN.md)。单工件结果不能直接用于新产品载荷、整厂节拍或联合仿真的资格声明。

2026-10-18。PI 要求继续平台建设，并增加工业机器人/机械臂实验平台，优先 ROS 2 与 Isaac 集成。本文件区分控制底座、完整生产任务和研究资格；机械臂能运动不等于抓取或 benchmark 已通过。

## 目标任务与设备理由

PI 已选择单机械臂上下料单元。首版实现：输送到位 → 抓取 → 检测夹具 → 工艺驻留 → 再抓取 → 输出托盘。合格/拒收分流、多工件队列是后续扩展。当前用明确的工艺驻留和夹具/门联锁表示检测工位，不声称模拟切削、焊接或真实加工质量。该任务能和现有批处理/灌装场景形成不同的物理机制，并可在将来连接其下游包装。

| 组件 | 存在理由 | 需要验证的机制 |
|---|---|---|
| 六轴工业机械臂 | 在多个受限工位间搬运，姿态和路径均有意义 | 可达性、轨迹跟踪、关节限制、工位/负载碰撞 |
| 夹爪或真空末端 | 抓取必须有力学保持条件 | 夹持/吸附建立、滑移、脱落、释放；不能以无条件焊接或瞬移代替成功证据 |
| 输入定位/缓冲 | 工件到达与机械臂处理节拍不同 | 缺料、堆积、到位传感、抓取姿态变化 |
| 加工/检测夹具与门 | 机械臂和工位需要互锁 | 夹紧前启动、未退出危险区域、提前下料、超时恢复 |
| 输出/拒收区 | 产生可计数且可验证的生产结果 | 正确工件/目标区域、放置误差、稳定性、误分类 |
| RGB-D、关节与夹持反馈 | 提供可解释、可替换的观测层 | 感知误差、时间戳、TF、关节/工位一致性；真值感知与相机感知分轨 |
| 任务调度与工位 PLC 逻辑 | 把孤立动作组成正常生产闭环 | 队列、握手、等待、恢复及跨设备异常传播 |

首版采用 **UR10**：Isaac Sim 6.2 的官方 ros2_control walkthrough 提供控制接口参考；完整上下料使用其 multiphysics 资产的 `short_suction` 变体。吸附用原生有力限的 surface gripper 约束，工件由接触动力学运动。UR10e＋Robotiq 仍是可替换候选，并有独立装配教程；本轮不声称验证了该组合。[ROS2 Control 原文](https://docs.isaacsim.omniverse.nvidia.com/6.2.0/ros2_tutorials/robot_control/tutorial_ros2_control.html)、[UR10e 装配原文](https://docs.isaacsim.omniverse.nvidia.com/6.2.0/robot_setup_tutorials/tutorial_import_assemble_manipulator.html)。

## 软件分工

```mermaid
flowchart LR
    Task[订单与工位状态机] --> Planner[脚本轨迹 / MoveIt 2 / 学习策略]
    Planner --> Gate[命令准入与预算]
    Gate --> Action[ROS2 FollowJointTrajectory]
    Action --> CM[独立进程 ros2_control]
    CM --> Bridge[topic_based_ros2_control 与关节桥]
    Bridge --> Arm[Isaac 机械臂与夹持物理]
    Arm --> Obs[JointState / TF / 相机 / 工位状态]
    Obs --> Task
    Obs --> View[可见信息过滤]
    View --> Detector[可替换 detector]
    Knowledge[准入知识包] --> Tester[Random / GA / LLM tester]
    View --> Tester
    Tester --> Gate
    Arm --> Oracle[独立物理与生产 oracle]
```

上下料的真实执行链是：外部 rclpy supervisor → 标准 trajectory action → 独立进程 Controller Manager / JointTrajectoryController → PickNik `topic_based_ros2_control` → Isaac 中的真实 articulation targets / states。工位服务和反馈走 ROS2，仿真发布 `/clock`。复用的是标准硬件插件，不是假 ROS transport 或伪造关节响应。[插件原始文档](https://github.com/PickNikRobotics/topic_based_ros2_control/blob/main/doc/user.md)。

任务状态机、物理进料/夹持/放置、工位联锁和独立工件 oracle 已实现。MoveIt、相机感知、完整 threat gateway、detector adapter 和统一 benchmark runner 接入尚未实现；图中这些是可替换模块的规划。早期 R1 保留进程内 ros2_control 路径；R2 因原生崩溃改用外置控制，失败日志仍保留。

ROS 2 属于控制、感知和组件通信层；Isaac Sim 提供机器人、接触、场景与传感器。Isaac Lab 3.0 的 Newton 路径可承担后续多环境训练/搜索，但必须先对齐资产、执行器、末端、时钟和重置语义。每个并行仿真世界不必启动一套 ROS 网络；批量 evaluator 可直接调用同一语义的 adapter，抽样用 ROS 完整链路确认。这个加速方案尚未验证。

本机原有 `C:/isaac/IsaacLab` 是 kit-less 环境；本轮在 `C:/cps-envs/robot-platform` 实际安装独立的 Windows 原生 ROS 2 Jazzy / Pixi、Python 3.12.15、Isaac Sim 6.2.0.0、PyTorch 2.11.0+cu128。RTX 3090 上已运行。当前 NVIDIA 文档支持此原生路径，外部节点和模拟器使用同一隔离环境。[官方安装说明](https://docs.isaacsim.omniverse.nvidia.com/6.2.0/installation/install_ros.html)。

控制器 YAML、joint names、单位 rad、namespace 和 `/clock` 必须跨组件一致。当前 domain=72、namespace=`cps_cell`，测试路由器只监听本机 127.0.0.1:7472。环境设置限于本次进程，不连接实体机械臂。

## 可替换模块合同

| 合同 | 需要独立配置的内容 |
|---|---|
| RobotSpec | 型号、资产版本/来源/许可、基座/工具坐标、惯量/碰撞/驱动、关节名称与限制 |
| EndEffectorSpec | 平行夹持/真空模型、建立条件、力或压差、破坏阈值、开闭与反馈 |
| CellSpec | 工位几何、夹具/门、输送/缓存、工艺条件、物料/订单身份 |
| ControllerSpec | 脚本/MoveIt/学习策略、控制频率、轨迹插补、超时/取消与恢复 |
| InstrumentationSpec | 关节、力/力矩、接触、图像、TF、工位遥测的采样、噪声、延迟和采集位置 |
| ThreatSpec | 攻击者的信息、目标/轨迹/反馈/TF/工位操作权限分别声明；限定可写位置、幅度、速率、时限和查询预算 |
| KnowledgeSpec | I/O/消息 schema、robot description、布局、工艺状态机、控制/感知模型分别准入 |
| OracleSpec | 工件是否被真实保持/正确放置、掉落/碰撞、非法工艺执行、吞吐/截止期，与 detector 警报分开 |

当前 `admit_trajectory` 只检查显式 joint 顺序、有限数值、位置范围、点数/时长和分段平均速度。它不是完整速度/加速度/碰撞约束，也不是硬件安全系统或统一 runner 的最终攻击权限实现。MoveIt 接入时也必须检查其是否考虑附载碰撞；不能从“规划成功”推出负载安全。

## 分阶段验收

| 阶段 | 必须有的实际证据 | 不能据此声称 |
|---|---|---|
| R0 环境/官方单关节检查 | ROS类型加载、真实 Controller Manager、目标跟踪及退出日志 | 已验证工业单元或抓取 |
| R1 UR10 控制底座 | 两个进程跨 ROS2 action；六关节多目标到位；真实 JointState/clock；非法关节目标被实际控制器拒绝；源码/配置可复现 | 碰撞安全、抓取成功、完整生产闭环 |
| R2 上下料主场景 | 有工件的抓取/搬运/加工握手/放置闭环；无夹持、错位和阻塞负对照；稳定输出、恢复、接触及重复性检查 | 已具有攻击难度或实物真实性 |
| R3 研究比较 | 冻结 threat/knowledge/预算，校准 detector，多种正常工况；Random/GA/LLM 公平对照 | 有限搜索已证明最坏情况 |
| R4 扩展 | 多机械臂/共享工位或 AMR，Isaac Lab 批量后端，外部资产/控制器迁移 | 规模增加自动提高代表性 |

R2 的成功 oracle 应至少要求工件离开输入支撑、在转运途中被保持、最终进入指定区域并稳定；只看夹爪闭合、机械臂轨迹完成或一个“picked”状态位不够。负对照应在禁用夹持、目标偏移、工位占用、延迟反馈等条件下暴露失败，而非通过隐式附着仍然成功。

ROS 时钟暂停/跳变、episode reset 与旧 action/TF/队列清理需专门验证。R1 先使用新进程启动的独立运行，不能将其当作已具备廉价的进程内多 episode reset。现有 batchline 的 0.6/1.2 s 事件时序差异保持为独立未解决事项，不因为增加机器人平台而消失。

## 本轮复用依据与阅读边界

核查了官方版本安装页、ROS2 Control 方法/接口、UR10e 装配步骤，以及官方 v6.2.0 的单关节和 UR10 控制示例源码。已安装 IsaacLab 的资产配置也提供 UR10/UR10e/Robotiq 候选。这里只据这些材料选择可复用组件，不作机器人 benchmark 的 novelty 排除，也不把文档中的成功当成本机运行结果。

代码与运行入口见 [README](../../sim/robotcell/README.md)、[场景合同](ROBOTCELL_SPEC.md) 和 [结果与失败历史](ROBOTCELL_RESULTS.md)。`configs/robot/qualification_v1.json` 冻结本轮验收，原始物理轨迹单独审计；设计项与实际实现边界一起记录到 RKA。
