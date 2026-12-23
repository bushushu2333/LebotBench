"""Desktop entry. Running with no options starts the offline short course after a countdown."""

import os
from pathlib import Path
import queue
import sys
import threading
import time
from dataclasses import replace
import webbrowser

APP = Path(__file__).resolve().parent
if str(APP) not in sys.path:
    sys.path.insert(0, str(APP))
import main as client


def configure():
    lib = APP.parent / 'python' / ('tcl' if os.name == 'nt' else 'lib')
    for var, part in [('TCL_LIBRARY', 'tcl8.6'), ('TK_LIBRARY', 'tk8.6')]:
        if (lib / part).is_dir():
            os.environ[var] = str(lib / part)


def run():
    configure()
    if sys.platform == 'darwin':
        # Finder normally supplies system directories only. Include common locations for opt-in CLIs.
        home = Path.home()
        search = [home / '.local/bin', home / '.npm-global/bin']
        os.environ['PATH'] = os.pathsep.join([os.environ.get('PATH', '/usr/bin:/bin'), *map(str, search)])
    if (
        len(sys.argv) > 1
        or (os.getenv('SSH_CONNECTION') and not os.getenv('DISPLAY'))
        or not (
            os.name == 'nt'
            or sys.platform == 'darwin'
            or os.getenv('DISPLAY')
            or os.getenv('WAYLAND_DISPLAY')
        )
    ):
        return client.main()
    try:
        import tkinter as tk
        from tkinter import messagebox

        win = tk.Tk()
    except Exception:
        return client.main()
    panel = Desktop(win, tk, messagebox)
    win.mainloop()
    return panel


