"""Three-frame moving-ball classifier. Pixels on a letterboxed 960x540 plane."""
import subprocess
from pathlib import Path
from math import hypot

import cv2 as cv
import numpy as np
from detect import FF, RATE

cv.setNumThreads(1)
with np.load(Path(__file__).with_name('ball_weights.npz')) as archive:
    WEIGHTS = [archive[f'arr_{i}'] for i in range(6)]

# Sparse square annulus around a candidate on the 960x540 review plane.
_RING_Y, _RING_X = np.mgrid[-15:16:3,-15:16:3]
_RING = np.maximum(abs(_RING_X),abs(_RING_Y))>=9
RING_X, RING_Y = _RING_X[_RING], _RING_Y[_RING]


def proposals(before, image, gray, after):
    change = cv.subtract(gray, cv.max(before, after))
    contrast = cv.subtract(gray, cv.blur(gray, (13,13)))
    yellow = cv.subtract(image[:,:,1], image[:,:,0])
    mask = (change > 7) & (contrast > 7) & ((gray > 100) | (yellow > 9))
    _, _, stats, _ = cv.connectedComponentsWithStats(mask.view('u1'), connectivity=8)
    items = []
    for x,y,w,h,area in stats[1:].tolist():
        if area < 2 or area > 145 or max(w,h)>19 or area < .25*w*h:
            continue
        patch = np.s_[y:y+h,x:x+w]
        signal = int(change[patch].max()) + int(contrast[patch].max())
        chroma = min(45, int(yellow[patch].max()))
        quality = signal + chroma + min(area,8)*3 - 3*max(0,max(w,h)-9)
        if quality >= 46:
            items.append((quality,x+w/2,y+h/2,w,h,area))
    return sorted(items,reverse=True)[:32]


def classify(frames, items):
    # The bundled weights were learned on another recording using 11x11 patches.
    mean,scale,w,b,v,c = WEIGHTS
    boxes = np.array(items, dtype='f')
    offsets = np.arange(-5,6)
    x = (boxes[:,1,None].astype(int)+offsets).clip(0,959)
    y = (boxes[:,2,None].astype(int)+offsets).clip(0,539)
    pixels = np.stack([frame[y[:,:,None],x[:,None,:]] for frame in frames],axis=1).astype('f')
    gray = pixels.mean(axis=-1)
    center = gray[:,1]
    color = pixels[:,1,:,:,1]-pixels[:,1,:,:,0]
    planes = np.stack([center-center.mean((1,2),keepdims=True),color,
                       center-gray[:,0],center-gray[:,2]],axis=1)
    pooled = planes[:,:,:10,:10].reshape(-1,4,5,2,5,2).mean((3,5))
    features = np.column_stack([pooled.reshape(len(items),-1),
                        planes[:,:,3:8,3:8].reshape(len(items),-1),
                        boxes[:,[0,2,3,4,5]],boxes[:,5]/(boxes[:,3]*boxes[:,4])])
    hidden = np.maximum(0,((features-mean)/scale).clip(-5,5)@w+b)
    scores = 1/(1+np.exp(-np.clip(hidden@v+c,-30,30)))
    # Motion outside the candidate patch helps distinguish an isolated ball
    # from a highlight attached to a moving player. Sample a sparse ring.
    keep = np.argsort(-scores.reshape(-1))[:8]
    keep = keep[scores.reshape(-1)[keep]>=.18]
    xx = (boxes[keep,1,None].astype(int)+RING_X).clip(0,959)
    yy = (boxes[keep,2,None].astype(int)+RING_Y).clip(0,539)
    diff = frames[0][yy,xx].astype('i2')-frames[2][yy,xx]
    clutter = (np.abs(diff).max(axis=2)>22).mean(axis=1)
    return sorted([(round(float(scores.flat[i]),5),items[i][1],items[i][2],round(float(c),3))
                   for i,c in zip(keep,clutter)],reverse=True)[:8]


def extract(src, clip):
    start,end = clip
    if not 0 < end-start <= 60:
        raise ValueError('Select a clip up to 60 seconds long.')
    vf = 'fps=30,scale=960:540:flags=area:force_original_aspect_ratio=decrease,pad=960:540:(ow-iw)/2:(oh-ih)/2,format=bgr24'
    cmd = [FF,'-nostdin','-loglevel','error','-threads','3','-ss',str(start),'-i',str(src),
           '-t',str(end-start),'-an','-filter_threads','1','-vf',vf,'-f','rawvideo','-']
    samples = []
    rows = [[]]
    stride = max(1,int((end-start)*30/9))
    prev = cur = gray = None
    with subprocess.Popen(cmd,stdout=subprocess.PIPE) as proc:
        try:
            i = 0
            while raw := proc.stdout.read(960*540*3):
                nxt = np.frombuffer(raw,'u1').reshape(540,960,3)
                next_gray = cv.cvtColor(nxt,cv.COLOR_BGR2GRAY)
                if i%stride==0 and len(samples)<9:
                    samples.append(next_gray)
                if prev is not None:
                    items = proposals(before,cur,gray,next_gray)
                    rows.append(classify((prev,cur,nxt),items) if items else [])
                prev,cur,before,gray = cur,nxt,gray,next_gray
                i += 1
            if proc.wait() or not samples:
                raise ValueError('Unable to decode clip.')
        finally:
            if proc.poll() is None:
                proc.kill()
    return np.median(samples,axis=0).astype('u1'),rows+[[]]


