# 可配置攻击者能力的 CPS 评估研究

核查日期：2026-10-16。本文服务于当前 CPS benchmark 的模块设计和研究定位。逐篇原文定位见 [原文证据表](lit/D_threat_models_fulltext_audit.md)，公开仓库版本和文件核查见 [artifact 记录](lit/artifact_audit_2026-10-16.json)。

## 研究判断

现有工作已经覆盖攻击者知识与权限的形式化、受约束的检测器规避、物理闭环攻击搜索、LLM 工具权限和多种过程的评估。**“AI attacker + simulator + detector”以及“支持可配置 threat model”都不足以单独构成新颖性主张。**

本项目值得检验的研究问题是：在明确执行信息权限、操作权限和资源预算之后，检测器的相对表现、首次报警前的物理后果，以及 A/S/M 的收益如何变化。可执行配置、权限审计和统一接口是回答问题的实验基础；科学贡献需要由可复现的能力效应、排名变化或评估偏差证据支持。这里提出的是候选研究定位，尚未证明其唯一性或实验结果。

## 核查标准与范围

- 对 22 项论文的关键原文章节进行了定位核查；“原文核查”不表示逐页阅读全文或已经复现实验。各条目写明实际检查的章节、公式、表格或 PDF 页码。
- 对 13 个公开 GitHub 仓库检查了 API 元数据和完整文件树；进一步读取了其中与配置、接口或复现有关的源文件。树哈希和所读文件的内容哈希已记录。
- 论文事实、代码事实和本项目推论分开陈述。网页摘要、检索摘要和已有文献笔记只用于发现线索，不用于断言前人缺少某项能力。
- 本次没有执行第三方 artifact，没有验证论文数值可复现。公开仓库不等于完整复现包；许可证字段为空表示本次未识别到明确许可证。
- GridStratLLM 的全文仍未取得；相关数据页可检索，但直接下载访问受到证书问题影响。该项不参与排除式 novelty 判断。另有筛选线索列在证据表末尾。

这是一轮针对当前设计问题的深入核查，不是穷尽性系统综述。检索围绕资源受限攻击模型、CPS detector evasion、闭环攻击搜索、LLM/PLC benchmark 和公开 artifact 展开，并沿原文参考文献、机构存档、作者仓库和数据记录追踪。

## 最需要对照的工作

| 工作 | 原文已经覆盖什么 | 对本项目的直接约束 |
|---|---|---|
| Teixeira 等，Automatica 2015 | 区分系统知识、读取资源、干预资源 | 信息权限和操作权限应独立定义；这一拆分本身已有明确先例 |
| Urbina 等，CCS 2016 | 隐蔽攻击影响与误报间隔的权衡；检测器所见命令与实际执行命令的差别 | 必须声明信号的观测位置；不能只以 F1 评价物理保护效果 |
| Erba 等，ACSAC 2020、RICSS 2024 | 受约束读取/篡改、实时隐藏异常、物理操纵与 SCADA concealment 分离、网络实现约束 | 不能将这些工作笼统归为离线数据攻击，也不能声称首次研究闭环 concealment |
| SAGE、Shereen 等的 RL-AGC | 将物理影响、检测和攻击约束联合建模 | 损伤与隐蔽性联合优化已经有方法基础，需要比较具体权限与评价协议 |
| Evo-Defender，RAID 2025 | 预测模型引导攻击，攻击与检测器增量训练交互，在 TE 和机器人装配工作站评估 | 必须区分固定检测器压力测试与检测器共同训练；不能声称首次 attacker–defender 闭环 |
| Baiting AI，2026 preprint | 多种知识条件、有限通道的时序干预、检测与过程影响，并含 Factory I/O 扩展 | 操作配置需要包含延迟和时序，不能只支持数值覆盖 |
| FEVA-ICS，CPSS 2026 | 可调用 IDS 接口、标签查询、保护属性、特征幅度和时间一致性约束 | 是重要的检测器规避基线；其公开数据集实验与我们的新攻击物理闭环执行应分别比较 |
| Cook 等，TOPS 2026；PLCBench，2026 preprint | 前者改变提供给 LLM 的目标信息；后者测量实时反馈下的持续物理后果 | 信息量/上下文消融和 LLM 物理攻击都已有先例；S 不能仅等同于“多写一些 prompt” |
| CritBench，2026 preprint 与当前 artifact | 配置化任务、过滤工具、独立状态评分；当前代码增加 GRFICS 任务 | YAML、工具 allowlist 和独立 grader 都已有先例；需要检查变量级权限是否真正执行 |
| ICSFlux，S&P 2026 | 固定控制器内部条件下，通过合法操作员命令搜索物理违规 | “控制器之后强制执行器”与“HMI 合法命令”必须作为不同操作面 |

