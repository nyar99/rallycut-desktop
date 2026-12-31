"""Extract low-rate activity features without holding a match in memory."""
from pathlib import Path
from functools import lru_cache
import re, subprocess, sys, tempfile, shutil
import numpy as np

def find_ffmpeg():
    if getattr(sys, 'frozen', False):
        from media import executable
        return executable()
    bundled = Path(__file__).resolve().with_name('ffmpeg.exe')
    if sys.platform == 'win32' and bundled.is_file():
        return str(bundled)
    try:
        from imageio_ffmpeg import get_ffmpeg_exe
        return get_ffmpeg_exe()
    except (ImportError, RuntimeError):
        path = shutil.which('ffmpeg')
        if path:
            return path
        raise RuntimeError('FFmpeg is missing. Run the RallyCut launcher to finish setup.') from None

FF = find_ffmpeg()
RATE = 6
DEFAULT_TAIL = 3.5

def run(*args):
    proc = subprocess.run([FF, '-nostdin', '-hide_banner', '-loglevel', 'error', *map(str,args)],
                          capture_output=True)
    if proc.returncode:
        raise RuntimeError(proc.stderr.decode(errors='replace')[-1300:] or 'FFmpeg could not process this file.')

@lru_cache(maxsize=16)
def _metadata(path,size,modified):
    return subprocess.run([FF,'-hide_banner','-nostdin','-i',path],capture_output=True).stderr.decode(errors='replace')

def metadata(src):
    path = Path(src).resolve()
    stat = path.stat()
    return _metadata(str(path),stat.st_size,stat.st_mtime_ns)

def is_hlg(src):
    video = next((line for line in metadata(src).splitlines()
                  if 'Video: ' in line and 'attached pic' not in line), '')
    return 'arib-std-b67' in video and 'bt2020' in video

def info(src):
    meta = metadata(src)
    m = re.search(r'Duration: (\d+):(\d+):([\d.]+)',meta)
    if not m or 'Video: ' not in meta:
        raise ValueError('Could not read a video and its duration. Try a local MP4 or MOV file.')
    h,mi,s = map(float,m.groups())
    return h*3600+mi*60+s, 'Audio: ' in meta

def read_chunks(src, filters, chunk):
    with tempfile.TemporaryFile() as errors:
        with subprocess.Popen([FF,'-hide_banner','-nostdin','-loglevel','error','-i',str(src),*filters,'pipe:1'],
                              stdout=subprocess.PIPE,stderr=errors) as proc:
            try:
                while block := proc.stdout.read(chunk):
                    yield block
                if proc.wait():
                    errors.seek(0)
                    raise RuntimeError(errors.read().decode(errors='replace')[-1300:] or 'Decode failed.')
            finally:
                if proc.poll() is None: proc.kill()

