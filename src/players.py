"""Two singles court tracks. Coordinates refer to the 640 x 360 padded review plane."""
import hashlib
from pathlib import Path
import sys
import numpy as np
from detect import RATE, read_chunks

HOME = Path(__file__).resolve().parent
MODEL = HOME / 'yolov8n-pose.onnx'
SHA256 = '04f6d2416266f2aba6c5ba8b26de33ed9eba3279f972ac02e33f9f1366547586'
DEFAULT_NET = 48

def session():
    if hashlib.sha256(MODEL.read_bytes()).hexdigest() != SHA256:
        raise ValueError('Pose model checksum mismatch')
    runtime = str(HOME/'runtime')
    if sys.platform == 'win32' and Path(runtime).is_dir() and runtime not in sys.path:
        sys.path.insert(0,runtime)
    import onnxruntime as ort
    ort.disable_telemetry_events()
    options = ort.SessionOptions()
    options.intra_op_num_threads = 4
    options.add_session_config_entry('session.intra_op.allow_spinning','0')
    return ort.InferenceSession(str(MODEL),sess_options=options,providers=['CPUExecutionProvider'])

def unpack(pred, zoom_top=72):
    # YOLOv8 pose: cx, cy, w, h, probability, then 17 COCO (x,y,probability) triples.
    rows = pred[:,pred[4]>.10].T.copy()
    rows = rows[np.isfinite(rows).all(axis=1)]
    if not len(rows): return rows
    zoom = rows[:,1]>360
    # Reject detections clipped at the edge of the magnified tile.
    x,y,w,h = rows[:,:4].T
    ok = ~zoom | ((x-w/2>2)&(x+w/2<638)&(y-h/2>378)&(y+h/2<638))
    rows[zoom,:4] = rows[zoom,:4]*.5 + [160,zoom_top/2-188,0,0]
    rows[zoom,5::3] = rows[zoom,5::3]*.5+160
    rows[zoom,6::3] = rows[zoom,6::3]*.5+zoom_top/2-188
    ok &= (h>=14)&(w>=4)&(h<325)&(w<h*1.8)&(y+h/2<=373)
    ok &= (rows[:,7::3]>.35).sum(axis=1)>=4
    rows = rows[ok]
    if not len(rows): return rows
    # Suppress duplicate boxes both within and across the two tiles.
    lt,rb = rows[:,:2]-rows[:,2:4]/2, rows[:,:2]+rows[:,2:4]/2
    area = rows[:,2]*rows[:,3]
    order = np.argsort(-rows[:,4])
    keep = []
    while len(order) and len(keep)<14:
        i,order = order[0],order[1:]
        keep.append(i)
        inter = np.maximum(0,np.minimum(rb[i],rb[order])-np.maximum(lt[i],lt[order])).prod(1)
        order = order[inter < .43*(area[i]+area[order]-inter)]
    return rows[keep]

def scan(src,progress,stop,*,zoom_top=72,model=None):
    if model is None:model = session()
    key = model.get_inputs()[0].name
    # The spare space in a square input fits an enlarged central strip from
    # the original frame. The second view adds no extra inference pass.
    vf = (f'fps={RATE}:start_time=0,scale=1280:720:force_original_aspect_ratio=decrease:flags=bicubic,'
          'pad=1280:720:(ow-iw)/2:(oh-ih)/2,setsar=1,split=2[a][b];'
          '[a]scale=640:360:flags=area,pad=640:376:0:0:color=0x727272[all];'
          f'[b]crop=640:264:320:{zoom_top}[zoom];[all][zoom]vstack,format=rgb24')
    args = ['-map','0:V:0','-filter_threads','2','-vf',vf,'-f','rawvideo']
    frames=[]
    arr = np.empty((1,3,640,640),np.float32)
    for buf in read_chunks(src,args,640*640*3):
        if stop.is_set(): return None
        frame = np.frombuffer(buf,np.uint8).reshape(640,640,3)
        np.multiply(frame.transpose(2,0,1),np.float32(1/255),out=arr[0])
        pred = model.run(None,{key:arr})[0]
        frames.append(unpack(pred[0],zoom_top))
        if len(frames)%RATE==0: progress(len(frames)/RATE)
    return frames

def feet(rows):
    ankles = rows[:,5:].reshape(-1,17,3)[:,15:]
    ankle_y = np.max(np.where(ankles[:,:,2]>.4,ankles[:,:,1],-1),axis=1)
    bottom = rows[:,1]+rows[:,3]/2
    return np.where(ankle_y>0,.6*ankle_y+.4*bottom,bottom)

