"""Experimental 3D contact speed and horizontal shot averages. Coordinates use the 960x540 scan plane."""
import numpy as np
from detect import RATE
from court import ground

FPS = 30


def vertical(layout):
    """Recover the vertical projection column in court coordinates.

    Assume a centred pinhole camera, square pixels and equally scaled court
    axes. The camera is behind the near baseline, looking towards the far end.
    """
    H = np.asarray(layout['matrix'],float)
    axes = H[:2,:2]-np.array([[480],[270]])*H[2,:2]
    den = H[2,1]**2-H[2,0]**2
    if H[2,1]>=0 or den<1e-6:
        return None
    f2 = (axes[:,0]@axes[:,0]-axes[:,1]@axes[:,1])/den
    if not 250**2 < f2 < 2400**2:
        return None
    f = np.sqrt(f2)
    K = np.array([[f,0,480],[0,f,270],[0,0,1]])
    rotation = np.linalg.solve(K,H)
    a,b = rotation[:,:2].T
    if abs(a@b) > .13*(a@a):
        return None
    return np.linalg.solve(H,K@(-np.cross(a,b)/np.linalg.norm(a)))


def hitter(layout, tracks, time, side):
    # A short median reduces jitter and the effect of jumping during a serve.
    k = int(time*RATE)
    rows = tracks[max(0,k-2):k+2,side]
    valid = rows[rows[:,4]>=.32]
    if len(valid)<2 or not np.any(rows[-2:,4]>=.32):
        return None
    feet = np.column_stack((valid[:,0],valid[:,1]+valid[:,3]/2))*1.5
    xy = ground(layout,feet)
    xy = xy[np.abs(xy[:,1])<17]
    if len(xy)<2:
        return None
    x,y = np.median(xy,axis=0)
    if abs(x)>8 or not 2<y*(1 if side==0 else -1)<17 or np.ptp(xy[:,1])>5:
        return None
    return x,y


def flight(layout, g, points, player, side, hit):
    # Only the bounce and the player's feet lie on the ground. Intersect
    # each airborne viewing ray with a proposed depth along the court.
    t = (points[:,0]-hit)/(points[-1,0]-hit)
    duration = (points[-1,0]-hit)/FPS
    u,v = ground(layout,points[:,1:]).T
    den = g[1]-v*g[2]
    if np.any(abs(den)<.05):
        return None
    sign = 1 if side==0 else -1
    # Approximate contact slightly in front of the player's stance.
    start = player[1]-.55*sign
    if (start-v[-1])*sign<8:
        return None
    fits = []
    # Horizontal quadratic drag dv/dt=-k*v². With a=k*v0*duration,
    # horizontal progress is log(1+a*t)/log(1+a). Approximate vertical
    # drag using the horizontal speed, fitting effective downward acceleration
    # for gravity plus spin. The solution is constrained to land at t=1.
    for a in np.linspace(0,1.2,25):
        if a:
            ratio = a/np.log1p(a)
            progress = np.log1p(a*t)/np.log1p(a)
            sag = ((1+2/a)*progress-t*t-2*t/a)/4
            slope = ((1+2/a)*ratio-2/a)/4
        else:
            ratio,progress,sag,slope = 1.,t,t*(1-t)/2,.5
        depth = start+(v[-1]-start)*progress
        height = (v-depth)/den
        x = u-height*(g[0]-u*g[2])
        # Fit back to the audio contact if a few frames are occluded.
        weight = 1-progress
        x0 = weight@(x-x[-1]*progress)/(weight@weight)
        if abs(x0-player[0])>2.1 or height.min()<-.08 or height.max()>5.5:
            continue
        if height[np.argmin(abs(depth))]<.78:
            continue
        basis = np.column_stack((1-progress,sag*duration**2))
        h0,accel = np.linalg.lstsq(basis,height,rcond=None)[0]
        if not .3<h0<3.55 or not 2<accel<24:
            continue
        dy = np.sqrt(np.mean((height-basis@[h0,accel])**2))
        dx = np.sqrt(np.mean((x-x0-(x[-1]-x0)*progress)**2))
        if dx>.23 or dy>.16:
            continue
        speed = np.hypot(start-depth[-1],x0-x[-1])/duration
        if not 6<speed<55:
            continue
        error = dx+dy
        # Differentiate progress and height at t=0 (normalized time).
        # Include vertical velocity even when the ball is travelling down.
        launch = np.hypot(speed*ratio,accel*duration*slope-h0*ratio/duration)
        fits.append((error,float(launch),float(speed)))
    if not fits:
        return None
    error,launch,speed = min(fits)
    # Suppress extrapolations across long gaps or poorly constrained drag.
    plausible = [v for e,v,_ in fits if e<=error+.025]
    if (points[0,0]-hit>4 or np.count_nonzero(t<=.3)<3 or
            error>.22 or np.ptp(plausible)>.22*launch or launch>65):
        return None
    return error,dict(hit=int(hit),bounce=int(points[-1,0]),
                      end='near' if side==0 else 'far',mps=round(speed,2),
                      launchMps=round(launch,2))


