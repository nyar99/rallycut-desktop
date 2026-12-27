"""Choose tennis points using actions rather than raw motion alone."""
import numpy as np
from detect import RATE,combine
from players import rollmax

def counts(mask,r):
    return np.convolve(mask.astype(int),np.ones(2*r+1,dtype=int),'full')[r:r+len(mask)]

def actions(t,sensitivity):
    # Ratios use bounding-box height so both ends of the court can contribute.
    n=len(t)
    p=t[:,5:].reshape(n,17,3)
    h=np.maximum(1,t[:,3])
    visible=p[:,:,2]>.39
    valid=(t[:,4]>.21)&visible[:,[5,6,11,12]].all(1)
    shoulder=p[:,5:7,:2].mean(1)
    center=p[:,11:13,:2].mean(1)
    wrists=(p[:,9:11,:2]-shoulder[:,None,:])/h[:,None,None]
    hand=visible[:,9:11]
    up=(wrists[:,:,1]<-.105)&hand
    reach=(abs(wrists[:,:,0])>.185)&(wrists[:,:,1]<.155)&hand
    feet=visible[:,15:17].all(1)
    width=abs(p[:,15,0]-p[:,16,0])/h
    wide=(width>(.32,.275,.235)[sensitivity])&feet&valid
    # Bent knees or a wide base support a return even when the racket disappears.
    ready=wide & (((wrists[:,:,1]<.18)&hand).any(1)|(width>.43))
    swing=np.zeros(n)
    overhead=np.zeros(n)
    speed=np.zeros(n)
    for d in (1,2,3):
        if n<=d: continue
        pair=valid[d:]&valid[:-d]
        both=hand[d:]&hand[:-d]&pair[:,None]
        change=np.linalg.norm(wrists[d:]-wrists[:-d],axis=2)
        lift=(up[d:]|up[:-d])&both
        active=lift|((reach[d:]|reach[:-d])&both)
        swing[d:]=np.maximum(swing[d:],(change*active).max(1))
        overhead[d:]=np.maximum(overhead[d:],(change*lift).max(1))
        if d==2:
            speed[d:]=np.where(pair,abs(center[d:,0]-center[:-d,0])*RATE/(h[d:]+h[:-d]),0)
    strong=swing>=(.33,.245,.18)[sensitivity]
    serve=overhead>=(.36,.27,.20)[sensitivity]
    push=(speed>(1.2,1.,.8)[sensitivity])&rollmax(wide,2)
    # One bad pose or a hand raised to wipe sweat should not create a point.
    busy=(counts(ready,4)>=3)|rollmax(push,3)
    arm=strong&rollmax(busy,4)
    # A service jump or a quick rise out of a crouch. Slow changes in depth
    # while walking should not look like a service motion.
    lift=np.zeros(n,bool)
    for lag in (2,3):
        pair=valid[lag:]&valid[:-lag]
        lift[lag:] |= pair & ((center[:-lag,1]-center[lag:,1])>.105*h[:-lag])
    return arm,serve,ready,push,busy,lift

def suggest_points(tracks, times, strengths, duration, sensitivity=1, lead=1.5, tail=1.5, gap=1.5, serve_reviews=None):
    if tracks is None or not len(tracks):
        raise ValueError('Point play needs player tracking. Choose Poses + hits or a basic mode instead.')
    n=len(tracks)
    sound=np.zeros(n)
    idx=np.clip(np.floor(times*RATE).astype(int),0,n-1)
    np.maximum.at(sound,idx,strengths)
    hit=rollmax(sound,3)>=(16,13,10)[sensitivity]
    anchors=np.zeros(n,bool)
    for side in range(2):
        arm,serve,ready,push,busy,lift=actions(tracks[:,side],sensitivity)
        # Preserve isolated serves. A raised arm needs an impact, a landing
        # into a wide stance, or a rise into the swing.
        service=serve & (hit | rollmax(busy,7) | ((counts(serve,3)>=3)&rollmax(lift,6)))
        stroke=arm & (hit | (counts(arm,3)>=2))
        response=ready & (counts(ready,4)>=3) & hit
        sprint=push & ((counts(push,4)>=2)|hit)
        anchors |= service | stroke | response | sprint
    # Fill the time between contacts during a rally, then pad each point once.
    active=np.flatnonzero(anchors)/RATE
    groups=combine([(float(s),float(s)+1/RATE) for s in active],duration,(2.7,3.35,4.0)[sensitivity])
    cuts=combine([(a-lead,b+tail) for a,b in groups],duration,gap)
    recovered=[]
    attempts=serve_attempts(tracks,times,strengths,sensitivity)
    for t,_,side in attempts:
        if any(a+1.0<=t<=b+1.5 for a,b in cuts):
            continue
        # A short attempt may have no rally. Allow for the toss and landing.
        recovered.append([t-max(lead,2.25),t+max(tail,2.5)])
    result=combine(cuts+recovered,duration,gap)
    if serve_reviews is not None:
        for a,b in result:
            isolated=any(0<=t-a<=3.5 and 0<=b-t<=4.5 for t,_,_ in attempts)
            if isolated or not any(a<=x and y<=b for x,y in cuts):
                serve_reviews.append([a,b])
    return result


def serve_attempts(tracks, times, strengths, sensitivity=1):
    """Find serve motions even when tracking disappears during the toss."""
    attempts=[]
    for side in (0,1):
        rows=tracks[:,side]
        h=np.maximum(rows[:,3],1)
        joints=rows[:,5:].reshape(-1,17,3)
        valid=(rows[:,4]>.10)&(abs(rows[:,0]-320)<np.minimum(100,1.7*h+5))
        valid &= (joints[:,5:7,2]>.4).all(1)
        shoulder=joints[:,5:7,1].mean(1)
        raised=(((shoulder[:,None]-joints[:,9:11,1])>.12*h[:,None])&(joints[:,9:11,2]>.45)).any(1)
        # With distant players sometimes only the toss frame survives.
        # Require a high wrist and a second impact around that frame.
        sparse_lift=valid & (((shoulder[:,None]-joints[:,9:11,1])>.08*h[:,None])&
                             (joints[:,9:11,2]>.65)).any(1)
        for time,strength in zip(times,strengths):
            if strength < (17,14,11)[sensitivity]:continue
            k=int(time*RATE)
            setup=np.flatnonzero(valid[max(0,k-14):max(0,k-4)])+max(0,k-14)
            if len(setup)<2:
                if side and sparse_lift[max(0,k-2):k+1].any():
                    paired=(times>=time+.25)&(times<=time+1.1)&(strengths>=12)
                    if paired.any():
                        attempts.append((float(time),float(strength),side))
                continue
            x,y,height=np.median(rows[setup][:,[0,1,3]],axis=0)
            if np.ptp(rows[setup,0])>.45*height:continue
            action=np.flatnonzero(valid[max(0,k-6):k+5])+max(0,k-6)
            if len(action)<2:continue
            swing=raised[action].any()
            step=np.max(abs(rows[action,0]-x))/height
            rise=(y-min(rows[action,1]))/height
            # A close player can raise an arm to signal or catch a ball.
            if side==0 and rise<.09:continue
            if not (swing and (step>.09 or rise>.09) or step>.23 and rise>.10):continue
            attempts.append((float(time),float(strength),side))
    # Suppress echoes and bounces around a single swing.
    chosen=[]
    for event in sorted(attempts,key=lambda e:-e[1]):
        if all(abs(event[0]-e[0])>2.5 for e in chosen):
            chosen.append(event)
    return sorted(chosen)
