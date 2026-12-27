"""Recover launch speed from partial single-camera tracks.

These reconstructions use additional assumptions about drag and a possible
bounce. Keep them separate from estimates with directly observed endpoints.
"""
import numpy as np

from court import ground
from detect import RATE
from shot_speed import FPS, vertical


def stance(layout, tracks, time, side):
    # Extend the stance window only when the player is missing at contact.
    k = int(time * RATE)
    sign = 1 if side == 'near' else -1
    for radius in (1, 3, 6):
        rows = tracks[max(0,k-radius):k+radius+1, int(sign < 0)]
        rows = rows[rows[:,4] >= .26]
        if not len(rows):
            continue
        feet = np.column_stack((rows[:,0], rows[:,1]+rows[:,3]/2))*1.5
        xy = ground(layout, feet)
        xy = xy[(abs(xy[:,0]) < 8.5) & (sign*xy[:,1] > 1) & (sign*xy[:,1] < 17)]
        if len(xy):
            x,y = np.median(xy,axis=0)
            return x, y-.55*sign, radius
    return None


def _line(t, value, weight):
    """Weighted line fit, one candidate per row."""
    norm = weight.sum(1, keepdims=True).clip(1e-8)
    tx = (weight*t).sum(1,keepdims=True)/norm
    mean = (weight*value).sum(1,keepdims=True)/norm
    slope = ((t-tx)*weight*(value-mean)).sum(1,keepdims=True)/(
        ((t-tx)**2*weight).sum(1,keepdims=True).clip(1e-8))
    return mean-slope*tx,slope


def reconstruct(layout, g, points, start, end, interval, sign):
    """Search plausible bounce depths and times, scoring both flight legs."""
    t = points[:,0][None,:]/FPS
    if (len(points)<6 or np.ptp(t)<.16 or t.min()>.46 or
            np.linalg.norm(np.ptp(points[:,1:],axis=0))<19):
        return None
    sx,sy,radius = start
    # Back-project rays at hypothesized depths without dividing by the
    # horizon coordinate (which is zero for a ray parallel to the court).
    p = np.linalg.solve(layout['matrix'],np.column_stack(
        (points[:,1:],np.ones(len(points)))).T)
    den = p[2]*g[1]-p[1]*g[2]
    if np.any(abs(den)<1e-7):
        return None
    last = min(55,interval-1) if end else min(55,int(points[-1,0])+13)
    if last<10:
        return None
    # k is an assumed effective drag per metre along the depth axis.
    frames,depth,k = np.meshgrid(np.arange(10,last+1),np.arange(1.,16.,1.),[.012,.022,.032])
    distance = sign*sy+depth
    duration = frames/FPS
    a = np.expm1(k*distance)
    speed = a/(k*duration)
    mask = (speed>6)&(speed<59)
    if end:
        remaining = interval/FPS-duration
        predicted = distance+np.log1p(.81*speed/(1+a)*k*remaining)/k
        mask &= abs(predicted-sign*(sy-end[1]))<5.
    if not mask.any():
        return None
    D,T,K,A,V = (v[mask,None] for v in (distance,duration,k,a,speed))
    u = np.minimum(t/T,1.)
    q = np.log1p(A*u)/(K*D)
    # Allow a loss of horizontal velocity at the bounce.
    dt = np.maximum(t-T,0)
    travel = D*q+np.log1p(.81*V/(1+A)*K*dt)/K
    y = sy-sign*travel
    h = (p[1]-y*p[2])/den
    x = p[0]*(g[1]-y*g[2])/den-g[0]*h
    # The vertical force has a constant component and a drag term
    # proportional to horizontal speed. Height at the bounce is zero.
    sag = T*T*((1+2/A)*q-u*u-2*u/A)/4
    early = (t<=T)
    weight = early.astype(float)
    # Robustly fit initial height and effective gravity. Regularize the latter
    # towards ordinary gravity when the observed arc is short.
    b = 1-q
    for _ in range(2):
        x0,slope = _line(travel,x,weight+.45*(~early))
        rx = x-x0-slope*travel
        aa=(b*b*weight).sum(1,keepdims=True)
        ab=(b*sag*weight).sum(1,keepdims=True)
        bb=(sag*sag*weight).sum(1,keepdims=True)+.008
        ah=(b*h*weight).sum(1,keepdims=True)
        bh=(sag*h*weight).sum(1,keepdims=True)+.008*9.81
        accel=((aa*bh-ab*ah)/(aa*bb-ab*ab).clip(1e-8)).clip(3,20)
        height=(ah-ab*accel)/aa.clip(1e-8)
        # Rebound height is less certain. Fit its upward component.
        vz=((dt*(h+4.9*dt*dt)).sum(1,keepdims=True)/
            (dt*dt).sum(1,keepdims=True).clip(1e-8)).clip(1,10)
        rh=h-(height*b+accel*sag+vz*dt-4.9*dt*dt)
        residual=np.hypot(rx,rh)
        weight=early*np.minimum(1,.24/residual.clip(1e-6))
    ratio=A/(K*D)
    vertical_speed=accel*T*((1+2/A)*ratio-2/A)/4-height*ratio/T
    launch=np.hypot(V*np.hypot(1,slope),vertical_speed)
    # Model and timing priors cannot rescue a track unsupported by pixels.
    support=(residual<.55)&early
    err=np.mean(np.minimum(residual,.9),axis=1,keepdims=True)
    cost=err+.068*abs(x0-sx)+.035*abs(K-.022)/.01+.006*abs(accel-9.81)
    valid=((height>.15)&(height<3.9)&(abs(x0-sx)<3.3)&(abs(slope)<1.)&
           (launch<65)&(support.sum(1,keepdims=True)>=5)&(err<.48))
    if end:
        dist=D+np.log1p(.81*V/(1+A)*K*(interval/FPS-T))/K
        cost+=.055*abs(dist-sign*(sy-end[1]))+.024*abs(x0+slope*dist-end[0])
    else:
        valid &= (support.sum(1,keepdims=True)>=7)&(err<.32)
    if not valid.any():
        return None
    cost=np.where(valid,cost,np.inf)
    best=cost.min()
    plausible=launch[cost<best+.035]
    lo,mid,hi=np.percentile(plausible,[10,50,90])
    if hi-lo>.40*mid:
        return None
    # Display only well-supported reconstructions. Spread is sensitivity
    # across plausible fits, not a calibrated error bar.
    best_idx = np.argmin(cost)
    reliable = (end is not None and hi-lo <= .20*mid and
                support.sum(axis=1)[best_idx] >= 9 and err.flat[best_idx] <= .25
                and radius <= 3 and end[2] <= 3)
    return dict(launchMps=round(float(mid),2),method='exchange' if end else 'partial',
                overlayReliable=bool(reliable))


