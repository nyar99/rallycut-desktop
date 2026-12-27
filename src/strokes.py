"""Experimental stroke cues for a fixed camera behind the near player.

Use the racket-side preparation before contact, not the side where the
follow-through ends. A slice is a swing cue, not a measurement of spin.
"""
import numpy as np

from detect import RATE
from launch_fit import stance
from shot_speed import FPS


def _bounce(points, start, hit):
    """Look for a descending then rising ball before the current contact."""
    segment = points[(points[:, 0] > start+2) & (points[:, 0] < hit-1)]
    for i in range(2, len(segment)-2):
        t, y = segment[i-2:i+3, (0, 2)].T
        if (max(np.diff(t)) <= 2 and y[2]-y[0] > 4 and y[2]-y[4] > 4
                and y[1] <= y[2] >= y[3]):
            return True
    return False


def _airborne(points, start, hit, depth):
    """Require a tracked incoming arc, not just the absence of a bounce."""
    if _bounce(points, start, hit):
        return False
    # Exclude the contact frame, which may already show the outgoing ball.
    arc = points[(points[:, 0] > start) & (points[:, 0] < hit)]
    tail = arc[arc[:, 0] >= hit-14]
    if len(tail) < 6 or hit-tail[-1, 0] > 3:
        return False
    t, y = tail[:, 0], tail[:, 2]
    if max(np.diff(t)) > 5 or y[-1]-min(y) < 8:
        return False
    # A rise after the apex of the flight suggests an unobserved rebound.
    if np.any(np.diff(y[np.argmin(y):]) < -3):
        return False
    # Deeper volleys need stronger evidence across the entire exchange.
    if depth is None or depth >= 10:
        return False
    if depth > 6.4:
        if max(np.diff([start, *arc[:, 0], hit])) > 3:
            return False
        # Away from the net require a visible change of direction too.
        # A passing ball can otherwise look like a volley on a missed reach.
        after = points[(points[:, 0] >= hit) & (points[:, 0] <= hit+6)]
        if len(after) < 3:
            return False
        incoming = tail[-1, 1:] - tail[-4, 1:]
        outgoing = after[-1, 1:] - after[0, 1:]
        if incoming @ outgoing >= 0:
            return False
        if np.any(np.diff(arc[np.argmin(arc[:, 2]):, 2]) < -2):
            return False
    return True


