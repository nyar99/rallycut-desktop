"""Independent 1080p search for the last flight, in 30 Hz clip coordinates."""
import subprocess
import numpy as np
import cv2 as cv
from detect import FF, RATE
from court import ground, BASE, HALF_WIDTH


def candidates(before, frame, after):
    delta = cv.subtract(frame, cv.max(before, after))
    high = cv.subtract(frame, cv.blur(frame, (19,19)))
    mask = cv.bitwise_and(cv.min(delta, high), cv.threshold(frame, 75, 255, cv.THRESH_BINARY)[1])
    blobs, _ = cv.findContours(cv.threshold(mask, 6, 255, cv.THRESH_BINARY)[1],
                               cv.RETR_EXTERNAL, cv.CHAIN_APPROX_SIMPLE)
    items = []
    for blob in blobs:
        x,y,w,h = cv.boundingRect(blob)
        if not 5 <= w*h <= 700 or max(w,h)>40 or min(w,h)<2:
            continue
        patch = mask[y:y+h,x:x+w]
        area = cv.countNonZero(cv.threshold(patch,6,255,cv.THRESH_BINARY)[1])
        if area < .25*w*h or area < 4:
            continue
        strength = int(patch.max()) + min(area,24)*.75
        if strength >= 19:
            items.append((strength,(x+w/2)/2,(y+h/2)/2))
    return [(min(.995,.56+s/112),x,y) for s,x,y in sorted(items,reverse=True)[:12]]


def rescan(src, clip, ball, tracks, *, video_end=None, tail=.8, mask_top=0):
    from ball_tracker import link
    a,b = clip
    length = min(3., b-a)
    start = max(0., (b if video_end is None else video_end)-length)
    vf = ('fps=30,scale=1920:1080:force_original_aspect_ratio=decrease:flags=area,'
          'pad=1920:1080:(ow-iw)/2:(oh-ih)/2,format=gray')
    cmd = [FF,'-nostdin','-loglevel','error','-threads','3','-ss',str(start),'-i',str(src),
           '-t',str(length+tail),'-an','-filter_threads','1','-vf',vf,'-f','rawvideo','-']
    rows = [[]]
    prev = cur = None
    with subprocess.Popen(cmd,stdout=subprocess.PIPE) as proc:
        try:
            while raw := proc.stdout.read(1920*1080):
                nxt = np.frombuffer(raw,'u1').reshape(1080,1920)
                if mask_top:
                    nxt = nxt.copy()
                    nxt[:mask_top] = 0
                if prev is not None:
                    rows.append(candidates(prev,cur,nxt))
                prev,cur = cur,nxt
            if proc.wait():
                raise ValueError('Could not decode the end of the rally.')
        finally:
            if proc.poll() is None:
                proc.kill()
    paths = link(rows,ball.get('court'),tracks,b-length)
    offset = round(30*(b-length-a))
    return [[[f+offset,x,y] for f,x,y in p] for p in paths]


def reaction(tracks, origin, frame, side, layout, landing):
    """Look for a reach, an abandoned lateral chase or a ball wide of the player."""
    from contacts import movement
    if tracks is None:
        return ''
    k = round((origin+frame/30)*RATE)
    window = tracks[max(0,k-3):k+6,side]
    if len(window)<7 or np.any(window[:,4]<.3):
        return ''
    feet = np.c_[window[:,0],window[:,1]+window[:,3]/2]*1.5
    xy = ground(layout, feet)
    if np.max(np.linalg.norm(np.diff(xy,axis=0),axis=1))>2.4:
        return ''
    gap = np.abs(xy[:,0]-landing[0])
    if gap[1:4].min()>2.0 and gap[0]-gap[3]>.7 and abs(gap[-1]-gap[-3])<.32:
        return 'chase slowed'
    if gap[2:6].min()>2.5 and abs(landing[1])>=abs(xy[3,1])-2:
        return 'passed receiver'
    if gap[2:].min()<2 and movement(window[2:])>.75:
        return 'receiver swung'
    return ''


