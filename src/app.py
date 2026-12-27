"""A single-file, private loopback editing session."""
import argparse, csv, json, mimetypes, re, secrets, subprocess, sys
import tempfile, threading, webbrowser
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from socketserver import TCPServer
from pathlib import Path
import numpy as np
from detect import run, info, impacts, motion, combine, suggest, RATE, is_hlg
import players, pose_archive, scoreboard
from pointplay import suggest_points

def choose(prompt="Choose a match, .rallyedit project or Resume.rallycut"):
    if sys.platform == 'darwin':
        script = '''
        try
            set picked to choose file with prompt "RallyCut — %s"
            return POSIX path of picked
        on error number -128
            return ""
        end try
        '''
        script = script % prompt
        return subprocess.check_output(['/usr/bin/osascript','-e',script]).decode('utf-8').removesuffix('\n')
    if sys.platform != 'win32':
        raise SystemExit('Pass a video path or a Resume.rallycut file on the command line.')
    # Windows' own file picker. Return the full Unicode path through stdout.
    ps = """
    Add-Type -AssemblyName System.Windows.Forms
    $pick = New-Object System.Windows.Forms.OpenFileDialog
    $pick.Title = 'RallyCut | Choose a match'
    $pick.Filter = 'Video files|*.mp4;*.mov;*.mkv;*.avi;*.m4v;*.webm;*.mts;*.m2ts;*.rallyedit;*.rallycut|All files|*.*'
    [Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
    if ($pick.ShowDialog() -eq 'OK') { [Console]::Write($pick.FileName) }
    """
    return subprocess.check_output(['powershell.exe','-NoProfile','-STA','-Command',ps]).decode('utf-8-sig')

def validate(raw, duration):
    if not isinstance(raw,list) or not 1<=len(raw)<=10000: raise ValueError('Keep at least one section.')
    for a,b in raw:
        if not (0<=a<b<=duration+.001 and b-a>=.05): raise ValueError('Invalid clip boundaries.')
    return combine(raw,duration)

def picture_args(src,geometry):
    if not is_hlg(src):
        return ['-vf',geometry]
    # Linearize BT.2020 HLG, compress highlights, then encode Rec.709 SDR.
    # Use the same transform for the compatibility preview and final export.
    vf = (geometry+',zscale=t=linear:npl=630,format=gbrpf32le,zscale=p=bt709,'
          'tonemap=tonemap=reinhard:param=0.35:desat=1.5:peak=1.59,'
          'zscale=t=bt709:m=bt709:r=limited:dither=ordered,format=yuv420p')
    return ['-vf',vf,'-color_primaries','bt709','-colorspace','bt709',
            '-color_trc','bt709','-color_range','tv']

def encode_section(src, a, b, audio, path, card=None, final=None, speed_filter=None):
    picture=picture_args(src,'pad=ceil(iw/2)*2:ceil(ih/2)*2')
    if card is not None:
        picture[1]+=','+scoreboard.overlay(card,final,b-a)
    if speed_filter:
        picture[1]+=','+speed_filter
    args = ['-ss',a,'-i',src,'-t',round(b-a,3),'-map','0:V:0',
            *picture,'-c:v','libx264','-crf','18',
            '-preset','veryfast','-pix_fmt','yuv420p','-threads','6']
    if audio:
        args += ['-map','0:a:0','-af',f'aresample=48000:async=1:first_pts=0,afade=t=in:d=0.012,afade=t=out:st={max(0,b-a-.018):.4f}:d=0.018',
                 '-ac','2','-c:a','pcm_s16le']
    run(*args,'-map_metadata','-1','-n',path)

def join_sections(listing, merged, clips, audio):
    # Keep the original H.264 frames, and align PCM at clip boundaries before
    # a single AAC encode. Do not carry phone location tags into the export.
    audio_args = ['-map','0:a:0','-af','aresample=48000:async=1:min_hard_comp=0.002:first_pts=0',
                  '-c:a','aac','-b:a','192k'] if audio else ['-an']
    run('-xerror','-f','concat','-safe','1','-i',listing,'-map','0:v:0','-c:v','copy',
        *audio_args,'-map_metadata','-1','-movflags','+faststart','-n',merged)
    length, has_sound = info(merged)
    if abs(length-sum(b-a for a,b in clips))>max(.5,.09*len(clips)) or has_sound!=audio:
        raise RuntimeError('Output duration or audio did not match the edit.')

