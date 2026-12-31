// Paths are in 960 x 540 video pixels at 30 fps relative to the source cut.
function ballData(clip){
 const row=vision.get(key(clip))
 return row?.ball || (row?.paths?.length ? row : null)
}
let scanningBall='',cancelScan=false
function ballControls(){
 const clip=clips[current],d=clip&&ballData(clip)
 const area=$('ballActions')
 area.replaceChildren()
 $('ballPanel').hidden=skips||!clip||(!d&&!canScanBall)
 setupSpeeds(d)
 if($('ballPanel').hidden)return
 const info=document.createElement('small')
 const paths=d?.paths||[],contacts=d?.contacts||[]
 const hits=contacts.filter(e=>e.box)
 info.textContent=paths.length?paths.length+' ball segments · '+hits.length+' possible far return'+(hits.length===1?'':'s'):'No tracked ball here'
 if(d?.version===1){
  info.textContent=(d.court?'Court found':'Court missing')+' · '+(d.partial?'Rescan extended clip':Math.round(100*d.observed/d.frames)+'% of frames tracked')
  if(d.poseFilter)info.textContent+=' · Pose filter on'
  if(!d.partial&&d.signals?.model==='ending-v1')info.textContent+=' · Rally classifier on'
  info.title='Frames with a ball detection, including possible false detections. '+(d.poseFilter?'Uses available player and wrist positions to reduce false tracks.':'Scan with poses loaded to filter player movement.')
 }else if(!d) info.textContent='Scan to locate the court and ball'
 if(clip[1]-clip[0]>60)info.textContent+=' · Scan limit 60 s per clip'
 area.append(info)
 function jump(label,frame,title){
  const button=document.createElement('button')
  button.textContent=label;button.title=title
  button.onclick=()=>{
   if(!ready||clips[current]!==clip)return
   $('showBall').checked=true
   stop();v.currentTime=Math.max(clip[0],(d.origin??clip[0])+frame/30-.65)
   mode='single';stopAt=Math.min(clip[1],(d.origin??clip[0])+frame/30+1.15);play()
  }
  area.append(button)
 }
 if(paths.length)jump('First flight',paths[0][0][0],'Replay the first tracked movement')
 for(const e of hits)jump((e.poseSamples?'Linked pose +':'Return? +')+((d.origin??clip[0])-clip[0]+e.frame/30).toFixed(1)+'s',e.frame,e.poseSamples?'Far player tracked in '+e.poseSamples+' frames around a possible return':'Ball approaches and leaves near a detected far player')
 if(contacts.length>hits.length){
  const uncertain=contacts.filter(e=>!e.box)
  for(const e of uncertain)jump((e.motion==='still'?'Still? +':'Check +')+((d.origin??clip[0])-clip[0]+e.frame/30).toFixed(1)+'s',e.frame,e.motion==='still'?'Little torso or arm movement during ball flight. Check for occlusion.':'Possible return from ball movement only. Far player not verified.')
 }
 $('scanBall').hidden=!canScanBall||clip[1]-clip[0]>60
 $('scanBall').disabled=!!scanningBall
 $('scanBall').textContent=scanningBall||'Scan clip'
 $('scanAll').hidden=!canScanBall
 $('scanAll').disabled=cancelScan
 $('scanAll').textContent=scanningBall?(cancelScan?'Stopping…':'Stop after clip'):'Scan all'
 $('scanAll').title='Scan kept clips up to 60 seconds each. Save the project to keep results.'
}
$('scanBall').onclick=()=>scanClips([clips[current]])
$('scanAll').onclick=()=>{
 if(scanningBall){cancelScan=true;ballControls();return}
 scanClips(clips.filter(([a,b])=>b-a<=60))
}
async function scanClips(queue){
 if(!ready||scanningBall||!queue[0])return
 try{
  for(const [i,range] of queue.entries()){
   if(cancelScan||!ready)break
   scanningBall='Scanning '+(i+1)+'/'+queue.length
   ballControls()
   const k=key(range)
   const ball=await post('ball',range)
   if(!clips.some(c=>key(c)===k))continue
   const previous=ballData(range)
   for(const h of ball.hits||[]){
    const old=previous?.hits?.find(o=>o.end===h.end&&o.correction&&
      Math.abs((previous.origin-ball.origin)*30+o.frame-h.frame)<=2)
    if(old)h.correction=old.correction
   }
   vision.set(k,{...vision.get(k),ball})
   lastDraw=''
  }
 }catch(error){message(error.message,true)}
 finally{scanningBall='';cancelScan=false;ballControls();if(clips[current]&&!skips){highlight();buttons()}}
}
function drawBall(){
 if(skips)return
 const t=v.currentTime
 const clip=clips.find(([x,y])=>x<=t&&t<y)
 if(!clip)return
 const d=ballData(clip)
 if(!d)return
 if($('showCourt').checked&&d.court?.lines){
  ctx.save();ctx.scale(2/3,2/3)
  ctx.beginPath()
  for(const [[x,y],[u,w]] of d.court.lines){
   ctx.moveTo(x,y);ctx.lineTo(u,w)
  }
  ctx.strokeStyle='#01373688';ctx.lineWidth=3;ctx.stroke()
  ctx.strokeStyle='#43ffe2';ctx.lineWidth=1.5;ctx.stroke()
  ctx.restore()
 }
 const f=Math.round((t-(d.origin??clip[0]))*30)
 if($('showSpeed').checked){
  const shot=overlayShots(d,clip).findLast(s=>f>=s.hit&&f<speedEnd(d,s))
  if(shot){
   ctx.save()
   const label=shot.label,speed=shot.launchMps
   const width=Math.max(99,20+8*label.length),height=label&&speed?52:33
   ctx.translate(622-width,16)
   ctx.fillStyle='#0d2849';ctx.fillRect(0,0,width,height)
   ctx.fillStyle='#41e2db';ctx.fillRect(0,0,width,2)
   ctx.textAlign='center';ctx.textBaseline='middle'
   if(label){
    ctx.fillStyle='#fff';ctx.font='bold 14px system-ui'
    ctx.fillText(label,width/2,speed?15:18,width-10)
   }
   if(speed){
    ctx.fillStyle='#bdf943';ctx.font='bold 17px system-ui'
    ctx.fillText(speedLabel(shot),width/2,label?36:18,width-10)
   }
   ctx.restore()
  }
 }
 if(!$('showBall').checked)return
 const path=d.paths.find(p=>p.length&&p[0][0]<=f&&p.at(-1)[0]>=f)
 const contact=d.contacts?.find(e=>Math.abs(f-e.frame)<=8)
 ctx.save();ctx.scale(2/3,2/3)
 if(contact){
  const box=contact.box
  ctx.strokeStyle=box?'#5beaff':'#ffbb58';ctx.lineWidth=2
  if(box&&!contact.poseSamples){
   const [x,y,w,h]=box
   ctx.setLineDash([4,3]);ctx.strokeRect(x-w/2-4,y-h/2-4,w+8,h+8);ctx.setLineDash([])
  }
  const x=Math.max(0,Math.min(765,contact.x-88)),y=Math.max(0,contact.y-84)
  ctx.fillStyle='#102c29ed';ctx.fillRect(x,y,194,24)
  ctx.fillStyle=ctx.strokeStyle;ctx.font='bold 15px system-ui'
  ctx.fillText(contact.poseSamples?(contact.motion==='moving'?'Moving · ':'Linked pose · ')+contact.poseSamples+' frames':box?'Possible far return':contact.motion==='still'?'Still · check view':'Ball only · check hit',x+7,y+17)
 }
 if(path){
  const pts=path.filter(([j])=>j<=f&&j>=f-9)
  if(!pts.length){ctx.restore();return}
  ctx.lineCap='round';ctx.lineJoin='round';ctx.beginPath()
  for(const [,x,y] of pts)ctx.lineTo(x,y)
  ctx.lineWidth=5;ctx.strokeStyle='#142e3a';ctx.stroke()
  ctx.lineWidth=2.6;ctx.strokeStyle='#ffdf36';ctx.stroke()
  const [j,x,y]=pts.at(-1)
  if(j===f){
   ctx.beginPath();ctx.arc(x,y,9,0,Math.PI*2)
   ctx.lineWidth=4;ctx.strokeStyle='#172d39';ctx.stroke()
   ctx.lineWidth=2.4;ctx.strokeStyle='#ffdf36';ctx.stroke()
  }
 }
 ctx.restore()
}