def _stroke(rows, ball, depth, opening, volley, far, left):
    # Input rows span two pose samples before through two after contact.
    joints = rows[:, 5:].reshape(5, 17, 3)
    good = (rows[:, 4] >= .24) & (rows[:, 3] > 10)
    scale = np.maximum(rows[:, 3], 1)
    hips = joints[:, 11:13, 0].mean(1)
    shoulder = joints[:, 5:7, 1].mean(1)
    flip = -1 if far != left else 1
    arm = 9 if left else 10
    x = flip*(joints[:, arm, 0]-hips)/scale
    y = (joints[:, arm, 1]-shoulder)/scale
    other = flip*(joints[:, 19-arm, 0]-hips)/scale
    ok = good & (joints[:, arm, 2] > .22)
    both = ok & (joints[:, 19-arm, 2] > .22)
    unknown = dict(kind='unknown')
    if not good.any():
        return unknown
    ref = min(np.flatnonzero(good), key=lambda i: abs(i-2))
    # Normalize observed ball positions to the player's height.
    dx = flip*(ball[:, 1]/1.5-hips[ref])/scale[ref]
    dy = (ball[:, 2]/1.5-shoulder[ref])/scale[ref]
    close = (abs(dx) < .95) & (dy > -.85) & (dy < .75)
    high = np.any(close & (dy < -.25))
    raised = np.any(ok[1:4] & (y[1:4] < -.105))
    overhead = high or raised
    visible = good.sum() >= 3 and ok.sum() >= 3 and ok[:3].sum() >= 2
    if opening and (depth is None or depth >= 8.8) and overhead:
        return dict(kind='serve', overlay=bool(visible and high and raised))
    if raised and high and depth is not None and depth < 9:
        return dict(kind='overhead', overlay=bool(visible))

    # Both hands often prepare on the same side on a two-handed backhand.
    # Favor the wrist before contact over the ball when the latter is sparse.
    weights = np.array([.7, 1., .45, 0., 0.])*ok
    prep = np.average(x, weights=weights) if weights.sum() else 0.
    paired = both[:3] & (abs(x[:3]-other[:3]) < .14)
    if paired.any():
        prep = .7*prep + .3*np.median(other[:3][paired])
    follow = np.median(x[3:][ok[3:]]) if ok[3:].any() else 0.
    contact = close & (abs(ball[:, 0]) <= 3) & (dy >= -.24)
    offset = np.median(dx[contact]) if contact.any() else 0.
    evidence = prep - .35*follow + .22*np.clip(offset, -.55, .55)
    if not ok[:3].any() or abs(evidence) < .065:
        return dict(kind='unknown', volley=True) if volley else unknown
    if ok.sum() >= 3 and np.ptp(x[ok]) < .09 and np.ptp(y[ok]) < .1:
        return unknown
    kind = 'forehand' if evidence > 0 else 'backhand'
    # Require clear preparation and either corroborating contact pixels
    # or a distinct follow-through. Occlusion can leave just the speed.
    supported = (contact.any() and offset*evidence > 0) or (
        ok[3:].any() and abs(prep-follow) >= .22)
    result = dict(kind=kind, overlay=bool(visible and abs(evidence) >= .15 and supported))
    if volley:
        result['volley'] = True
    before = ok[:2]
    after = ok[2:]
    if before.any() and after.any():
        lift = min(y[:2][before])
        drop = max(y[2:][after])
        finish = y[np.flatnonzero(ok)[-1]]
        # High preparation, a cut down through contact and a low finish.
        if (lift < .04 and drop-lift > .19 and finish > .08
                and not raised and abs(prep) > .09
                and (kind == 'backhand' or (follow > .18 and finish > .18))
                and np.any(both[2:] & (abs(x[2:]-other[2:]) > .25))):
            result['slice'] = True
    return result


def classify(ball, tracks):
    """Annotate hits in place without changing timing, cuts or speeds."""
    if tracks is None or not len(tracks) or not ball.get('hits'):
        return
    points = np.array([p for path in ball['paths'] for p in path], float).reshape(-1, 3)
    points = points[np.argsort(points[:, 0])]
    bounces = {s['hit']: s['bounce'] for s in ball.get('speeds', []) if 'bounce' in s}
    previous = None
    for hit in ball['hits']:
        f, far = hit['frame'], hit['end'] == 'far'
        time = ball['origin'] + f/FPS
        indices = int(time*RATE) + np.arange(-2, 3)
        rows = tracks[indices.clip(0, len(tracks)-1), int(far)]
        rows[(indices < 0) | (indices >= len(tracks))] = 0
        pos = stance(ball['court'], tracks, time, hit['end']) if ball.get('court') else None
        depth = abs(pos[1]) if pos else None
        local = points[abs(points[:, 0]-f) <= 5]
        local[:, 0] -= f
        volley = False
        if previous and previous['end'] != hit['end']:
            start = previous['frame']
            volley = start not in bounces and _airborne(points, start, f, depth)
        args = (rows, local, depth, previous is None, volley, far)
        hit['stroke'] = _stroke(*args, False)
        hit['leftStroke'] = _stroke(*args, True)
        previous = hit
    ball['overlayVersion'] = 1


def refresh_overlay(ball, tracks):
    """Upgrade saved scans without replacing cuts, corrections or speed values."""
    if (not isinstance(ball, dict) or ball.get('overlayVersion') == 1
            or not ball.get('hits') or not ball.get('paths') or tracks is None):
        return
    from launch_fit import supplement
    speeds = ball.get('speeds', [])
    if any(s.get('method') == 'exchange' for s in speeds):
        copy = dict(ball, speeds=[s for s in speeds if s.get('method') != 'exchange'])
        supplement(copy, tracks)
        fitted = {s['hit']: s for s in copy['speeds']}
        for shot in speeds:
            if shot.get('method') == 'exchange':
                new = fitted.get(shot['hit'], {})
                shot['overlayReliable'] = bool(new.get('overlayReliable')
                    and new['launchMps'] == shot.get('launchMps'))
    classify(ball, tracks)