def write_table(table, clips):
    with table.open('x',newline='') as out:
        writer = csv.writer(out)
        writer.writerow(['section','source_start_seconds','source_end_seconds','duration_seconds'])
        for i,(a,b) in enumerate(clips): writer.writerow([i+1,a,b,round(b-a,3)])

def export(src, clips, audio, progress, previous=None, cards=None, speeds=None):
    scoreboard.validate_speeds(speeds,clips)
    if cards is not None:scoreboard.validate_cards(cards,len(clips)+1)
    stamp = datetime.now().strftime('%Y%m%d-%H%M%S-%f')
    target = src.parent / (src.stem[:85]+' - RallyCut '+stamp+'.mp4')
    tmp = src.parent / ('rally-'+secrets.token_hex(6))
    tmp.mkdir()
    # Save the complete plan BEFORE the first encode and mark each finished
    # section by atomic rename. An interrupted process leaves a resumable job.
    plan = tmp/'Resume.rallycut'
    stat = src.stat()
    plan.write_text(json.dumps(dict(source=src.name,size=stat.st_size,modified=stat.st_mtime_ns,
                                    hlg_to_sdr=is_hlg(src),
                                    clips=clips,cards=cards,speeds=speeds)),encoding='utf-8')
    print('If interrupted, open this file in RallyCut to resume:',plan)
    listing = tmp/'join.txt'
    parts = [tmp/f'part{i:05}.mkv' for i in range(len(clips))]
    listing.write_text(''.join(f"file '{part.name}'\n" for part in parts),encoding='ascii')
    table = tmp/'cuts.csv'
    write_table(table,clips)
    try:
        for i,((a,b),part) in enumerate(zip(clips,parts)):
            old = previous/part.name if previous else None
            if old and old.is_file() and not old.is_symlink():
                try:
                    length,has_audio = info(old)
                    if abs(length-(b-a))<.12 and has_audio==audio:
                        part.hardlink_to(old)
                        progress(f'Reused section {i+1} of {len(clips)}',int(95*i/len(clips)))
                        continue
                except (OSError,ValueError):
                    pass
            progress(f'Encoding section {i+1} of {len(clips)}',int(95*i/len(clips)))
            pending = tmp/'encoding.mkv'
            options = {}
            if cards:
                options['card'] = cards[i]
                if i==len(clips)-1:
                    options['final'] = cards[-1]
            if speeds and speeds['rows'][i]:
                options['speed_filter'] = scoreboard.speed_overlay(speeds['rows'][i],speeds['unit'])
            encode_section(src,a,b,audio,pending,**options)
            pending.rename(part)
        progress('Joining sections into one MP4',96)
        merged = tmp/'match.mp4'
        join_sections(listing,merged,clips,audio)
        merged.rename(target)
        table.rename(target.with_suffix('.csv'))
    except Exception as ex:
        raise RuntimeError(f'{ex} Finished sections saved. Open {plan} in RallyCut to resume.') from ex
    # Clean up only files generated by this successful attempt.
    try:
        for part in parts: part.unlink()
        listing.unlink()
        plan.unlink()
        tmp.rmdir()
    except OSError as ex: print('Saved successfully. Leftover working files:',ex)
    return str(target)

def resume(plan):
    data=json.loads(plan.read_text(encoding='utf-8'))
    folder=plan.parent
    name=data['source']
    if Path(name).name!=name or (sys.platform=='win32' and ':' in name) or not folder.name.startswith('rally-'):
        raise ValueError('Invalid RallyCut recovery file.')
    src=folder.parent/name
    stat=src.stat()
    if (stat.st_size,stat.st_mtime_ns)!=(data['size'],data['modified']):
        raise ValueError('The original recording has changed.')
    duration,audio=info(src)
    clips=validate(data['clips'],duration)
    if clips!=data['clips']: raise ValueError('The cut list has changed.')
    # Never mix an older HLG intermediate with tone-mapped sections.
    reuse = folder if data.get('hlg_to_sdr',False)==is_hlg(src) else None
    return export(src,clips,audio,lambda msg,p:print(f'{p}%  {msg}'),reuse,cards=data.get('cards'),speeds=data.get('speeds'))

