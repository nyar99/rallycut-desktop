"""Locate racquet contacts independently of whether a bounce can be measured."""
import numpy as np
from detect import RATE
from shot_speed import FPS, uninterrupted


def movement(rows):
    """Wrist displacement relative to the shoulder, in body heights."""
    if len(rows)<2:
        return 0.
    joints=rows[:,5:].reshape(-1,17,3)
    arms=(joints[:,9:11,:2]-joints[:,5:7,:2])/np.maximum(1,rows[:,3,None,None])
    ok=(joints[:,9:11,2]>.28)&(joints[:,5:7,2]>.28)
    motion=np.linalg.norm(np.diff(arms,axis=0),axis=2)
    return min(1.,float(np.max(motion*(ok[1:]&ok[:-1])))*2.5)


def cues(points,tracks,time,f,side):
    k=int(time*RATE)
    rows=tracks[max(0,k-1):k+3,side]
    rows=rows[rows[:,4]>.22]
    swing=movement(rows)
    if len(rows):
        x,y,w,h=np.median(rows[:,:4],axis=0)*1.5
    else:
        x,y,h=480,250 if side else 320,45 if side else 180
    local=points[(points[:,0]>=f-11)&(points[:,0]<=f+11)]
    if not len(local):
        return swing,0.,0.,0.
    dt=local[:,0]-f
    dx=abs(local[:,1]-x)
    dy=abs(local[:,2]-(y-.18*h))
    dist=np.hypot(dx/(h+.001),dy/(h+.001))
    if not len(rows):
        dist=np.maximum(dy/h,dx/200)+.3
    proximity=np.maximum(0,1-dist*.68)*np.exp(-abs(dt)/13)
    reach=float(proximity.max())
    if len(rows):
        wrists=rows[:,5:].reshape(-1,17,3)[:,9:11]
        wrists=wrists[wrists[:,:,2]>.32,:2]*1.5
        if len(wrists):
            gap=np.linalg.norm(local[:,None,1:]-wrists,axis=2).min(axis=1)/h
            reach=max(reach,float(np.max(np.maximum(0,1-gap)*np.exp(-abs(dt)/11))))
    pre=local[dt<=0]
    post=local[dt>=0]
    turn=0.
    if len(pre)>=2 and len(post)>=2 and pre[-1,0]>=f-7 and post[0,0]<=f+7:
        def velocity(arr):
            return (arr[-1,1:]-arr[0,1:])/(arr[-1,0]-arr[0,0])
        a,b=velocity(pre[-4:]),velocity(post[:4])
        turn=float(np.clip((1-a@b/max(1.,np.linalg.norm(a)*np.linalg.norm(b)))*.65,0,1))
    # Flight usually contracts in the image travelling away from the camera.
    flight=0.
    if len(post)>=3:
        speed=np.linalg.norm(post[-1,1:]-post[0,1:])/(post[-1,0]-post[0,0])
        flight=float(np.clip((8-speed)/5 if side else (speed-3)/8,0,1))
    return swing,reach,turn,flight


