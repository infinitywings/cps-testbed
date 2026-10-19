# 可组合的 CPS 测试与评估框架

2026-10-19 范围修订：主实验单位提升为相互耦合的多流程ICS。现有独立场景保留为组件回归；整厂方案见 [PLANTWIDE_ICS_DESIGN.md](scenarios/PLANTWIDE_ICS_DESIGN.md)。新增跨工段物料/热量双边账本、工件身份与有限队列、共享资源和统一时钟；物理耦合、消息权限、知识与detector视图分别配置。当前是设计合同，尚无整厂执行结果。

2026-10-17 更新。当前优先级是先设计并跑通完整框架，利用已有 testbed、detector、知识提取和测试策略，再在可运行平台上确定研究贡献。相关工作用于选择可复用组件和设计对照；已有方法覆盖某个模块，不意味着应删除这个模块或缩小平台用途。

用户确认的是这一方向，以及 testbed、detector、threat model、知识应可替换。首个v0闭环现已在 `sim/runner` 落地：two-tank、GDN/MinMax、Random/GA、可配置权限和None/JSON知识provider，含搜索、选择、独立确认及日志。[UNIFIED_RUNNER.md](UNIFIED_RUNNER.md) 给出实际接口、命令、验证和限制。下文仍是更广的平台目标；在线agent、多后端、独立controller等尚未全部实现。[RESEARCH_DESIGN.md](RESEARCH_DESIGN.md) 保留比较可靠性与多保真确认这条候选研究线。

2026-10-17 已增加本地Qwen tester：输入仅包含公开动作接口、准入知识与授权反馈，输出为JSON计划；在episode之间调整下一方案，episode内部仍固定执行。模型调用和非法方案均有预算与审计，无隐式Random fallback。新增配对clean物理对照与预声明正对照。实现及比较边界见 [QWEN_TESTER.md](QWEN_TESTER.md)。

后续诊断增加了独立的搜索提示/历史摘要与动作表示层：`llm_search` 和可选的 `budget_weights_v1`。表示映射只读取公开动作契约，解码后仍经过相同权限检查；知识内容、权限、搜索策略和表示方法可分别对照。v3主比较保留raw-seconds，避免将表示变化混入提示/搜索接口改进。详见 [QWEN_DIAGNOSIS.md](QWEN_DIAGNOSIS.md)。

2026-10-18：S1/S2配料—热处理—缓冲—灌装的正常生产已实现，见 [BATCHLINE_RESULTS.md](scenarios/BATCHLINE_RESULTS.md)；保留事件时序收敛限制。PI同时选择了机械臂上下料单元，现有ROS2/外部ros2_control/Isaac物理原型及模块合同见 [ROBOTCELL_DESIGN.md](scenarios/ROBOTCELL_DESIGN.md)。两个新场景均尚未接入统一runner的攻击/检测合同。新增模块仍须说明生产用途、动态、控制/采集位置和后果；two-tank 保留为联调场景。

## 1 一个实验由哪些部分组成

实验实例由下列版本化配置共同确定：

`Scenario + Testbed + Controller + Detector + ThreatPolicy + Knowledge + ModelService + Tester + Objective + Protocol + Execution`

并非所有组合都兼容。例如，消息序列检测器需要消息遥测，受限观察的策略不能读取未开放的内部变量，真实设备可能没有快照恢复。启动前由兼容性检查给出支持、条件支持或不支持，以及具体原因。