class Project:
    def __init__(self,src,cache):
        self.src,self.cache = src,cache
        self.dur,self.audio = info(src)
        self.state = dict(canScanBall=True,name=src.name,duration=self.dur,audio=self.audio,stage='scan',message='Starting',percent=0)
        self.lock = threading.Lock()
        self.shot_impacts = None
        self.features = None
        self.frames = self.tracks = self.poses = None
        self.net = None
        self.skip = threading.Event()
        self.analysis_lock = threading.Lock()

    def update(self,**kw):
        with self.lock: self.state.update(kw)

    def job(self,action):
        try: action()
        except Exception as ex:
            print('Error:',ex)
            self.update(stage='error' if self.features is None else 'ready',message=str(ex),percent=0,failed=True)

    def scan(self):
        t,s = np.array([]),np.array([])
        if self.audio:
            self.update(message='Listening for impacts')
            t,s = impacts(self.src,lambda sec:self.update(percent=min(20,int(20*sec/self.dur))))
        start = 20 if self.audio else 0
        self.update(message='Measuring movement')
        m = motion(self.src,lambda sec:self.update(percent=min(30,start+int((30-start)*sec/self.dur))))
        self.update(message='Tracking both players and estimating poses',tracking=True)
        try:
            self.frames = players.scan(self.src,lambda sec:self.update(percent=min(99,30+int(70*sec/self.dur))),self.skip)
            if self.frames:
                self.assign(players.DEFAULT_NET)
            else:
                self.update(poseNote='Player tracking skipped. Using basic detection.')
        except Exception as ex:
            print('Pose tracking unavailable:',ex)
            self.frames = self.tracks = self.poses = None
            self.update(poseNote='Tracking unavailable. Using basic detection.')
        self.features = t,s,m
        serve_reviews = []
        if self.poses is not None:
            mode = 'points'
            initial = suggest_points(self.tracks,t,s,self.dur,serve_reviews=serve_reviews)
        else:
            mode = 'both' if self.audio else 'motion'
            initial = suggest(self.dur,self.features,mode)
        self.update(stage='ready',tracking=False,message='',percent=100,initial=initial,serveReviews=serve_reviews,mode=mode,rate=RATE)

    def assign(self,net):
        if net==self.net: return
        tracks = players.track(self.frames,net)
        quality,scores = players.signals(tracks)
        coverage = (tracks[:,:,4]>0).mean(axis=0)
        usable = quality.any(1).mean()>=.10
        self.tracks, self.net = tracks,net
        self.poses = (quality,scores) if usable else None
        note = '' if usable else 'Too few reliable poses. Using basic detection.'
        self.update(net=net,coverage=[round(float(c)*100) for c in coverage],poseNote=note)

    def load_poses(self, data):
        if data.get('source') != self.src.name or not abs(data['duration']-self.dur) <= .01:
            raise ValueError('Choose a project for the same recording.')
        with self.analysis_lock:
            if self.tracks is not None:
                raise ValueError('This project already has pose tracks.')
            tracks, net = pose_archive.decode(data['poses'], self.dur)
            coverage = (tracks[:,:,4]>0).mean(axis=0)
            self.tracks, self.net = tracks, net
            self.update(net=net, coverage=[round(float(c)*100) for c in coverage])

    def proxy(self):
        run('-i',self.src,'-map','0:V:0','-map','0:a:0?',
            *picture_args(self.src,"scale='min(960,iw)':-2:force_divisible_by=2:force_original_aspect_ratio=decrease"),
            '-pix_fmt','yuv420p','-c:v','libx264','-preset','veryfast','-threads','6','-crf',24,'-c:a','aac','-movflags','+faststart',self.cache/'view.mp4')
        self.update(stage='ready',proxy=True,message='Preview ready. Export uses the original.',percent=100)

    def write(self,clips,cards=None,speeds=None):
        path = export(self.src,clips,self.audio,lambda msg,p:self.update(message=msg,percent=p),cards=cards,speeds=speeds)
        self.update(stage='ready',message='Saved MP4 and cut list beside the source file. '+path,percent=100)
        print('Saved',path)

