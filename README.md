# LebotBench

**用 AI 干活，你的电脑有多快？** 让电脑找资料、改代码、操作网页，再看看同时做很多件事时，速度会怎样变化。跑完自动打开一份只保存在本机的报告。

### [⬇ 下载 LebotBench.zip](https://github.com/bushushu2333/LebotBench/releases/latest/download/LebotBench.zip)　·　[查看四台电脑的实测成绩](https://ailebot.cn/lebotbench/#rank)

Windows、macOS、Linux 共用一个压缩包。需要 [Python 3.12 或更高版本](https://www.python.org/downloads/) 和 Chrome、Edge、Chromium 中的任意一个浏览器。无需注册、购买 API 或安装第三方 Python 包。

## 三步测完

1. **下载并解压。** 点击上方下载链接。也可以点仓库上方的绿色 **Code** 按钮，选择 **Download ZIP**。请先解压到可写的文件夹。
2. **在要测试的电脑上启动。** 先保存工作，接好电源，等其他程序空闲。打开能看到 `main.py` 的文件夹，按下表操作。
3. **看报告。** 程序预热后跑七轮。结束时，默认浏览器会打开本地报告。你可以看到综合分、每类任务的速度，以及和几台参考电脑的差距。

| 电脑系统 | 怎么启动 | 也可以在这个文件夹打开终端运行 |
| --- | --- | --- |
| Windows | 双击 `Start-Windows.cmd` | `py -3.12 -B main.py` |
| macOS | 双击 `Start-Mac.command` | `python3 -B main.py` |
| Linux | 打开终端运行 `sh start-linux.sh` | `python3 -B main.py` |

如果系统不支持直接启动脚本，可以使用右侧命令。Windows 如果找不到 `py`，且已安装合适的 Python，也可以输入 `python -B main.py`。

**报告没有弹出？** 打开 `results` 里最新的文件夹，双击 `LebotBench.html`。每次测试都有单独的文件夹，之前的报告也能再看。旁边的 `result.json` 保存了每轮记录、硬件、系统和浏览器版本。报告和成绩不会自动上传。分享前请检查其中的设备信息。

## 分数怎么看？

我们暂时把一台 Mac mini M4 的表现记为 **100 万分**。120 万分代表在这套任务里综合速度约高 20%。如果你关心的是每天要等多久，优先看报告中对应的任务用时。

| 电脑 | 综合分 | 修好一处代码问题 | 32 组小任务一起跑 |
| --- | ---: | ---: | ---: |
| DGX Spark | 124.32 万 | 330 毫秒 | 每秒 8,543 个 |
| Mac mini M4 | 100.00 万 | 296 毫秒 | 每秒 2,698 个 |
| HP ProDesk | 37.16 万 | 841 毫秒 | 每秒 1,149 个 |
| 锐龙 7 5700G 主机 | 31.31 万 | 955 毫秒 | 每秒 1,564 个 |

这些是四台实机的测量结果。参考 Mac 测试前还有约 33% 的处理器占用，两次分数相差约 12.5%。因此，当前 100 万分是临时参考。比较具体电脑时，请尽量使用相同的 Python 版本、相近的浏览器版本和电源设置，重复几次再判断。榜单使用 CPython 3.12.10。

程序使用准备好的任务和临时文件，在独立的浏览器环境中操作表格。它不调用大模型，分数不能代表模型的回答质量、生成文字的速度，也不能推算能开多少个真实 AI 助手。

## 想进一步了解

- [测试方法和计分规则](METHOD.md) 解释了每项任务的内容、计分方式和适用范围。
- 在没有桌面的电脑上可以运行 `python3 -B main.py --no-open`。用 `--output-dir ./my-reports` 可以指定保存报告的位置。仍需安装支持无界面运行的 Chrome、Edge 或 Chromium。
- [发布版本和下载记录](https://github.com/bushushu2333/LebotBench/releases) · [反馈问题](https://github.com/bushushu2333/LebotBench/issues) · [MIT 许可](LICENSE)
