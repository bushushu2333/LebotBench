"""Desktop entry point. The same seven-round engine backs the CLI and the GUI."""
import os
from pathlib import Path
import queue
import sys
import threading

APP = Path(__file__).resolve().parent
if str(APP) not in sys.path:
    sys.path.insert(0, str(APP))

import desktop_browser
import main as client


def configure():
    # The application may be read-only (including macOS App Translocation).
    if '--output-dir' not in sys.argv and not any(a.startswith('--output-dir=') for a in sys.argv):
        sys.argv.extend(['--output-dir', str(Path.home() / 'LebotBench' / 'Reports')])
    lib = APP.parent / 'python' / ('tcl' if os.name == 'nt' else 'lib')
    for var, component in [('TCL_LIBRARY', 'tcl8.6'), ('TK_LIBRARY', 'tk8.6')]:
        if (lib / component).is_dir():
            os.environ[var] = str(lib / component)


def run():
    configure()
    cli = any(x in sys.argv[1:] for x in ('--no-open', '--help', '-h'))
    graphical = not cli and (os.name == 'nt' or sys.platform == 'darwin' or
                             bool(os.getenv('DISPLAY') or os.getenv('WAYLAND_DISPLAY')))
    if os.getenv('SSH_CONNECTION') and not os.getenv('DISPLAY'):
        graphical = False
    with desktop_browser.support(allow_window=graphical):
        if not graphical:
            client.main()
            return
        try:
            import tkinter as tk
            win = tk.Tk()
        except Exception as exc:
            print("未能显示进度窗口，继续在后台测试。", exc, flush=True)
            client.main()
            return
        present(win, tk)


def present(win, tk):
    events = queue.Queue()
    ink, pale, orange, muted = '#211f1d', '#fcfaf6', '#fb571b', '#6b6560'
    family = 'PingFang SC' if sys.platform == 'darwin' else 'Microsoft YaHei UI' if os.name == 'nt' else 'sans-serif'
    win.title('LebotBench')
    win.configure(bg=pale)
    win.resizable(False, False)
    if (APP / 'icon.png').is_file():
        try:
            win.brand = tk.PhotoImage(file=str(APP / 'icon.png'))
            win.iconphoto(True, win.brand)
        except tk.TclError:
            pass
    panel = tk.Frame(win, bg=pale, padx=28, pady=25)
    panel.pack()
    def text(value, size, color=ink, weight='normal', pad=0):
        label = tk.Label(panel, text=value, bg=pale, fg=color, font=(family, size, weight),
                         anchor='w', justify='left', wraplength=405, padx=0, pady=0)
        label.pack(anchor='w', fill='x', pady=(pad, 0))
        return label
    text('LebotBench', 14, '#d5490c', 'bold')
    title = text('正在准备测试', 20, ink, 'bold', 13)
    description = text('正在检查电脑和浏览器。', 12, muted, pad=6)
    meter = tk.Canvas(panel, width=410, height=9, bg='#ebe6df', highlightthickness=0, bd=0)
    meter.pack(pady=(20, 0))
    bar = meter.create_rectangle(0, 0, 7, 9, fill=orange, outline='')
    footer = text('请保持电脑接电，结束后会自动打开本地报告。', 11, muted, pad=13)
    win.update_idletasks()
    x = max(0, (win.winfo_screenwidth() - win.winfo_reqwidth()) // 2)
    y = max(0, (win.winfo_screenheight() - win.winfo_reqheight()) // 2)
    win.geometry(f'+{x}+{y}')
    win.protocol('WM_DELETE_WINDOW', win.iconify)
    win.lift()

    def worker():
        try:
            report, opened = client.main(on_event=events.put)
            events.put(('finished', report, opened))
        except (Exception, SystemExit) as error:
            import traceback
            traceback.print_exc()
            events.put(('error', str(error)))

    def pump():
        while not events.empty():
            event = events.get()
            if event[0] == 'error':
                win.deiconify()
                win.destroy()
                raise_on_exit.append(event[1])
                return
            if event[0] == 'finished':
                _, path, opened = event
                meter.coords(bar, 0, 0, 410, 9)
                title.configure(text='测试完成')
                description.configure(text='正在打开本机报告。' if opened else '报告已保存，可双击下面的文件查看。')
                footer.configure(text=str(path))
                win.protocol('WM_DELETE_WINDOW', win.destroy)
                if opened:
                    win.after(1100, win.destroy)
                else:
                    win.deiconify()
                    tk.Button(panel, text='打开报告', command=lambda: client.open_report(path)).pack(pady=(12, 0))
                return
            _, progress, message = event
            title.configure(text='测试进行中' if progress < 8 else '正在生成报告')
            description.configure(text=message)
            meter.coords(bar, 0, 0, max(8, int(410 * progress / 8)), 9)
        win.after(180, pump)
    raise_on_exit = []
    threading.Thread(target=worker, name='benchmark', daemon=False).start()
    win.after(100, pump)
    win.mainloop()
    if raise_on_exit:
        raise RuntimeError(raise_on_exit[0])


if __name__ == '__main__':
    try:
        run()
    except Exception as exc:
        print('本机测试未完成。请确认已完整解压文件，电脑可以正常打开浏览器。', exc, file=sys.stderr)
        if sys.platform == 'darwin' and '--no-open' not in sys.argv:
            try:
                from tkinter import messagebox
                messagebox.showerror('LebotBench', '未能完成测试，请确认文件完整且浏览器可用。\n' + str(exc)[:360])
            except Exception:
                pass
        raise SystemExit(1)