| 模块 | 负责什么 | 可以替换什么 | 当前基础和近期接法 |
|---|---|---|---|
| Scenario / task package | 过程语义、信号与单位、工况、任务、合法运行范围、危害定义、数据划分 | 工业过程、场景、参数分布、工作负载 | two-tank、conveyor；后续接水网、电网等独立过程家族 |
| Testbed adapter | 生命周期、I/O、时钟、重置、执行和真实状态导出 | NumPy ODE、MuJoCo、Isaac、PLC-Lab、其他仿真器或实验台 | 包装现有环境，不把特定引擎写进 runner |
| Controller adapter | 合法控制逻辑、采样周期和运行状态 | 软PLC、不同控制程序、外部PLC | v0允许控制器封装在testbed内；支持外置时再独立替换，避免重复执行控制扫描 |
| Detector adapter | 训练/加载、预处理、在线打分、报警和状态重置 | GDN、MinMax、忠实SIMPLE、IPAL中的可用实现及其他检测器 | 重用现有GDN与baseline接口；算法、预处理与校准配置分别留档 |
| Threat policy / gateway | 生成允许的观察、知识与反馈；验证和执行允许的干预；计费 | 读写范围、攻击位置、幅度/时长/并发、知识权限、查询和修订能力 | 从现有Capability扩展；权限由运行时执行，不能只写成标签 |
| Knowledge provider | 从允许的材料形成带出处的知识包 | 无知识、人工说明、文档/代码提取、关系图、不变量、历史数据摘要、检索服务 | 已实现空包/JSON人工整理包并供Qwen使用；后续把已有过程理解方法作为provider接入 |
| Predictive model service | 提供预测、候选评分或不确定性 | 学习模型、简化物理模型、已有方法中的surrogate | 与真实plant分离；声明训练数据、误差范围、服务权限和查询成本 |
| Tester / attacker | 生成候选、利用反馈、选择最终计划或闭环策略 | 脚本、随机、GA、BO、RL、LLM及现有测试器 | 已接Random/GA与跨episode Qwen；不强制所有方法使用相同内部基因编码 |
| Objective / oracle | 定义搜索目标；测量实际后果、违约和报警 | 隐蔽损伤、STL违约、覆盖、失效多样性、测试成本等目标 | 复用当前损伤oracle；搜索反馈经过policy，完整真实结果只给评价侧 |
| Runner / scheduler | 驱动各模块、推进时钟、管理批次与资源、记账与日志 | 串行/批量/并行执行、不同设备、多保真调度 | 先CPU完整链路，再加入GPU/多后端调度 |
| Protocol / evaluator | 划分数据、校准、预算比较、统计、复现与报告 | 不同研究轨道、误报预算、评价量和统计方案 | 保留物理量和报警量；区分工程联调与正式比较 |
| Optional response policy | 报警后采取的响应及其动态效果 | 无响应、停机、控制切换等实验响应策略 | 当前为无响应；真实的损伤减轻结论需显式响应模型 |

Scenario、controller、oracle有过程依赖。插件化表示依赖关系清楚、替换有检查，不表示无需适配就能任意互换。数据集回放可实现测试接口的子集，但必须声明它不能回答新干预的闭环物理后果。

## 2 闭环中的数据和权限

```mermaid
flowchart LR
    C[实验配置与注册表] --> R[Runner 与预算记录]
    R --> T[Testbed 与合法控制器]
    T --> G[观察和动作权限网关]
    G --> A[Tester 或 Attacker]
    A --> G
    G --> T
    K[知识包与预测服务] --> G
    T --> D[Detector 输入适配与报警]
    D --> F[允许的反馈过滤]
    F --> A
    T --> O[受信任的后果 Oracle]
    O --> F
    O --> E[评价与报告]
    D --> E
    R --> E
```

图中的反馈边均受policy约束：没有报警/分数/oracle反馈权限时，相应内容不进入tester。Detector读取自己的遥测视图；它与攻击者视图、PLC输入及真实状态分别生成。

每个控制周期记录真实传感器值、PLC实际收到的值、控制器名义命令、plant实际应用的动作、detector遥测、tester观察，以及各自时间戳。干预插入面按场景声明，例如监督输入、控制器前传感器、控制器后执行器、仅监控遥测；不同插入面不能被同一个“write”标签掩盖。

运行顺序由testbed的时间契约规定，并在跨后端比较前校验。不能默认所有plant均按当前two-tank顺序运行。缺失、陈旧、延迟和数值保持分别表示；记录采样时间、送达时间及有效性。在线planner有决策截止时间、推理期间plant是否继续运行、超时后的动作规则。

