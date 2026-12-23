"""Local deterministic checkout, catalog, game replay and dependency index jobs.

Each process owns its temporary project directory. Inputs are immutable; builds
overwrite the same output files. Only known, generated Python source is compiled.
"""
import io
import json
import re
import zipfile
import zlib
from html import escape
from html.parser import HTMLParser

SCENES = ('code', 'web', 'game', 'io')


def require(ok, message):
    if not ok:
        raise ValueError(message)


def archive(files):
    data = io.BytesIO()
    with zipfile.ZipFile(data, 'w') as pack:
        for name, body in files.items():
            info = zipfile.ZipInfo(name)
            pack.writestr(info, body, zipfile.ZIP_DEFLATED, compresslevel=5)
    return data.getvalue()


def invoice_source(i, patched):
    lines = []
    for k in range(16):
        first = 500 + 35 * k
        op = '>' if (i, k) in ((9, 5), (22, 2)) and not patched else '>='
        lines.append(
            f'def invoice_{i}_{k}(cents):\n'
            f'    """Apply the offer from {first} cents inclusive."""\n'
            f'    if cents {op} {first}:\n'
            f'        return cents - (cents * {i + 1} // 100)\n'
            f'    return cents\n'
        )
    return ''.join(lines).encode('ascii')


class Catalog(HTMLParser):
    def __init__(self):
        super().__init__()
        self.items = []

    def handle_starttag(self, tag, attrs):
        if tag == 'button':
            attr = dict(attrs)
            self.items.append((int(attr['data-key']), attr['aria-label']))


def race(level):
    """Fixed-point runner. Replay the same controls at 60 simulation ticks/s."""
    x, y, dy = 0, 0, 0
    loot, hits = 0, 0
    for tick in range(1440):
        if tick % 39 == 0 and y == 0:
            dy = 15
        dy -= 1
        y = max(0, y + dy)
        x += 3 + tick % 3
        cell = x // 16
        if level[cell] == 1 and y < 32:
            x = (cell + 1) * 16
            hits += 1
        elif level[cell] == 2 and 32 <= y <= 88:
            level[cell] = 0
            loot += 1
    return [x, y, loot, hits]


def level_data():
    # Small generated tile maps with ground obstacles and airborne collectibles.
    return bytes(
        1 if (x * 47 + level * 17) % 67 < 4 else
        2 if (x * 17 + level * 43) % 29 < 6 else 0
        for level in range(80) for x in range(640)
    )


class Project:
    def __init__(self, root):
        self.root = root
        self.sources = {f'zone_{n:02d}.py': invoice_source(n, False) for n in range(48)}
        for name, body in self.sources.items():
            (root / name).write_bytes(body)
        self.patched = {f'zone_{n:02d}.py': invoice_source(n, True) for n in range(48)}
        products = [
            [i, f'商品 {i:04} & <{i % 13}>', (i * 67) % 499, i % 5 != 0]
            for i in range(1200)
        ]
        self.products = root / 'catalog.json'
        self.products.write_bytes(json.dumps(products, ensure_ascii=False).encode())
        self.items = [(r[0], r[1]) for r in sorted(products, key=lambda r: (r[2], r[0]))
                      if r[3] and r[2] <= 449]
        self.map_pack = root / 'levels.bin'
        self.map_pack.write_bytes(zlib.compress(level_data()))
        self.documents = {
            f'package_{n:03d}.txt': ''.join(
                f'issue{n % 13} module{n} build{k} category{(k + n) % 17} '
                f'review{n % 9} offline docs fixture number{n * 45 + k}\n'
                for k in range(45)).encode('ascii')
            for n in range(128)
        }
        # Unchanged dependencies remain cached. Restore just four changed files.
        for name, body in self.documents.items():
            (root / name).write_bytes(body)
        self.bundle = root / 'changes.zip'
        self.bundle.write_bytes(archive({name: body for i, (name, body) in
                                         enumerate(self.documents.items()) if not i % 32}))

    def code(self):
        files = {}
        repaired = []
        for name, original in self.sources.items():
            content = (self.root / name).read_bytes()
            require(content == original, '源文件与快照不一致')
            if b'if cents > ' in content:
                content = content.replace(b'if cents > ', b'if cents >= ')
                repaired.append(name)
            files[name] = content
        require(repaired == ['zone_09.py', 'zone_22.py'], '订单修复位置不匹配')
        build = archive(files)
        with zipfile.ZipFile(io.BytesIO(build)) as packed:
            for i, (name, expected) in enumerate(self.patched.items()):
                require(packed.read(name) == expected, '订单构建包内容不正确')
                # No filesystem input is executed.
                scope = {'__builtins__': {}}
                exec(compile(expected, name, 'exec', dont_inherit=True), scope)
                for k in range(16):
                    rule = scope[f'invoice_{i}_{k}']
                    first = 500 + 35 * k
                    for value in range(first - 64, first + 64):
                        due = value if value < first else value - value * (i + 1) // 100
                        require(rule(value) == due, '订单回归测试未通过')
        return 48 * 16 * 128

    def web(self):
        filtered = [r for r in json.loads(self.products.read_bytes()) if r[3] and r[2] < 450]
        filtered.sort(key=lambda r: (r[2], r[0]))
        items = []
        for page in range(0, len(filtered), 36):
            cards = ''.join(
                f'<li><h2>{escape(title)}</h2><b>{price}</b>'
                f'<button data-key="{idx}" aria-label="{escape(title)}">加入</button></li>'
                for idx, title, price, _ in filtered[page:page + 36])
            parser = Catalog()
            parser.feed(f'<main><ul>{cards}</ul></main>')
            parser.close()
            items.extend(parser.items)
        require(items == self.items, '网页筛选、分页或转义校验未通过')
        return len(items)

    def game(self):
        bundle = zlib.decompress(self.map_pack.read_bytes())
        scorecards = [race(bytearray(bundle[k:k + 640])) for k in range(0, len(bundle), 640)]
        payload = json.dumps(scorecards, separators=(',', ':')).encode('ascii')
        require(len(scorecards) == 80 and zlib.crc32(payload) == GAME_CRC, '游戏回放状态不匹配')
        return 80 * 1440

    def io(self, restore=True):
        if restore:
            with zipfile.ZipFile(self.bundle) as packed:
                for i in range(0, 128, 32):
                    name = f'package_{i:03d}.txt'
                    (self.root / name).write_bytes(packed.read(name))
        index = {}
        for n, (name, expected) in enumerate(self.documents.items()):
            doc = (self.root / name).read_bytes()
            require(doc == expected, '依赖包恢复不完整')
            for token in re.findall(rb'[a-z]+[0-9]*', doc):
                index.setdefault(token, set()).add(n)
        encoded = json.dumps({k.decode(): sorted(v) for k, v in index.items()},
                             sort_keys=True, separators=(',', ':')).encode()
        restored = json.loads(zlib.decompress(zlib.compress(encoded)))
        for n in range(128):
            require(restored[f'module{n}'] == [n], '工作区索引损坏')
        for n in range(13):
            require(restored[f'issue{n}'] == list(range(n, 128, 13)), '工作区搜索结果不正确')
        return 128


GAME_CRC = 3586497370
CHECKS = {'code': 98304, 'web': 863, 'game': 115200, 'io': 128}


def job(project, scene):
    # Fixed-size intervals keep IPC and clock granularity out of short operations.
    for i in range(4):
        checks = project.io(restore=(i == 0)) if scene == 'io' else getattr(project, scene)()
        require(checks == CHECKS[scene], '工作流未完整执行')
