"""Build both the public and offline versions. Local comparison uses no server."""
import base64
import hashlib
import json
import math
import re
from pathlib import Path

here = Path(__file__).resolve().parent
out = here.parent / 'public'
out.mkdir(exist_ok=True)
repo = 'https://github.com/bushushu2333/LebotBench'
site = 'https://ailebot.cn/lebotbench/'
version = 'v2.0.1'
downloads = 'downloads/' + version + '/'
packages = (
    'LebotBench-macOS-arm64.zip',
    'LebotBench-macOS-x64.zip',
    'LebotBench-Windows-x64.zip',
    'LebotBench-Linux-x64.tar.gz',
    'LebotBench-Linux-arm64.tar.gz',
)


def read(name):
    return (here / name).read_text(encoding='utf8')


def scores(name, legacy=False):
    if not legacy and not (here/name).is_file():
        return {'date': '', 'machines': []}
    data = json.loads(read(name))
    assert re.fullmatch(r'[0-9. /–-]+', data['date'])
    if legacy:
        assert isinstance(data['note'], str) and '<' not in data['note']
    rows = data['machines']
    assert len(rows) == 4 and {row['id'] for row in rows} == {'mac','dgx','ryzen','hp'}
    numeric = ['score','solo','multi','web']
    numeric += ['first','repeat','ontime'] if legacy else ['game','io','retention','pre','low','high']
    clean = []
    for row in rows:
        text = ['name','spec']+(['note'] if legacy else [])
        for field in text:
            assert isinstance(row[field],str) and not re.search(r'[<>&]',row[field])
        for field in numeric:
            val=row[field]
            assert type(val) in [float,int] and math.isfinite(val) and (val >= 0 if field in ('pre','ontime') else val > 0), field
        if not legacy:
            assert row['low'] <= row['score'] <= row['high']
            assert row['pre']<=100 and row['score']==round(row['score'])
        clean.append({k: row[k] for k in ['id',*text,*numeric]})
    return {'date': data['date'], 'machines':clean, **({'note':data['note']} if legacy else {})}


data = {'current': scores('v2scores.json'), 'legacy': scores('scores.json',True)}
scripts = read('app.js')+'\n'+read('compare.js')
src = read('index.html').replace('@@APP@@', scripts).replace('@@STYLE@@', read('style.css'))
src = src.replace('@@GITHUB@@', repo).replace('@@VERSION@@', version)
script = src.split('<script>', 1)[1].split('</script>', 1)[0].encode()
src = src.replace('@@SCRIPT_HASH@@', base64.b64encode(hashlib.sha256(script).digest()).decode())
src = src.replace('@@DATA@@', json.dumps(data, ensure_ascii=False, separators=(',', ':'), allow_nan=False).replace('<', r'\u003c'))
online = src.replace('@@DOWNLOADS@@', './' + downloads)
offline = src.replace('@@DOWNLOADS@@', site + downloads)
for key, name, mime in [('HERO', 'runner.webp', 'image/webp'), ('ICON', 'icon.svg', 'image/svg+xml')]:
    content = (here / name).read_bytes()
    hashed = ('logo' if key == 'ICON' else Path(name).stem) + '-' + hashlib.sha256(content).hexdigest()[:10] + Path(name).suffix
    (out / hashed).write_bytes(content)
    online = online.replace('@@' + key + '@@', './' + hashed)
    offline = offline.replace('@@' + key + '@@', 'data:' + mime + ';base64,' + base64.b64encode(content).decode())

for word in ('@@', 'LebotQuick', '网页快测', '约 6 秒', '完整版', 'Web Worker', '100 分作参考',
             '开源开源', '在线跑分', '开始跑分', '快速测试', '192.168.', '/Users/',
             'openclaw', 'worker-src blob:', 'v0.1.0', 'Start-Mac.command', 'Python', 'start-linux.sh'):
    assert word not in online, word

for document, prefix in [(online, './'), (offline, site)]:
    assert '@@' not in document and 'id="start"' in document and 'id="downloads"' in document
    assert 'href="' + repo + '"' in document and 'href="' + repo + '/releases/latest"' in document
    assert document.count(' download>') == len(packages)
    assert "connect-src 'none'" in document
    for name in packages:
        assert document.count('href="' + prefix + downloads + name + '" download>') == 1, name

(out / 'index.html').write_text(online, encoding='utf8')
(here.parent / 'LebotBench.html').write_text(offline, encoding='utf8')
print('Website built', version, len(online.encode()), 'bytes ·', len(data['current']['machines']),'v2 records')