def impacts(src, progress):
    # 10 ms windows. Compare energy in the middle and upper bands against
    # the local background, then require a sharp rising edge.
    bands = []
    win = np.hanning(160).astype('f')
    for buf in read_chunks(src,['-map','0:a:0','-af','aresample=16000:async=1:first_pts=0','-ac','1','-f','s16le'],320*2000):
        x = np.frombuffer(buf,dtype='<i2')
        x = x[:x.size//160*160].reshape(-1,160)
        if not len(x): continue
        spec = abs(np.fft.rfft(x*win))**2
        bands.append(np.stack([spec[:,3:19].sum(1),spec[:,19:64].sum(1)],axis=1))
        progress(len(bands)*20)
    if not bands: return np.array([]),np.array([])
    db = 10*np.log10(1+np.concatenate(bands)/1600)
    n = len(db)
    if n<40: return np.array([]),np.array([])
    # A lower quartile per half-second keeps a hit from setting its own threshold.
    floor = np.percentile(np.pad(db,((0,(-n)%50),(0,0)),mode='edge').reshape(-1,50,2),25,axis=1)
    floor = np.repeat(floor,50,axis=0)[:n]
    cumulative = np.vstack([np.zeros(2),np.cumsum(db,axis=0,dtype=float)])
    before = (cumulative[10:n-2]-cumulative[:n-12])/10
    contrast = db[12:] - (.6*before+.4*floor[12:])
    score = .6*contrast[:,0]+.4*contrast[:,1]
    score[(db[12:,0]<31)|(db[12:,1]<19)|(contrast.min(1)<3)] = 0
    # Nonmaximum suppression for echoes and closely spaced transients.
    idx = np.flatnonzero((score>7)&(score>=np.roll(score,1))&(score>np.roll(score,-1)))
    blocked = np.zeros(len(score),bool)
    selected = []
    for i in idx[np.argsort(-score[idx])]:
        if blocked[i]: continue
        selected.append(i)
        blocked[max(0,i-29):i+30] = True
    idx = np.array(sorted(selected),dtype=int)
    return (idx+12)/100,score[idx]

def motion(src, progress):
    args = ['-map','0:V:0','-vf',f'fps={RATE}:start_time=0,scale=192:108:flags=area,format=gray','-f','rawvideo']
    prev = None
    data = []
    for buf in read_chunks(src,args,192*108*RATE*8):
        frames = np.frombuffer(buf,np.uint8).reshape(-1,108,192)[:,10:106,16:176].astype(np.int16)
        dif = np.diff(frames,axis=0,prepend=frames[:1] if prev is None else prev)
        prev = frames[-1:]
        # Remove exposure changes. Reduce sensitivity to camera shifts and wind
        # by subtracting the typical change across the whole view.
        delta = abs(dif - np.median(dif,axis=(1,2),keepdims=True))
        threshold = np.maximum(13,3*np.median(delta,axis=(1,2),keepdims=True))
        activity = (delta>threshold).reshape(-1,12,8,20,8).sum((2,4)).reshape(len(frames),-1)
        strong = np.partition(activity,-8,axis=1)[:,-8:].sum(1)
        data.extend(np.maximum(0,strong - 8*np.median(activity,axis=1)))
        progress(len(data)/RATE)
    if not data: raise ValueError('No frames decoded.')
    return np.asarray(data,dtype=float)

def combine(ranges, duration, gap=0):
    out = []
    for a,b in sorted(ranges):
        a,b = max(0.,a),min(b,duration)
        if b<=a: continue
        if out and a-out[-1][1] <= gap+1e-6:
            out[-1][1] = max(b,out[-1][1])
        else: out.append([a,b])
    return [[round(float(a),3),round(float(b),3)] for a,b in out]

def suggest(dur, features, mode='both', sensitivity=1, lead=2.5, tail=DEFAULT_TAIL, gap=4, poses=None):
    times, strength, movement = features
    use_pose = mode in ('players','pose') and poses is not None
    selected = strength >= (14,10.5,8)[sensitivity]
    hits = times[selected]
    events = []
    if use_pose:
        from players import evidence
        action,seen,near_action=evidence(*poses,sensitivity)
    if mode not in ('motion','pose') and len(hits):
        # A short cluster can be a serve and a return. Include isolated, very
        # distinct sounds to protect aces and double faults.
        d = np.diff(hits)
        paired = (d>=.30)&(d<=2.75)
        accepted = np.r_[False,paired]|np.r_[paired,False]
        if use_pose:
            # Suppress moderate background sounds when the tracked players
            # are still. Keep loud isolated contacts and protect blind spots.
            idx = np.minimum((hits*RATE).astype(int),len(seen)-1)
            accepted &= ~seen[idx]|near_action[idx]
        accepted |= strength[selected] >= (27,20,15)[sensitivity]
        events.extend(hits[accepted])
    if mode!='sound':
        m = np.convolve(movement,[.2,.3,.3,.2],mode='full')[1:len(movement)+1]
        low,high = np.percentile(m,[30,94])
        use_audio = len(events)>0 and mode in ('both','players')
        ratio = ((.85,.62,.38) if use_audio else (.62,.38,.20))[sensitivity]
        limit = max((27,15,8)[sensitivity],low+ratio*(high-low))
        active = m>=limit
        sustained = np.convolve(active.astype(int),np.ones(6,dtype=int),'full')[2:len(active)+2]
        moving = sustained >= (4 if use_audio else 3)
        if use_pose:
            n = min(len(moving),len(seen))
            moving[:n] &= ~seen[:n]
            events.extend(np.flatnonzero(action)/RATE)
        events.extend(np.flatnonzero(moving)/RATE)
    if not events: return []
    # Bridge the spaces between strokes even with very short user handles.
    groups = combine([(float(t),float(t)+1/RATE) for t in events],dur,2.6)
    clips = combine([(a-lead,b+tail) for a,b in groups],dur,gap)
    if clips and clips[0][0] < gap: clips[0][0]=0
    if clips and dur-clips[-1][1] < gap: clips[-1][1]=dur
    return clips
