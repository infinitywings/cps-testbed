# 物理模拟组件选型与验证边界

2026-10-19。PI要求思考并检索学术界/工业界认可的额外物理组件。结论：需要按物理领域引入成熟组件和独立参考模型。当前整厂代码仍有价值，但它是明确假设下的低阶动态模型，不能独立承担液体空间流动、真实清洗效果、吸盘密封或接触损伤的物理有效性结论。本轮完成原始技术材料审阅与选型建议，没有安装或运行新的Modelica/CFD后端。

## 推荐组合与优先级

| 对象 | 推荐组件 | 在本项目中的作用 | 边界与优先级 |
|---|---|---|---|
| 水罐、管路、泵阀、夹套和供回水网络 | **OpenModelica + Modelica Standard Library Fluid/Media** | 建立P1/P2/P3/P6连续过程参考模型，再通过adapter替换自写的容量分配/集中换热 | 第一优先。1D网络适合全厂动态；不自动解析罐内3D混合、射流或晃液 |
| 温压相关密度、比热、黏度、焓 | **Modelica.Media；需要Python统一物性或额外流体时用CoolProp** | 替换不适用工况下的固定rho/cp，保持物性与能量变量一致 | 不必同时叠加两个物性库；现有虚构B示踪物不能自动映射成真实混合物 |
| 机械臂运动、输送与刚体碰撞 | **Isaac/PhysX继续集成；扩展已有MuJoCo作独立对照** | 在相同质量、惯量、驱动、摩擦、碰撞几何和控制时序下比较运动/接触结果 | MuJoCo的精确重放不等于物理真值；现有conveyor证据不能转移到UR10 |
| 对分布式接触压力敏感的抓取/装配 | **Drake hydroelastic contact**，按研究机制选择 | 检查接触面/压力分布简化对夹持、滑移或装配结果的影响 | 可选参考。它不是液体求解器，也不是完整有限元变形/破坏模型 |
| 局部罐内混合、灌注、自由表面、溢流 | **OpenFOAM的适当多相流/输运求解模块** | 为具体瓶口/槽体/喷嘴建立局部参考问题，测混合时间、压降、溢流量等 | 第二阶段局部验证；网格、时间步、边界条件和物性仍需收敛/校准 |
| 运动容器晃液、液体冲击与多刚体耦合 | **DualSPHysics + Project Chrono** | 液体与运动结构互相影响时的候选参考，复用已有FSI耦合 | 仅在该现象决定后果时启用；不能用其海岸/浮体算例的验证替代我们的包装工况验证 |
| 模型交换与协同仿真 | **FMI/FMUs + FMPy或OMSimulator**；网格场耦合另评估preCICE | 对接统一runner，声明输入输出、时钟、事件、状态保存和初始化能力 | FMI是接口标准，ROS2是通信层，均不自动保证守恒、稳定性或确定性 |

