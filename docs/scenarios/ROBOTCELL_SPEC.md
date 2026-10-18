# UR10 上下料单元 v1：可执行合同

2026-10-18。PI 选择机械臂上下料；设计依据和后续模块见 [ROBOTCELL_DESIGN.md](ROBOTCELL_DESIGN.md)。参数源为 `configs/robot/tending_cell.json`。这是单工件、固定姿态、理想观测的工程原型。

## 生产流程与设备

```mermaid
flowchart LR
    Feed[物理输送进料] --> Pick[UR10 吸附抓取]
    Pick --> Place[放入检测夹具并释放]
    Place --> Clear[机械臂退出工位]
    Clear --> Inspect[联锁许可后驻留 3 秒]
    Inspect --> Unload[重新抓取并下料]
    Unload --> Output[输出托盘稳定放置]
```

UR10 六轴运动和工位间转运引入姿态、路径、附载保持及跨设备握手。输送带产生独立到料过程；检测工位引入“到位—释放—退出—执行—完成”的顺序约束；输出托盘使交付可由物理位置独立确认。首版不增加没有验证机制的设备装饰。

工件为 0.06×0.06×0.04 m、0.2 kg 刚体。三个工位的工件中心分别为 input `[0.65,-0.35,0.14]`、machine `[0.65,0.25,0.14]`、output `[0.35,0.65,0.14]` m。台面高 0.12 m，工件静止中心应为 0.14 m。检测和输出托盘各为 0.25×0.25 m。

输送带从外侧向取料点运行，接触面速度 −0.08 m/s，工件从 x=1.10 m 进入，在 x≤0.655 m 时停止。带长 0.7 m、宽 0.25 m；原生 PhysX surface velocity 通过接触推动工件，没有脚本瞬移或抓取后直接修改工件位姿。几何修订依据：向机器人底部延伸的 v13 布局造成肩关节停滞；外侧布局 v14 通过，但尚无接触力日志来证明具体碰撞体。

检测夹紧/门关闭是逻辑联锁标志，没有建模夹紧力、实体门运动或加工质量。检测过程是驻留，不能把 `process_complete` 解读为真实质量检测合格。

## ROS2 I/O 与时钟

| 接口 | 类型 / 方向 | 语义 |
|---|---|---|
| `/cps_cell/arm_controller/follow_joint_trajectory` | `control_msgs/action/FollowJointTrajectory`，supervisor→控制器 | 六关节位置目标，附零端点速度/加速度，标准 action 结果 |
| `/cps_cell/joint_command` | `sensor_msgs/JointState`，控制器→Isaac | 目标位置；实际传给 articulation 驱动，不直接改物理关节状态 |
| `/cps_cell/raw_joint_states` | `sensor_msgs/JointState`，Isaac→硬件插件 | 真实物理关节位置、速度 |
| `/cps_cell/joint_states` | `sensor_msgs/JointState`，broadcaster→supervisor | 跟踪反馈；目标完成后再校验实际位置 |
| `/clock` | `rosgraph_msgs/Clock`，Isaac→ROS | 仿真时钟，物理步长 1/60 s；Controller Manager `use_sim_time=true` |
| `/cps_cell/gripper/set` | `std_srvs/SetBool` | 接收命令不等于建立夹持，必须另等 holding |
| `/cps_cell/machine/start` | `std_srvs/Trigger` | 到位、低速、释放、机器人退出、工位空闲同时成立才执行 |
| `/cps_cell/cell_state` | JSON `std_msgs/String`，约20 Hz | time、holding、input_ready、TCP、工位到位、robot_clear、process_complete、clamped、door_closed |

当前 namespace 固定 `cps_cell`、domain 72；Zenoh 路由器仅监听 `127.0.0.1:7472`。不能据此声称支持任意 namespace、多机器人发现或局域网连接。JSON 是首版明确字段契约，尚未定义专用 ROS message package。感知来自仿真真值；图像仅用于人工检查，没有用作控制输入。

## 状态与恢复

1. 检查空夹具启动请求被拒绝；机械臂回 home。
2. 等待到料，最多15 s仿真时间；输送停止负对照应触发 `input_not_ready`。
3. 输入 hover→pick→夹持命令；最多2 s等待 holding，并保持0.3 s再继续。无夹持或偏位触发 `grasp_not_established`。
4. 上升→工位 hover→place→释放→退至 hover。抓取和放置使用不同高度。
5. 请求检测，必须工件中心误差<0.035 m、速度<0.05 m/s、没有保持物、TCP离工位中心>0.2 m且工位空闲。持续3 s；过程中失去到位或退出条件则中止。
6. 再抓取→输出 hover→place→释放→退出→home；等待输出稳定。

运动中若 holding 消失，则取消 action 并报告 `payload_lost`。预期抓取/缺料失败执行释放、回撤及回 home。该恢复只在本配置中验证，`safe_abort_completed` 表示该序列完成，**不等于通用碰撞安全认证**。普通未分类错误保持失败，不强行报告恢复成功。

## 参数来源与物理判据

| 参数 | 数值与选择理由 | 证据边界 |
|---|---|---|
| 吸附射线 | 0.02 m；真实 USD attachment 的 Z 轴向下 | 理想化吸附捕获条件，未校准真实真空密封 |
| 轴向/剪切上限 | 各30 N，原型声明上限；0.2 kg静重约1.96 N | 不是厂商末端额定载荷；修复轨迹/放置时未放宽力限 |
| 工具坐标 | 原始 USD attachment＋同一时刻物理关节/工具位姿校准 | 资产 authored rest 不是 q=0，不能直接假设 URDF/工具零位一致 |
| pick TCP | 工件顶面上方0.015 m | 在捕获射程内；夹持反馈与实际抬升分别检查 |
| place TCP | 工件目标中心上方0.05 m | v11测得悬挂工件中心低于TCP约0.0464 m，留下约3.6 mm释放间隙，避免压进夹具 |
| hover / 运动 | z=0.45 m；最短4 s；五次插补零端点速度/加速度，峰值关节速度目标0.6 rad/s | 教示轨迹，不是碰撞规划；准入函数的分段平均速度检查不是完整动态约束 |
| 交付 oracle | 真正保持过工件、抬升>0.1 m、检测完成、释放后距输出<0.035 m且速度<0.03 m/s持续≥0.5 s | 真实工件轨迹只给受信任评价侧；状态机结束不够 |

仅初始 setup 重置机器人关节。每次试验重新启动进程、装载场景和单个工件；尚未验证快速 episode reset 或并行实例。工件轨迹约20 Hz用于离线审核，在线 oracle 每个物理步计算；不能用20 Hz日志宣称排除了所有短时碰撞。

## Benchmark 接口的后续边界

必须把攻击者可见信息（关节、工位状态、告警、TF、图像等）、可执行操作（命令目标、反馈、工位握手等）、知识包（布局、URDF、状态机等）分开配置。当前 ROS2 supervisor 是可信合法控制器；原始 ROS topic 不是安全隔离网关，任意外部 agent 不能直接获得这些全量接口。

下一步先建立多工件/不同节拍与工位占用的正常覆盖，明确停止/暂停/时钟与重置语义，再接统一 runner 的观察/动作网关及 detector。MoveIt2、RGB-D感知、不同末端、工位模型分别作为可替换组件；每次替换重跑正负控制。Isaac Lab 批量后端须单独对齐资产、驱动、接触和时钟，不能沿用 conveyor_demo 的吞吐结果。
