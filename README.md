# LebotBench

**用 AI 干活，你的电脑有多快？** 让电脑找资料、改代码、操作网页，再看看同时做很多件事时，速度会怎样变化。跑完自动打开一份只保存在本机的报告。

[官网](https://ailebot.cn/lebotbench/)　·　[四台电脑实测榜](https://ailebot.cn/lebotbench/#rank)　·　[所有发行版本](https://github.com/bushushu2333/LebotBench/releases)

## 下载后，双击就能测

**不需要安装 Python，也不用打开终端。** 选一份与你的电脑匹配的文件，完整解压，双击 **LebotBench**。测试结束后，默认浏览器会自动打开保存在本机的报告。

| 电脑 | 从 GitHub 下载 | 直接从官网下载 |
| --- | --- | --- |
| Mac · Apple 芯片 | [M 系列](https://github.com/bushushu2333/LebotBench/releases/download/v0.2.0/LebotBench-macOS-arm64.zip) | [直接下载](https://ailebot.cn/lebotbench/downloads/v0.2.0/LebotBench-macOS-arm64.zip) |
| Mac · Intel | [Intel 版](https://github.com/bushushu2333/LebotBench/releases/download/v0.2.0/LebotBench-macOS-x64.zip) | [直接下载](https://ailebot.cn/lebotbench/downloads/v0.2.0/LebotBench-macOS-x64.zip) |
| Windows · Intel 或 AMD | [Windows x64](https://github.com/bushushu2333/LebotBench/releases/download/v0.2.0/LebotBench-Windows-x64.zip) | [直接下载](https://ailebot.cn/lebotbench/downloads/v0.2.0/LebotBench-Windows-x64.zip) |
| Linux · Intel 或 AMD | [Linux x64](https://github.com/bushushu2333/LebotBench/releases/download/v0.2.0/LebotBench-Linux-x64.tar.gz) | [直接下载](https://ailebot.cn/lebotbench/downloads/v0.2.0/LebotBench-Linux-x64.tar.gz) |
| Linux · ARM 设备，如 DGX Spark | [Linux ARM64](https://github.com/bushushu2333/LebotBench/releases/download/v0.2.0/LebotBench-Linux-arm64.tar.gz) | [直接下载](https://ailebot.cn/lebotbench/downloads/v0.2.0/LebotBench-Linux-arm64.tar.gz) |

- **Mac** 在苹果菜单里打开“关于本机”。看到 M 系列芯片就选第一项，看到 Intel 就选第二项。首次打开时可能会遇到开发者验证提示，目前版本尚未通过 Apple 公证。
- **Windows** 解压整个 ZIP 后，打开文件夹，双击带橙色图标的 `LebotBench.exe`。请保留旁边的 `resources` 文件夹。此版本没有商业代码签名，系统可能显示安全提示。
- **Linux** 解压到允许执行程序的本地目录，双击文件夹里的 `LebotBench`。图形桌面需支持运行可执行文件，部分文件管理器会要求确认执行权限。
- 准备好能正常打开网页的桌面电脑。请先保存工作，接好电源，等后台程序空闲，再开始测试。运行中会有进度提示。程序优先使用已安装的 Chrome、Edge 或 Chromium。若默认浏览器弹出一页测试表格，请保持页面打开，等待它自动完成。

**报告在哪里？** 打开用户主目录里的 `LebotBench → Reports`，找到最新的日期时间文件夹，双击 `LebotBench.html` 就能再次查看。报告和原始记录不自动上传。请在分享前检查设备信息。

## 分数怎么看？

我们暂时把一台 Mac mini M4 的表现记为 **100 万分**。120 万分代表在这套任务里综合速度约高 20%。如果你关心的是每天要等多久，优先看报告中对应的任务用时。

| 电脑 | 综合分 | 修好一处代码问题 | 32 组小任务一起跑 |
| --- | ---: | ---: | ---: |
| DGX Spark | 124.32 万 | 330 毫秒 | 每秒 8,543 个 |
| Mac mini M4 | 100.00 万 | 296 毫秒 | 每秒 2,698 个 |
| HP ProDesk | 37.16 万 | 841 毫秒 | 每秒 1,149 个 |
| 锐龙 7 5700G 主机 | 31.31 万 | 955 毫秒 | 每秒 1,564 个 |

这些是四台实机的测量结果。参考 Mac 测试前还有约 33% 的处理器占用，两次分数相差约 12.5%。因此，当前 100 万分是临时参考。比较具体电脑时，请尽量使用相同的 Python 版本、相近的浏览器版本和电源设置，重复几次再判断。榜单使用 CPython 3.12.10。

程序使用准备好的任务和临时文件，在本机浏览器中操作模拟表格。它不调用大模型，分数不能代表模型的回答质量、生成文字的速度，也不能推算能开多少个真实 AI 助手。


## 了解项目

- [每种任务怎么测，分数怎么算](METHOD.md)
- [查看源码运行和打包步骤](packaging/README.md)
- [反馈问题](https://github.com/bushushu2333/LebotBench/issues) · [MIT 许可](LICENSE)

桌面包附带的运行环境遵循各自的开源许可，相关声明在包内的 notices 文件夹中。图形界面在桌面系统上使用，Linux 服务器也可以通过命令行保存报告。