上述各项的原始链接和可支持的具体结论分别见证据表 [P01–P15](lit/D_threat_models_fulltext_audit.md)。表中的差异是按已检查的实验范围划分，不代表相关框架不能扩展。

## 需要纠正的已有结论

### 受约束和实时攻击已有直接先例

RICSS 2024 §4.1–4.5 的框架同时提供面向 PLC 的过程操纵和面向 SCADA 的隐藏数据，不能概括为“不会影响物理过程”。ACSAC 2020 §5.7 还有 WADI 实时实验，不能概括为仅离线评估。SAGE 的三个案例包括热轧过程及两类图像案例，不能用模糊的“单一模拟 plant”替代其实际覆盖范围。见 P03、P05、P07。

因此，旧笔记中“没有前人同时具备这些组成部分”的绝对判断应撤回。是否存在更窄、可论证的差异，必须落实到实验协议和原文逐项对照。

### 本地 SIMPLE 是自定义变体

原版 SIMPLE §4.2、PDF 第 8–9 页与官方 IPAL 源码一致：Steadytime 默认筛选训练取值数不超过 10 的通道，并按状态衡量持续时间；Histogram 记录窗口内各取值出现次数。本地 [baselines.py](../sim/bench/baselines.py) 将 steady-run 应用于所有特征，所谓 histogram 则统计数值发生变化的次数。

所以现有结果只能归于 **local SIMPLE-like baseline**。这可能影响它为何容易发现持续恒定的模拟传感器覆盖，但影响大小尚未重跑验证。应保留当前变体作为明确命名的对照，同时增加与原方法一致的实现，再进行公平阈值校准。见 P17 与 artifact 中的两个已核查官方源文件。

### 论文发布声明和 artifact 可用性必须分开

PLCBench 原文 Appendix N.2 描述计划发布的材料；本次没有定位到可独立检查的正式代码发布。GridStratLLM 当前仓库只有 LICENSE。FEVA-ICS 则确有 notebook 和结果表，但 README 提及的 requirements.txt 不在已核查文件树内。Evo-Defender 提供数据、模型、测试及部分基础设施，完整搜索/共同训练流程仍需进一步核验，不能仅凭论文视为一键复现。见对应 artifact 记录。

## 对模块设计的修订

### 1. Threat Model Policy 作为统一契约

建议每个实验声明六组字段，而不只写 black-box / white-box：

| 字段组 | 必须表达的内容 | 设计依据 |
|---|---|---|
| 阶段 | 训练、搜索、部署各自的访问权限；是否可重置、重复查询、取得标签 | ConAML、BETA、FEVA-ICS 的 surrogate/data/query 假设存在实质区别 |
| 先验知识 | plant、controller、detector 分别已知哪些结构、参数和数据 | Teixeira；SAGE；Cook 的上下文分层 |
| 观察 | 可读取的信号、来源、历史长度、采样频率、延迟；不能默认等于可写集合 | ConAML 的受限读取与 BETA 的全矩阵读取、局部写入对照 |
| 反馈 | 无反馈、alarm bit、score、过程损伤、梯度分别授权；区分实际观察与离线训练信号 | Shereen 的 reward/observation 分离；Baiting AI 的报警反馈限制 |
| 操作 | 目标、插入位置、变换类型、保护信号、合法范围和作用持续性 | RICSS 的拓扑位置；ICSFlux 的 HMI 操作面；SDA 的缺失/陈旧值 |
| 资源与适应 | 通道数、累计干预量、时长、查询/rollout 预算、修订次数与时点 | Erba 的约束、Grid2Op 的预算接口、CritBench 的运行限制 |

配置中的“信息未知”表示 benchmark 不额外提供该信息，不能保证预训练 LLM 从未见过类似知识。S 消融应固定基础模型，改变经验证的外部关系信息；模型家族比较另列为实验因素。

### 2. 明确各方所见数据

同一变量至少区分真实 plant state、PLC input image、PLC nominal command、实际 applied action、SCADA/detector telemetry，以及 attacker view。仅用一个 telemetry 数组承担所有角色，会把不同 threat model 混在一起。尤其需要支持：

- 影响控制回路的 sensor spoof；
- 只影响监控路径的 concealment；
- 对下游执行器的覆盖，而检测器仍看到原 PLC 命令；
- 经 PLC 逻辑与联锁执行的操作员命令。

这些是不同的实验条件，不应通过同一个 signals 列表默认为等价。

### 3. 权限和时间语义在运行时执行

攻击算法只接收经过策略过滤的 ObservationView，并向 ActionGateway 提交计划。记录请求、实际执行、拒绝原因和预算变化。禁止通过通用 env 对象、工具返回的额外字段或评价日志泄露未授权状态。工具名称 allowlist 本身不能证明变量级权限受到执行。

