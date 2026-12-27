"""Score-blind evidence in camera coordinates. Never read player identities or labels."""
import numpy as np
from court import ground, BASE, HALF_WIDTH
from detect import RATE


def opening(ball, tracks):
    # The server typically stands close to the centre mark, receiver wider.
    # Both stand on the same side relative to their own view of the net.
    layout = ball.get('court')
    if tracks is None or not layout:
        return .5, .5
    k = round(ball['origin']*RATE)
    xs = []
    for side in (0, 1):
        rows = tracks[k:k+round(1.4*RATE), side]
        rows = rows[rows[:, 4] > .30]
        if len(rows) < 3:
            xs.append(None)
            continue
        feet = np.c_[rows[:, 0], rows[:, 1]+rows[:, 3]/2]*1.5
        xy = ground(layout, feet)*(1-2*side)
        x = xy[(xy[:, 1] > 8) & (xy[:, 1] < 18) & (abs(xy[:, 0]) < 6), 0]
        xs.append(float(np.median(x)) if len(x) >= 3 and np.std(x) < .95 else None)
    near, far = xs
    if near is None and far is None:
        return .5, .5
    if near is not None and far is not None:
        delta = abs(far)-abs(near)
        x = near if abs(near) > abs(far) else far
        if near*far < 0 and min(abs(near),abs(far)) > .5:
            x *= .18
    else:
        delta = (1.9-abs(near)) if near is not None else (abs(far)-1.9)
        x = near if near is not None else far
    return float(.5+.48*np.tanh(1.45*delta)), float(.5+.48*np.tanh(1.6*x))


def ending(ball, duration, tracks):
    """Conservative terminal-flight heuristics. Positive favors the near end."""
    layout = ball.get('court')
    paths = [np.asarray(p, float) for p in ball.get('paths', []) if len(p) >= 5]
    if not layout or not paths:
        return .5, 'insufficient track'
    pts = np.vstack(paths)
    pts = pts[pts[:, 0].argsort()]
    hits = ball.get('hits') or []
    finish = duration*30
    last = hits[-1] if hits and finish-hits[-1]['frame'] < 90 else None
    def result(sign, confidence, reason):
        return round(.5 + sign*(confidence-.5), 4), reason

    # A local downward then upward turn can locate a bounce on the plane.
    # Suppress changes of direction at the racket and early rally bounces.
    for j in range(len(pts)-3, 2, -1):
        f, x, y = pts[j]
        if finish-f > 74 or pts[-1, 0]-f > 40:
            break
        if y < max(pts[j-2:j+3, 2]) or pts[j+2, 0]-pts[j-2, 0] > 8:
            continue
        if min(y-pts[j-2, 2], y-pts[j+2, 2]) < 3:
            continue
        if last and f <= last['frame']+5:
            continue
        if (x-pts[j-2, 1])*(pts[j+2, 1]-x) < -18:
            continue
        lateral, depth = ground(layout, [[x,y]])[0]
        if not 1 < abs(depth) < 20 or abs(lateral) > 11:
            continue
        sign = -1 if depth > 0 else 1
        # A failed shot can fall back onto the hitter's side of the net.
        if last and (last['end']=='near') != (sign==1) and abs(depth)<4:
            return result(sign, .76, 'possible net error')
        margin = min(HALF_WIDTH-abs(lateral), BASE-abs(depth))
        if abs(margin) < .32:
            return result(sign if margin>=0 else -sign, .56, 'close to line')
        if margin < 0:
            return result(-sign, .82, 'possible out bounce')
        # An unanswered in-court bounce away from the receiver is stronger.
        away = False
        if tracks is not None:
            k = int((ball['origin']+f/30)*RATE)
            receiver = tracks[k:k+3, int(depth < 0)]
            receiver = receiver[receiver[:,4] > .3]
            if len(receiver):
                feet = np.c_[receiver[:,0],receiver[:,1]+receiver[:,3]/2]*1.5
                away = np.min(abs(ground(layout,feet)[:,0]-lateral)) > 2
        return result(sign, .82 if away else .69, 'unreturned bounce')
    if last:
        f = last['frame']
        shot = pts[(pts[:,0]>=f)&(pts[:,0]<=f+50)]
        sign = 1 if last['end']=='near' else -1
        if len(shot)>=6:
            # A track ending abruptly inside the projected net band.
            x,y = shot[-1,1:]
            net_y = layout['matrix'][1][2]/layout['matrix'][2][2]
            if (shot[-1,0]-f < 28 and abs(x-480)<205 and
                    net_y-36 < y < net_y+6 and y-shot[:,2].min()>5):
                return result(-sign,.68,'possible net stop')
            if (sign==1 and y < net_y-45 and shot[-1,0]-f>24):
                return result(-sign,.61,'possible long shot')
            if sign==-1 and y>net_y+75 and shot[-1,0]-f>15:
                return result(-sign,.61,'deep near flight')
        return result(-sign,.56,'uncertain last contact')
    return .5, 'no terminal contact'


def measure(ball, tracks, duration):
    server, even = opening(ball, tracks)
    from rally_end import outcome
    near, reason = ending(ball, duration, tracks)
    near, reason = outcome(ball, tracks, duration, near, reason)
    return dict(serverNear=server, even=even, nearWin=near, reason=reason)
