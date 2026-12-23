# LebotBench 2.0

**用 AI 做开发，时间花在了哪里？** 先看电脑处理一项工作和同时做四项工作有多快。再选你自己的 AI，看它能做对几题、要等多久、同时开几个任务更合适。两份结果分开看。

[官网](https://ailebot.cn/lebotbench/)　·　[四台电脑实测](https://ailebot.cn/lebotbench/#rank)　·　[对照两份报告](https://ailebot.cn/lebotbench/#compare)　·　[发行版本](https://github.com/bushushu2333/LebotBench/releases)

**想测电脑的最佳表现，请先保存工作、接通电源、退出其他软件，再单独运行。** 如果想知道平时忙起来有多慢，可以按日常状态再测一次。程序不会帮你关软件。

## 下载后，双击就能测

**不需要安装 Python，也不用打开终端。** 选一份与你的电脑匹配的文件，完整解压，双击 **LebotBench**。测试结束后，默认浏览器会自动打开保存在本机的报告。

| 电脑 | 从 GitHub 下载 | 直接从官网下载 |
| --- | --- | --- |
| Mac · Apple 芯片 | [M 系列](https://github.com/bushushu2333/LebotBench/releases/download/v2.0.1/LebotBench-macOS-arm64.zip) | [直接下载](https://ailebot.cn/lebotbench/downloads/v2.0.1/LebotBench-macOS-arm64.zip) |
| Mac · Intel | [Intel 版](https://github.com/bushushu2333/LebotBench/releases/download/v2.0.1/LebotBench-macOS-x64.zip) | [直接下载](https://ailebot.cn/lebotbench/downloads/v2.0.1/LebotBench-macOS-x64.zip) |
| Windows · Intel 或 AMD | [Windows x64](https://github.com/bushushu2333/LebotBench/releases/download/v2.0.1/LebotBench-Windows-x64.zip) | [直接下载](https://ailebot.cn/lebotbench/downloads/v2.0.1/LebotBench-Windows-x64.zip) |
| Linux · Intel 或 AMD | [Linux x64](https://github.com/bushushu2333/LebotBench/releases/download/v2.0.1/LebotBench-Linux-x64.tar.gz) | [直接下载](https://ailebot.cn/lebotbench/downloads/v2.0.1/LebotBench-Linux-x64.tar.gz) |
| Linux · ARM 设备，如 DGX Spark | [Linux ARM64](https://github.com/bushushu2333/LebotBench/releases/download/v2.0.1/LebotBench-Linux-arm64.tar.gz) | [直接下载](https://ailebot.cn/lebotbench/downloads/v2.0.1/LebotBench-Linux-arm64.tar.gz) |

- **Mac** 在苹果菜单里打开“关于本机”。看到 M 系列芯片就选第一项，看到 Intel 就选第二项。首次打开时可能会遇到开发者验证提示，目前版本尚未通过 Apple 公证。
- **Windows** 解压整个 ZIP 后，打开文件夹，双击带橙色图标的 `LebotBench.exe`。请保留旁边的 `resources` 文件夹。此版本没有商业代码签名，系统可能显示安全提示。
- **Linux** 解压到允许执行程序的本地目录，双击文件夹里的 `LebotBench`。图形桌面需支持运行可执行文件，部分文件管理器会要求确认执行权限。

[校验下载文件](https://github.com/bushushu2333/LebotBench/releases/download/v2.0.1/SHA256SUMS.txt)　·　[官网校验文件](https://ailebot.cn/lebotbench/downloads/v2.0.1/SHA256SUMS.txt)

## 第一次用，先看这三项

| 你想知道什么 | 怎么选 | 看什么 |
| --- | --- | --- |
| 换电脑能快多少 | 双击后等待短测自动开始 | 改代码、做网页、模拟闯关、整理文件。看看单独做一份要多久、同时做四份有多快 |
| 同时开很多工作会不会变慢 | 选长测，在持续运行 15 分钟后看报告 | 前后速度、内存和换页、磁盘余量。系统未提供的温度会标明未测 |
| 常用的 AI 能不能把事做对 | 选择「测我的 AI」把题目复制给工具，或选择「自动测试」 | 合格率、耗时、每小时能完成多少份合格任务和能核实的费用 |

默认跑分全程离线，报告保存在用户主目录的 **LebotBench/Reports**。双击 **LebotBench.html** 能重新打开。选两份 **result.json** 可在[官网本地对照](https://ailebot.cn/lebotbench/#compare)，文件留在浏览器里。图形体验可在报告里单独测，模拟闯关只检查角色动作和碰撞结果。

Mac 和 Windows 的自动模式可选兼容接口、Codex CLI 或 Claude Code。Linux 图形菜单依赖 Zenity，自动模式使用[命令行](AGENTS-BENCH.md)。真实模型调用可能收费，需要先确认。服务的首字等待包含网络、排队和模型处理，报告不会把它全算在网络上。

## 怎样比才公平

- **选电脑**时，让所有电脑在本地做一样的事。单独做占 40%，四份一起做占 35%，连续做占 25%。Mac mini M4 的三次短测暂作 100 万分参考，校准前 CPU 占用约 16% 至 23%。长测暂时只报实际速度。旧版分数单独存档。
- **选 AI** 时，用一样的题目、验收、并发、时限和预算。要比较模型就固定工具，要比较工具就固定模型。两样一起换时，结论只适用于整套搭配。手动答题和自动计时分开。
- **看适用范围**时，请记住首批 24 道公开题只验收编程、网页和游戏的规则修改。它们不能预测交付一整个项目的能力。测试电脑、测试 AI 和本机模型专项各自保留原始指标。

## 进一步了解

[计分方法](METHOD.md) · [本机工作回放](REPLAY.md) · [环境和显卡](HEALTH.md) · [测 AI](AGENTS-BENCH.md) · [题目](CHALLENGES.md) · [接入工具](ADAPTERS.md) · [本机模型](LOCALMODEL.md)

[源码与打包](packaging/README.md) · [反馈问题](https://github.com/bushushu2333/LebotBench/issues) · [MIT 许可](LICENSE)。内置运行环境的许可见发行包中的 notices。
