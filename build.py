"""Build and smoke-test a single native RallyCut desktop distribution."""
from pathlib import Path
import hashlib
import importlib.metadata as metadata
import platform
import shutil
import subprocess
import sys
import sysconfig

def run(*args):
    subprocess.run(list(map(str,args)),check=True)

mac = sys.platform == 'darwin'
target = ('macOS-' + platform.machine()) if mac else 'Windows-x64'
build = Path('package')
build.mkdir()
notices = build / 'Licenses'
notices.mkdir()
for name in ('opencv-python-headless','numpy','onnxruntime','pyinstaller','packaging','flatbuffers','sympy','mpmath','coloredlogs','humanfriendly','protobuf'):
    dist = metadata.distribution(name)
    for f in dist.files or []:
        if f.name.lower().startswith(('license','copying','thirdpartynotices','notice')):
            target_file = notices / name / str(f).replace('../','')
            target_file.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(dist.locate_file(f),target_file)
for path in [Path(sysconfig.get_path('stdlib'))/'LICENSE.txt',Path(sys.base_prefix)/'LICENSE.txt']:
    if path.is_file():
        shutil.copyfile(path,notices/'Python.txt')
        break
for filename in ['README.md','CHANGELOG.md','LICENSE']:
    shutil.copyfile(filename,build/filename)
args = [sys.executable,'-m','PyInstaller','--noconfirm','--clean','--onedir','--windowed',
        '--name','RallyCut','--exclude-module','imageio_ffmpeg','--exclude-module','sympy',
        '--collect-binaries','onnxruntime','--log-level','WARN']
for name in ['ball_weights.npz','editor.html','score_ui.js','winner.js','scoreline.js','ball_ui.js','yolov8n-pose.onnx']:
    args += ['--add-data', 'src/'+name+':.']
if mac:
    args += ['--osx-bundle-identifier','app.rallycut.desktop']
run(*args,'src/desktop.py')
archive = Path(f'RallyCut-{target}.zip').resolve()
if mac:
    bundle = build/'RallyCut.app'
    shutil.move('dist/RallyCut.app',bundle)
    run('codesign','--force','--deep','--sign','-',bundle)
    run('codesign','--verify','--deep','--strict',bundle)
    exe = bundle/'Contents/MacOS/RallyCut'
else:
    shutil.move('dist/RallyCut',build/'RallyCut')
    exe = build/'RallyCut/RallyCut.exe'
try:
    subprocess.run([str(exe.resolve()),'--check'],check=True,timeout=240)
except Exception:
    if Path('check-error.txt').exists():
        print(Path('check-error.txt').read_text(encoding='utf-8'))
    raise
if mac:
    run('ditto','-c','-k','--keepParent',build,archive)
else:
    shutil.make_archive(str(archive.with_suffix('')),'zip',build)
print(hashlib.sha256(archive.read_bytes()).hexdigest(),archive.name)
