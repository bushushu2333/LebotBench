# 开发和打包

普通用户从 [发行版页面](https://github.com/bushushu2333/LebotBench/releases/latest) 直接下载。这里介绍源码运行方式。

## 源码测试

源码使用 Python 3.12 及以上版本，和参考机比较请使用 CPython 3.12.10。没有第三方 Python 包依赖。在项目根目录中运行下面的命令。

```sh
python3 -B -m unittest discover -s tests
python3 -B desktop.py
```

桌面入口默认倒计时后开始短测，测完打开本地报告。默认保存位置为用户主目录的 LebotBench/Reports。只需要命令行时运行 `python3 -B main.py --no-open`，Windows 可将 python3 换成 py -3.12。Start-Mac.command、Start-Windows.cmd 和 start-linux.sh 是开发环境的启动脚本。

服务器解压桌面包后可执行 `./LebotBench --no-open --output-dir ./reports`。本机开发测试不依赖系统浏览器或模型服务。单独的 WebGL 预览需要浏览器。自动 AI 测试的方法见 [AGENTS-BENCH.md](../AGENTS-BENCH.md)。

## 构建五个发行包

使用带 Apple Command Line Tools 的 macOS 构建主机。需要 CPython 3.12、Go 1.21 或更新版本、curl、sips、iconutil 和 codesign。此版本使用 Go 1.25.7 构建。以下命令从仓库根目录运行。

```sh
python3 -B packaging/build.py
cd dist
shasum -a 256 LebotBench-* > SHA256SUMS.txt
```

用 `--target macOS-arm64`、`--target macOS-x64`、`--target Windows-x64`、`--target Linux-arm64` 或 `--target Linux-x64` 可以只生成指定包。构建脚本从 python-build-standalone 的固定发行版本中取得 CPython 运行环境，校验 packaging/runtime-lock.json 里的摘要，带上所需模块、图形库及许可证。工具链、压缩时间和本地签名会影响最终文件摘要。

Mac 的 .app 采用本地临时签名。公开发行前如需 Developer ID 签名和 Apple 公证，请在自己的签名环境完成。Windows 的图标资源已包含在仓库中，如替换图标，可在 packaging/launcher 目录执行 `go run github.com/akavel/rsrc@v0.10.2 -arch amd64 -ico LebotBench.ico -o icon_windows_amd64.syso`。Windows 使用 GUI 子系统。Linux 为 x64 和 ARM64 提供原生启动器和基于 glibc 的运行环境。Linux 包把 packaging/linux.py 作为独立桌面入口，系统有 Zenity 时提供测试选项，无图形环境时直接运行本机短测。

## 复核

在允许执行的本地目录中解压，核对报告、内置 Python 版本与 reference-quick.json 摘要。短测应有 3 轮，长测应有 7 轮。运行 `python3 -B main.py --check 路径/result.json` 可复算报告。应用版本在 views.py 和 packaging/build.py 中声明，计分规则、时长与工作内容由 replay.py 与 replay_work.py 管理。legacy.py 保留 0.2 的复核入口。