v0可先服务可信插件，通过经过过滤的值对象验证权限语义。仅靠Python对象接口不是针对任意恶意插件的安全隔离；开放外部agent时，需要独立进程、工具代理、文件/网络权限隔离和泄漏测试，并在运行记录中声明隔离级别。

## 3 Threat model 与知识分别配置

Threat policy决定允许看到和做到什么。Knowledge provider决定在这些权限内提供何种知识。Tester决定如何使用这些知识。三个因素可以独立做对照。

**权限配置**至少覆盖：

- `phase`: acquisition/train、search、deployment、evaluation；各阶段的先验、查询、reset与反馈权限。
- `observe`: 通道、物理/监控/命令来源、历史长度、采样频率、信号标签与语义说明。
- `act`: 可写通道、插入面、操作类型、幅度/速率/时长/并发、修订次数。
- `feedback`: 报警、分数、物理后果、目标值、模型服务及错误信息。
- `resources`: episode与目标查询数、模型服务查询、总计算/推理成本，以及是否允许暂停仿真。

非法提案的拒绝、限幅或修复规则必须显式配置，记录原提案与实际执行，所有方法遵守同一规则。`validate()`不能悄悄给予某个测试器额外修复能力。

**知识配置**至少拆为五个维度：

| 维度 | 例子 | 必须记录的内容 |
|---|---|---|
| 原始材料与获取 | 控制源码、I/O表、工艺说明、历史轨迹、可授权的交互 | 来源、访问时间、可用划分、获取成本与权限 |
| 提取方法 | 人工整理、已有规则发现器、LLM辅助过程理解、其他现有方法 | 方法/模型版本、输入、输出和处理成本 |
| 表达方式 | 文本、拓扑/依赖图、不变量、状态机、模型接口 | 信号绑定、单位、时钟、作用域与可机器读取格式 |
| 质量与覆盖 | 完整/部分、正确/有误、不同置信度、过时知识 | 校验依据、适用条件、未覆盖部分；质量变化本身可作为实验变量 |
| 使用方式 | 直接上下文、按需检索、规划约束、候选筛选、预测服务 | 暴露给tester的具体内容、查询记录和成本 |

知识包可包含`source_ids`、`schema_version`、`scope`、`claims/relations`、`validation_status`、`uncertainty`和`costs`。知识提取器提出的关系与通过指定证据验证的关系分别保存。验证集不能借用最终audit数据；若验证使用了特权oracle，这属于声明的evaluator设置，不能称为无该权限的现实攻击者。

知识资产可表达模型知识，预测服务则负责调用和计算。需要区分“可查询模型”“可读参数/权重”和“可读训练数据”，不能因接入同一个服务名而视为相同threat model。

项目的RKA知识库用于研究管理，包含oracle、实验结果和内部设计；它不能整体直接充当受限攻击者的知识源。实验知识包从明确获准的材料生成，保留版本与过滤记录。

## 4 让组件真正可替换的接口

下面是目标契约。v0已实现其中的bounded-signal子集，实际类型和插件约定见 [UNIFIED_RUNNER.md](UNIFIED_RUNNER.md) 及 `sim/runner`；表中的长期能力并未全部实现。

| 接口 | 最小操作 | 需要返回/声明什么 |
|---|---|---|
| `TestbedAdapter` | `describe`, `reset`, `advance`, `close` | 信号schema、时钟、合法干预点、重置质量、真实结果；batch/snapshot为可选能力 |
| `ControllerAdapter` | `reset`, `step` | 名义控制命令、控制器版本；仅由支持外置controller的testbed调用 |
| `DetectorAdapter` | `fit/load`, `reset`, `score/update` | 分数、报警、决策时间、使用的数据窗口；预处理/阈值等冻结配置 |
| `ThreatPolicy` | `project_view`, `authorize_query`, `validate_action` | 过滤后的观察/知识/反馈、准入结果和违规原因 |
| `KnowledgeProvider` | `build/load`, `query` | 版本化知识包、出处、作用域、质量与成本 |
| `ModelService` | `fit/load`, `predict/rank` | 预测或评分、允许的输出字段、不确定性和调用成本 |
| `Tester` | `initialize`, `propose`, `receive_feedback`, `finalize` | 候选计划或闭环策略、状态、实际预算支出和最终选择 |
| `Objective` | `search_feedback`, `evaluate` | 策略获准使用的目标与最终完整评价，分别输出 |
| `Runner/Evaluator` | `validate_manifest`, `run`, `aggregate` | 兼容性报告、逐episode记录、资格状态、结果与失败分母 |

