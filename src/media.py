"""Fetch a pinned upstream FFmpeg wheel once. Only the media executable is extracted."""
import hashlib
import os
import platform
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

PACKAGES = {
    'arm64': ('40/5c/f3d8a657d362cc93b81aab8feda487317da5b5d31c0e1fdfd5e986e55d17', 'macosx_11_0_arm64', 'b1ae3173414b5fc5f538a726c4e48ea97edc0d2cdc11f103afee655c463fa742'),
    'x86_64': ('da/58/87ef68ac83f4c7690961bce288fd8e382bc5f1513860fc7f90a9c1c1c6bf', 'macosx_10_9_intel.macosx_10_9_x86_64', '9d2baaf867088508d4a3458e61eeb30e945c4ad8016025545f66c4b5aaef0a61'),
    'win32': ('2c/c6/fa760e12a2483469e2bf5058c5faff664acf66cadb4df2ad6205b016a73d', 'win_amd64', '02fa47c83703c37df6bfe4896aab339013f62bf02c5ebf2dce6da56af04ffc0a')
}

def executable(before_download=None):
    windows = sys.platform == 'win32'
    key = 'win32' if windows else platform.machine()
    prefix, tag, digest = PACKAGES[key]
    base = Path(os.environ['LOCALAPPDATA']) if windows else Path.home() / 'Library/Application Support'
    folder = base / 'RallyCut' / ('media-0.6.0-' + key)
    target = folder / ('ffmpeg.exe' if windows else 'ffmpeg')
    if target.is_file():
        return str(target)
    if before_download:
        before_download()
    folder.mkdir(parents=True, exist_ok=True)
    curl = str(Path(os.environ['SystemRoot']) / 'System32/curl.exe') if windows else '/usr/bin/curl'
    url = f'https://files.pythonhosted.org/packages/{prefix}/imageio_ffmpeg-0.6.0-py3-none-{tag}.whl'
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        archive = Path(tmp) / 'media.whl'
        subprocess.run([curl,'-q','--proto','=https','--proto-redir','=https','-fsSL','--retry','2','--max-time','150','-o',str(archive),url],check=True)
        if hashlib.sha256(archive.read_bytes()).hexdigest() != digest:
            raise ValueError('FFmpeg download did not pass integrity verification.')
        with zipfile.ZipFile(archive) as wheel:
            member, = [n for n in wheel.namelist() if n.startswith('imageio_ffmpeg/binaries/ffmpeg-')]
            stage = Path(tmp) / target.name
            stage.write_bytes(wheel.read(member))
            stage.chmod(0o700)
            stage.replace(target)
    return str(target)
