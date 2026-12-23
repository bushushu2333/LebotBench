"""Build the release on macOS. Uses pinned runtimes and a fresh staging area per target."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import plistlib
import shutil
import subprocess
import tarfile
import tempfile
import zipfile

PACK = Path(__file__).resolve().parent
ROOT = PACK.parent
VERS = '2.0.0'
LOCK = json.loads((PACK/'runtime-lock.json').read_bytes())
PBS = {'url':'https://codeload.github.com/astral-sh/python-build-standalone/tar.gz/refs/tags/20250529',
       'sha256':'62b10d6851664cb7cec1b70440845cf37b2fad9a06a0453989e3ba289dba0fc6'}
SOURCES = [
    'desktop.py','main.py','views.py','studio.py','replay.py','replay_work.py',
    'reference-quick.json','systeminfo.py','health.py','health_graphics.py',
    'productivity.py','agent_io.py','challenges.py','challenges_cases.py','localmodel.py',
    'adapter_codex.py','adapter_claude.py','adapter_common.py','LICENSE','METHOD.md',
    'CHALLENGES.md','REPLAY.md','HEALTH.md','LOCALMODEL.md','AGENTS-BENCH.md','ADAPTERS.md',
]

def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def run(*args, **kw):
    subprocess.run(list(map(str,args)),check=True,**kw)

def get(cache, name, spec):
    path = cache / name
    if not path.exists():
        run('curl','-fsSL','--retry','4','--max-time','240','-o',path,spec['url'])
    if sha(path) != spec['sha256']:
        raise RuntimeError('Wrong input archive: '+name)
    return path

def runtime(src, dest):
    with tarfile.open(src,'r:gz') as z:
        for item in z:
            if not item.isfile():
                continue
            n = item.name
            if (not n.startswith('python/') or '..' in Path(n).parts or
                    n.startswith(('python/include/', 'python/libs/', 'python/share/', 'python/Scripts/')) or
                    ('/bin/' in n and not n.endswith('/bin/python3.12')) or
                    any('/'+word+'/' in n for word in ['site-packages','ensurepip','idlelib','pkgconfig','__pycache__','test','tests','demos'])):
                continue
            p=dest/n
            p.parent.mkdir(parents=True,exist_ok=True)
            p.write_bytes(z.extractfile(item).read())
            p.chmod(0o755 if item.mode & 0o111 else 0o644)
    dll=dest/'python/lib/libpython3.12.so.1.0'
    if dll.exists():
        dll.with_suffix('').with_suffix('').symlink_to(dll.name)

def notices(cache, dest, spec):
    dest.mkdir(parents=True,exist_ok=True)
    with tarfile.open(get(cache,'pbs.tar.gz',PBS),'r:gz') as z:
        for member in z:
            parts = Path(member.name).parts
            if member.isfile() and len(parts)==2 and (parts[1].startswith('LICENSE') or parts[1]=='python-licenses.rst'):
                (dest/parts[1]).write_bytes(z.extractfile(member).read())
    shutil.copyfile(PACK/'LICENSE.go.txt',dest/'LICENSE.go.txt')
    (dest/'SOURCES.txt').write_text('LebotBench '+VERS+'\nhttps://github.com/bushushu2333/LebotBench\n'
           'Python 3.12.10 / python-build-standalone 20250529\n'+spec['url']+'\n'+spec['sha256']+'\n'
           'https://github.com/astral-sh/python-build-standalone/tree/20250529\n'
           'This package uses a subset of the runtime. Source and build scripts are available above.\n'
           'Dependency notices apply to the respective included components.\n',encoding='utf8')

def icons(tmp):
    folder=tmp/'LebotBench.iconset'
    folder.mkdir()
    for n in [16,32,128,256,512]:
        for factor in [1,2]:
            name='icon_%dx%d%s.png'%(n,n,'@2x' if factor==2 else '')
            run('sips','-s','format','png','-z',n*factor,n*factor,PACK/'icon.svg','--out',folder/name,
                stdout=subprocess.DEVNULL)
    run('iconutil','-c','icns',folder,'-o',tmp/'LebotBench.icns')
    return folder/'icon_128x128.png'

def make_mac(tmp, bundle, res, arch):
    mac=res.parent/'MacOS'
    mac.mkdir()
    spec=dict(CFBundleIdentifier='cn.ailebot.LebotBench',CFBundleName='LebotBench',
               CFBundleDisplayName='LebotBench',CFBundleExecutable='LebotBench',
               CFBundlePackageType='APPL',CFBundleIconFile='LebotBench.icns',
               CFBundleShortVersionString=VERS,CFBundleVersion='20000',
               LSMinimumSystemVersion='11.0',NSHighResolutionCapable=True,
               NSHumanReadableCopyright='LebotBench contributors')
    (res.parent/'Info.plist').write_bytes(plistlib.dumps(spec))
    shutil.copyfile(tmp/'LebotBench.icns',res/'LebotBench.icns')
    run('clang','-arch','arm64' if arch=='arm64' else 'x86_64','-mmacosx-version-min=11.0',
        '-Os',PACK/'macos.c','-o',mac/'LebotBench')
    lib=res/'python/lib'
    for binary in [lib/'libpython3.12.dylib', *lib.rglob('*.so'), res/'python/bin/python3.12']:
        run('codesign','--force','--sign','-','--timestamp=none',binary)
    run('codesign','--force','--sign','-','--timestamp=none',bundle)
    run('codesign','--verify','--deep','--strict',bundle)

def make_go(bundle, os_name, arch):
    win=os_name=='Windows'
    env=dict(os.environ, GOOS=os_name.lower(),GOARCH='amd64' if arch=='x64' else arch,CGO_ENABLED='0')
    name='LebotBench.exe' if win else 'LebotBench'
    flags='-s -w'+(' -H windowsgui' if win else '')
    run('go','build','-trimpath','-buildvcs=false','-ldflags='+flags,'-o',bundle/name,'.',
        cwd=PACK/'launcher',env=env)

def pack(folder, target, name):
    if target.endswith('.zip'):
        with zipfile.ZipFile(name,'w',zipfile.ZIP_DEFLATED,compresslevel=6) as f:
            for p in sorted(folder.rglob('*')):
                if p.is_file():
                    f.write(p,p.relative_to(folder.parent))
        with zipfile.ZipFile(name) as f:
            if f.testzip():
                raise RuntimeError('Bad ZIP')
    else:
        def normalize(info):
            info.uid=info.gid=0
            info.uname=info.gname=''
            return info
        with tarfile.open(name,'w:gz',compresslevel=6) as f:
            f.add(folder,arcname=folder.name,filter=normalize)

def build(cache,output,options):
    with tempfile.TemporaryDirectory(prefix="LebotBench-build-") as tmpstr:
        tmp=Path(tmpstr)
        logo=icons(tmp)
        for key in options:
            print('Building',key,flush=True)
            os_name,arch=key.split('-')
            bundle=tmp/key/('LebotBench.app' if os_name=='macOS' else 'LebotBench')
            res=bundle/('Contents/Resources' if os_name=='macOS' else 'resources')
            app=res/'app'
            app.mkdir(parents=True)
            for f in SOURCES:
                source = PACK/'linux.py' if os_name=='Linux' and f=='desktop.py' else ROOT/f
                shutil.copyfile(source,app/f)
            shutil.copyfile(logo,app/'icon.png')
            spec=LOCK[key]
            runtime(get(cache,key+'.tar.gz',spec),res)
            notices(cache,res/'notices',spec)
            if os_name=='macOS':
                make_mac(tmp,bundle,res,arch)
            else:
                make_go(bundle,os_name,arch)
            target='LebotBench-'+key+('.tar.gz' if os_name=='Linux' else '.zip')
            pack(bundle,target,tmp/target)
            shutil.move(tmp/target,output/target)
            print(sha(output/target),target,flush=True)
            shutil.rmtree(bundle)

if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--cache',type=Path,default=ROOT/'build'/'deps')
    ap.add_argument('--out',type=Path,default=ROOT/'dist')
    ap.add_argument('--target',choices=LOCK,action='append')
    args=ap.parse_args()
    for folder in (args.cache,args.out):
        folder.mkdir(parents=True,exist_ok=True)
    build(args.cache.resolve(),args.out.resolve(),args.target or LOCK)