def pose_risks(rows, tracks, start):
    """Score proximity to each player and their possible racquet reach.

    Pose frames represent the middle of a 1/RATE interval. Interpolate only
    between adjacent reliable samples, with no carry across tracking gaps.
    """
    risks = [{} for _ in rows]
    if tracks is None or not len(tracks):
        return risks
    points = [(f,p[1],p[2]) for f,row in enumerate(rows) for p in row]
    if not points:
        return risks
    frames,x,y = np.asarray(points).T
    at = (start+(frames+.5)/30)*RATE-.5
    lo = np.floor(at).astype(int)
    alpha = at-lo
    for side in range(2):
        a,b = (tracks[k.clip(0,len(tracks)-1),side] for k in (lo,lo+1))
        nearest = np.where((alpha<.5)[:,None],a,b)
        both = (a[:,4]>=.32)&(b[:,4]>=.32)
        pose = np.where(both[:,None],a+(b-a)*alpha[:,None],nearest)
        cx,cy,w,h = pose[:,:4].T*1.5
        valid = (pose[:,4]>=.32)&(h>12)&(w>4)&(at>=-.5)&(at<len(tracks)-.5)
        # The torso is more suspect than the margins of the detection box.
        dx,dy = abs(x-cx),abs(y-cy)
        risk = np.where((dx<.55*w)&(dy<.53*h),.68,0.)
        risk[(dx<np.minimum(.40*w,.21*h))&(dy<.42*h)] = 1.
        for wrist in (9,10):
            offset = 5+3*wrist
            wx,wy,confidence = pose[:,offset:offset+3].T
            distance = np.hypot(x-1.5*wx,y-1.5*wy)
            reach = (confidence>.32)&(distance<.43*h)
            risk = np.maximum(risk,np.where(reach,.82,0.))
        for idx in np.flatnonzero(valid & (risk>0)):
            f,u,v = points[idx]
            risks[f].setdefault((u,v),[0.,0.])[side] = float(risk[idx])
    return risks


