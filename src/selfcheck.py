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
        check_editor(project)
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

def check_editor(project):
    import app
    import json
    import threading
    from urllib.request import build_opener, ProxyHandler, Request
    from urllib.parse import urlsplit
    opened = threading.Event()
    address = []
    def launch(url):
        address.append(url)
        opened.set()
        return True
    previous = app.webbrowser.open
    app.webbrowser.open = launch
    project.update(restored=True)
    errors = []
    def serve():
        try:
            app.serve(project,True)
        except Exception as exc:
            errors.append(exc)
            opened.set()
    thread = threading.Thread(target=serve,daemon=True)
    try:
        thread.start()
        if not opened.wait(8):
            raise RuntimeError('Editor did not start')
        if errors:
            raise errors[0]
        url = address[0]
        client = build_opener(ProxyHandler({}))
        page = client.open(url,timeout=5).read()
        if not all(t in page for t in [b'function scoreCards',b'function ballControls',b'function winnerFeatures',
                                      b'function serveSequences',b'function inferScoreline',b'function reviewHits']):
            raise RuntimeError('Incomplete packaged editor')
        state = json.load(client.open(url+'state',timeout=5))
        if state['stage'] != 'ready':
            raise RuntimeError('Recording did not load')
        request = Request(url+'ball',data=b'[0,1]',headers={'Origin':'http://'+urlsplit(url).netloc})
        scan = json.load(client.open(request,timeout=15))
        if scan.get('frames') != 30 or 'court' not in scan or 'speeds' not in scan:
            raise RuntimeError('Court and ball scan failed: '+str(scan.get('error','unexpected frame count')))
        from serve_sequence import observe
        if observe({}, {}, 1) is not None or 'signals' not in scan:
            raise RuntimeError('Rally and serve analysis unavailable')
        request = Request(url+'close',data=b'{}',headers={'Origin':'http://'+urlsplit(url).netloc})
        client.open(request,timeout=5).close()
        thread.join(5)
        if thread.is_alive():
            raise RuntimeError('Session did not close')
    finally:
        app.webbrowser.open = previous