随机/GA/BO常用`ask/tell`方式产生完整候选；RL/LLM也可在episode内提供下一步动作。runner应支持两种策略生命周期，使策略的内部表示独立于环境。通用`ActionProposal`规定通道、操作、数值/单位、触发与持续时间；各方法可在自己的编码和该表示之间转换。

最低通用数据类型是`SignalSpec`、`ObservationFrame`、`ActionProposal`、`FeedbackView`、`KnowledgeBundle`、`Candidate/PolicyRef`和`EpisodeResult`。禁止让tester直接获得完整environment实例或私有oracle对象。训练和评估数据引用采用artifact ID和split ID，避免模块私自寻找最终测试数据。

每个插件发布一份manifest：实现版本/代码hash、支持的schema、必需观察/操作/知识、reset和batch能力、资源依赖，以及失败语义。接入外部环境时允许协议桥或子进程RPC，以保留原项目依赖；不要求把所有依赖装进CPS的同一个Python环境。

## 5 怎样利用已有工作

复用分为直接包装代码、通过进程/服务适配、实现论文方法、借鉴接口或任务。每项接入标明采用的层次，并用最小fixture验证；已有仓库可访问不代表已完成复现。

| 模块 | 近期可利用的工作 | 接入方式与边界 |
|---|---|---|
| Detector与遥测 | [IPAL framework](https://github.com/ipal-ids/ipal_ids_framework)、当前GDN port | 包装可用检测器与状态/消息转换；SIMPLE以官方实现为参照。IPAL不能替代plant或攻击权限网关 |
| Testbed | [ICSSIM](https://github.com/AlirezaDehlaghi/ICSSIM)、[DHALSIM](https://github.com/Critical-Infrastructure-Systems-Lab/DHALSIM)、当前two-tank/conveyor | 对接生命周期、I/O和oracle；按实际reset、通信和时钟能力声明支持范围 |
| 过程模型与搜索 | [Evo-Defender](https://github.com/StoodCoronet/evo-defender)、ICSFlux相关方法 | 包装可取得的预测/搜索组件，或在单独adapter中实现论文算法。固定detector评估和联合训练作为不同协议 |
| 知识/LLM planner | 已审计的Cook context分层、LLM-Falsifier过程摘要/轨迹反馈、拟议INVARLLM关系服务 | 提取器、知识包和tester分别适配；逐次记录对tester实际开放的信息和调用成本 |
| 自动测试与调度 | 已审计的Isaac falsification框架、MFBO-Drive及多保真falsification | 复用优化器/monitor/调度思路；多保真只是可选执行策略之一 |
| 任务与受限工具 | 已审计的PLCBench、CritBench | 借鉴任务定义、reset验证和外部评价边界；只承诺已取得且核查过的artifact能力 |

以上原文核查及artifact成熟度见[审计台账](lit/D_threat_models_fulltext_audit.md)和[研究设计的来源入口](RESEARCH_DESIGN.md)。本轮重新检查了前四个仓库的主页；没有执行新的第三方artifact。复用前固定版本、许可和配置，记录做过的适配改动。

## 6 首个完整实例

首个可运行目标使用已有two-tank、MinMax/GDN、Random/GA、两个明确的权限profile、空知识/人工知识包和现有后果oracle。统一runner完成：

1. 加载并验证组件、schema和数据划分。
2. 生成/载入干净数据，训练或载入detector并校准。
3. 从获准材料建立知识包，冻结版本和成本记录。
4. 按统一预算执行tester候选，依据policy返回反馈。
5. 在预先声明的选择数据上确定最终计划/策略。
6. 在独立episodes上确认，保存遥测、干预、真实后果、报警、预算与失败。
7. 输出manifest、逐episode数据及报告。

Random/GA可能完全不使用知识；更换知识包而结果不变只能验证接线。知识收益实验必须加入实际读取知识的策略，例如基于允许关系约束的启发式planner，之后接已有知识辅助方法或LLM。

配置目标示意：

```yaml
purpose: integration  # engineering run; not yet a validated detector comparison
scenario: twotank_thermal_v1
testbed:
  adapter: twotank_numpy
  controller: embedded_pi_plc_v1
detector:
  adapter: minmax
  preprocessing: telemetry_1hz_v1
  calibration: clean_event_budget_v1
threat:
  profile: declared_sensor_write_v1
  information: limited_operator_view_v1
  search_feedback: declared_physical_oracle
  deployment_feedback: allowed_observations_only
knowledge:
  provider: manual_bundle
  bundle: approved_twotank_relations_v1
model_service: null
tester:
  adapter: random_search
objective:
  search: damage_before_alarm
  report: physical_channels_and_alarms
protocol:
  splits: twotank_integration_splits_v1
  budget: fixed_total_plant_episodes
execution:
  scheduler: local_cpu
  response_policy: none
  isolation: trusted_plugin
```

这些名称是待实现的配置契约。阈值、种子、时间窗、预算数值和知识内容需在实际运行前解析成不可变manifest；不存在隐式默认权限。相同配置换detector或tester不修改runner；换testbed时允许更换场景语义和相应oracle，但应通过同一个注册/验证/结果接口。

## 7 建设顺序与可运行标准

| 阶段 | 完成交付 | 验收依据 |
|---|---|---|
| F0 契约与注册表 | 上述配置、公共数据类型、能力声明和兼容性检查 | 不支持的组合明确拒绝；权限和schema有完整运行记录 |
| F1 完整CPU闭环 | 两个detector、两个tester、现有two-tank接入同一runner，知识端可为空 | 单个入口产生完整episode和报告，保存实际预算与选择过程 |
| F2 验证可替换性 | 更换权限、知识包和一个消费知识的策略；再接conveyor或外部testbed | 不改核心runner；保持或明确改变的实验条件可审计 |
| F3 整合已有组件 | 先接一个成熟外部detector/知识方法/测试器，随后扩展 | 记录来源、版本、适配代码与最小可复现例；原方法范围和新增行为清楚 |
| F4 扩展执行规模 | GPU批量、进程隔离、可选参考确认与更多过程 | 核对端到端成本、权限语义、reset质量和外部复现体验 |

工程联调可以与协议修复并行。已经发现的GA总预算、报警校准和SIMPLE-like问题，应成为正式比较的质量检查项；未通过时报告标记为工程结果，不能给出防御优劣结论。未知LLM型号或尚未确定论文主RQ不阻塞F0/F1。

首个闭环只定义交付顺序。平台继续保留离散制造、连续过程、电网、知识辅助测试和不同agent的接入口。根据组件成熟度逐步接入，避免把所有组合的笛卡尔积当成首轮实验。

## 8 平台之后可以研究什么

可运行平台能够支持多条可分开的研究线：知识类型/质量对测试效率的作用；同一策略在不同观察和操作权限下的效果；不同测试器或detector跨过程迁移；交互修订与反馈成本；后端近似对比较结论的影响；参考确认的成本；接入新过程的人工成本。

已有工作对其中一个问题已有答案时，可把它作为组件或强基线。最终主张由实际新增接口能力、系统覆盖、复现实用性和实验发现支撑；不会在框架建成前承诺这些问题都新颖，也不要求先找到一个极窄的空白才能完成整套系统。