def track(frames,net=DEFAULT_NET):
    # Re-associate by predicted position, scale, and detection quality. The
    # labels stay with the court ends after a changeover, not with individuals.
    tracks = np.zeros((len(frames),2,56),np.float32)
    for side in range(2):
        last = -100
        pos = velocity = None
        for i,rows in enumerate(frames):
            if not len(rows): continue
            fy = feet(rows)
            x,h = rows[:,0],rows[:,3]
            distance = abs(x-320)/320
            split = 3.6*net
            if side==0:
                ok = (fy>=split)&(fy<375)&(distance<.99)&(h>=25)
                court_prior = abs(fy-285)/205 + .85*distance
            else:
                ok = (fy<split)&(fy>split*.29)&(distance<.70)&(h<145)
                court_prior = abs(fy-.64*split)/110 + 1.6*distance
            if not ok.any(): continue
            scores = 1.6*rows[:,4]+.25*(rows[:,7::3]>.5).mean(axis=1)-court_prior
            loc = np.stack((x,fy),axis=1)
            dt = i-last
            matched = dt<=RATE
            if matched:
                scale = tracks[last,side,3]
                predicted = pos+velocity*min(dt,2)
                delta = np.linalg.norm(loc-predicted,axis=1)/scale
                size = abs(np.log(h/scale))
                ok &= (delta<.85+.44*dt)&(size<.83)
                # Low-confidence detections can extend but never start a track.
                ok &= (rows[:,4]>.24)|((delta<.55)&(size<.38)&(dt<=3))
                scores -= (1.1*delta+.55*size)/dt
            else:
                ok &= (rows[:,4]>.32)&(scores>-.1)
            if not ok.any(): continue
            best = np.argmax(np.where(ok,scores,-np.inf))
            tracks[i,side]=rows[best]
            velocity = (.5*velocity+.5*(loc[best]-pos)/dt) if matched else np.zeros(2)
            pos,last=loc[best],i
    return tracks

def rollmax(x,r):
    return np.maximum.reduce([np.roll(np.pad(x,r),k)[r:r+len(x)] for k in range(-r,r+1)])

def signals(tracks):
    """Score swing-like arm changes and lateral pushes in body heights.
    A fixed pose translating slowly should have a low score."""
    count=len(tracks)
    quality = np.zeros((count,2),bool)
    scores = np.zeros((count,2),np.float32)
    for side in range(2):
        t=tracks[:,side]
        k=t[:,5:].reshape(count,17,3)
        reliable=k[:,:,2]>.42
        height=np.maximum(t[:,3],1)
        shoulders=k[:,5:7,:2].mean(axis=1)
        hips=k[:,11:13,:2].mean(axis=1)
        valid=(t[:,4]>.20)&reliable[:,[5,6,11,12]].all(axis=1)
        quality[:,side]=valid
        arms=(k[:,9:11,:2]-shoulders[:,None,:])/height[:,None,None]
        wrists=reliable[:,9:11]
        elevated=(arms[:,:,1]<-.095)&wrists
        extended=((abs(arms[:,:,0])>.195)&(arms[:,:,1]<.18)&wrists)
        wide=(abs(k[:,15,0]-k[:,16,0])>.275*height)&reliable[:,15:17].all(1)
        score=scores[:,side]
        for lag in [1,2]:
            if count<=lag: continue
            paired=valid[lag:]&valid[:-lag]
            h=(height[lag:]+height[:-lag])*.5
            lateral=abs(hips[lag:,0]-hips[:-lag,0])/h*RATE/lag
            swing=np.linalg.norm(arms[lag:]-arms[:-lag],axis=2)
            visible=wrists[lag:]&wrists[:-lag]
            reach=(extended|elevated)
            dynamic=(reach[lag:]|reach[:-lag])&visible
            arm=np.max(np.where(dynamic,swing,0),axis=1)
            # Ignore uncorroborated wrist jitter. Reward an overhead motion,
            # an extended arm, or a quick lateral push from a wide stance.
            overhead=((elevated[lag:]|elevated[:-lag])&visible).any(axis=1)
            stance=wide[lag:]|wide[:-lag]
            action=arm*(4.1 if lag==1 else 3.4)+.25*overhead+.12*stance
            run=np.minimum(1.7,lateral/1.65)*np.where(stance,1.,.66)
            value=np.maximum(action,run)
            score[lag:]=np.maximum(score[lag:],np.where(paired,np.minimum(2,value),0))
    return quality,scores

def evidence(quality,scores,sensitivity):
    limit=(1.25,1.,.75)[sensitivity]
    # A second player reacting nearby strengthens moderate evidence.
    corroborated=np.minimum(rollmax(scores[:,0],5),rollmax(scores[:,1],5))
    activity=np.maximum(scores.max(1),corroborated*1.23)
    seen=rollmax(quality.any(1),3)
    # Ignore an isolated noisy frame unless there is a particularly strong action.
    votes=np.convolve((activity>.58*limit).astype(int),np.ones(5),'full')[2:2+len(activity)]
    action=(activity>=limit)&((votes>=2)|(activity>=1.48*limit))
    return action,seen,rollmax(activity,4)>=.50*limit