function launchShots(data){
 return (data?.speeds||[]).filter(s=>Number.isFinite(s.launchMps))
}
function methodLabel(shot){
 return ({exchange:'Exchange fit',partial:'Partial flight',timing:'Timing only'})[shot.method]||'Observed bounce'
}
// Preview and export share the same independent evidence checks.
function overlayShots(data,clip){
 const result=[]
 for(const shot of reviewHits(data,clip)){
  if(shot.correction==='miss')continue
  const reliable=shot.method==='exchange'?shot.overlayReliable===true:
    !shot.method&&Number.isFinite(shot.bounce)&&shot.bounce>shot.hit
  const launchMps=reliable&&Number.isFinite(shot.launchMps)?shot.launchMps:null
  const label=(shot.correction||shot.showStroke)&&shot.stroke!=='unknown'?shotNames[shot.stroke]||'':''
  if(label||launchMps)result.push({...shot,label,launchMps})
 }
 return result
}
function speedEnd(data,shot){
 const next=data.hits?.find(h=>h.frame>shot.hit)
 return Math.min(shot.hit+39,next?.frame??Infinity)
}
function speedExport(){
 const unit=$('speedUnit').value
 const rows=clips.map(clip=>{
  const data=ballData(clip),shots=overlayShots(data,clip)
  const times=shots.map(s=>data.origin-clip[0]+s.hit/30)
  return shots.map((s,i)=>[times[i],Math.min(data.origin-clip[0]+speedEnd(data,s)/30,times[i+1]??Infinity,clip[1]-clip[0]),
    s.launchMps?Math.round(s.launchMps*(unit==='mph'?2.236936:3.6)):null,...(s.label?[s.label]:[])])
 })
 return rows.some(row=>row.length)?{unit,rows}:null
}
function speedLabel(shot){
 const unit=$('speedUnit').value
 return Math.round(shot.launchMps*(unit==='mph'?2.236936:3.6))+' '+unit
}
const shotNames={
 serve:'Serve',forehand:'Forehand',backhand:'Backhand',overhead:'Overhead',
 'forehand slice':'Forehand slice','backhand slice':'Backhand slice',
 'forehand volley':'Forehand volley','backhand volley':'Backhand volley',
 'forehand slice volley':'Forehand slice volley','backhand slice volley':'Backhand slice volley',
 volley:'Volley',unknown:'Unclear',miss:'No hit'
}
for(const [id,name] of Object.entries(shotNames))$('correctStroke').add(new Option(name,id))
function prediction(h,near,opening){
 const player=['A','B'].includes(near)?(h.end==='near'?near:near==='A'?'B':'A'):''
 if(opening)return {player,predicted:'serve',showStroke:true}
 const left=player?rules['left'+player]:rules.leftA&&rules.leftB
 const cue=left?h.leftStroke:h.stroke
 if(!cue)return {player,predicted:''}
 if(!player&&!!rules.leftA!==!!rules.leftB&&cue.kind!=='serve')return {player,predicted:'unknown'}
 const tag=cue.kind==='unknown'&&cue.volley?'volley':
   cue.kind+(cue.slice?' slice':'')+(cue.volley?' volley':'')
 return {player,showStroke:cue.overlay===true,predicted:Object.hasOwn(shotNames,tag)?tag:'unknown'}
}
function reviewHits(data,clip){
 const speeds=launchShots(data)
 if(!data?.hits)return speeds
 const near=clip&&vision.get(key(clip))?.near
 // A point clip starts with a serve, even when the toss is occluded.
 const firstAttempt=clip&&vision.get(key(clip))?.reviewedEnding==='First fault'
 const opening=clip&&(firstAttempt||decisions.get(key(clip))!=='-')?data.hits.find(h=>h.correction!=='miss'):null
 return data.hits.map(h=>{
  const {player,predicted,showStroke}=prediction(h,near,h===opening)
  const correction=Object.hasOwn(shotNames,h.correction)?h.correction:''
  return {...speeds.find(s=>s.hit===h.frame&&s.end===h.end),
   hit:h.frame,end:h.end,player,predicted,showStroke,correction,stroke:correction||predicted}
 })
}
function syncStroke(){
 const clip=clips[current],data=clip&&ballData(clip)
 const hit=data?.hits?.[+$('shotList').value]
 const control=$('correctStroke')
 control.hidden=!hit
 if(!hit)return
 const {predicted}=reviewHits(data,clip)[+$('shotList').value]
 control.options[0].textContent=predicted?'Auto · '+shotNames[predicted]:'Set shot type'
 control.value=hit.correction||''
}
$('shotList').onchange=syncStroke
$('correctStroke').onchange=()=>{
 const data=ballData(clips[current]),hit=data?.hits?.[+$('shotList').value]
 if(!hit)return
 if($('correctStroke').value)hit.correction=$('correctStroke').value
 else delete hit.correction
 lastDraw='';ballControls()
}
function setupSpeeds(data){
 const shots=reviewHits(data,clips[current]),list=$('shotList')
 const available=clips.some(c=>launchShots(ballData(c)).length)
 $('includeSpeed').disabled=!clips.some(c=>overlayShots(ballData(c),c).length)
 $('speedPanel').hidden=$('ballPanel').hidden||(!available&&!data)
 if($('speedPanel').hidden)return
 const previous=list.dataset.clip===key(clips[current])?list.value:''
 list.dataset.clip=key(clips[current])
 list.replaceChildren()
 shots.forEach((s,i)=>list.add(new Option((i+1)+' · '+(s.end==='near'?'Near':'Far')+(s.stroke?' · '+shotNames[s.stroke]+(s.correction?' ✓':''):'')+(s.launchMps?' ≈ '+speedLabel(s)+(s.method?' · '+methodLabel(s):''):' · hit only'),String(i))))
 if(previous&&shots[+previous])list.value=previous
 syncStroke()
 list.hidden=$('replayShot').hidden=!shots.length
 $('speedCSV').hidden=!available
 $('hitsCSV').hidden=!clips.some(c=>ballData(c)?.hits?.length)
 $('speedNote').textContent=shots.length?shots.length+' hits · '+launchShots(data).length+' speeds · '+overlayShots(data,clips[current]).length+' alerts':
  !tracking?'Load poses and rescan for speeds':!data?.speeds||data.speeds.length?'Scan with audio for off-racquet speeds':'No clear hit and bounce with synced audio'
}
$('speedUnit').onchange=()=>{lastDraw='';ballControls()}
$('replayShot').onclick=()=>{
 const clip=clips[current],data=clip&&ballData(clip),shot=reviewHits(data,clip)[+$('shotList').value]
 if(!ready||!shot)return
 $('showSpeed').checked=true
 stop();v.currentTime=Math.max(clip[0],data.origin+shot.hit/30-.4)
 mode='single';stopAt=Math.min(clip[1],data.origin+(shot.bounce??(shot.hit+12))/30+.55);play()
}
$('speedCSV').onclick=()=>{
 const lines=['clip,shot,hitter_end,contact_source_s,bounce_source_s,estimated_off_racquet_mph,estimated_off_racquet_kmh,estimated_horizontal_avg_mph,estimated_horizontal_avg_kmh,method']
 clips.forEach((clip,i)=>{
  const data=ballData(clip)
  launchShots(data).forEach((s,j)=>lines.push([i+1,j+1,s.end==='near'?'near':'far',
   (data.origin+s.hit/30).toFixed(3),Number.isFinite(s.bounce)?(data.origin+s.bounce/30).toFixed(3):'',
   Math.round(s.launchMps*2.236936),Math.round(s.launchMps*3.6),
   Number.isFinite(s.mps)?Math.round(s.mps*2.236936):'',Number.isFinite(s.mps)?Math.round(s.mps*3.6):'',
   s.method||'observed_bounce'].join(',')))
 })
 download(lines.join('\r\n')+'\r\n','text/csv','.speeds.csv')
}
$('hitsCSV').onclick=()=>{
 const lines=['clip,hit,hitter_end,contact_source_s,estimated_off_racquet_mph,estimated_off_racquet_kmh,method,player,shot_type,prediction,correction']
 clips.forEach((clip,i)=>{
  const data=ballData(clip)
  reviewHits(data,clip).forEach((s,j)=>lines.push([i+1,j+1,s.end==='near'?'near':'far',
   (data.origin+s.hit/30).toFixed(3),s.launchMps?Math.round(s.launchMps*2.236936):'',
   s.launchMps?Math.round(s.launchMps*3.6):'',s.launchMps?(s.method||'observed_bounce'):'',
   s.player,s.stroke,s.predicted,s.correction].join(',')))
 })
 download(lines.join('\r\n')+'\r\n','text/csv','.hits.csv')
}