class Desktop:
    def __init__(self, win, tk, dialogs):
        self.win, self.tk, self.dialogs = win, tk, dialogs
        self.jobs = queue.Queue()
        self.active = False
        self.family = (
            'PingFang SC'
            if sys.platform == 'darwin'
            else 'Microsoft YaHei UI' if os.name == 'nt' else 'sans-serif'
        )
        self.paper = '#fcfaf6'
        self.timer = None
        self.dest = Path.home() / 'LebotBench' / 'Reports'
        win.title('LebotBench 2.0')
        win.configure(bg=self.paper)
        win.resizable(False, False)
        if (APP / 'icon.png').is_file():
            try:
                win.brand = tk.PhotoImage(file=str(APP / 'icon.png'))
                win.iconphoto(True, win.brand)
            except tk.TclError:
                pass
        self.panel = tk.Frame(win, bg=self.paper, padx=28, pady=24)
        self.panel.pack()
        self.home(7)
        win.protocol('WM_DELETE_WINDOW', self.close)
        win.after(120, self.pump)

    def show(self):
        w = self.win
        w.update_idletasks()
        x = max(0, (w.winfo_screenwidth() - w.winfo_reqwidth()) // 2)
        y = max(0, (w.winfo_screenheight() - w.winfo_reqheight()) // 2)
        w.geometry(f'+{x}+{y}')
        w.lift()

    def label(self, s, size=12, color='#645f57', weight='normal', pad=5):
        t = self.tk.Label(
            self.panel,
            text=s,
            bg=self.paper,
            fg=color,
            font=(self.family, size, weight),
            wraplength=435,
            justify='left',
            anchor='w',
        )
        t.pack(fill='x', pady=(pad, 0))
        return t

    def button(self, s, fn, emphasis=False):
        b = self.tk.Button(
            self.panel,
            text=s,
            command=fn,
            font=(self.family, 13, 'bold' if emphasis else 'normal'),
            fg='#bb3908' if emphasis else '#302f2e',
            pady=4,
        )
        b.pack(fill='x', pady=(8, 0))
        return b

    def reset(self, title):
        self.pause()
        for c in self.panel.winfo_children():
            c.destroy()
        self.label('LebotBench     /     2.0', 14, '#c94409', 'bold', 0)
        self.label(title, 20, '#211f1d', 'bold', 12)

    def pause(self):
        if self.timer:
            self.win.after_cancel(self.timer)
            self.timer = None

    def home(self, seconds=0):
        self.reset('今天想测什么？')
        self.label('先保存工作，退出其他软件。后台下载和同步可能让分数偏低。')
        self.quick = self.button('立即开始本机短测', lambda: self.launch('quick'), True)
        self.button('15 分钟长测　·　看持续速度', lambda: self.launch('standard'))
        self.button('测我的 AI　·　复制题目到任意工具', lambda: self.launch('manual'))
        self.button('自动测试　·　接入模型或智能体工具', self.configure_agent)
        self.label(
            '改代码、做网页、模拟闯关、整理文件。测完自动打开报告。\n不会调用在线模型，也不会上传成绩。',
            11,
            pad=14,
        )
        if seconds:
            self.button('暂停倒计时', self.home)
            self.countdown(seconds)
        self.show()

    def countdown(self, left):
        if not left:
            self.launch('quick')
            return
        self.quick.configure(text=f'立即开始本机短测　·　{left} 秒后自动开始')
        self.timer = self.win.after(1000, lambda: self.countdown(left - 1))

    def configure_agent(self):
        self.reset('选择 AI 测试方式')
        self.label('只发送预设题目。模型或工具可能收费，开始前会再次确认。')
        tk = self.tk

        def select(options):
            var = tk.StringVar(value=options[0])
            tk.OptionMenu(self.panel, var, *options).pack(fill='x', pady=(6, 0))
            return var

        def field(label, secret=False):
            self.label(label, 11)
            ent = tk.Entry(self.panel, show='*' if secret else '', width=44, font=(self.family, 12))
            ent.pack(fill='x')
            return ent

        engine = select(
            [
                '兼容接口 · 一次提交',
                '兼容接口 · 双次复核',
                '本机模型测速 · 20 次请求',
                'Codex CLI',
                'Claude Code CLI',
            ]
        )
        model = field('模型名称')
        url = field('服务地址（含 /v1，使用 CLI 时留空）')
        token = field('接口密钥（可选，只在本次兼容接口测试中使用）', True)
        scale = select(['体验 · 1 题', '试跑 · 8 题 × 2 次', '完整 · 24 题 × 3 次'])
        levels = select(['1 路', '4 路', '1、2、4、8 路'])

        def begin():
            import productivity
            import localmodel

            mode = engine.get()
            target = url.get().strip()
            key = token.get().strip()
            name = model.get().strip()
            try:
                if not name:
                    raise ValueError('请输入实际模型名称。')
                if mode.startswith('本机'):
                    if key:
                        raise ValueError('本机专项不接收密钥。')
                    localmodel._url(target)
                    localmodel._model(name)
                    config = (target, name)
                    action = 'local'
                    note = (
                        '固定发出 20 次请求，不使用下方的题量和并发设置。请确认本机服务不会转发到云端。'
                    )
                else:
                    scale_name = {'体验': 'sample', '试跑': 'trial', '完整': 'full'}[scale.get()[:2]]
                    lanes = (1, 2, 4, 8) if '、' in levels.get() else (int(levels.get()[0]),)
                    tool = {'Codex CLI': 'codex', 'Claude Code CLI': 'claude'}.get(mode, '')
                    if tool and (key or target):
                        raise ValueError('CLI 使用自身登录状态，请清空网址和密钥。')
                    if scale_name == 'sample' and lanes != (1,):
                        raise ValueError('一题体验只支持单路。')
                    config = productivity.Settings(
                        name,
                        url=target,
                        token=key,
                        adapter=str(APP / ('adapter_' + tool + '.py')) if tool else '',
                        harness=tool,
                        strategy='review' if '双次' in mode else 'single',
                        scale=scale_name,
                        levels=lanes,
                    )
                    info = config.manifest()
                    calls = info['total'] * (2 if config.strategy == 'review' else 1)
                    action = 'agent'
                    if tool:
                        note = f'最多启动 {calls} 次已安装的 {mode}。每次启动可能有多次模型调用。只在已信任并配置好该程序时继续。'
                    else:
                        note = f'最多发出 {calls} 次请求，每次最多申请 1,400 个输出 Token。只向你信任的服务发送密钥。'
                    note += ' 每题最多 10 分钟。此模式没有硬性金额上限。'
                if self.dialogs.askokcancel(
                    '确认测试范围和可能产生的费用',
                    f'{name}　·　{target or mode}\n\n{note}\n\n费用由服务商决定。确认开始吗？',
                    default='cancel',
                ):
                    token.delete(0, tk.END)
                    self.launch(action, config)
            except (ValueError, OSError) as e:
                self.dialogs.showerror('请检查设置', str(e))

        self.button('核对请求次数和费用', begin, True)
        self.button('返回', self.home)
        self.show()

    def launch(self, mode, config=None):
        if self.active:
            return
        self.active = True
        self.mode = mode
        self.cancel = threading.Event()
        self.reset('测我的 AI' if mode == 'manual' else '正在测试')
        self.desc = self.label('正在准备，请稍候。')
        self.meter = self.tk.Canvas(
            self.panel, width=430, height=9, bg='#ebe6df', highlightthickness=0, bd=0
        )
        self.meter.pack(pady=(18, 0))
        self.bar = self.meter.create_rectangle(0, 0, 6, 9, fill='#fb571b', outline='')
        if mode == 'manual':
            self.label('请保留此窗口。在浏览器粘贴答案后，即可在本机验收。关闭此窗口会停止验收服务。')
            self.button('结束体验', self.close)
        else:
            self.label('请保持电脑接电，结束后会自动打开本地报告。', 11, pad=14)
            self.button('停止测试', self.close)
        if mode == 'agent':
            from productivity import Responsiveness

            self.probe = Responsiveness()
            config = replace(config, cancel=self.cancel, responsiveness=self.probe)
            self.pulse = self.label('正在记录窗口响应。', 11, pad=5)
            self.tick(self.probe)
        self.show()

        def worker():
            try:
                push = lambda f, msg: self.jobs.put(('progress', 8 * f, msg))
                if mode == 'manual':
                    import studio

                    studio.start(
                        self.dest, True, lambda url, _: self.jobs.put(('manual', url)), self.cancel
                    )
                    self.jobs.put(('done',))
                    return
                if mode == 'agent':
                    push(0, '正在测窗口空闲时的响应，约 5 秒。')
                    if self.cancel.wait(5):
                        raise InterruptedError()
                    path = client.agent_run(config, self.dest, push)
                elif mode == 'local':
                    path = client.local_run(*config, self.dest, push, cancel=self.cancel)
                else:
                    path = client.hardware(mode, self.dest, push, cancel=self.cancel)
                self.jobs.put(('report', path, client.open_report(path)))
            except InterruptedError:
                self.jobs.put(('done',))
            except (Exception, SystemExit) as e:
                self.jobs.put(('error', str(e)[:260]))

        threading.Thread(target=worker, name='LebotBench', daemon=False).start()

    def close(self):
        if not self.active:
            self.win.destroy()
        else:
            self.cancel.set()
            self.desc.configure(text='正在结束测试并清理临时文件。')

    def tick(self, probe):
        def shown():
            if active():
                probe.sample(k, max(0, (time.perf_counter() - target) * 1000))
                self.tick(probe)

        def draw():
            if active():
                self.pulse.configure(text='窗口响应采样　·　' + time.strftime('%H:%M:%S'))
                self.win.after_idle(shown)

        active = (
            lambda: self.active
            and self.mode == 'agent'
            and self.probe is probe
            and not self.cancel.is_set()
        )
        k = probe.k
        delay = 220 if k == 0 else 5000
        target = time.perf_counter() + delay / 1000
        self.win.after(delay, draw)

    def pump(self):
        while not self.jobs.empty():
            e = self.jobs.get()
            if e[0] == 'progress':
                self.desc.configure(text=e[2])
                self.meter.coords(self.bar, 0, 0, max(6, 430 * min(1, e[1] / 8)), 9)
            elif e[0] == 'manual':
                self.desc.configure(text='已在这台电脑上准备好 24 道题。')
                self.meter.coords(self.bar, 0, 0, 430, 9)
                self.button('在浏览器中打开题目', lambda link=e[1]: webbrowser.open(link, new=2))
                self.show()
            else:
                self.active = False
                if e[0] == 'done':
                    self.win.destroy()
                    return
                if e[0] == 'error':
                    self.dialogs.showerror('测试未完成', e[1])
                    self.home()
                    continue
                self.reset('测试完成')
                self.label('报告已保存在这台电脑上。')
                self.label(str(e[1]), 11)
                self.button('打开报告', lambda file=e[1]: client.open_report(file), True)
                self.button('再测一项', self.home)
                self.show()
                if e[2]:
                    self.timer = self.win.after(2400, self.win.destroy)
        self.win.after(150, self.pump)


if __name__ == '__main__':
    run()
