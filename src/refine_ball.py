"""Revisit short gaps near likely contacts on the 1080p scan plane."""
import subprocess

import numpy as np
import cv2 as cv

from detect import FF


def windows(paths, events, count):
    """Predict search regions, never observations, from both ends of each flight."""
    known = {f for path in paths for f,_,_ in path}
    targets = {}
    for path in paths:
        for direction in (-1,1):
            edge = path[::-1] if direction>0 else path
            f,x,y = edge[0]
            if not any(abs(f-e)<=13 for e in events):
                continue
            block = np.array(edge[:5])
            if len(block)<4 or abs(block[-1,0]-f)>8:
                continue
            velocity = np.linalg.lstsq((block[1:,0]-f)[:,None],block[1:,1:]-[x,y],rcond=None)[0][0]
            speed = np.linalg.norm(velocity)
            for k in range(1,8):
                j = f+direction*k
                if j in known:
                    break
                if not 0<j<count-1:
                    continue
                pos = [x,y]+velocity*(j-f)
                radius = min(90,8+k*(2+.22*speed))
                targets.setdefault(j,[]).append((*pos,radius))
    return targets


def peaks(before, image, after, regions):
    result = set()
    for x,y,r in regions:
        x0,x1=max(0,int(2*(x-r))),min(1920,int(2*(x+r)))
        y0,y1=max(0,int(2*(y-r))),min(1080,int(2*(y+r)))
        if x1-x0<6 or y1-y0<6:
            continue
        patch=np.s_[y0:y1,x0:x1]
        gray=image[patch]
        delta=cv.subtract(gray,cv.max(before[patch],after[patch]))
        contrast=cv.subtract(gray,cv.blur(gray,(19,19)))
        mask=(delta>6)&(contrast>6)&(gray>77)
        _,_,stats,_=cv.connectedComponentsWithStats(mask.view('u1'),connectivity=8)
        for a,b,w,h,area in stats[1:].tolist():
            if not 3<=area<=480 or max(w,h)>40 or area<.23*w*h:
                continue
            roi=np.s_[b:b+h,a:a+w]
            score=int(delta[roi].max())+int(contrast[roi].max())+min(20,area)
            if score>=45:
                result.add((score,(x0+a+w/2)/2,(y0+b+h/2)/2))
    return sorted(result,reverse=True)[:20]


def collect(src,clip,paths,count,events):
    targets=windows(paths,events,count)
    if not targets:
        return {}
    # Retain surrounding frames for temporal contrast. Index after fps
    # conversion so seeks and fractional source rates match the initial pass.
    frames=sorted({j+k for j in targets for k in (-1,0,1)})
    ranges=[]
    for f in frames:
        if not ranges or f>ranges[-1][1]+1:
            ranges.append([f,f])
        else:
            ranges[-1][1]=f
    select='+'.join(f'between(n,{a},{b})' for a,b in ranges)
    vf=(f"fps=30,trim=end_frame={count},select='{select}',scale=1920:1080:force_original_aspect_ratio=decrease:flags=area,"
        "pad=1920:1080:(ow-iw)/2:(oh-ih)/2,format=gray")
    cmd=[FF,'-nostdin','-loglevel','error','-threads','3','-ss',str(clip[0]),'-i',str(src),
         '-an','-filter_threads','1','-vf',vf,'-frames:v',str(len(frames)),
         '-fps_mode','passthrough','-f','rawvideo','-']
    result={}
    prev=cur=None
    with subprocess.Popen(cmd,stdout=subprocess.PIPE) as proc:
        try:
            for f in frames:
                raw=proc.stdout.read(1920*1080)
                if len(raw)!=1920*1080:
                    break
                nxt=np.frombuffer(raw,'u1').reshape(1080,1920)
                if f-1 in targets:
                    result[f-1]=peaks(prev,cur,nxt,targets[f-1])
                prev,cur=cur,nxt
        finally:
            if proc.poll() is None and len(result)<len(targets):
                proc.kill()
    return result


def extend(paths, candidates):
    """Require coherent motion in two new observations before extending a path."""
    refined = [[list(p) for p in path] for path in paths]
    occupied = {f for path in paths for f,_,_ in path}
    proposals = []
    for index,path in enumerate(paths):
        for direction in (-1,1):
            edge = path[::-1] if direction>0 else path
            f,x,y = edge[0]
            if len(edge)<4 or f+direction not in candidates:
                continue
            _,a,b=edge[3]
            dx,dy=(x-a)/(f-edge[3][0]),(y-b)/(f-edge[3][0])
            added=[]
            quality=0
            for k in range(1,8):
                j=f+direction*k
                if j in occupied or abs(j-(added[-1][0] if added else f))>2:
                    break
                dt=j-(added[-1][0] if added else f)
                best=None
                for score,u,v in candidates.get(j,()):
                    err=np.hypot(u-x-dx*dt,v-y-dy*dt)
                    tol=(2.2+.23*np.hypot(dx,dy))*abs(dt)
                    if err>tol or np.hypot(u-x,v-y)<.6:
                        continue
                    item=(min(score,180)/180-err/tol,u,v)
                    if best is None or item>best:
                        best=item
                if best is None:
                    continue
                q,u,v=best
                quality+=q
                dx=.75*(u-x)/dt+.25*dx
                dy=.75*(v-y)/dt+.25*dy
                x,y=u,v
                added.append([j,x,y])
            if len(added)>=2 and quality>0:
                proposals.append((quality,index,added))
    for _,index,added in sorted(proposals,reverse=True):
        free=[]
        for point in added:
            if point[0] in occupied:
                break
            free.append(point)
        if len(free)>=2:
            refined[index].extend(free)
            refined[index].sort()
            occupied.update(p[0] for p in free)
    return refined
