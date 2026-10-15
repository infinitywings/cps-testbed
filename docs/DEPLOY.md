# 迁移部署指南：把 CPS 工具链搬到 RTX 3090 机器

目标机器：RTX 3090（24 GB）+ 128 GB 内存 + Windows 11。
源机器：RTX 4060 笔记本，也就是 2026-10-14 搭好并验证过这套工具链的那台。
项目目标和下一步计划见 [PROJECT_CONTEXT.md](PROJECT_CONTEXT.md)。

**状态（2026-10-14）：** 已经按本指南部署到 3090 台式机（`CHENGLONG-DESKT`，Windows 用户 `missi`）：bootstrap OK，verify 8/8 OK，PLC-Lab 带界面测试通过，Isaac Lab 3.0 的 Cartpole 冒烟测试通过（需要第 11.1 步的 uv 绕过办法）。这台机器上 CPS 放在 OneDrive 里的 `C:\Users\missi\OneDrive\Desktop\workspace\CPS`，没有用第 4.1 步建议的 `C:\work\CPS`。详细见第 14 步。

按顺序做完第 1–8 步，就能在新机器上复现笔记本上的全部能力。第 9 步需要图形界面，可选；第 10 步讲怎么在新机器上用 Claude；第 11 步是新加的 Isaac Lab 部分。

---

## 0. 包里有什么

```
CPS-package-<日期>.zip
├─ MANIFEST.txt                  打包时间、源机器信息、每个文件的 SHA-256（前 16 位）
├─ installers\                   （只有用 -IncludeInstallers 打包时才有）
│   ├─ blender-5.2.1-...-windows.amd64-release.zip
│   └─ PLC-Lab-3D-Studio_latest.zip
└─ CPS\                          项目本体
    ├─ CLAUDE.md                 给 Claude Code 的项目说明（每次会话自动读取）
    ├─ docs\                     本指南、项目背景 PROJECT_CONTEXT.md、相关工作 RELATED_WORK.md
    ├─ setup\                    部署脚本
    │   ├─ bootstrap.ps1         检查 + 安装（Python 环境、Blender 插件和 GPU 设置、Claude 记忆）
    │   ├─ verify.ps1            无界面端到端自检（不改动项目文件）
    │   ├─ isaaclab.ps1          安装 Isaac Lab 3.0（kit-less，Newton 物理引擎）并检查 GPU
    │   ├─ make_package.ps1      重新打包用
    │   ├─ thirdparty\blender_addons\   MHJ "PLC-Lab 3D Studio Tools" v3.17 和 "MCP for Blender" 插件
    │   └─ claude-memory\        这个项目的 Claude 记忆文件
    ├─ .claude\skills\plclab3d\  plclab3d skill（建模约定、脚本、踩过的坑）
    ├─ models\conveyor_demo\     参考工作站：build.py、.blend、.fbx、I/O 表、control.py、PLC-Lab 工程文件
    ├─ tools\mqtt\broker.yaml    本地 MQTT broker 配置
    ├─ pyproject.toml, uv.lock   Python 依赖（paho-mqtt、amqtt）
    └─ .mcp.json                 Blender MCP 服务器配置
```

**不在包里、需要另外装的：** Blender 5.2.1、PLC-Lab 3D Studio（除非打包时带了 installers）、Git、uv、NVIDIA 驱动、Isaac Lab（由脚本从 GitHub 下载）。

---

## 1. 在笔记本上打包

