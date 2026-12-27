"""Opening serve evidence in camera coordinates, independent of scoring."""
import numpy as np
from court import project, BASE, SERVICE, HALF_WIDTH
from rally_end import bounces


def far_launch(paths, layout):
    """Recover a distant toss followed by a fast descending departure."""
    center, baseline = project(layout['matrix'], [[0, -BASE]])[0]
    width = project(layout['matrix'], [[HALF_WIDTH, -BASE]])[0, 0] - center
    if width < 30:
        return None
    for toss in paths:
        if len(toss) < 6 or toss[0][0] > 90:
            continue
        t, x, y = min(toss, key=lambda q: q[2])
        if not (baseline-.95*width < y < baseline-.3*width and
                toss[0][2]-y > .18*width and abs(x-center) < .65*width):
            continue
        for flight in paths:
            if len(flight) < 6:
                continue
            f, u, v = flight[0]
            if (3 <= f-t <= 22 and abs(u-x) < .18*width and
                    abs(v-y) < .25*width and flight[-1][2]-v > .3*width and
                    abs(u-center) > .05*width and (flight[-1][1]-u)*(u-center) < 0):
                return f, bool(u < center)
    return None


def observe(ball, evidence, duration):
    paths = ball.get('paths') or []
    layout = ball.get('court')
    if not layout or not paths or ball.get('partial'):
        return None
    hits = ball.get('hits') or []
    server, even = evidence['serverNear'], evidence['even']
    if abs(server-.5) >= .22 and abs(even-.5) >= .18 and hits:
        near, right = server > .5, even > .5
        frame = hits[0]['frame']
        if frame > 120 or (hits[0]['end']=='near') != near:
            return None
    else:
        launch = far_launch(paths, layout)
        if not launch:
            return None
        frame, right = launch
        near = False

    # Never interpret an extended rally or an observed return as a double fault.
    returned = any(h['frame'] >= frame+10 and (h['end']=='near') != near for h in hits)
    result = dict(near=near, right=right, returned=returned, short=duration-frame/30 <= 3.5)
    if returned or not result['short']:
        return result

    # A serve must land diagonally in the service box, independent of score.
    events = bounces(paths, layout, frame+7, frame+39)
    if events:
        x, y = events[0][1]
        depth = -y if near else y
        lateral = -x if near == right else x
        result['margin'] = round(float(min(depth, SERVICE-depth, lateral, HALF_WIDTH-lateral)), 3)
        if depth < 0:
            result['net'] = True
    else:
        # A flight stopping at the net can leave no bounce. Require a sustained
        # slowdown or a track ending there, not just passage across the band.
        net = project(layout['matrix'], [[0, 0]])[0, 1]
        pts = sorted(q for path in paths if len(path)>=4 for q in path
                     if frame <= q[0] <= frame+38)
        if len(pts) >= 8:
            t, x, y = pts[-1]
            stopped = t >= frame+27 and abs(y-pts[-5][2]) < 6
            if (abs(y-net) < 14 and abs(x-480) < 200 and y-pts[0][2] > 40
                    and (stopped or t < frame+27)):
                result['net'] = True
    return result
