"""Linux native package. Keep GTK in a separate process from the benchmark."""
from contextlib import contextmanager
import os
from pathlib import Path
import shutil
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import desktop_browser
import main


@contextmanager
def progress(enabled):
    proc = None
    if enabled and shutil.which('zenity'):
        try:
            proc = subprocess.Popen(
                ['zenity', '--progress', '--no-cancel', '--auto-close', '--percentage=0',
                 '--width=430', '--title=LebotBench', '--text=正在准备测试，完成后将自动打开本地报告。'],
                stdin=subprocess.PIPE, encoding='utf8', stdout=subprocess.DEVNULL)
        except OSError:
            pass
    elif enabled and shutil.which('notify-send'):
        try:
            subprocess.run(['notify-send','LebotBench','正在测试电脑，结束后会自动打开本地报告。'],
                           timeout=3, check=False)
        except (OSError, subprocess.TimeoutExpired):
            pass

    def update(event):
        if proc is None or proc.poll() is not None:
            return
        _, done, message = event
        try:
            proc.stdin.write(f'# {message}\n{min(99,int(100*done/8))}\n')
            proc.stdin.flush()
        except OSError:
            pass
    try:
        yield update
    finally:
        if proc is not None:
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


def start():
    args = sys.argv[1:]
    window = (not any(arg in ('--no-open','--help','-h') for arg in args)
              and bool(os.getenv('DISPLAY') or os.getenv('WAYLAND_DISPLAY'))
              and (not os.getenv('SSH_CONNECTION') or bool(os.getenv('DISPLAY'))))
    if not any(arg == '--output-dir' or arg.startswith('--output-dir=') for arg in args):
        sys.argv.extend(['--output-dir', str(Path.home()/'LebotBench'/'Reports')])
    with desktop_browser.support(allow_window=window), progress(window) as step:
        main.main(on_event=step)


if __name__ == '__main__':
    start()
