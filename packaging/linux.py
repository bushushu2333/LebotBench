"""Packaged Linux entry. GTK remains in a separate process to avoid Tk/XCB conflicts."""

from pathlib import Path
import os
import shutil
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import main


def start():
    if (
        len(sys.argv) > 1
        or not (os.getenv('DISPLAY') or os.getenv('WAYLAND_DISPLAY'))
        or not shutil.which('zenity')
    ):
        return main.main()
    try:
        pick = subprocess.run(
            [
                'zenity',
                '--list',
                '--title=LebotBench 2.0',
                '--text=请选择测试。7 秒后自动开始本机短测。请先退出其他软件。',
                '--timeout=7',
                '--width=470',
                '--height=300',
                '--column=选择测试',
                '本机短测',
                '15 分钟长测',
                '测我的 AI',
            ],
            capture_output=True,
            encoding='utf8',
            timeout=12,
        )
        if pick.returncode == 1:
            return
        selection = pick.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        selection = ''
    if selection == '测我的 AI':
        return main.main(argv=['--studio'])
    cmd = ['--mode', 'standard'] if selection == '15 分钟长测' else []
    try:
        proc = subprocess.Popen(
            [
                'zenity',
                '--progress',
                '--no-cancel',
                '--auto-close',
                '--percentage=0',
                '--width=430',
                '--title=LebotBench 2.0',
                '--text=正在准备测试，完成后将自动打开本机报告。',
            ],
            stdin=subprocess.PIPE,
            encoding='utf8',
            stdout=subprocess.DEVNULL,
        )
    except OSError:
        return main.main(argv=cmd)

    def update(event):
        _, done, message = event
        if proc.poll() is None:
            try:
                proc.stdin.write(f'# {message}\n{min(99,int(100*done/8))}\n')
                proc.stdin.flush()
            except OSError:
                pass

    try:
        return main.main(on_event=update, argv=cmd)
    finally:
        try:
            proc.stdin.write('100\n')
            proc.stdin.close()
        except OSError:
            pass
        try:
            proc.wait(timeout=2)
        except subprocess.TimeoutExpired:
            proc.terminate()
            proc.wait(timeout=5)


if __name__ == '__main__':
    start()