def uninterrupted(points, hit):
    """Reject audio transients during a continuous flight, e.g. near its apex."""
    before = points[(points[:,0]>=hit-6)&(points[:,0]<=hit)]
    after = points[(points[:,0]>=hit)&(points[:,0]<=hit+6)]
    if min(len(before),len(after))<3 or after[0,0]-before[-1,0]>3:
        return False
    def velocity(p):
        return (p[-1,1:]-p[0,1:])/(p[-1,0]-p[0,0])
    a,b = velocity(before),velocity(after)
    return np.linalg.norm(a-b)<3.5+.25*np.linalg.norm(a)


def estimate(paths, layout, tracks, origin, impacts=None, hits=None):
    if not layout or tracks is None or not paths or (impacts is None and hits is None):
        return []
    try:
        g = vertical(layout)
    except np.linalg.LinAlgError:
        return []
    if g is None:
        return []
    points = np.array([p for path in paths for p in path],float)
    times,strengths = impacts if impacts is not None else (np.array([]),np.array([]))
    local = (times-origin)*FPS
    events = local[(local>=0)&(local<=points[-1,0])&(strengths>=12)]
    shots = []
    last = -1
    for j in range(4,len(points)-3):
        bounce,x,y = points[j]
        # Look for a downward flight followed by visible upward motion.
        if y<245 or y<points[j-2:j+3,2].max():
            continue
        if y-points[j-3,2]<5 or y-points[j+3,2]<3:
            continue
        if points[j+3,0]-bounce>6 or np.linalg.norm(points[j+1,1:]-points[j,1:])>42:
            continue
        # A normal bounce does not reverse horizontal travel on screen.
        left = x-points[j-3,1]
        right = points[j+3,1]-x
        if left*right < -35 or bounce-points[j-3,0]>6:
            continue
        bx,by = ground(layout,[[x,y]])[0]
        if abs(bx)>6 or not 1.5<abs(by)<14:
            continue
        side = int(by>0)
        candidates = []
        # Approximate sound travel from the hitter to a camera-mounted
        # microphone. Off-camera audio or A/V sync errors can bias timing.
        if abs(g[2])<1e-6:
            continue
        timings = []
        if hits is not None:
            for contact in hits:
                if (contact['end']=='far')!=bool(side):
                    continue
                center = contact['frame']
                if 11<=bounce-center<=56:
                    timings.extend((center+offset,offset) for offset in (0,-1,1,-2,2))
        else:
            for event in events[(events>bounce-55)&(events<bounce-8)]:
                player = hitter(layout,tracks,origin+event/FPS,side)
                if player is None:
                    continue
                delay = np.hypot(player[0]-g[0]/g[2],player[1]-g[1]/g[2])/343
                timings.append((round(float(event-delay*FPS-.5)),0))
        for hit,offset in timings:
            player = hitter(layout,tracks,origin+hit/FPS,side)
            if player is None:
                continue
            if hit<=last or not 13<=bounce-hit<=54:
                continue
            if uninterrupted(points,hit):
                continue
            i = np.searchsorted(points[:,0],hit)
            segment = points[i:j+1]
            if len(segment)<.68*(bounce-hit+1) or segment[0,0]-hit>6:
                continue
            if np.diff(segment[:,0]).max()>5:
                continue
            result = flight(layout,g,segment,player,side,hit)
            if result:
                candidates.append((result[0]+.025*abs(offset),result[1]))
        if candidates:
            error,shot = min(candidates,key=lambda c:c[0])
            # A near tie with a substantially different speed is ambiguous.
            if any(e<=error+.025 and abs(s['launchMps']/shot['launchMps']-1)>.18
                   for e,s in candidates):
                continue
            shots.append(shot)
            last = bounce
    return shots
