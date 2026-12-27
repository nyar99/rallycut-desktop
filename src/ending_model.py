"""Estimate the chance that the near player won, independent of player names."""
import numpy as np
from contacts import movement
from court import ground
from detect import RATE
from ending_weights import WEIGHTS
import point_signals


def player_features(tracks, court, end, side):
    # Court-relative displacement is comparable between the two camera angles.
    k=round(end*RATE)
    v=tracks[max(0,k-12):k,side]
    out=[]
    for part in (v[:6],v[6:]):
        ok=part[part[:,4]>.3]
        if len(ok)<4:
            out.extend([0.]*4)
            continue
        xy=ground(court,np.c_[ok[:,0],ok[:,1]+.5*ok[:,3]]*1.5)
        wide=np.median(abs(xy[:,0]))
        depth=np.median(abs(xy[:,1]))
        chase=abs(xy[-1,0]-xy[0,0])
        out.extend([movement(ok)-.5,np.clip((wide-2)/3,-1,1),
                    np.clip((11-depth)/7,-1,1),np.clip((chase-1)/2,-1,1)])
    return np.array(out)

def features(b, tr, a, z, o):
    # Convert detector outputs to categorical direction cues. No heuristic
    # probability magnitudes, game IDs, timestamps or score features in X.
    raw,kind=point_signals.ending(b,z-a,tr)
    direction=np.sign(o['nearWin']-.5)
    reason=o['reason']
    landing=reason in ('unreturned bounce','out bounce','unanswered in-court bounce',
             'possible out bounce','two bounces','passed receiver','chase slowed','possible missed swing')
    f=round(30*(z-a))
    hits=b.get('hits') or []
    h=hits[-1] if hits else None
    age=f-h['frame'] if h else 999
    side=(1 if h['end']=='near' else -1) if h else 0
    last=side if age<90 else 0
    x={'terminal_direction':direction,'landing_direction':direction*landing,
       'original_landing':np.sign(raw-.5) if kind in ('unreturned bounce','possible out bounce') else 0.,
       'net_direction':direction*('net' in reason)*.65,
       'last_hitter':last*.75,'contact_age':last*np.clip((age-48)/42,-1,1)*.65,
       'older_contact':side*.45 if 90<=age<120 else 0.,
       'audio_contact':last*.45 if h and h.get('audio') else 0.}
    layout=b['court']
    net=layout['matrix'][1][2]/layout['matrix'][2][2]
    for key in ('paths','endPaths'):
        tail=[p for p in b[key] if len(p)>=5 and f-58<=p[-1][0]<=f+12]
        v=[0.]*4
        if tail:
            p=np.array(tail[-1],float)
            dt,xp,yp=p[-1]-p[0]
            v=[(p[-1,2]-net)/55, yp/max(1,dt)/6,
               (abs(p[-1,1]-480)-abs(p[0,1]-480))/90,
               (f-p[-1,0]-20)/35]
        for k,val in zip(('height','vertical','outward','gap'),v):
            x[key+'_'+k]=np.clip(val,-1,1)*.42
    difference=player_features(tr,layout,z,0)-player_features(tr,layout,z,1)
    for k,val in zip([p+'_'+q for p in ('early','late') for q in ('swing','wide','net','chase')],difference):
        x[k]=np.clip(val,-1,1)*.6
    return x

def score_signals(ball, tracks, duration):
    evidence = point_signals.measure(ball, tracks, duration)
    if (tracks is None or not len(tracks) or not ball.get('court') or
            ball.get('partial') or 'endPaths' not in ball or 'paths' not in ball):
        return evidence
    from serve_sequence import observe
    serve = observe(ball, evidence, duration)
    if serve:
        evidence['serve'] = serve
    origin = ball['origin']
    values = features(ball, tracks, origin, origin+duration, evidence)
    logit = sum(weight*values[key] for key,weight in WEIGHTS.items())
    if not np.isfinite(logit):
        return evidence
    probability = float(1/(1+np.exp(-np.clip(logit,-30,30))))
    return dict(evidence, nearWin=probability, model='ending-v1')