def serve(p, launch, html=None):
    key = '/'+secrets.token_urlsafe(20)+'/'
    if html is None:
        root = Path(__file__).parent
        html = (root/'editor.html').read_bytes()
        for token, name in [(b'/* SCORELINE */', 'scoreline.js'), (b'/* WINNER_MODEL */', 'winner.js'), (b'/* SCORE_UI */', 'score_ui.js'),
                            (b'/* BALL_UI */', 'ball_ui.js')]:
            html = html.replace(token, (root/name).read_bytes())
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*a): pass
        def reply(self,obj):
            data = json.dumps(obj).encode()
            self.send_response(200)
            self.send_header('Content-Type','application/json')
            self.send_header('Cache-Control','no-store')
            self.send_header('Content-Length',str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        def route(self):
            return self.path[len(key):] if self.path.startswith(key) and self.headers.get('Host')==host else None
        def do_POST(self):
            route = self.route()
            if not route or self.headers.get('Origin')!='http://'+host: return self.send_error(403)
            try:
                size = int(self.headers.get('Content-Length',0))
                limit = int(p.dur*RATE*640)+65536 if route=='load-poses' else 1000000
                if not 0<size<=limit: raise ValueError('Invalid request.')
                data = json.loads(self.rfile.read(size))
                if route=='close':
                    if p.state['stage']!='ready' and p.state['stage']!='error': raise ValueError('Please wait for processing to finish.')
                    self.reply({})
                    return threading.Thread(target=server.shutdown,daemon=True).start()
                if route=='skip':
                    p.skip.set()
                    return self.reply({})
                if route=='load-poses':
                    if not p.state.get('restored') or p.state['stage']!='ready':
                        raise ValueError('Open a saved project first.')
                    p.load_poses(data)
                    return self.reply(dict(net=p.net,coverage=p.state['coverage'],restored=True))
                if route=='ball':
                    if p.state['stage']!='ready':
                        raise ValueError('Wait until the editor is ready.')
                    clip = validate([data],p.dur)[0]
                    with p.analysis_lock:
                        from ball_tracker import scan
                        if p.audio and p.tracks is not None and p.shot_impacts is None:
                            try:
                                p.shot_impacts = (p.features[:2] if p.features is not None
                                                  else impacts(p.src,lambda _:None))
                            except RuntimeError:
                                p.shot_impacts = (np.array([]),np.array([]))
                        result = scan(p.src,clip,p.tracks,p.shot_impacts)
                    return self.reply(result)
                if route=='finish':
                    if p.tracks is None or not isinstance(data,list) or len(data)>10000:
                        raise ValueError('Missing tracks or invalid clip list.')
                    with p.analysis_lock:
                        rows = []
                        for start,end in data:
                            if not 0 <= start < end <= p.dur+.001:
                                raise ValueError('Invalid finish time.')
                            rows.append(pose_archive.finish(p.tracks,p.net,start,end))
                        return self.reply(dict(rows=rows, net=p.net))
                if route=='suggest':
                    if p.features is None: raise ValueError('Open the original video to run detection.')
                    mode,i,a,b,g,net = data
                    if mode not in ['points','both','sound','motion','players','pose'] or i not in (0,1,2) or not all(0<=v<=60 for v in [a,b,g]) or not 20<=net<=80: raise ValueError('Invalid settings.')
                    with p.analysis_lock:
                        if p.frames: p.assign(net)
                        serve_reviews = []
                        if mode=='points':
                            if p.poses is None:
                                raise ValueError('Point play needs clearer player tracking. Check the net position or choose a different mode.')
                            clips = suggest_points(p.tracks,p.features[0],p.features[1],p.dur,i,a,b,g,serve_reviews=serve_reviews)
                        else:
                            clips = suggest(p.dur,p.features,mode,i,a,b,g,poses=p.poses)
                        return self.reply(dict(clips=clips,serveReviews=serve_reviews,coverage=p.state.get('coverage'),poseNote=p.state.get('poseNote'),net=p.net))
                if route=='export':
                    if isinstance(data,dict):
                        raw=data.get('clips')
                        clips=validate(raw,p.dur)
                        if clips!=raw:raise ValueError('Scoreboard needs one interval per clip.')
                        cards=data.get('cards')
                        if cards is not None:
                            scoreboard.validate_cards(cards,len(clips)+1)
                        speeds=scoreboard.validate_speeds(data.get('speeds'),clips)
                    else:
                        clips=validate(data,p.dur)
                        cards=speeds=None
                    action = lambda:p.write(clips,cards,speeds)
                elif route=='proxy': action = p.proxy
                else: return self.send_error(404)
                with p.lock:
                    if p.state['stage']!='ready': raise ValueError('Already processing.')
                    p.state.update(stage=route,message='Preparing files',percent=0,failed=False)
                threading.Thread(target=p.job,args=(action,),daemon=(route!='export')).start()
                self.reply({})
            except Exception as ex: self.reply({'error':str(ex)})
        def do_HEAD(self):
            if self.route() not in ('source','preview'):
                return self.send_error(404)
            self.do_GET()
        def do_GET(self):
            route = self.route()
            if route=='':
                self.send_response(200)
                self.send_header('Content-Type','text/html; charset=utf-8')
                self.send_header('Referrer-Policy','no-referrer')
                self.send_header('X-Frame-Options','DENY')
                self.send_header('Content-Length',str(len(html)))
                self.end_headers()
                self.wfile.write(html)
            elif route=='poses' and p.tracks is not None:
                with p.analysis_lock:
                    record = pose_archive.encode(p.tracks,p.net)
                self.reply(record)
            elif route=='state':
                with p.lock: state = p.state.copy()
                self.reply(state)
            elif route and re.fullmatch(r'tracks/[0-9]{1,6}',route) and p.tracks is not None:
                # Only transfer the minute being viewed. Coordinates are in
                # tenths of a pixel. Scores use a separate percentage scale.
                start = int(route.split('/')[1])*60*RATE
                part = p.tracks[start:start+60*RATE].copy()
                part[:,:,:4] *= 10
                part[:,:,4] *= 100
                part[:,:,5::3] *= 10
                part[:,:,6::3] *= 10
                part[:,:,7::3] *= 100
                self.reply(np.rint(part).astype(int).tolist())
            elif route in ['source','preview']:
                path = p.src if route=='source' else p.cache/'view.mp4'
                if not path.is_file(): return self.send_error(404)
                size = path.stat().st_size
                first,last = 0,size-1
                rng = re.fullmatch(r'bytes=(\d+)-(\d*)',self.headers.get('Range',''))
                if rng:
                    first=int(rng[1])
                    if rng[2]: last=min(last,int(rng[2]))
                    if first>last: return self.send_error(416)
                self.send_response(206 if rng else 200)
                if rng: self.send_header('Content-Range',f'bytes {first}-{last}/{size}')
                self.send_header('Accept-Ranges','bytes')
                self.send_header('Content-Length',str(last-first+1))
                self.send_header('Content-Type',mimetypes.guess_type(str(path))[0] or 'video/mp4')
                self.end_headers()
                if self.command == 'HEAD': return
                try:
                    with path.open('rb') as f:
                        f.seek(first)
                        while first<=last:
                            buf=f.read(min(256*1024,last-first+1))
                            if not buf: break
                            self.wfile.write(buf)
                            first+=len(buf)
                except (ConnectionError,OSError): pass
            else: self.send_error(404)
    class LocalServer(ThreadingHTTPServer):
        def server_bind(self):
            # A loopback-only endpoint has no need for the system's reverse DNS lookup.
            TCPServer.server_bind(self)
            self.server_name, self.server_port = self.server_address[:2]

    with LocalServer(('127.0.0.1',0),Handler) as server:
        host = '127.0.0.1:'+str(server.server_port)
        url = 'http://'+host+key
        print('Keep this window open while editing. Open',url)
        if not p.state.get('restored'):
            threading.Thread(target=p.job,args=(p.scan,),daemon=True).start()
        if launch and not webbrowser.open(url):
            raise RuntimeError('Could not open the editor. Set a default browser and try again.')
        server.serve_forever()

def restore_edit(plan, src, cache):
    data = json.loads(plan.read_text(encoding='utf-8'))
    project = Project(src, cache)
    if data.get('version') != 1 or data['source'] != src.name or abs(data['duration']-project.dur) > .01:
        raise ValueError('Choose the original match used to save this project.')
    clips = validate(data['clips'], project.dur) if data['clips'] != [] else []
    indices = data.get('accepted', [])
    current = data.get('current', 0)
    position = data.get('position', 0)
    if (any(type(i) != int or not 0 <= i < len(clips) for i in indices)
            or type(current) != int or not -1 <= current < len(clips)
            or not 0 <= position <= project.dur + .01):
        raise ValueError('Invalid review position.')
    baseline = data.get('baseline', clips)
    baseline = validate(baseline, project.dur) if baseline else []
    extensions = data.get('extensions', [])
    seen = set()
    for i, (start, end) in extensions:
        if (type(i) is not int or not 0 <= i < len(clips) or i in seen
                or type(start) not in (int, float) or type(end) not in (int, float)
                or not clips[i][0]-.001 <= start < end <= clips[i][1]+.001):
            raise ValueError('Invalid extension record.')
        seen.add(i)
    winners = data.get('winners', [''] * len(clips))
    vision = data.get('vision', [None] * len(clips))
    rules = data.get('rules', {'anchors': [], 'two': True})
    if (not isinstance(winners, list) or len(winners) != len(clips)
            or any(not isinstance(w, str) or len(w) > 30 or
                   (w and (i not in indices or (w != '-' and set(w) - {'A', 'B'})))
                   for i, w in enumerate(winners))
            or not isinstance(vision, list) or len(vision) != len(clips)
            or not isinstance(rules, dict) or not isinstance(rules.get('anchors'), list)
            or len(rules['anchors']) > 3 or any(type(t) not in (float, int) or not 0 <= t <= project.dur
                                                for t in rules['anchors'])):
        raise ValueError('Invalid scoring data.')
    # Preserve research metadata without enabling the separate comparison service.
    project.update(winners=winners, vision=vision, rules=rules, archivedBlind=data.get('blind'))
    if data.get('poses') is not None:
        project.load_poses(data)
        from strokes import refresh_overlay
        from ending_model import score_signals
        for row, (a,b) in zip(vision,clips):
            if isinstance(row, dict):
                ball = row.get('ball')
                refresh_overlay(ball, project.tracks)
                if isinstance(ball, dict) and ball.get('court') and 'origin' in ball:
                    ball['signals'] = score_signals(ball, project.tracks, b-a)
    project.update(stage='ready', baseline=baseline, extensions=extensions, restored=True, initial=clips, accepted=indices,
                   current=current, position=position, mode='motion', rate=RATE,
                   message='', percent=100)
    return project

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('video',nargs='?')
    parser.add_argument('--no-browser',action='store_true')
    parser.add_argument('--check',action='store_true',help='Run a local tracking and export test, then exit.')
    opt=parser.parse_args()
    if opt.check:
        from selfcheck import check
        check()
        return
    file=opt.video or choose()
    if file and Path(file).suffix.lower()=='.rallycut':
        print('Saved',resume(Path(file).resolve()))
        return
    elif file:
        with tempfile.TemporaryDirectory(prefix='rally-preview-') as folder:
            path = Path(file).resolve()
            if path.suffix.lower() == '.rallyedit':
                original = choose("Select the original video for this project")
                if not original: return
                project = restore_edit(path, Path(original).resolve(), Path(folder))
            else:
                project = Project(path, Path(folder))
            try: serve(project,not opt.no_browser)
            except KeyboardInterrupt: pass

if __name__=='__main__':
    main()