def timed_exchange(start, end, interval):
    """Fallback for two audio contacts with fresh poses but no reliable arc."""
    if max(start[2], end[2]) > 3:
        return None
    distance = np.hypot(start[0]-end[0], start[1]-end[1])
    if distance < 12:
        return None
    # Integrate dt/ds = exp(k*s)/v0, increasing the time per metre after
    # a possible bounce. Vary the assumed bounce point, including volleys.
    k, fraction, offset, frames = np.meshgrid(
        [.012, .022, .032], [.65, .8, .95, 1.], [-1., 0., 1.], [-1, 0, 1])
    length = distance + offset
    first = np.expm1(k*length*fraction)
    rest = np.expm1(k*length)-first
    horizontal = (first+rest/.81)*FPS/(k*(interval+frames))
    # Approximate vertical component for a waist-high groundstroke.
    duration = first/(k*horizontal)
    vz = 4.905*duration - np.where(fraction < 1, 1./duration, 0.)
    lo, mid, hi = np.percentile(np.hypot(horizontal, vz), [10, 50, 90])
    if lo < 7 or hi > 55 or hi-lo > .4*mid:
        return None
    return dict(launchMps=round(float(mid), 2), method='timing')


def supplement(ball,tracks):
    layout = ball.get('court')
    if tracks is None or not layout or not ball.get('hits') or not ball['paths']:
        return
    g=vertical(layout)
    if g is None:
        return
    hits=ball['hits']
    points=np.array([p for path in ball['paths'] for p in path],float).reshape(-1,3)
    points=points[np.argsort(points[:,0])]
    # A bounce at or beyond the next contact cannot anchor this flight.
    ball['speeds'] = [s for s in ball['speeds'] if not any(
        s['hit'] < h['frame'] <= s.get('bounce', -1) for h in hits)]
    known={s['hit'] for s in ball['speeds']}
    positions=[stance(layout,tracks,ball['origin']+h['frame']/FPS,h['end']) for h in hits]
    for i,h in enumerate(hits):
        hit=h['frame']
        if hit in known or positions[i] is None:
            continue
        following=hits[i+1] if i+1<len(hits) else None
        interval=following['frame']-hit if following else 999
        end=None
        if following and 18<=interval<=66 and following['end']!=h['end']:
            end=positions[i+1]
        clip=points[(points[:,0]>=hit)&(points[:,0]<hit+min(55,interval))]
        clip[:,0]-=hit
        estimate=reconstruct(layout,g,clip,positions[i],end,interval,1 if h['end']=='near' else -1)
        # Later detections can include a second bounce or net deflection.
        if not estimate and not end and len(clip) and clip[-1,0] >= 30:
            estimate=reconstruct(layout,g,clip[clip[:,0]<24],positions[i],None,interval,
                                 1 if h['end']=='near' else -1)
        if not estimate and end and h.get('audio') and following.get('audio'):
            estimate=timed_exchange(positions[i],end,interval)
        if estimate:
            ball['speeds'].append(dict(hit=hit,end=h['end'],**estimate))
    ball['speeds'].sort(key=lambda s:s['hit'])
