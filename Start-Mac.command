#!/bin/sh
# Use an installed CPython only. main.py checks for a supported browser.
here=$(CDPATH= cd -P "$(dirname "$0")" && pwd) || exit 1
PATH="$PATH:$HOME/.local/bin:/usr/local/bin:/opt/homebrew/bin:/opt/homebrew/opt/python@3.12/bin:/usr/local/opt/python@3.12/bin:/Library/Frameworks/Python.framework/Versions/3.12/bin"
export PATH

find_python() {
    for version in '3.12' '>=3.12'; do
        if [ "$version" = '3.12' ]; then
            candidates="python3.12 python3 python"
            check='sys.version_info[:2] == (3,12)'
        else
            candidates="python3 python python3.13 python3.14 python3.15"
            check='sys.version_info >= (3,12)'
        fi
        for candidate in $candidates; do
            path=$(command -v "$candidate") || continue
            if "$path" -I -B -S -c "import sys; sys.exit(not (sys.implementation.name == 'cpython' and $check))" >/dev/null 2>&1; then
                printf '%s\n' "$path"
                return 0
            fi
        done
        if command -v uv >/dev/null 2>&1; then
            path=$(uv python find --offline --no-python-downloads --no-config --no-project "cpython@$version" 2>/dev/null) || continue
            if [ -x "$path" ]; then
                printf '%s\n' "$path"
                return 0
            fi
        fi
    done
    return 1
}

if [ ! -f "$here/main.py" ]; then
    echo '找不到 main.py。请先完整解压 LebotBench，再启动。' >&2
    status=1
elif python_path=$(find_python); then
    "$python_path" -B -X utf8 "$here/main.py" "$@"
    status=$?
else
    echo '未找到 CPython 3.12 或更新版本。请从 https://www.python.org/downloads/ 安装，推荐 3.12.10。' >&2
    status=1
fi
if [ "$#" -eq 0 ] && [ -t 0 ]; then
    printf '按回车键结束。'
    read -r _reply
fi
exit "$status"