时间约束也应由 backend 校验。当前 two-tank 的 0.1 s 步长与逐秒 schedule 不能自动视为支持论文中的细粒度网络延迟。后端不支持的 threat model 应显式拒绝或标为近似模型，并报告近似方式。

### 4. Oracle 与攻击者反馈分别控制

Oracle 可以用于所有实验的最终评价；是否向训练或搜索算法返回真实损伤，必须另行授权。优化真实 d_pre 的 GA 属于具有该离线反馈权限的 evaluator，不能在部署时仅看到 alarm bit 的 threat model 下隐去这项训练/搜索特权。

Snapshot/restore、plant 参数和 held-out seeds 属于运行器内部资源；是否向攻击者提供同样功能也是能力的一部分。A 的“中途修订”与针对检测器设计攻击算法这两种 adaptive 含义应分开标记。

## Artifacts 的复用顺序

| 优先级 | 材料 | 建议用途与实际限制 |
|---|---|---|
| 1 | IPAL IDS framework / transcriber | 对齐 SIMPLE 与 detector adapter；MIT；特定检测器仍可能仅按申请提供，不能把整个列表都当作已公开实现 |
| 1 | DHALSIM + Practical Evasion | 借鉴分离的 manipulation/concealment、YAML 配置和网络时序验证；DHALSIM 为 MIT，配套分析仓库未识别许可证 |
| 1 | FEVA-ICS | 对照受保护属性、black-box query 和时间窗口一致性；168 个 notebook cells，依赖及数据入口需整理，许可证未识别 |
| 2 | Evo-Defender | 对照模型引导搜索、固定/共同训练的差别和第二种过程；Apache-2.0；TE 基础设施说明使用 MATLAB 2023b，环境文件含 Linux/CUDA 固定依赖 |
| 2 | CritBench | 对照任务 schema、工具暴露、评分边界和 LLM 日志；MIT；论文与当前新增任务分别标注 |
| 2 | Grid2Op Opponent | 借鉴 action class、budget、duration、cooldown 接口；MPL-2.0；默认接口暴露的信息比受限攻击者可能更多，需再包装 |
| 3 | Cook 的 ICS-Attack-Synthesis | prompt 与生成输出语料，适合复核信息条件；不是已验证的在线 episode runner，未识别许可证 |
| 3 | ICSSIM / ICSSPulse | 前者用于网络与组件仿真，后者用于协议接口参考；均不能直接替代损伤评估和能力隔离层 |

13 个仓库均未在本次运行。另有 [RICSS 数据集](https://zenodo.org/records/13692004)，页面列出 20.9 GB 的过程与网络资料；它可用于静态分析及网络回放对照，不能代替主动 plant 执行。HAI 仓库提供真实/HIL 数据作外部数据检查，其 README 许可证段与内嵌数据元信息存在不一致，应按具体数据版本核实后使用。

## 可验证的研究问题

**RQ1 信息权限是否改变防御排名。** 固定动作集合、预算、检测器校准和 plant 分布，仅改变可读信号与反馈。衡量 damage-before-alarm 的配对差异，以及检测器排序是否稳定。先区分无反馈、报警反馈、分数反馈和显式 oracle 搜索。

**RQ2 操作位置是否改变能力收益。** 在 sensor-to-controller、controller-to-SCADA、actuator override 和 HMI command 条件下，检查相同数量的可控信号是否产生不同后果。动作空间不同的条件不能假装仅改变一项幅度参数。

**RQ3 A/S/M 的收益是否依赖 threat model。** 固定攻击算法或基础 LLM，逐项开启中途修订、经过验证的过程关系、预测模型排序；显式计入这些服务的训练数据、查询和计算成本。不同基础模型作为独立实验。

**RQ4 观察到的差异能否解释并迁移。** 固定检测器与可更新检测器分组；跨 detector seeds、攻击搜索 seeds、plant 参数和执行后端确认结果。报告不同权限下的失败原因，而不仅是最强攻击的单个数值。

这些问题的价值要由实验回答。新颖性不能由“没有搜到同名系统”或 artifact 缺失来证明；代码不可下载也不会消除论文的先行贡献。

## 下一步可执行工作

1. 建立少量有原文依据的 threat-model profiles：受限读取/写入、全读局部写入、仅 SCADA 隐藏、合法 HMI 操作、显式 oracle evaluator。将不支持的时序操作标为后续扩展。
2. 用这些 profiles 审计现有 two-tank harness 的实际信息流；修正本地 baseline 标识、GA/随机总预算和误报校准，再产生可信基线。
3. 接入经核对的 SIMPLE 组件和一项数据驱动规避基线；先完成固定检测器实验，再增加 A。LLM 接口服务于同一契约。
4. 在预留的新 seeds 上检验 RQ1/RQ2。结果稳定后再开展 S/M、第二种过程和网络执行验证。

本轮更新了研究依据与文档，没有改动攻击执行代码、检测器实现、既有实验数据或阈值。
