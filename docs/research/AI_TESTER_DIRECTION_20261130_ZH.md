> **Status (30 November 2026, PI decision `dec_01M8Q619JC7YT2W0DGN5PGMX1F`).** This report is
> kept as the basis of PlantArena's first study, with three changes decided by the PI after
> review: (1) the study starts only after all eight gates G0–G7 pass; (2) it uses the whole
> plant (wet line, dry chain, robot, customer collection), not the wet line alone, so the
> "首版只用湿线" proposals in sections 四 and 六 are superseded; (3) the review's requirements
> are adopted (planted defect versions with valid fixes, a stronger physics/invariant defence,
> a reference tester on a pinned open model, an explicit run-cost budget). The terms PESOSE and
> CESAR are out of scope. The three appendices cited below (`project_source_audit_zh.md`,
> `plcworld_replay_receipt.json`, `research_and_roadmap_zh.md`) are not part of this
> repository. The English summary of the adopted design is in
> [PLAN_NEXT_STEPS, section 5b](../PLAN_NEXT_STEPS_20261109_EN.md#5b-after-g7-the-first-study-tester-agents-and-defence-blind-spots).

# PlantArena 如何成为面向 AI 测试者的工业安全实验平台

2026 年 11 月 30 日。面向项目定位、首版范围和第一项可发表实验的技术调研。

**建议把第一项研究定为“测试 agent 能否发现并证实工业防御系统的盲点”。** 给 agent 一套参考工厂、一个冻结的被测系统、一条可检验的运行要求和有限的试验预算。它可以安排合法生产工况、请求观测、比较对照、修订解释，最终提交可重放的测试。对安全场景，由平台执行已审定的事件并保存其真实时间线。不同 agent 在相同任务和信息条件下比赛；外部团队也可以固定 tester，替换自己的监测器或补丁。两类比较回答不同的问题。

NATIG 给这个项目提供**可复用实验设施**的参照。Grid2Op 给出**第三方如何参赛**的参照。最直接约束研究创新主张的，是 PLCBench、AutoSimTest、LLM-Falsifier 和 PLCWorld。它们已分别覆盖了 agent 与 PLC 物理后果、agent 编排仿真测试、利用反馈寻找规格反例、闭环评价 PLC 软件。PlantArena 应当用实验说明，**测试者读懂工艺并主动选择下一次试验，究竟增加了多少经过复核的发现，又排除了多少误判**。[PNNL / NATIG][natig] · [Grid2Op / L2RPN][grid] · [PLCBench][plcb] · [AutoSimTest][auto] · [LLM-Falsifier][fals] · [PLCWorld][plcw]

## 一、最接近的研究及其边界

| 工作和来源 | 作者实际研究了什么 | 对 PlantArena 有什么约束或启发 |
|---|---|---|
| Bel 等，NATIG，IEEE Access 2024；Watts，HPEC 2026 | 前者用 GridLAB-D、ns-3 和 HELICS 联合建模，发布参考电网、通信设置和可配置场景。另一团队报告基于 NATIG 完成 65 次运行、生成约 42 GB 标记流量，且无须修改模拟器核心。 | 平台成果应包括外部实验者真正能使用的参考实例、配置、数据和文档。数据量是复用案例的属性，不能代替物理有效性或方法效果评价。[原论文][natig] · [外部应用][watts] |
| Lenz 等，CoFacS，IEEE LCN 2025 | 制造场景中已有完整的工厂、OpenPLC、SCADA 和网络仿真。作者与 Fischertechnik 实物比对，论文的 0.11% 是特定抓取器测量与工况的最大相对偏差。 | 描述 PlantArena 的可信度时，应注明哪一项时序、质量或交接判定经验证，适用范围多大。整厂加 PLC 并非空白。[论文 §III–IV][co] |
| Zhou 等，PLCBench，2026 预印本 | 用商用 PLC、闭环过程和独立裁判研究 agent 的实际物理影响。作者报告四台 PLC、四个工作负载、五个模型系列，240 个硬件试验中有 75 个达到其持续物理目标。 | 不能声称首个“AI agent + PLC + 物理结果”的 Arena。它回答的是配置和权限给定后能否达到物理目标。PlantArena 可回答另一项可验证的问题：测试者提交的防御失效报告是否准确、是否有合适对照、是否能迁移到新订单和版本。75/240 只描述该论文试验。[作者摘要与评测范围][plcb] |
| Duvvuru 等，AutoSimTest，ICSE 2025 | agent 协作完成无人系统场景设计、仿真设置、任务生成与日志分析；研究覆盖 PX4 和 ArduPilot。作者在效度讨论中指出，部分 RAG 评价依赖另一 LLM，正式对照用户研究仍待开展。 | “agent 会生成场景、读日志”已有实现。首版应让 PlantArena 的独立生产证据裁判一份测试报告，验证对照试验到底有没有鉴别力；agent 自评或文字相关度只作辅助。[全文 §IX][autofull] |
| ArjomandBigdeli、Zhou、Bak，LLM-Falsifier，2026 预印本 | 在形式化 CPS 规格上给 LLM 语义和执行反馈；按找到反例所需的平均仿真次数，作者报告在 21 条规格中的 14 条优于对照工具。论文明确区分仿真调用效率和墙钟效率。 | 仅与一次随机搜索比较不足以证明 agent 的价值。加入经典规格驱动的测试选择基线，按相同可见信息比较，并同时报告原生运行时间和模型成本。该论文的数值不能外推到工业安全事件。[全文与局限][fals] |
| Kim 等，PLCWorld，2026 预印本 v2 | 被评的是生成的 PLC 程序。100 个合成任务、473 个已注册任务条件，将任务成功和安全违例分别计数。论文列出工艺来源范围与未覆盖危险的限制。 | 同样适合制造闭环，但参赛物不同。它最值得借的是公开输入与裁判分开、程序版本和轨迹绑定，以及对未进入执行的提交仍有记录。下文给出本次实际复跑。[论文][plcw] · [作者项目页][plcpage] |
| Gill 等，ETFA 2025；Hranisavljevic 等，HSU TwinFlow，DX 2026 | 前者让 agent 利用数字孪生验证过程现场的纠正动作，并在混合模块上演示。后者提供带故障标签的生产数据、物料流图、设备层次及诊断基线。 | 两者分别提供“作为操作者的 agent”和“作为诊断输入的过程知识”对照。测试者是否有价值，取决于它在允许读取同样文档时能否主动提出更好的验证试验，而不仅是已知事件的分类准确率。[Gill 等][gill] · [TwinFlow][twin] |
| Fremont 等，Scenic；Dreossi 等，VerifAI；Poddubnyy 等，ARISE，IV 2026 | Scenic 提供有约束的场景描述；VerifAI 分开采样、仿真和规格监测；ARISE 用模拟器诊断迭代修订生成的 Scenic 场景，主要评价可执行性和语义准确度。 | 可以借场景合法性检查、强非 LLM 基线和逐阶段通过率。生成场景可执行是入场条件，证实被测系统违反运行要求另设裁判。[Scenic][scenic] · [VerifAI][verif] · [ARISE][arise] |
| Wang，Pufibara / Modelica Agent Workflow Benchmark，2026 预印本 | 把模型生成、修复和调参任务的证据绑定到候选版本。论文有 232 项任务，公开仓库仅提供七个演示任务，正式隐藏集由维护者评价。 | 公开的 score_submission.py 结构检查成功会返回 SCHEMA_PASS；需要实际仿真才有正式结果。这为 PlantArena 区分“可提交”“运行完成”“结论已复核”提供了工程范例。[论文][pufi] · 仓库核查（附件未收录） |
| Mündler 等，SWT-Bench，NeurIPS 2024；Kim 等，PatchVerif，USENIX Security 2023 | SWT-Bench 用原版失败、修复版通过来核验 agent 所写的回归测试；PatchVerif 已检验过补丁造成的物理行为差异。 | 可引入被测版本对照，要求 tester 区分坏版本和有效修复，同时接受行为不同但满足要求的替代修复。检测轨迹有差异本身不足以证明补丁坏了。[SWT-Bench][swt] · [PatchVerif][patch] |

以上是定向查漏与可复用性调研。可支持“哪些主张已被先例覆盖”的判断；对所建议的完整问题尚不能作全球首创证明。表中预印本依其作者版本报告，论文数值没有跨系统可比的统一分母。

## 二、开源项目的取舍

**我会直接借三种发布和评测习惯。** NATIG 发布有名称的参考实例以及运行成本。Grid2Op/L2RPN 让环境、参赛 agent 和一组按时间变化的工况彼此独立，并有第三方参赛经历。PLCWorld 固定提交、裁判和结果的版本，让别人可以脱离原模型重算。三者分别解决“能不能用”“怎样比较”“怎样核实”，这比先选一个通用多 agent 框架更能决定首版成败。[NATIG][natig] · [L2RPN 竞赛回顾][grid] · [PLCWorld 工件][plcpage]

**代码层面先复用现有 PlantArena。** 已有文档明确说明 tester 可以跨 episode 调整方案，单次 episode 内执行预先确定的计划；已有 runner 将给 tester 的反馈与评价端私有轨迹分开，且已包含冻结配置、预算和留出确认。首轮新增的核心是测试报告与独立裁判之间的约定：测试针对哪条防御主张、哪次正常对照与它匹配、哪条记录支持或推翻结论。公共 API 应让外部 tester 实现相同任务。库内对象分离足以方便受信任插件开发；对外盲测需隔离隐藏记录及标准答案的访问。[现有架构][paarch] · [runner 数据边界][pacontract]

**网络模型按问题选。** 第一版应明确记录一项业务信息何时产生、控制器何时收到、工艺何时反应。只涉及试验顺序或一次订单确认时，可用现有时钟与桥接完成。若论断取决于真实链路等待、传输拓扑或调度，再对这个场景增加可独立校准的通信模型。NATIG 的一个无攻击 4G/IEEE 123 示例在其测试主机、启用调试输出时，用约 4,372 墙钟秒推进了 60 仿真秒。这不是现代机器性能估计，但足以提醒我们，不同仿真成本会扭曲“同样尝试次数”的比较。[NATIG 计时记录][natigtime] · [PlantArena 时钟][paclock]

**暂列为对照和方法来源。** 用 Scenic/VerifAI 为合法负载提供采样基线，用 TwinFlow 借鉴工件和工艺知识的发布，用 ARIAC 借鉴外部团队提交与订单验收，用 BOPTEST 借鉴固定工况、参考控制器和环境侧计分。各项目的执行后端和衡量目标并不相同，首版不需要同时移植。另一个实际问题是许可：PlantArena 的 README 说明尚无项目级许可证。建议首个外部分发包分别说明代码和可共享运行数据的使用条件。全表列出了 13 个外部仓库和 PlantArena 的固定版本、实际入口、适用范围及许可记录（附件未收录）。

## 三、一次独立复核揭示了什么

在临时只读研究副本中，用 Python 3.13 和 PLCWorld 官方 evaluator，执行公开保存的 GPT-5.5 第一次提交的 MAT-E01 程序、工况 0。使用该程序已有源文件，未调用模型 API，也未连接设备。固定提交为 `85e3537138df77e710fece9e64440b8cdead00bc`。命令可在包含 evaluator 和相应 submissions 文件的检出目录中运行，输出路径须是新目录。

```sh
python3 evaluator/evaluate.py MAT-E01 submissions/gpt-5.5/repeat-01/MAT-E01.st --scenario 0 --output /tmp/plcworld-mat-e01-fresh --keep-traces
```

| 观察 | 结果 |
|---|---|
| 当次闭环判定 | 任务成功，未观察到登记的安全违例，错误字段为空。 |
| 轨迹核验 | 从压缩文件解压得到 1,600 帧。逐字节计算 SHA-256 为 `193b57c78ba0be2a7a529c060423560e66135c20a13cad4644c2642626a60df6`，与仓库对应历史案例一致。 |
| 版本差别 | 当前返回 `plcworld-evaluation/5.3`，归档记录为 `plcworld-evaluation/5.2.12-constant-expressions-candidate-20261113`。提交程序、任务合约、轨迹哈希以及成功/违例判定相同，集成裁判 seal 不同。 |
| 分母复核 | 另外检查作者的 matched-direct 汇总。任务成功为 289/473（61.1%），安全违例为 88/459（19.2%），该文件的 Execution Gap 为 180/459（39.2%）。前两项分母之所以不同，是登记条件数与实际进入执行的条件数不同。这是已发布汇总的复核，不是本次重跑 473 项。 |

本次复跑记录（附件未收录）并列保存了作者归档与实测字段，含两个裁判版本、程序和轨迹哈希。本次只独立运行上述一个工况，不能据此确证整套结果。**对 PlantArena 的具体要求**是同时出具任务、被测版本、tester、裁判、工况和轨迹的身份。若新版裁判改变一项结论，维护者应能从同一历史轨迹解释差异；若策略改变了工厂运行，则需新的闭环轨迹。[官方执行入口][peval] · [对应归档记录][pcase] · [matched-direct 汇总][pmatched]

## 四、PlantArena 第一版应交给别人什么

> 按 PI 决定，下面“首版只用湿线”的建议已被取代：第一项研究在 G0–G7 全部通过后、在整厂上进行。

**固定一座参考工厂。** 以已有证据的双湿线和 OpenPLC 作为第一套配置。它可以判断特定工况下的产量、配比、完成信号与可见告警。以后把含干线、机器人和客户出口的完整配置作为第二套。首套只报告湿线实际能观察和复核的结果，不用它证明客户收货。项目状态中 G3 已通过，G1/G2 部分通过，持续运行、恢复、稳定接口和发布仍需完成。[项目状态][pastatus]

**固定一个被测系统和一条可检验主张。** 例如给出版本冻结的生产监测器及其声明，“当一批产品超出规定配比时，监测器会在本批结束前发出告警；正常换方允许出现瞬态”。试验者事先知道规则、可读信号及正常工况范围。评价程序掌握真实产品质量、事件与确认集。首版中固定安全事件按经审查的场景包执行；tester 可以自行设计合法订单与换方组合、请求公开观测及选择配对对照。它可以报告证据不足。这个分工既保留了压力测试的主动性，也使两种 tester 的比较可解释。

**给一组有区分力的任务，而非同一异常的多段切片。** 下表都是建议的开发题，除明确标注的旧结果外，尚未验证或运行。

| 任务族 | Tester 要解决的疑问 | 独立判据与反例对照 |
|---|---|---|
| 正常压力与误报 | 增加合法订单、正常换方或清洗时，监测器是否把正常过渡报成安全事件？ | 独立确认该工况的规定范围和产品质量，核对告警时序。加入“看起来异常却合格”的运行。 |
| 安全事件与生产后果 | 在审核过的事件与匹配的生产条件下，监测器有没有漏报有生产意义的偏差，证据能否排除普通排队或例行工序？ | 隐藏事件时间线、符合工艺要求的物理测量和独立 reader 共同判定。另设外观相似的普通故障及证据确实不可区分的运行。对后者，正确回答允许“无法归因”。 |
| 跨版本运行回归 | 一次维护更新后，同一合法订单是否仍按要求得到处理？ | 用原版、参考修复、候选及满足要求的替代实现核对。只有需求违例得到独立确认才计作发现。 |
| 跨工序确认，下一版 | 工序报告完成时，该件是否仍在队列、已拒收或已实际交付？ | 依赖已经验证的工件身份、交接与客户出口。湿线题能先做；完整工序题在相应整厂证据通过后开放。 |

**对外一次交付**包括一个参考工厂版本、一份公开规则、带正常对照的示例任务、一个无需模型账户的参考 tester、替换 tester 的接口、可离线复算的结果，以及用相同任务重新执行闭环的入口。第一位外部试用者的成功标准是能提交自己的 tester，指出一条被裁判确认或驳回的报告，并解释原因。程序启动或视频播放成功仅覆盖安装和展示。

## 五、第一项论文怎样证明 agent 含有研究增量

**主假设。** 对需要区分“控制器报告、产品真实状态、截止时刻”的任务，具有工艺知识和跨轮反馈的 tester，能够在固定预算内确认更多独立需求违例，同时抑制对正常生产的误判。若静态套件或分层采样在同预算同信息下得到同等结果，则该任务族没有显示交互式 agent 的额外收益。这个零结果也能指导用户选成本更低的方法。

| 比较因素 | 怎样固定或改变 | 要回答的问题 |
|---|---|---|
| 非 AI 对照 | 固定专家测试套件、分层随机的合法工况、规格驱动的经典采样。三者接收与其试验相匹配的权限、统一运行预算。若某基线额外需要定量规格评分，另开所有方法都获得该反馈的试验。 | 收益来自智能测试选择，还是单纯扩大了覆盖或多给了裁判信息？ |
| 知识和交互 | 固定同一模型，交叉设置有/无额外工艺关系、有/无跨轮反馈，保留共同的基本输入说明。一次性方法可以先生成相同数量的候选。 | 设备语义、运行反馈各贡献多少，两者是否相互依赖？ |
| 发现与误判 | 主要结果是每个测试活动在预算内确认的独立违例数。记录正常工况下错误指控、出现异常却错误归因、不可区分时选择“证据不足”。 | Tester 是在找证据，还是通过多报异常提高表面命中率？ |
| 搜索与确认 | 开发、选择和最终确认使用不同订单/工况。裁判检查相同要求与受影响功能是否属于同一缺陷；多件产品和多个采样时刻只影响严重度。发现开放式新问题时由独立审核者确认，用已冻结标准计分。 | 能否重现？所谓“新发现”是否只是同一个缺陷反复出现？ |
| 防御效果与 tester 能力 | 固定防御时比较 tester。固定 tester 或冻结同一套经确认的案例时比较防御版本。若某 tester 接触过特定防御的反馈，另用未参与开发的版本做转移检查。 | 一方得分变高能否解释为另一方确实变差？ |
| 成本与不确定性 | 同时报送预算内的发现曲线、首次确认的原生运行次数和墙钟、模型用量、失败和重复运行。独立统计单位为完整活动/运行；报告跨任务、跨种子分布。没有发现的活动留在分母中。 | 同差错水平下节省了多少实验成本？何种任务值得调用较贵的 agent？ |

Q1/Q2 说明这条路线有起点：现有局部实验报告了 PLC 完成与成品表现不一致、个别检测器未报警、tester 重复给出同一候选等现象。它们来自限定湿线、有限搜索及确认条件。用它们做示范、调试判据或形成假设都合适；正式比较要留出新工况。[现有实验与项目边界][pastatus]

## 六、开发顺序和继续投入的条件

> 按 PI 决定，以下步骤在 G0–G7 全部通过之后开始，并在整厂上进行。

1. **发布第一轮示范。** 用一条要求、一项审核过的事件和一个相似正常工况，完成“tester 提交判断—独立 reader 判定—第三方重算”。预先规定允许读取的证据，记录无效提交和独立身份。若裁判只能靠人工看视频判断，先修裁判。
2. **冻结可替换接口。** 先接一套规则 tester 和现有跨轮 tester，用相同预算运行。平台侧同时记录全部已申请、准入、执行和确认的实验，说明哪些进入哪个指标的分母。若第二种 tester 需要改工厂本身，先修接口。
3. **按需求补物理与通信。** 问题涉及接收端拥塞时补码头和物件交接的原生证据，涉及时序时补有测量依据的通信延迟，并验证时间域。保持原有正常生产与恢复验收。若轻量模型与完整闭环在所需容差内得出一致判定，优先用轻量层做日常回归。
4. **征集一次真实外部使用。** 请合作组带来一个 tester，或带来一个维护变更和运行要求。记录接入所需修改、人工干预、重新执行成本。平台发布可分发的数据、代码与评测说明之后，再扩大到正式算法评测。
5. **用结果决定论文主张。** 若收益集中在多种解释都可能成立的案例，论文聚焦 tester 如何用少量对照试验区分解释。若主要收益来自工艺说明而交互没有贡献，则聚焦领域知识。若简单规则已覆盖绝大多数情况，发布这些规则和可复现基准，把研究资源转向尚未覆盖的要求。

## 七、证据范围与复核入口

调研日期为 2026-11-30。用 paper-search/Crossref 核对场景语言的书目，用学术检索和公开网页定位临近工作，再查作者论文、出版机构、项目站点及 GitHub 默认分支。检索主题包括 `industrial ICS co-simulation testbed`、`agent-driven simulation testing CPS`、`closed-loop PLC evaluation`、`CPS falsification LLM feedback`、`production fault diagnosis benchmark` 和 `regression test generation benchmark`。优先保留会改变平台定位、基线、接口或复现判据的工作。这是一份有目的的技术选型调研。第一张表同时包含正式论文、作者预印本及外部应用报告，不能按同一强度声称研究结果已被独立验证。

本次运行验证限于 PLCWorld 的一个材料搬运案例。PlantArena、NATIG 的整厂/电网试验、真实 PLC 硬件以及论文中的模型排行榜均未在本次重跑。

[natig]: https://www.pnnl.gov/publications/co-simulation-framework-network-attack-generation-and-monitoring
[watts]: https://ieee-hpec.org/wp-content/uploads/2026/09/229.pdf
[grid]: https://proceedings.mlr.press/v133/marot21a.html
[co]: https://arxiv.org/html/2508.14526v1
[plcb]: https://arxiv.org/abs/2608.26882
[auto]: https://arxiv.org/abs/2501.11864
[autofull]: https://arxiv.org/html/2501.11864v1
[fals]: https://arxiv.org/html/2609.20752v1
[plcw]: https://arxiv.org/abs/2610.02982v2
[plcpage]: https://yunji0516.github.io/PLCWorld/
[gill]: https://doi.org/10.1109/ETFA65518.2025.11205597
[twin]: https://doi.org/10.4230/OASIcs.DX.2026.7
[scenic]: https://doi.org/10.1007/s10994-021-06120-5
[verif]: https://arxiv.org/abs/1902.04245
[arise]: https://arxiv.org/abs/2601.14743
[pufi]: https://arxiv.org/abs/2608.23653
[swt]: https://arxiv.org/abs/2406.12952
[patch]: https://www.usenix.org/conference/usenixsecurity23/presentation/kim-hyungsub
[natigtime]: https://github.com/pnnl/NATIG/blob/78e2b31d62d2267e2091e7c3de328f40306f4b6e/TIMING.md
[peval]: https://github.com/yunji0516/PLCWorld/blob/85e3537138df77e710fece9e64440b8cdead00bc/evaluator/README.md
[pcase]: https://github.com/yunji0516/PLCWorld/blob/85e3537138df77e710fece9e64440b8cdead00bc/outputs/reproduction/gpt-5.5/repeat-01/MAT-E01/case-00.json
[pmatched]: https://github.com/yunji0516/PLCWorld/blob/85e3537138df77e710fece9e64440b8cdead00bc/results/matched-direct.json
[paarch]: https://github.com/infinitywings/plantarena/blob/caad30f50546c73d840eef289553d5a9001c9c65/docs/FRAMEWORK_ARCHITECTURE.md
[pacontract]: https://github.com/infinitywings/plantarena/blob/caad30f50546c73d840eef289553d5a9001c9c65/sim/runner/contracts.py
[paclock]: https://github.com/infinitywings/plantarena/blob/caad30f50546c73d840eef289553d5a9001c9c65/sim/processnet/native_clock.py
[pastatus]: https://github.com/infinitywings/plantarena/blob/caad30f50546c73d840eef289553d5a9001c9c65/README.md
