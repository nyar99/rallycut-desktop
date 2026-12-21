"""Exercise the actual model and complete video pipeline without using personal media."""
import platform
from contextlib import redirect_stdout
from io import StringIO
import tempfile
from pathlib import Path

def check():
    from detect import run, info, is_hlg, metadata
    from app import Project, export
    print('Checking RallyCut on', platform.system(), platform.machine())
    with tempfile.TemporaryDirectory(prefix='RallyCut check ') as folder:
        root = Path(folder)
        src = root/'Test match.mp4'
        # Synthetic HLG-tagged test pattern with stereo audio.
        run('-f','lavfi','-i','testsrc2=size=320x180:rate=24:duration=2',
            '-f','lavfi','-i','sine=frequency=440:duration=2','-ac','2',
            '-vf','setparams=color_primaries=bt2020:color_trc=arib-std-b67:colorspace=bt2020nc',
            '-c:v','libx264','-pix_fmt','yuv420p','-color_trc','arib-std-b67',
            '-colorspace','bt2020nc','-color_primaries','bt2020','-c:a','aac',src)
        project = Project(src, root)
        project.scan()
        if not is_hlg(src) or project.frames is None or len(project.frames)!=12:
            raise RuntimeError('Failed to decode the test video or run the pose model.')
        project.proxy()
        with redirect_stdout(StringIO()):
            out = export(src, [[0,.5],[1,1.75]], True, lambda *_:None)
        seconds, audio = info(out)
        if abs(seconds-1.25)>.12 or not audio or not Path(out).with_suffix('.csv').is_file():
            raise RuntimeError('The test export did not match the requested cuts.')
        for video in (out,root/'view.mp4'):
            if 'bt709' not in metadata(video) or is_hlg(video):
                raise RuntimeError('The HLG to SDR check failed.')
            run('-xerror','-i',video,'-map','0:v:0','-map','0:a:0','-f','null','-')
    print('Passed pose inference, SDR preview, MP4 joining, audio and cut list checks.')
