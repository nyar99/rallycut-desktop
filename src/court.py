"""Fit a regulation singles court to a fixed baseline view, in 960x540 coordinates."""
import cv2 as cv
import numpy as np

# ITF court plan, metres from the net. Positive y is towards the camera.
HALF_WIDTH, BASE, SERVICE = 4.115, 11.885, 6.40
W = HALF_WIDTH
LINES = [[[-W,-BASE],[W,-BASE]], [[-W,BASE],[W,BASE]],
         [[-W,-BASE],[-W,BASE]], [[W,-BASE],[W,BASE]],
         [[-W,-SERVICE],[W,-SERVICE]], [[-W,SERVICE],[W,SERVICE]],
         [[0,-SERVICE],[0,SERVICE]]]


def project(matrix, points):
    a = np.asarray(points, dtype=np.float64)
    return cv.perspectiveTransform(a.reshape(-1,1,2),np.asarray(matrix,dtype='d')).reshape(a.shape)


def ground(court, pixels):
    """For court-surface locations (feet or known bounces), never airborne balls."""
    return project(np.linalg.inv(court['matrix']), pixels)


def intersect(side, cross):
    m,b = side
    a,c = cross
    x = (c-b)/(m-a)
    return [x,m*x+b]


def segments(gray):
    bright = cv.morphologyEx(gray,cv.MORPH_TOPHAT,cv.getStructuringElement(cv.MORPH_ELLIPSE,(9,9)))
    mask = np.uint8((bright>13)&(gray>95))*255
    mask[:210]=0
    found = cv.HoughLinesP(mask,1,np.pi/720,42,minLineLength=68,maxLineGap=14)
    groups = [[],[],[]]
    if found is None:
        return mask,groups
    # A second pass below the crowd prevents short service lines losing votes.
    lower = mask.copy()
    lower[:275] = 0
    extra = cv.HoughLinesP(lower,1,np.pi/720,32,minLineLength=70,maxLineGap=18)
    segments = found.reshape(-1,4)
    if extra is not None:
        segments = np.vstack([segments,extra.reshape(-1,4)])
    py,px = np.where(mask>0)
    for x,y,u,v in segments.astype(float):
        if abs(u-x)<40:
            continue
        m = (v-y)/(u-x)
        b = y-m*x
        mid = m*480+b
        if abs(m)<.10 and mid>235:
            k=0
        elif .13<abs(m)<1.8 and 80<mid<375:
            k=1 if m<0 else 2
        else:
            continue
        if k==0 and mid<255:
            continue
        # Refine a segment against the whole stripe, excluding unrelated lines.
        if abs(u-x)<88:
            continue
        keep = (px>=min(x,u)-80)&(px<=max(x,u)+80)&(py>245)
        xx,yy = px[keep],py[keep]
        for tol in (4.,2.5,2.0):
            ids = np.abs(yy-(m*xx+b))<tol
            if ids.sum()<65:
                break
            X,Y=xx[ids],yy[ids]
            xc=X-X.mean()
            if xc@xc<1:
                break
            m=(xc@Y)/(xc@xc)
            b=Y.mean()-m*X.mean()
        groups[k].append((abs(u-x),m,b))
    for k,items in enumerate(groups):
        unique=[]
        for length,m,b in sorted(items,reverse=True):
            if any(abs((m-a)*480+b-c)<5 and abs(m-a)<.04 for a,c in unique):
                continue
            unique.append((m,b))
        groups[k]=unique[:12 if k==0 else 5]
    return mask,groups


def fit(gray):
    mask,(horizontal,left,right)=segments(gray)
    if not horizontal or not left or not right:
        return None
    distance=cv.distanceTransform(255-mask,cv.DIST_L2,3)
    best=None
    t=np.linspace(.04,.96,80)[:,None]
    # Match baselines and the near service line against both pairs of converging
    # sidelines. The far baseline may be hidden behind the net or a player.
    for base in horizontal:
        yb=base[0]*480+base[1]
        if not 290<yb<532 or yb<max(a*480+b for a,b in horizontal[:3])-16:
            continue
        for service in horizontal:
            ys=service[0]*480+service[1]
            if not 30<yb-ys<180 or abs(service[0]-base[0])>.06:
                continue
            for l in left:
                for r in right:
                    bl,br=intersect(l,base),intersect(r,base)
                    sl,sr=intersect(l,service),intersect(r,service)
                    width=br[0]-bl[0]
                    if not 290<width<1090 or not 0.35*width<sr[0]-sl[0]<.89*width:
                        continue
                    if not 290<(sl[0]+sr[0])/2<670:
                        continue
                    H=cv.getPerspectiveTransform(np.float32([[-W,BASE],[W,BASE],[-W,SERVICE],[W,SERVICE]]),
                                                 np.float32([bl,br,sl,sr]))
                    lines=project(H,LINES)
                    if not np.isfinite(lines).all() or lines[0,0,1]<125 or lines[0,1,0]-lines[0,0,0]<96:
                        continue
                    if not 70<yb-lines[0,:,1].mean()<330:
                        continue
                    pts=np.rint(lines[:,0,None]*(1-t)+lines[:,1,None]*t).astype(int)
                    x,y=pts.transpose(2,0,1)
                    valid=(x>=0)&(x<960)&(y>=0)&(y<540)
                    d=distance[y.clip(0,539),x.clip(0,959)]
                    support=((d<=2.1)&valid).mean(1)
                    score=float(support.mean())
                    if min(support[[1,2,3,5]])<.50 or score<.65:
                        continue
                    # The projected centre service stripe should pass through painted
                    # court below the net, even if the far half is occluded.
                    center_pts=project(H,[[0,y] for y in np.linspace(.8,SERVICE,40)])
                    cx,cy=np.rint(center_pts).astype(int).T
                    offsets=np.arange(-12,13)
                    stripe=distance[cy.clip(0,539)[:,None],(cx[:,None]+offsets).clip(0,959)]
                    weights=np.exp(-stripe**2/4).mean(0)
                    offset=offsets[weights.argmax()]
                    center_score=weights.max()
                    if center_score<.32 or min(support[4],support[5])<.45 or support[:6].mean()<.80:
                        continue
                    score=float(.87*support[:6].mean()+.13*center_score)
                    if best is None or score>best['support']:
                        # Include the service T as an extra correspondence. Small
                        # slope errors in short horizontal lines amplify at centre.
                        xy=np.float64([[-W,BASE],[W,BASE],[-W,SERVICE],[W,SERVICE],
                                       [-W,-BASE],[W,-BASE],[0,SERVICE]])
                        uv=project(H,xy)
                        uv[-1,0]+=offset
                        H=cv.findHomography(xy,uv,method=0)[0]
                        if H is None or not np.isfinite(H).all():
                            continue
                        lines=project(H,LINES)
                        best=dict(matrix=H.tolist(), lines=lines.round(2).tolist(),support=score)
    return best