在 CPS 目录下运行，打出的 zip 在 `dist\` 里：

```bash
powershell -ExecutionPolicy Bypass -File setup/make_package.ps1
```

如果新机器上还没有 Blender 和 PLC-Lab 的安装包，加 `-IncludeInstallers`。它会从 `Downloads` 里把 Blender 5.2.1 和 PLC-Lab 的 zip 一起打进去，包会多出约 720 MB：

```bash
powershell -ExecutionPolicy Bypass -File setup/make_package.ps1 -IncludeInstallers
```

用 U 盘、局域网共享或网盘把 zip 拷到 3090 机器上。`dist\` 在 OneDrive 里，如果两台机器登录的是同一个 OneDrive 账号，zip 会自动同步过去。

> 打包脚本不会动项目文件。它在临时目录里组装出一份干净的副本：去掉 `.venv`、`dist`、`__pycache__` 和 `*.blend1`，再从本机复制两个 Blender 插件和 Claude 记忆文件进去。

---

## 2. 准备 3090 机器的驱动

1. 确认系统是 **Windows 11**。Isaac Sim 6.x 和 Isaac Lab 3.0 不支持 Windows 10。
2. 更新 NVIDIA 驱动，用 NVIDIA App 或官网下载都可以：
   - Isaac Lab 3.0 最低要求 **580.88**，推荐 **581.42** 以上；
   - 如果以后要装完整版 Isaac Sim 6.1，需要 **595.97** 以上。
3. 在终端里运行 `nvidia-smi`，确认能看到 RTX 3090 和驱动版本。

---

## 3. 装基础工具：Git、uv，开启长路径

普通 PowerShell 里运行下面两条。装完后**重新打开一个终端**，让 PATH 生效：

```bash
winget install --id Git.Git -e
```

```bash
winget install --id astral-sh.uv -e
```

Isaac Lab 的目录层级很深，必须开启 Windows 长路径支持。在**管理员** PowerShell 里运行（这会改一个注册表项，需要你自己确认）：

```powershell
New-ItemProperty -Path "HKLM:\SYSTEM\CurrentControlSet\Control\FileSystem" -Name LongPathsEnabled -Value 1 -PropertyType DWORD -Force
```

---

## 4. 解压项目，安装 Blender 5.2.1

### 4.1 解压项目

建议解压到一个**不在 OneDrive 里的本地目录**，比如 `C:\work\`，得到 `C:\work\CPS\`。原因有两个：
- `.venv` 和 Isaac 的缓存不能在机器之间同步；
- 两台机器同时改同一个 OneDrive 文件夹容易产生冲突。

要在两台机器之间同步代码，用第 11 步的 git 方式。

如果 zip 是从网上下载的，解压后在 PowerShell 里解除"来自互联网"标记：

```powershell
Get-ChildItem C:\work\CPS -Recurse | Unblock-File
```

### 4.2 安装 Blender 5.2.1

1. 用 `installers\` 里的 zip，或者从 blender.org 下载 **5.2.1**。笔记本上用的是 5.2.1 LTS Release Candidate，下载页上的 5.2.x 正式版也可以。
2. 解压后把文件夹**改名为 `Blender 5.2`**，放到：
   ```
   C:\Users\<你的用户名>\AppData\Local\Programs\Blender\Blender 5.2\blender.exe
   ```
   CLAUDE.md 和 skill 文档里写的都是这个路径。如果你的 Windows 用户名不是 `cheng`，bootstrap 会自动改写文档里的路径。
3. 如果放在别的位置，就设置环境变量 `CPS_BLENDER` 指向 blender.exe。脚本会认这个变量，但 CLAUDE.md 里的命令示例仍然是默认路径。

---

## 5. 安装 PLC-Lab 3D Studio（可选，只有图形界面仿真才需要）

1. 用 `installers\PLC-Lab-3D-Studio_latest.zip`（也可以从 MHJ-Software 官网下载），解压后运行安装程序，安装到默认位置 `C:\Program Files (x86)\MHJ-Software\PLC-Lab-3D-Studio\`。
2. **许可证：** 试用版，新机器会重新开始一个 15 天的试用期。笔记本上 2026-10-29 到期；3090 台式机上是 TRIAL，有效期到 **2026-10-30**，绑定 `missi@CHENGLONG-DESKT`（2026-10-14 在起始页上看到）。长期使用需要购买正式许可。
3. 第一次运行时，Windows 防火墙可能会弹窗，询问是否允许 `Mhj.DeviceConnector.Server` 联网。**这个决定由你来做。** 本机 localhost 上的 MQTT 通信不需要放行公网：3090 上有两条阻止 `plc-lab 3d studio.exe` 入站的规则，MQTT 照样正常。
4. MHJ 的示例工程会装到 `Documents\PLC-Lab-3D-Studio\`。**不要直接修改它们**，需要时先复制到 `models\` 下。

---

## 6. 运行 bootstrap

在 `C:\work\CPS` 里打开 PowerShell。先只做检查：

```powershell
powershell -ExecutionPolicy Bypass -File setup\bootstrap.ps1 -CheckOnly
```

所有项目都应该是 OK。Windows、驱动、长路径、git、uv、Blender 是必需的；PLC-Lab 显示 WARN 可以先不管。确认无误后正式运行：

```powershell
powershell -ExecutionPolicy Bypass -File setup\bootstrap.ps1
```

它会依次做这些事：

| 步骤 | 做了什么 | 改动的位置 |
|---|---|---|
| Python env | `uv sync` 按 `uv.lock` 创建 `.venv`（paho-mqtt、amqtt） | `CPS\.venv` |
| Add-ons | 把两个插件复制进 Blender 的用户插件目录（已存在的不覆盖） | `%APPDATA%\Blender Foundation\Blender\5.2\scripts\addons` |
| Blender prefs | 启用两个插件，把 Cycles 设成 OptiX（找不到就用 CUDA）并保存偏好设置 | Blender 的 `userpref.blend` |
| .mcp.json | 把 Blender MCP 的 uvx 路径改成本机的路径 | `CPS\.mcp.json` |
| User paths | 如果 Windows 用户名不是 `cheng`，改写文档里的用户路径 | `CLAUDE.md` 和 skill 的 `*.md` |
| Claude memory | 把记忆文件放进本项目对应的记忆目录（已存在的不覆盖） | `%USERPROFILE%\.claude\projects\<项目路径>\memory` |

可选参数：
- `-BlenderExe <路径>`：手动指定 blender.exe；
- `-DryRunBlenderPrefs`：只检查，不保存 Blender 偏好设置；
- `-ClaudeHome <路径>`：Claude 配置不在默认位置时使用。

> 记忆文件只会复制目标位置还没有的。如果新机器上已经用 Claude 打开过这个文件夹、并且留下了自己的记忆，`MEMORY.md` 会保留新机器上原来的那份，需要手动把新复制进来的几条加进索引。

> Blender MCP 插件的版本要和 `uvx mcp-for-blender` 服务器的版本对得上。如果 Claude 报告版本不匹配，运行 `uvx mcp-for-blender install-addon` 更新插件，然后在 Blender 里重新启用。

---

## 7. 无界面自检

```powershell
powershell -ExecutionPolicy Bypass -File setup\verify.ps1
```

预期 8 项全部是 OK。下面是 2026-10-14 在笔记本上实际跑出的结果；3090 台式机上同一天也是 8/8 OK，GPU 那一行显示 RTX 3090（OptiX）：

```
Build (build.py) OK     ...\cps-verify-...\conveyor_demo.blend
I/O table        OK     identical to the project copy
Lint .blend      OK     16 objects, 14 tagged, no warnings
Export FBX       OK     MHJ "Apply Scale & Export" operator
FBX round trip   OK     all 14 tags survived
GPU render       OK     OPTIX: NVIDIA GeForce RTX 4060 Laptop GPU, 2.5 s -> ...\preview.png
PLC-Lab bindings OK     M1 -> belt, K1 -> creator, B1 -> light barrier
MQTT broker      OK     MQTT OK: B1=True Level=0.75 via ::1 and 127.0.0.1
0 failed, 0 warnings
```

说明：
- 所有中间文件都写在 `%TEMP%\cps-verify-<时间>\`，项目里的文件不会被改动。
- MQTT 测试会在 18830 端口临时启动一个 broker，测完自动关掉，不影响 1883 端口。
- 加 `-SkipRender` 可以跳过渲染。

---

## 8. 常用命令（与笔记本上相同）

在 Git Bash 中、CPS 目录下运行：

```bash
BLENDER="$LOCALAPPDATA/Programs/Blender/Blender 5.2/blender.exe"
"$BLENDER" -b --factory-startup --python-exit-code 1 -P models/conveyor_demo/build.py
```

启动 MQTT broker（后台运行）：

```bash
.venv/Scripts/amqtt.exe -c tools/mqtt/broker.yaml
```

运行 soft-PLC（先在 PLC-Lab 里按 RUN）：

```bash
.venv/Scripts/python.exe .claude/skills/plclab3d/scripts/plc_mqtt.py --symbols models/conveyor_demo/station0.symbols.csv --program models/conveyor_demo/control.py --seconds 40 --log
```

完整流程见 `.claude/skills/plclab3d/SKILL.md`。

---

## 9. 带界面的端到端测试（可选，需要 PLC-Lab）

1. 启动 broker（第 8 步）。
2. 打开 PLC-Lab，点左上角的文件夹图标，打开 `C:\work\CPS\models\conveyor_demo\conveyor_demo.fbx`。工程设置和 skill 绑定会从同一个文件夹里读取。
3. 确认工具栏上的设备是 **MQTT**，地址是 localhost。
4. 按 RUN，再点一次 **Reload Model**，得到一个干净的场景。
5. 运行第 8 步的 soft-PLC 命令，跑 40 秒。

**预期结果：** 零件每 4 秒生成一个，落在传送带起点；第一个零件大约在 16–17 秒挡住光栅；之后每 4 秒数到一个。40 秒内应数到 6 个左右，日志末尾是 `parts_counted` 约等于 6。

**3090 台式机实测（2026-10-14）：通过。** 第一个零件在 16.78 秒挡住光栅，之后每 4 秒一次；40 秒结束时日志末尾是 `parts_created=10, parts_counted=6`。

> 这台机器（单屏，Claude 桌面版 computer-use）的屏幕坐标在 `.claude\skills\plclab3d\reference\gui-automation.md` 的 "Desktop (RTX 3090 …)" 一节，笔记本的 3 屏坐标在同一个文件里。换了机器或屏幕布局，让 Claude 操作 PLC-Lab 之前要先截图重新确认坐标。

---

## 10. 在新机器上使用 Claude Code

1. 安装 Claude Desktop，登录同一个账号，在 Code 里打开 `C:\work\CPS` 文件夹。
2. 下面这些会自动加载：
   - `CLAUDE.md`；
   - `plclab3d` skill；
   - bootstrap 安装的记忆文件（回复用中文、工具链要点、CAREER 提案、两台机器的配置）；
   - `.mcp.json` 里的 Blender MCP。注意：用 Blender MCP 之前要先打开 Blender 窗口。
3. 建议的第一句话：
   > 读 docs/PROJECT_CONTEXT.md，然后按 "Next steps" 第 2 步开始 Isaac Lab 可行性测试。

---

## 11. 安装 Isaac Lab 3.0（kit-less，Newton 物理引擎）

> 2026-10-14 已在 3090 台式机上装好，Cartpole 冒烟测试通过（见下文）。当时是按第 11.1 步的绕过办法手动装的，脚本随后照着改过，只做了干跑检查，还没有从头完整重跑一遍。笔记本的 RTX 4060 只有 8 GB 显存，不用来跑 Isaac Lab。

```powershell
powershell -ExecutionPolicy Bypass -File setup\isaaclab.ps1
```

它会：
1. 检查长路径、git、uv、驱动（低于 580.88 会直接退出）；
2. 准备一份普通的 Python 3.12，放在 `C:\isaac\python312`（已存在就跳过）：用 `uv python install` 下载 python-build-standalone 到临时目录，再把带版本号的目录复制出来；
3. 把 `release/3.0.0` 分支克隆到 `C:\isaac\IsaacLab`。路径刻意取得很短，并且不放在 OneDrive 里；
4. 用 `C:\isaac\python312` 建 `.venv`。已经有 `.venv` 的话，只检查它是不是从这里建的；
5. 设好第 11.1 步的两个环境变量，用 `uv run` 自动安装核心依赖：PyTorch、Warp、Newton，第一次会下载几个 GB；
6. 检查 PyTorch 和 Warp 能不能看到 GPU。

脚本参数：
- `-Dest`：改安装位置；
- `-Branch`：改分支；
- `-Python`：改 Python 3.12 拷贝的位置（默认 `C:\isaac\python312`）；
- `-RunCartpole`：装完后直接训练 Cartpole 示例（50 次迭代）。

### 11.1 不要用 uv 管理的 Python（3090 台式机上必需）

**现象：** 在 `C:\isaac\IsaacLab` 里直接运行 `uv run ...`，报 `Missing expected target directory for Python minor version link`。

**原因：** 在 Windows 11 build 26300 + uv 0.11.15 上，uv 通过一个 junction（`%APPDATA%\uv\python\cpython-3.12-windows-x86_64-none`）启动它自己管理的 Python，而经过这个 junction 的 Win32 进程创建会失败（astral-sh/uv#19622）。Git Bash 还能通过它启动 Python，所以问题不容易被发现。Isaac Lab 的 `pyproject.toml` 里写了 `python-preference = "only-managed"`，强制 uv 走这条路。

**办法：**
- `.venv` 用 `C:\isaac\python312` 来建。它是 python-build-standalone 3.12.13 的普通拷贝，从 uv 下载的带版本号目录复制而来，不经过 junction；
- 在 `C:\isaac\IsaacLab` 里运行**每一条** uv 命令之前，先在当前终端设好这两个环境变量（`isaaclab.ps1` 会自己设）：

```powershell
$env:UV_PYTHON_PREFERENCE='only-system'; $env:UV_PYTHON_DOWNLOADS='never'
```

忘了设的话，uv 只会报错退出，不会删掉 `.venv`。设好后重跑即可。

### 11.2 冒烟测试

训练官方的 Cartpole 示例，跑完 50 次迭代会自己结束：

```powershell
cd C:\isaac\IsaacLab
$env:UV_PYTHON_PREFERENCE='only-system'; $env:UV_PYTHON_DOWNLOADS='never'
uv run isaaclab train --rl_library rsl_rl --task Isaac-Cartpole-Direct --max_iterations 50 physics=newton_mjwarp
```

3090 台式机上的实测结果（2026-10-14，4096 个并行环境）：第一次迭代约 27 秒（Warp JIT 编译），之后每次迭代约 0.34 秒；算上 PPO 更新，吞吐约 19–22.5 万 env-steps/s。

说明：
- 这条路径**不安装 Isaac Sim**。我们的快速搜索层只需要物理，不需要 RTX 渲染。
- 将来如果需要完整版 Isaac Sim，加 `--extra isaacsim`，并使用 `physics=isaacsim_physx`。

接下来的工作（把 conveyor_demo 移植到 Isaac Lab，并测吞吐、复位一致性和损害信号）见 PROJECT_CONTEXT.md 的 Next steps 第 2 步。

---

## 12. 两台机器之间同步（建议）

两份 CPS 会各自修改。推荐把 CPS 做成一个 git 仓库，推到私有远端（GitHub 私有仓库或学校的 GitLab），两台机器各自 clone。`.gitignore` 至少要写：

```
.venv/
dist/
__pycache__/
*.blend1
```

注意：`.blend`、`.fbx` 和 PLC-Lab 的工程文件是二进制文件或由工具生成的文件，会被一起提交。

---

## 13. 常见问题

| 现象 | 原因 / 解决办法 |
|---|---|
| bootstrap 报 `uv` / `git` not found | 刚装完没有重新打开终端，PATH 还没生效 |
| `Blender` 显示 WARN，路径不对 | 没有放到默认路径。改名或移动到第 4.2 步的路径，或者设置 `CPS_BLENDER` |
| `Export FBX` 显示 WARN（fallback） | MHJ 插件没有启用。重新运行 bootstrap，或在 Blender 偏好设置里手动启用 |
| `GPU render` 显示 CPU | Cycles 没找到 NVIDIA 显卡。检查驱动，然后重新运行 bootstrap 的 Blender prefs 步骤 |
| PLC-Lab 按 RUN 时提示 "Connection to MQTT broker failed" | broker 没启动，或者只监听了 127.0.0.1（PLC-Lab 走的是 ::1）。用仓库里的 broker.yaml |
| Isaac Lab 克隆或安装时报路径过长 | 没开长路径，或者安装目录太深。见第 3 步，并保持 `C:\isaac\IsaacLab` |
| `uv run` 报 CUDA 或驱动相关错误 | 驱动低于 580.88。更新驱动后重试 |
| Isaac Lab 里 `uv run` 报 `Missing expected target directory for Python minor version link` | 当前终端没设 `UV_PYTHON_PREFERENCE=only-system` 和 `UV_PYTHON_DOWNLOADS=never`，uv 去用它自己管理的 Python 了。见第 11.1 步 |
| Claude 说 Blender MCP 连不上 | Blender 窗口没开，或者插件版本不匹配（见第 6 步的提示） |

---

## 14. 在 3090 台式机上的验证状态（2026-10-14）

- `bootstrap.ps1`、`verify.ps1`：笔记本和 3090 台式机上都跑过，verify 都是 8/8 OK。`make_package.ps1` 只在笔记本上跑过（另外从解压出来的包里也完整跑过一遍）。
- PLC-Lab 带界面的端到端测试：3090 上通过（第 9 步）。
- PLC-Lab 许可证：3090 台式机上是 TRIAL，有效期到 2026-10-30，绑定 `missi@CHENGLONG-DESKT`；笔记本上的到 2026-10-29。之后需要正式许可。
- Isaac Lab 3.0：在 3090 上手动装好（带第 11.1 步的绕过办法），Cartpole 冒烟测试通过（第 11.2 步）。`isaaclab.ps1` 之后照着改过，只做了干跑检查：脚本能解析；在一个复制了 Isaac Lab Python 设置的临时项目里，确认 uv 拿到了这两个环境变量，`.venv` 从 `C:\isaac\python312` 建出，`uv run` 用的也是它。脚本**还没有从头完整重跑过**。
- RTX 3090 不在 Isaac Sim 官方配置表里：表里的最低档是 RTX 4080 / 16 GB，3090 有 24 GB 显存和 RT 核心，没有被列为不支持。kit-less 模式（Newton）在 3090 上实测可用；完整版 Isaac Sim（RTX 渲染）在 3090 上还没试过。