def link(rows, court, tracks=None, start=0.):
    """Propose velocity-consistent tracks, then select a disjoint sequence."""
    # At the far end reject spectators outside the alleys and surrounding space.
    if court:
        far,near = court['lines'][:2]
        def playable(x,y):
            fy = (far[0][1]+far[1][1])/2
            ny = (near[0][1]+near[1][1])/2
            r = max(0.,min(1.,(y-fy)/(ny-fy)+.40))
            lo,hi = [a[0]*(1-r)+b[0]*r for a,b in zip(far,near)]
            return lo-.24*(hi-lo)<=x<=hi+.24*(hi-lo)
        rows = [[p for p in row if playable(p[1],p[2])] for row in rows]
    # The optional fourth value is the fraction of nearby moving pixels.
    motion = [{(p[1],p[2]):p[3] if len(p)>3 else .20 for p in row[:5]} for row in rows]
    rows = [[p[:3] for p in row[:5]] for row in rows]
    risks = pose_risks(rows,tracks,start)
    clear = (0.,0.)
    # Dynamic programming over time. Pay a cost per flight to discourage
    # isolated detections. Never insert simulated points during an occlusion.
    dp=[0.]*(len(rows)+1)
    chosen=[None]*len(dp)
    for f,items in enumerate(rows):
        if dp[f]>dp[f+1]:
            dp[f+1]=dp[f]
            chosen[f+1]=None
        for p,x,y in items:
            for j in range(f+1,min(f+4,len(rows))):
                for q,u,v in rows[j]:
                    dx,dy=(u-x)/(j-f),(v-y)/(j-f)
                    if not 1.0<hypot(dx,dy)<49:
                        continue
                    path=[[f,x,y],[j,u,v]]
                    score=p+q
                    cost=0.
                    clutter=motion[f][x,y]+motion[j][u,v]
                    near_sum,far_sum=risks[f].get((x,y),clear)
                    a,b=risks[j].get((u,v),clear)
                    near_sum+=a
                    far_sum+=b
                    for k in range(j+1,min(f+105,len(rows))):
                        t,a,b=path[-1]
                        dt=k-t
                        if dt>4:
                            break
                        best=None
                        for r,m,n in rows[k]:
                            err=hypot(m-a-dx*dt,n-b-dy*dt)
                            if err>2.6+.15*hypot(dx,dy)+1.05*(dt-1):
                                continue
                            candidate=(r-.13*err,r,m,n,err)
                            if best is None or candidate>best:
                                best=candidate
                        if best is None:
                            continue
                        _,r,m,n,err=best
                        dx=.28*dx+.72*(m-a)/dt
                        dy=.28*dy+.72*(n-b)/dt
                        path.append([k,m,n])
                        score+=r
                        near_risk,far_risk=risks[k].get((m,n),clear)
                        near_sum+=near_risk
                        far_sum+=far_risk
                        clutter+=motion[k][m,n]
                        cost+=.07*err+.16*(dt-1)
                        size=len(path)
                        if size<5 or size<.55*(k-f+1) or score/size<(.70 if size>=8 else .78):
                            continue
                        if hypot(m-x,n-y)<(15 if court and y<far[0][1] else 24):
                            continue
                        # Player details can score highly but usually drift slowly.
                        speed=hypot(m-x,n-y)/(k-f)
                        total=dp[f]+score-cost-3.2+size*min(.25,.14*(speed-4))
                        # A ball can pass through a player box at impact. Only
                        # penalize sustained overlap with the same player,
                        # especially slow tracks moving with clothing or a wrist.
                        overlap=max(near_sum,far_sum)/size
                        activity=clutter/size
                        penalty=max(0.,overlap-.35)*max(.4,1.9-.19*speed)
                        # Retain isolated candidates even when seen against
                        # a player. Crowded patches alone are weaker evidence.
                        penalty*=min(1.3,activity*6)
                        penalty+=max(0.,activity-.25)*1.7
                        total-=size*penalty
                        if total>dp[k+1]:
                            dp[k+1]=total
                            chosen[k+1]=path.copy()
    result=[]
    i=len(rows)
    while i:
        if chosen[i]:
            result.append(chosen[i])
            i=chosen[i][0][0]
        else:
            i-=1
    return result[::-1]


def analyze(gray,rows,clip,tracks=None):
    import court
    layout=court.fit(gray)
    paths=link(rows,layout,tracks,clip[0])
    return dict(paths=paths,contacts=[],origin=clip[0],court=layout,
                frames=len(rows),observed=sum(map(len,paths)),version=1,poseFilter=tracks is not None)


def analyze_hits(ball,tracks,impacts,candidates,duration=None):
    from launch_fit import supplement
    from strokes import classify
    from contacts import detect_hits
    from refine_ball import extend
    from shot_speed import estimate
    paths,layout,start = ball['paths'],ball['court'],ball['origin']
    anchors = estimate(paths,layout,tracks,start,impacts)
    refined = extend(paths,candidates)
    hits = detect_hits(refined,tracks,start,ball['frames'],impacts,anchors)
    speeds = estimate(refined,layout,tracks,start,impacts,hits)
    # Retain a supported original fit if the second pass added clutter.
    for shot in anchors:
        if any(abs(h['frame']-shot['hit'])<=3 and h['end']==shot['end'] for h in hits):
            if not any(s['hit']<=shot['bounce'] and shot['hit']<=s['bounce'] for s in speeds):
                speeds.append(shot)
    speeds.sort(key=lambda s:s['hit'])
    for shot in speeds:
        match=min(hits,key=lambda h:abs(h['frame']-shot['hit']))
        match['frame']=shot['hit']
    observed=sum(map(len,refined))
    ball.update(paths=refined,hits=hits,speeds=speeds,refined=observed-ball['observed'],
                observed=observed)
    supplement(ball,tracks)
    classify(ball,tracks)
    from ending_model import score_signals
    ball['signals'] = score_signals(ball,tracks,duration if duration is not None else ball['frames']/30)
    return ball


def scan(src,clip,tracks=None,impacts=None):
    from refine_ball import collect
    gray,rows=extract(src,clip)
    ball = analyze(gray,rows,clip,tracks)
    events=[]
    if impacts is not None:
        events=[(t-clip[0])*30 for t in impacts[0] if clip[0]<=t<clip[1]]
    if not events and tracks is not None:
        from contacts import detect_hits
        visual = detect_hits(ball['paths'],tracks,clip[0],ball['frames'],None)
        events=[h['frame'] for h in visual]
    candidates=collect(src,clip,ball['paths'],ball['frames'],events)
    if ball.get('court'):
        from rally_end import rescan
        ball['endPaths'] = rescan(src,clip,ball,tracks)
    return analyze_hits(ball,tracks,impacts,candidates,clip[1]-clip[0])
