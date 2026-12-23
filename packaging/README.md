# 开发和打包

普通用户从 [发行版页面](https://github.com/bushushu2333/LebotBench/releases/latest) 直接下载。这里介绍源码运行方式。

## 源码测试

源码使用 Python 3.12 及以上版本，和参考机比较请使用 CPython 3.12.10。没有第三方 Python 包依赖。在项目根目录中运行下面的命令。

```sh
python3 -B -m unittest discover -s tests
python3 -B desktop.py
```

桌面入口会显示进度，结束后打开本地 HTML，默认在用户主目录的 LebotBench/Reports 下创建时间子目录。只需终端输出时使用 `python3 -B main.py`，默认写入程序目录下的 results。Windows 可将 python3 换成 py -3.12。也可以使用仓库中的 Start-Mac.command、Start-Windows.cmd 或 start-linux.sh 启动命令行版本。它们需要开发环境。

两个入口都支持 `--output-dir 路径` 和 `--no-open`。例如 Linux 服务器解压桌面版后可以在程序目录运行 `./LebotBench --no-open --output-dir ./reports`。无桌面或禁止打开窗口时，请在机器上备好支持无界面运行的 Chrome、Edge 或 Chromium。图形桌面没有这个浏览器时会尝试让系统默认浏览器完成相同的 DOM 工作，并在报告里注明。

## 构建五个发行包

使用带 Apple Command Line Tools 的 macOS 构建主机。需要 CPython 3.12、Go 1.21 或更新版本、curl、sips、iconutil 和 codesign。此版本使用 Go 1.25.7 构建。以下命令从仓库根目录运行。

```sh
python3 -B packaging/build.py
cd dist
shasum -a 256 LebotBench-* > SHA256SUMS.txt
```

用 `--target macOS-arm64`、`--target macOS-x64`、`--target Windows-x64`、`--target Linux-arm64` 或 `--target Linux-x64` 可以只生成指定包。构建脚本从 python-build-standalone 的固定发行版本中取得 CPython 运行环境，校验 packaging/runtime-lock.json 里的摘要，带上所需模块、图形库及许可证。工具链、压缩时间和本地签名会影响最终文件摘要。

Mac 的 .app 采用本地临时签名。公开发行前如需 Developer ID 签名和 Apple 公证，请在自己的签名环境完成。Windows 的图标资源已包含在仓库中，如替换图标，可在 packaging/launcher 目录执行 `go run github.com/akavel/rsrc@v0.10.2 -arch amd64 -ico LebotBench.ico -o icon_windows_amd64.syso`。Windows 使用 GUI 子系统。Linux 为 x64 和 ARM64 提供原生启动器和基于 glibc 的运行环境。Linux 包把 packaging/linux.py 作为独立桌面入口，优先通过系统 Zenity 显示进度。没有 Zenity 时尝试发送桌面通知，再继续测试。

## 复核

每个包都要完整解压，在可执行的本地目录中运行，避免在压缩文件管理器内直接打开。核对生成的 HTML、result.json、包内 CPython 版本、参考文件摘要、七轮记录和任务通过数。桌面发行版本号由 main.py 管理，计分规则标识由 bench.py 管理，二者相互独立。只有测量内容变化时才应重做参考数据。