def bounces(paths, layout, start, end):
    """Fit the incoming and outgoing slopes locally. Only map impacts to ground."""
    points = sorted(t for p in paths if len(p)>=5 for t in p if start-5<=t[0]<=end+5)
    events = []
    for j in range(2,len(points)-2):
        f,x,y = points[j]
        if not start<=f<=end or (events and f-events[-1][0]<8):
            continue
        a,b,_,c,d = points[j-2:j+3]
        if d[0]-a[0]>9 or b[0]>=f or c[0]<=f or y<max(b[2],c[2]):
            continue
        if y-a[2]<3 or y-d[2]<3:
            continue
        vx = (x-a[1])/(f-a[0])
        ux = (d[1]-x)/(d[0]-f)
        if vx*ux < -2 or abs(ux-vx)>3+.45*abs(vx):
            continue
        if max(abs(x-b[1]-vx*(f-b[0])),abs(c[1]-x-ux*(c[0]-f)))>4:
            continue
        # Intersect the two vertical slopes within the frame sampling interval.
        vin = (b[2]-a[2])/(b[0]-a[0])
        vout = (d[2]-c[2])/(d[0]-c[0])
        if vin<=0 or vout>=0:
            continue
        dt = (c[2]-vout*(c[0]-f)-b[2]-vin*(f-b[0]))/(vin-vout)
        if abs(dt)>1.6:
            continue
        yy = max(y,min(y+5,b[2]+vin*(f+dt-b[0])))
        loc = ground(layout, [[x+dt*vx,yy]])[0]
        if abs(loc[0])<=10 and 0.25<abs(loc[1])<20:
            events.append((f,loc))
    return events


def recover_hit(paths, tracks, origin, finish):
    """A departure near a moving wrist can recover a missed late contact."""
    from contacts import cues
    if tracks is None:
        return None
    for p in reversed(paths):
        f,x,y = p[0]
        if len(p)<7 or not finish-84<=f<=finish-10:
            continue
        if np.hypot(p[-1][1]-x,p[-1][2]-y)<32:
            continue
        for side in (0,1):
            swing,reach,_,flight = cues(np.asarray(p,float),tracks,origin+f/30,f,side)
            if swing>.62 and reach>.52 and flight>.25:
                return dict(frame=f,end='far' if side else 'near')
    return None


def outcome(ball, tracks, duration, prior, reason):
    layout = ball.get('court')
    paths = ball.get('endPaths',[])
    if not layout or 'endPaths' not in ball:
        return prior,reason
    finish = round(duration*30)
    hits = ball.get('hits') or []
    hit = hits[-1] if hits and finish-hits[-1]['frame']<90 else None
    recovered = hit is None
    if recovered:
        hit = recover_hit(paths,tracks,ball['origin'],finish)
    start = hit['frame']+6 if hit else finish-52
    sign = (1 if hit['end']=='near' else -1) if hit else 0
    def vote(direction, strength, label):
        return float(round(.5+direction*(strength-.5),4)), label
    # Never join coordinates from independent detectors into a single bounce.
    events = bounces(paths,layout,start,finish+12)
    backup = bounces(ball.get('paths',[]),layout,start,finish)
    if not events:
        events = backup
    if events:
        f,loc = events[0]
        x,y = loc
        receiver = int(y<0)
        winner = 1 if receiver else -1
        crossed = sign==winner
        margin = min(HALF_WIDTH-abs(x), BASE-abs(y))
        corroborated = any(abs(t-f)<=3 and np.linalg.norm(z-loc)<.85 for t,z in backup) if events is not backup else False
        double = any(8<t-f<39 and y*z[1]>0 and abs(z[1])>abs(y) and
                     np.linalg.norm(z-loc)<10 for t,z in events[1:])
        if sign and not crossed and abs(y)<2 and f-start<25:
            return vote(-sign,.76,'short of net')
        if not sign or crossed:
            if margin<-.45:
                return vote(-winner,.86 if corroborated else .73,'out bounce')
            if margin>.32:
                state = reaction(tracks,ball['origin'],f,receiver,layout,loc)
                if double:
                    return vote(winner,.93,'two bounces')
                if state in ('chase slowed','passed receiver'):
                    return vote(winner,.9,state)
                if state=='receiver swung':
                    # A swing alone does not establish a miss. Require the
                    # ball to continue beyond the bounce without reversing.
                    for path in paths:
                        after = [t for t in path if 0<t[0]-f<=20]
                        if len(after)<7 or after[0][0]-f>5:
                            continue
                        dx = np.diff(np.asarray(after)[:,1])
                        if abs(dx.sum())>22 and abs(dx.sum())>.9*abs(dx).sum():
                            return vote(winner,.68,'possible missed swing')
                if crossed or corroborated:
                    return vote(winner,.83 if corroborated else .71,'unanswered in-court bounce')
    if reason in ('possible out bounce','unreturned bounce'):
        return prior,reason
    if hit:
        if recovered:
            return vote(-sign,.61,'recovered departure')
        if reason=='uncertain last contact':
            return vote(-sign,.73,'last contact without verified landing')
        if reason in ('possible long shot','deep near flight'):
            return vote(-sign,.54,reason)
    return prior,reason