如实验室已有相应许可，**Simscape Fluids / Simscape Multibody**可作为工业工具参考路径。公开benchmark的默认执行链应尽量不依赖商业许可；付费工具名称本身不构成物理验证证据。[MathWorks官方产品与接口说明](https://www.mathworks.com/products/simscape-fluids.html)

## 为什么不继续把所有物理都写成自己的ODE

现有M1能证明质量/示踪物/显热核算闭合和跨流程相互影响；供水仍是容量分配近似，尚无实际压力网络、泵曲线与流动惯性。时间步减半后部分工段事件仍相差约29 s，所以对“精细攻击时机”应继续保留限制。成熟过程库可减少基础方程/介质/求解器的重复实现，但仍必须检查我们的控制事件、分步耦合和参数；更换库不会自动修复这些问题。

新CIP模型的液膜、清洗时间和交换系数也是工程假设。开发中已出现“控制器清洗完成、内部膜残留仍不达代理标准，而最终配比仍在产品容差内”的情形。这说明清洗代理、成品质量和真实卫生/化学效果必须分开；不能通过把所有短洗标成bad来制造检测挑战。

Isaac surface gripper使用D6约束连接接触刚体，并用刚度、阻尼和力限描述保持/断开。要研究真空泄漏或密封失效，应增加负压回路、有效面积/泄漏及剪切/力矩模型，并通过试验数据辨识；把30 N阈值换成另一个碰撞引擎并不会得到真实吸盘模型。[NVIDIA原始技术说明](https://docs.isaacsim.omniverse.nvidia.com/6.2.0/robot_simulation/ext_isaacsim_robot_surface_gripper.html)

## 全厂与局部精度如何组合

```mermaid
flowchart TB
  Runner[统一实验runner与预算] --> Control[PLC与生产调度]
  Control --> Thermal[Modelica热流体网络 / 当前低阶过程adapter]
  Control --> Robot[ROS2与Isaac机械臂]
  Thermal <--> Coupling[时钟 物料 能量 工件接口]
  Robot <--> Coupling
  Local[OpenFOAM或SPH局部参考问题] --> Params[校准参数 / 降阶模型 / 有效域]
  Params --> Thermal
  Params --> Robot
  Check[解析算例 / 独立引擎 / 实验数据] --> Qualification[分机制的验证记录]
  Thermal --> Qualification
  Robot --> Qualification
```

整厂长时间生产适合动态网络与事件模型；局部高分辨率流动用于校准和确认。封闭刚性容器在没有显著晃液效应的任务中，可以用合适的质量、重心和惯量；研究晃液引发失稳/溢出时，则必须显式加入自由表面与流固作用，并证明网格/粒子分辨率足够。这个选择由要评分的物理后果决定。

同一个物理状态只能由一个引擎推进，不能让PhysX和Chrono同时积分同一刚体。共享流体回路应优先在一个连续求解器内解决强耦合的压力—流量方程，再向外暴露控制与测量；“每个泵一个FMU”可能引入代数环和耦合误差。Wetter等的原文具体分析了热流体FMU的流向、压力/流量与直接输入输出依赖，不能把“导出成FMU”视为已经完成耦合验证。[原文§2–4](https://build.openmodelica.org/Documentation/BuildSysPro%203.7.0/IBPSA/Resources/Images/Fluid/FMI/UsersGuide/2015-WetterFuchsNouidui.pdf)

对于benchmark公平性，后端是独立配置轴，不能随tester偷偷变化。同一比较单元内Random、GA、Qwen应共享物理版本、参数、初态、控制扫描/通信步长和复现实验预算，仍分别执行信息与动作权限。跨精度比较应事先固定抽样规则和参考工况，包含成功、失败与临界事件，不能只挑对某一方法有利的攻击重放。分别报告物理交互次数与墙钟成本；CFD运行更慢不代表给其调用者额外免费试验。若不同后端使物理后果或方法排序改变，应报告模型敏感性，而非把复杂后端直接指定为真值。这里是研究设计建议，尚无全厂跨后端结果。

首个FMU原型建议先验证FMI 2.0能力；所读OpenModelica导出API明确给出ME/CS选项。实际使用的求解器、事件处理、可变通信步长和state save/reset必须在锁定版本上探测，不能从FMI规范的能力推定每个工具都实现了。此处不声称本机已安装OpenModelica或已完成FMU兼容性测试。[导出API](https://build.openmodelica.org/Documentation/OpenModelica.Scripting.buildModelFMU.html)、[FMPy项目](https://github.com/CATIA-Systems/FMPy)、[FMI标准组织](https://fmi-standard.org/)

## 近期实施建议

1. **热流体参考切片**：先用Modelica.Fluid/Media建立“共享热源＋两个夹套负载”，与当前同输入/边界的模型对照温度、热量、响应时间；再增加供水泵阀/管路压降。参数来自设备资料或明确工程假设，不能靠只调最终吞吐去匹配。
2. **接触/执行器验证切片**：记录Isaac的desired/command/feedback及统一时间；用静载、落体、斜面滑移、单关节阶跃和抓取载荷阶梯校准，再复核MuJoCo中的相同任务。两引擎一致只是交叉检查，仍需解析或测量依据。
3. **局部液体切片**：选择一个确实影响损伤的灌注/溢流或搬运晃液问题，做OpenFOAM或SPH网格/粒子与时间步细化、物料闭合、参考实验对照；由结果决定是否需要在线耦合，或仅校准降阶模型。
4. **为每个模块记录物理有效域**：支持/忽略的机制、参数来源、求解器/步长、校准与独立测试工况、误差区间、适用边界。超界结果单列`model_out_of_domain`，不直接叫设备损坏。

现有整厂/CIP/ROS2实现目标继续推进；增加上述参考后端作为物理有效性工作，而不是把已有低阶通过结果升级成高保真证明。本次问题属于研究选型，没有安装新商业工具或修改用户的全局软件环境。

## 原始材料审阅记录

| 来源 | 实际阅读范围 | 支持的结论 / 不能外推的内容 |
|---|---|---|
| [Modelica.Fluid UsersGuide](https://build.openmodelica.org/Documentation/Modelica.Fluid.UsersGuide.html)；[BalanceEquations](https://doc.modelica.org/om/Modelica.Fluid.UsersGuide.ComponentDefinition.BalanceEquations.html) | 用户指南和质量/动量/能量平衡、DynamicPipe与简化组件说明 | 1D热流体组件及假设可检视；不证明我们的网络参数正确 |
| [CoolProp官方文档](https://coolprop.org/) | 物性模型、介质/混合物、IF97与接口 | 物性库可复用；不是流场/整厂求解器 |
| [MuJoCo computation](https://mujoco.readthedocs.io/en/stable/computation/index.html) | Soft contact、约束与动力学基础 | 接触模型有明确近似；确定性不等于真实接触力 |
| [Drake hydroelastic guide](https://drake.mit.edu/doxygen_cxx/group__hydroelastic__user__guide.html) | 接触表示、刚性/柔顺配置与“What can't you do” | 分布式接触压力；不含真正形变状态，不能当断裂/损伤FEM |
| [OpenFOAM v13 damBreak](https://doc.cfd.direct/openfoam/user-guide-v13/dambreak)；[solver modules](https://doc.cfd.direct/openfoam/user-guide-v13/solvers-modules) | VOF方法、边界条件、物性与时间步控制、模块分类 | 可建立自由表面/多相参考；教程运行不等于本场景实验验证 |
| [Domínguez等DualSPHysics原文](https://arxiv.org/pdf/2104.00537) | §2方法、§4.3 Chrono耦合、§6/Table4验证案例、§7计算/适用范围限制 | 有流体—结构耦合及验证方法先例；没有重跑其算例，不外推验证到我们的设备 |
| [Wetter/Fuchs/Nouidui 2015原文](https://build.openmodelica.org/Documentation/BuildSysPro%203.7.0/IBPSA/Resources/Images/Fluid/FMI/UsersGuide/2015-WetterFuchsNouidui.pdf) | §2–4接口假设、FMI-ME/CS、代数环、流向/压力依赖 | 支持谨慎选择FMU边界；2015 FMI2讨论不能替代当前工具能力测试 |
| [FMI](https://fmi-standard.org/)、[FMPy](https://github.com/CATIA-Systems/FMPy)、[preCICE](https://precice.org/couple-your-code-overview.html) | 接口/项目说明 | 候选耦合工具；未完成本机安装或benchmark |
| [Isaac surface gripper](https://docs.isaacsim.omniverse.nvidia.com/6.2.0/robot_simulation/ext_isaacsim_robot_surface_gripper.html) | About、属性与attachment实现 | D6约束及保持力界限，不是负压/密封求解 |

OpenModelica完整latest/v1.26 FMI用户指南页面曾超时；使用可读的官方`buildModelFMU` API核实导出能力。OpenFOAM.com部分页面拒绝访问，采用可读的CFD Direct/Foundation v13文档，未把不同分支/版本的求解器名称混用。以上为针对性原文审阅，不声称完整读完所有论文或已有本机新后端结果。
