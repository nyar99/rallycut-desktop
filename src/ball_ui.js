// Paths are in 960 x 540 video pixels at 30 fps relative to the source cut.
function ballData(clip){
 const row=vision.get(key(clip))
 return row?.ball || (row?.paths?.length ? row : null)
}
let scanningBall=false
function ballControls(){
 const clip=clips[current],d=clip&&ballData(clip)
 const area=$('ballActions')
 area.replaceChildren()
 $('ballPanel').hidden=skips||!clip||(!d&&!canScanBall)
 if($('ballPanel').hidden)return
 const info=document.createElement('small')
 const paths=d?.paths||[],contacts=d?.contacts||[]
 const hits=contacts.filter(e=>e.box)
 info.textContent=paths.length?paths.length+' ball segments · '+hits.length+' possible far return'+(hits.length===1?'':'s'):'No tracked ball here'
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
 $('scanBall').disabled=scanningBall
 $('scanBall').textContent=scanningBall?'Tracking…':'Scan clip'
}
$('scanBall').onclick=async()=>{
 if(!ready||scanningBall||!clips[current])return
 const range=clips[current],k=key(range)
 scanningBall=true;ballControls()
 try{
  const ball=await post('ball',range)
  const old=vision.get(k)||{}
  // Retain extra zoomed player detections from the full match pass.
  for(const e of ball.contacts){
   const match=old.ball?.contacts?.find(p=>p.box&&Math.abs(p.frame-e.frame)<=2&&!old.ball.origin)
   if(match&&!e.box&&e.motion!=='still')e.box=match.box
  }
  vision.set(k,{...old,ball})
  epoch++;trackPart=-1;trackData=[];lastDraw=''
 }catch(error){message(error.message,true)}
 finally{scanningBall=false;ballControls()}
}
function drawBall(){
 if(!$('showBall').checked||skips)return
 const t=v.currentTime
 const clip=clips.find(([x,y])=>x<=t&&t<y)
 if(!clip)return
 const d=ballData(clip)
 if(!d)return
 const f=Math.round((t-(d.origin??clip[0]))*30)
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
