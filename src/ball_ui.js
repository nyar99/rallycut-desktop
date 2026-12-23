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
   vision.set(k,{...vision.get(k),ball})
   lastDraw=''
  }
 }catch(error){message(error.message,true)}
 finally{scanningBall='';cancelScan=false;ballControls()}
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
  const shot=overlayShots(d).findLast(s=>f>=s.hit&&f<speedEnd(d,s))
  if(shot){
   ctx.save()
   ctx.translate(526,16)
   ctx.fillStyle='#0d2849';ctx.fillRect(0,0,96,33)
   ctx.fillStyle='#41e2db';ctx.fillRect(0,0,96,2)
   ctx.fillStyle='#bdf943';ctx.font='bold 17px system-ui'
   ctx.textAlign='center';ctx.textBaseline='middle'
   ctx.fillText(speedLabel(shot),48,18,88)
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
function overlayShots(data){
 return launchShots(data).filter(s=>s.method!=='timing'||$('includeTiming').checked)
}
$('includeTiming').onchange=()=>{lastDraw='';ballControls()}
function speedEnd(data,shot){
 const next=data.hits?.find(h=>h.frame>shot.hit)
 return Math.min(shot.hit+39,next?.frame??Infinity)
}
function speedExport(){
 const unit=$('speedUnit').value
 const rows=clips.map(clip=>{
  const data=ballData(clip),shots=overlayShots(data)
  const times=shots.map(s=>data.origin-clip[0]+s.hit/30)
  return shots.map((s,i)=>[times[i],Math.min(data.origin-clip[0]+speedEnd(data,s)/30,times[i+1]??Infinity,clip[1]-clip[0]),
    Math.round(s.launchMps*(unit==='mph'?2.236936:3.6))])
 })
 return rows.some(row=>row.length)?{unit,rows}:null
}
function speedLabel(shot){
 const unit=$('speedUnit').value
 return Math.round(shot.launchMps*(unit==='mph'?2.236936:3.6))+' '+unit
}
function reviewHits(data){
 const speeds=launchShots(data)
 if(!data?.hits)return speeds
 return data.hits.map(h=>speeds.find(s=>s.hit===h.frame&&s.end===h.end)||
   {hit:h.frame,end:h.end})
}
function setupSpeeds(data){
 const shots=reviewHits(data),list=$('shotList')
 const available=clips.some(c=>launchShots(ballData(c)).length)
 $('includeSpeed').disabled=!available
 $('speedPanel').hidden=$('ballPanel').hidden||(!available&&!data)
 if($('speedPanel').hidden)return
 const previous=list.dataset.clip===key(clips[current])?list.value:''
 list.dataset.clip=key(clips[current])
 list.replaceChildren()
 shots.forEach((s,i)=>list.add(new Option((i+1)+' · '+(s.end==='near'?'Near':'Far')+(s.launchMps?' ≈ '+speedLabel(s)+(s.method?' · '+methodLabel(s):''):' · hit only'),String(i))))
 if(previous&&shots[+previous])list.value=previous
 list.hidden=$('replayShot').hidden=!shots.length
 $('speedCSV').hidden=!available
 $('hitsCSV').hidden=!clips.some(c=>ballData(c)?.hits?.length)
 $('speedNote').textContent=shots.length?shots.length+' hits · '+launchShots(data).length+' speeds · '+overlayShots(data).length+' shown':
  !tracking?'Load poses and rescan for speeds':!data?.speeds||data.speeds.length?'Scan with audio for off-racquet speeds':'No clear hit and bounce with synced audio'
}
$('speedUnit').onchange=()=>{lastDraw='';ballControls()}
$('replayShot').onclick=()=>{
 const clip=clips[current],data=clip&&ballData(clip),shot=reviewHits(data)[+$('shotList').value]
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
 const lines=['clip,hit,hitter_end,contact_source_s,estimated_off_racquet_mph,estimated_off_racquet_kmh,method']
 clips.forEach((clip,i)=>{
  const data=ballData(clip)
  reviewHits(data).forEach((s,j)=>lines.push([i+1,j+1,s.end==='near'?'near':'far',
   (data.origin+s.hit/30).toFixed(3),s.launchMps?Math.round(s.launchMps*2.236936):'',
   s.launchMps?Math.round(s.launchMps*3.6):'',s.launchMps?(s.method||'observed_bounce'):''].join(',')))
 })
 download(lines.join('\r\n')+'\r\n','text/csv','.hits.csv')
}