def detect_hits(paths, tracks, origin, count, impacts, anchors=()):
    if tracks is None or not paths or sum(map(len,paths))<5:
        return []
    points=np.asarray([p for path in paths for p in path],float)
    seeds=[]
    if impacts is not None:
        times,strengths=impacts
        local=(times-origin)*FPS
        ids=np.where((local>=0)&(local<count))[0]
        seeds=[(float(local[i]),float(strengths[i])) for i in ids]
    # Also test sharp turns without a clear impact sound.
    for p,q in zip(paths,paths[1:]):
        if q[0][0]-p[-1][0]<=9:
            mid=(q[0][0]+p[-1][0])/2
            if not any(abs(mid-t)<5 for t,_ in seeds):
                seeds.append((mid,0.))
    # A split at the player can hide both the turn and the impact sound.
    # Consider the start of the outgoing segment, then check the pose and
    # whether it fits between two opponent contacts.
    departures=set()
    for p,q in zip(paths,paths[1:]):
        first=q[0][0]
        if first-p[-1][0]>=5 and len(q)>=7:
            departures.add(first)
            if not any(abs(first-t)<4 for t,_ in seeds):
                seeds.append((first,0.))
    # A bounce rises from the court while retaining lateral direction.
    # Treat sounds there as weaker evidence even if a player is close.
    bounces=[]
    for j in range(3,len(points)-3):
        f,x,y=points[j]
        a,b=points[j-3],points[j+3]
        if (y>253 and b[0]-a[0]<=9 and y-max(a[2],b[2])>3
                and (x-a[1])*(b[1]-x)>-30 and y==points[j-2:j+3,2].max()):
            bounces.append(f)
    options=[]
    for t,strength in seeds:
        for side in (0,1):
            # Camera microphone is behind the near player.
            center=round(t-(3 if side else 1)) if strength else round(t)
            best=None
            for f in range(max(0,center-2),min(count,center+3)):
                swing,reach,turn,flight=cues(points,tracks,origin+f/FPS,f,side)
                sound=min(1.,max(0.,(strength-7)/15))
                score=1.9*sound+1.2*swing+1.4*reach+.72*turn+.44*flight
                if any(abs(center-j)<=4 for j in bounces):
                    score-=1.75
                # Do not award the toss itself as a strike.
                if f<=points[0,0]+5 and points[0,2]-points[4,2]>8 and abs(points[4,1]-points[0,1])<20:
                    score-=2.
                if f>points[-1,0]+10:
                    score-=.8
                leaving=any(abs(j-f)<=3 for j in departures)
                if leaving and flight>.4 and reach>.27:
                    score+=.55
                if (not strength and leaving and reach>=.35 and
                        swing>=.42 and flight>=.45):
                    score+=.45
                score-=.11*abs(f-center)
                # A serve toss climbs slowly ahead of the first fast flight.
                if len(points) and f<points[0,0]+4 and points[0,2]>225 and flight<.3:
                    score-=1.35
                # At the far baseline foreshortening can make two opposing
                # shots look almost continuous. A well-timed swing and nearby
                # moving ball should outweigh that weak negative cue.
                if uninterrupted(points,f):
                    score-=.32 if side and reach>.48 and swing>.48 and sound>.22 else 1.25
                if side and reach>.45 and flight>.4 and strength>=12:
                    score+=.48
                if not side and sound>.65 and reach>.6 and swing>.6:
                    score+=.35
                if not side and strength>=18 and leaving and reach>.6:
                    score+=.7
                supported = any(abs(q['hit']-f)<=2 and (q['end']=='far')==bool(side) for q in anchors)
                if supported:
                    score+=2.1
                visual = (leaving and swing>=.42 and flight>=.45 and reach>=.35)
                visual |= turn>=.65 and swing>=.45 and reach>=.4
                if not supported and not strength and not visual:
                    continue
                if strength>21 and f<75 and reach>.3 and swing>.65:
                    score+=.6
                if strength>15 and reach>=.4 and not swing and flight>.4:
                    score+=.45
                if not supported and reach<.08 and (sound<.5 or swing<.4):
                    continue
                if best is None or score>best[0]:
                    best=(score,f,side,strength)
            if best and best[0]>1.75:
                options.append(best)
    # Singles exchanges normally alternate ends. Retain a restart after a pause.
    options.sort(key=lambda e:e[1])
    states=[]
    for idx,(score,f,side,strength) in enumerate(options):
        prior=(0.,[])
        for j,(_,prev,s,_) in enumerate(options[:idx]):
            gap=f-prev
            if gap<14 or (side==s and gap<53):
                continue
            value,chain=states[j]
            # Reward plausible exchange intervals. Avoid inserting a spurious
            # return just a few frames after a bounce or the end of a rally.
            bonus=-.55
            if side!=s and 19<=gap<=62:
                bonus=.85+.36*max(0.,1-abs(gap-38)/18)
            if value+bonus>prior[0]:
                prior=(value+bonus,chain)
        states.append((prior[0]+score-3.04,prior[1]+[idx]))
    _,chosen=max(states+[(0.,[])])
    # A ball rolling past a stationary player after the rally also makes
    # a sharp sound. Without a following exchange require swing evidence.
    if chosen:
        _,f,side,strength=options[chosen[-1]]
        swing,reach,turn,flight=cues(points,tracks,origin+f/FPS,f,side)
        supported=any(abs(q['hit']-f)<=2 and (q['end']=='far')==bool(side) for q in anchors)
        if not supported and ((swing<.38 and reach<.55 and f>=points[-1,0]-12) or
                              (swing<.45 and turn>.75 and not side and f>=points[-1,0]-12) or
                              (strength<14 and uninterrupted(points,f))):
            chosen.pop()
    return [dict(frame=options[i][1],end='far' if options[i][2] else 'near',
                 audio=bool(options[i][3])) for i in chosen]
