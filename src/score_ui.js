function tally(events,tb,two,single=false,gameMode='no-ad',setBreak=single?'open':'none'){
 const games=[0,0],p=[0,0],history=[]
 let ended=false,inBreak=tb
 for(const w of events){
  if(ended)return {error:'Extra points after the period ended.'}
  const k=w==='A'?0:1
  p[k]++
  if(inBreak){
   const target=tb?10:Number(setBreak)
   ended=p[k]>=target&&(p[k]-p[1-k]>=2)
   if(ended&&!tb)games[k]++
   continue
  }
  if(p[k]>=4&&(gameMode==='no-ad'||p[k]-p[1-k]>=2)){
   games[k]++;p.fill(0)
   history.push(games.join('–'))
   ended=games[k]>=6&&games[k]-games[1-k]>=2
   inBreak=games[0]===6&&games[1]===6&&setBreak!=='none'
  }
 }
 return {games,p,ended,inBreak,history}
}
function pointText([a,b],mode){
 if(mode==='ad'&&Math.min(a,b)>=3)return a===b?'Deuce':'Advantage '+(a>b?'A':'B')
 return [a,b].map(n=>[0,15,30,40][n]).join('–')
}
function expectedCourt(events,tie,two,single=false,gameMode='no-ad',setBreak){
 if(events.includes(''))return ''
 const state=tally(events.join('').replaceAll('-',''),tie,two,single,gameMode,setBreak)
 if(state.error||state.ended)return ''
 const [a,b]=state.p
 if(!state.inBreak&&gameMode==='no-ad'&&a===3&&b===3)return 'Deciding point · either side'
 return (a+b)%2?'Left · odd':'Right · even'
}
function scoreCards(labels,q,rules,firstServer=''){
 if(!rules.formatConfirmed)throw Error('Set your match format first.')
 if(labels.includes(''))throw Error('Label every kept clip before exporting the score. Use No point for non-scoring clips.')
 const names=['A','B'].map(k=>{
  const label=(rules['player'+k]||'Player '+k).normalize('NFC').toUpperCase().replaceAll("'","’")
  return [...label.replace(/[^\p{L}\p{N} .’-]/gu,'').trim()].slice(0,12).join('')||k
 })
 let server=firstServer,period=-1,state,events=''
 function card(){
  const {games,p,inBreak}=state
  const caption=period>=2?'TIEBREAK '+(period-1):'SET '+(period+1)+(inBreak?'  TIEBREAK':'')
  const points=p.map((n,k)=>inBreak?String(n):n>3&&n>p[1-k]?'AD':String([0,15,30,40][Math.min(n,3)]))
  const turn=state.history.length+(inBreak?Math.floor((p[0]+p[1]+1)/2):0)
  const serve=server&&!state.ended?(turn%2?(server==='A'?'B':'A'):server):''
  return {names,caption,points,games:games.map(String),serve}
 }
 const cards=[]
 for(let i=0;i<labels.length;i++){
  const k=q.findIndex(n=>n>i)-1
  if(k!==period){
   if(k>=2)server=''
   else if(state&&server&&state.games.reduce((a,b)=>a+b,0)%2)server=server==='A'?'B':'A'
   period=k;events=''
   state=tally('',k>=2,true,rules.singleSet,rules.gameMode,rules.setBreak)
  }
  cards.push(card())
  if(labels[i]!=='-')events+=labels[i]
  state=tally(events,k>=2,true,rules.singleSet,rules.gameMode,rules.setBreak)
  if(state.error)throw Error('Check the scoring or period start at clip '+(i+1)+'.')
 }
 cards.push(card())
 return cards
}
function receiverAt(labels,q,rules,index){
 if(!rules.firstServer||!rules.formatConfirmed||labels.slice(0,index).includes(''))return ''
 try{
  const server=scoreCards(labels.slice(0,index+1).map((w,i)=>i===index?'-':w),q,rules,rules.firstServer)[index].serve
  return server==='A'?'B':server==='B'?'A':''
 }catch{return ''}
}
function hasFormat(){
 return rules.formatConfirmed&&['ad','no-ad'].includes(rules.gameMode)&&['7','10','open','none'].includes(rules.setBreak)
}
function askFormat(){
 stop()
 $('gameMode').value=rules.gameMode||''
 $('setBreak').value=rules.setBreak||(rules.singleSet?'open':'')
 $('formatCancel').textContent=hasFormat()?'Cancel':'Review only'
 $('formatDialog').showModal()
}
$('enableScore').onclick=$('formatButton').onclick=askFormat
$('formatDialog').onclose=()=>{
 if(!hasFormat())rules={...rules,reviewOnly:true}
}
$('formatCancel').onclick=()=>$('formatDialog').close()
$('formatForm').onsubmit=e=>{
 e.preventDefault()
 remember()
 const setBreak=$('setBreak').value
 rules={...rules,gameMode:$('gameMode').value,setBreak,formatConfirmed:true,reviewOnly:false,
        two:true}
 $('formatDialog').close()
 render()
}
$('nextFault').onclick=()=>{
 if(skips)return
 for(let n=1;n<=clips.length;n++){
  const i=(current+n)%clips.length
  if(vision.get(key(clips[i]))?.faultReview&&!decisions.has(key(clips[i])))return selectClip(i,true)
 }
}
$('jumpServe').onclick=$('secondAttempt').onclick=()=>{
 const [x,y]=clips[current]
 const t=vision.get(key(clips[current]))?.secondServe
 if(!ready||skips||!(x<t&&t<y))return
 stop();v.currentTime=t;mode='single';stopAt=y;play()
}
const periodFields=['set2','tb1','tb2']
const periodNames=['Set 1','Set 2','TB 1','TB 2']
let inferenceCache
function sequenceEvidence(){
 return serveSequences(clips,clips.map(c=>{
  const b=ballData(c)
  return b&&!b.partial&&b.signals||{}
 }))
}
function currentInference(){
 if(blind||!(rules.scoreline||rules.inferFromVideo)||!hasFormat())return null
 const manual=manualLabels()
 const obs=sequenceEvidence().map((signals,i)=>{
  const c=clips[i]
  if(secondServe(i))return {...signals,serveReview:true}
  return vision.get(key(c))?.serveReview?{...signals,serveReview:true}:signals
 })
 const token=JSON.stringify([obs,manual,rules.scoreline,rules.gameMode,rules.setBreak,rules.firstServer])
 if(inferenceCache?.token===token)return inferenceCache
 try{
  const target=rules.scoreline?parseResult(rules.scoreline):null
  if(!obs.some(o=>Number.isFinite(o.nearWin)))throw Error('Scan the ball first.')
  const rows=inferScoreline(obs,target,rules,manual)
  const auto=rows.filter(r=>r.action==='auto').length
  const confirm=rows.filter(r=>r.action==='confirm').length
  const needed=rows.length-auto-manual.filter(Boolean).length
  const modeled=obs.filter(o=>o.model==='ending-v1').length
  const stay=rows[0]?.stayProbability??.5
  const ends=stay>.8?'Same ends likely':stay<.2?'Changeovers likely':'Ends uncertain'
  const mode=target?'Using result':'No final score'
  inferenceCache={token,rows,status:mode+' · '+ends+' · '+modeled+'/'+obs.length+' clips · '+auto+' automatic · '+needed+' to review ('+confirm+' suggested)'}
 }catch(e){inferenceCache={token,error:e.message}}
 return inferenceCache
}
$('inferResult').onclick=()=>{
 if(!hasFormat())return askFormat()
 if(!rules.firstServer)return alert('Select First server in the export settings.')
 const scoreline=$('resultInput').value.trim()
 try{if(scoreline)parseResult(scoreline)}catch(e){return alert(e.message)}
 remember()
 rules={...rules,scoreline,inferFromVideo:!scoreline}
 buttons();highlight()
 if(currentInference()?.rows)$('missing').click()
}
$('stopInference').onclick=()=>{
 remember()
 rules={...rules,scoreline:'',inferFromVideo:false}
 syncScoreFields();buttons();highlight()
}
function boundaries(){
 const rows=currentInference()?.rows
 if(rows){
  const second=rows.findIndex(r=>r.set===2),n=clips.length
  return [0,second<0?n:second,n,n,n]
 }
 // Anchor periods to source time so deleting earlier clips doesn't shift the score.
 return [0,...periodFields.map((_,i)=>{
  const index=clips.findIndex(([,end])=>end>rules.anchors[i])
  return index<0?clips.length:index
 }),clips.length]
}
$('applyScore').onclick=()=>{
 const starts=periodFields.map(id=>Number($(id).value)||clips.length+1)
 if(starts.some((n,i)=>!Number.isInteger(n)||n<2||n>clips.length+1||
   (i&&n<=clips.length&&starts[i-1]>=n)))return alert('Enter increasing first clip numbers, leaving later periods blank if unknown.')
 remember()
 rules={...rules,scoreline:"",inferFromVideo:false,anchors:starts.filter(n=>n<=clips.length).map(n=>clips[n-1][0]),two:true}
 buttons();highlight()
}
$('missing').onclick=()=>{
 const i=labelsForCuts().indexOf('')
 if(i>=0)selectClip(i,true)
}
$('multi').onclick=()=>{
 const w=$('sequence').value.trim().toUpperCase()
 if(!/^[AB]{2,30}$/.test(w))return alert('Enter the point winners in order, for example AB.')
 acceptDecision(w)
}
for(const [id,w] of [['winA','A'],['winB','B'],['noPoint','-']])$(id).onclick=()=>acceptDecision(w)
$('fault').onclick=()=>{
 if(!ready||skips||!clips[current])return
 if(!hasFormat())return askFormat()
 if(!secondServe(current))return acceptDecision('-','First fault')
 let w=receiverAt(labelsForCuts(),boundaries(),rules,current)
 if(!w){
  const server=prompt('Who double-faulted? Enter A ('+(rules.playerA||'Player A')+') or B ('+(rules.playerB||'Player B')+').')?.trim().toUpperCase()
  if(!['A','B'].includes(server))return
  w=server==='A'?'B':'A'
 }
 acceptDecision(w,'Double fault')
}
$('confirmPick').onclick=()=>{
 const pick=$('confirmPick')
 if(!pick.hidden&&pick.value)acceptDecision(pick.value)
}
$('skipPick').onclick=()=>acceptDecision('')
function gameHistory(labels){
 if(labels.includes(''))return ''
 return tally(labels.join('').replaceAll('-',''),false,rules.two,rules.singleSet,rules.gameMode,rules.setBreak).history
}
let blind=null
function inTest(c){
 return !!(blind&&c&&c[1]>blind.intervals[0][0]&&c[0]<blind.intervals.at(-1)[1])
}
function testReview(){
 const lookup=new Map(clips.map(c=>[key(extensions.get(key(c))||c),c]))
 return blind.intervals.map(range=>{
  const c=lookup.get(key(range))||clips.find(c=>key(c)===key(range))
  return [range,c?(decisions.get(key(c))||''):'removed']
 })
}
function blindProgress(){
 $('blindPanel').hidden=!blind
 if(!blind)return
 const test=testReview(),n=test.filter(([,w])=>w).length
 const removed=test.filter(([,w])=>w==='removed').length
 $('blindProgress').textContent='Blind test · '+n+'/'+test.length+' reviewed'+(removed?' · '+removed+' removed or recut':'')
 $('compare').hidden=n!==test.length
 $('metrics').textContent=''
 $('exportTest').hidden=true
}
$('compare').onclick=async()=>{
 const review=testReview()
 if(review.some(([,w])=>!w))return
 const stats=await post('compare',review)
 if(JSON.stringify(review)!==JSON.stringify(testReview()))return
 const pct=(n,d)=>d?(100*n/d).toFixed(1)+'%':'n/a'
 $('metrics').textContent=stats.correct+'/'+stats.calls+' correct ('+pct(stats.correct,stats.calls)+
  ') · '+(stats.total-stats.calls)+' tied · '+stats.skipped+' excluded · Always A '+pct(stats.baseline,stats.total)+
  ' · Above 90% '+stats.highCorrect+'/'+stats.high+' · Brier '+(stats.brier?.toFixed(3)??'n/a')
 $('exportTest').hidden=false
 $('exportTest').onclick=()=>download(['start_s,end_s,selection,p_A,pick,correct,ending,last_hitter',
  ...stats.rows.map(r=>[r.start,r.end,r.label,r.pA,r.pick,r.correct,r.ending,r.lastHitter].join(','))].join('\r\n'),'text/csv','.blind-test.csv')
}
$('finishKind').onchange=()=>{
 if(!clips[current]||skips)return
 const id=key(clips[current])
 vision.set(id,{...vision.get(id),reviewedEnding:$('finishKind').value})
}
function showScore(){
 previewCards=undefined;lastDraw=""
 if(!clips[current])return
 blindProgress()
 const labels=labelsForCuts(),q=boundaries(),w=labels[current]
 const k=q.findIndex(n=>n>current)-1
 const configured=hasFormat()
 $('formatButton').textContent=configured?(rules.gameMode==='ad'?'Advantage':'No-ad')+' · Edit':'Set match format'
 const inference=currentInference(),estimate=inference?.rows?.[current]
 $('inferResult').disabled=!!blind||!ready
 $('stopInference').hidden=!(rules.scoreline||rules.inferFromVideo)
 if(!skips)for(const [i,el] of Array.from($('list').children).entries()){
  const button=el.children[0],row=inference?.rows?.[i]
  if(row?.action==='auto'){
   button.dataset.auto='1'
   button.textContent=row.pick+'*'
   button.title='Automatic winner · click to review'
  }else if(button?.dataset.auto){
   delete button.dataset.auto
   button.textContent='▶'
   button.title='Play this section'
   if(accepted.has(key(clips[i])))markAccepted(el,i)
  }
 }
 $('inferenceStatus').textContent=inference?.error||inference?.status||''
 const useReported=false
 const data=vision.get(key(clips[current]))
 $('fault').hidden=!!blind
 const receiver=receiverAt(labels,q,rules,current)
 const name=k=>{
  const text=rules['player'+k]?.trim()
  return text?text.charAt(0).toUpperCase()+text.slice(1):'Player '+k
 }
  $('fault').title=secondServe(current)?(receiver?'Second fault awards the point to '+name(receiver):'Record a second fault'):'Record the first fault without changing the score'
 $('noPoint').textContent='No point'
 $('noPoint').title='Keep without scoring, for example a replay'
 $('deciderNote').hidden=!useReported||!data?.deciderReview
 if(useReported&&data?.deciderReview){
  const projected=labels.slice(0,q[1])
  if(k===0&&!w)projected[current]='A'
  const history=gameHistory(projected)
  $('auditResult').textContent=history?(w?'Recorded':'If A wins')+' · '+[4,6,7].map(j=>history[j]||'?').join(' → '):'Check the missing first-set points.'
 }
 $('faultNote').hidden=!!blind||!data?.faultReview
 $('nextFault').hidden=!!blind||!clips.some(c=>vision.get(key(c))?.faultReview&&!decisions.has(key(c)))
 periodFields.forEach((id,i)=>$(id).value=q[i+1]<clips.length?q[i+1]+1:'')
 $('sequence').value=w.length>1?w:''
 $('finishLabel').hidden=!rules.collectEndings
 $('finishKind').value=data?.reviewedEnding||''
 $('winB').textContent=name('B')+' won'
 $('winA').textContent=name('A')+' won'

 function score(period,end){
  if(!configured)return 'Choose match format'
  const group=labels.slice(q[period],end)
  if(group.includes(''))return 'Missing clip '+(q[period]+group.indexOf('')+1)
  const r=tally(group.join('').replaceAll('-',''),period>=2,rules.two,rules.singleSet,rules.gameMode,rules.setBreak)
  if(r.error)return 'Check period start'
  if(period<2&&r.inBreak)return r.games.join('–')+' · TB '+r.p.join('–')
  if(period>=2)return r.p.join('–')
  return r.games.join('–')+' games'+(r.ended?'':' · '+pointText(r.p,rules.gameMode))
 }
 $('scoreLine').textContent=periodNames[k]+' · '+score(k,current)
 let model=null
 if(configured&&!blind&&!inference&&!w&&!data?.faultReview&&!data?.serveReview){
  if(useReported&&q[2]<clips.length){
   model=winnerEstimate(evidenceForCuts(),clips,labels,q,k,current,rules.two)
  }else if(data){
   model={video:pointEvidence(evidenceForCuts(),clips,labels).probabilities[current]}
  }
 }
 const pick=estimate?.action==='confirm'?estimate.pick:suggestedWinner(model)
 for(const [id,word] of [['winA','A'],['winB','B'],['noPoint','-']]){
  $(id).setAttribute('aria-pressed',(w||pick)===word)
  $(id).classList.toggle('suggested',pick===word)
 }
 $('confirmPick').hidden=$('skipPick').hidden=!pick
 $('confirmPick').value=pick
 $('confirmPick').textContent=pick?'Confirm '+pick+' & next':''
 const hints=[]
 const event=!blind&&!w&&sequenceEvidence()[current]?.serveEvent
 if(event==='first fault')hints.push('Likely first fault · review and press Fault')
 else if(event==='double fault'&&secondServe(current))hints.push('Likely double fault · press Fault to confirm'+(receiver?' for '+name(receiver):''))
 else if(event==='double fault')hints.push('Possible double fault · check the previous serve')
 else if(secondServe(current)&&!w)hints.push(receiver?'Another fault gives '+name(receiver)+' the point':'Another fault gives the receiver the point')
 else if(estimate?.action==='auto')hints.push('Automatic '+w+' · choose a winner to override')
 else if(estimate?.action==='check')hints.push('Check for a missing point or non-scoring clip')
 else if(w)hints.push(w==='-'?(isFirstFault(current)?'First fault':'No point'):
   (data?.reviewedEnding==='Double fault'?'Double fault · ':'')+(w.length===1?name(w)+' won':'Recorded '+w))
 else if(!configured)hints.push('Choose the rules before scoring')
 else if(pick)hints.push('Suggested winner · '+name(pick))
 else hints.push('Choose the winner to play the next point')
 if(estimate&&!['fixed','check'].includes(estimate.action))hints.push(name(estimate.pick)+' '+(100*estimate.confidence).toFixed(1)+'% model estimate')
 const court=configured&&expectedCourt(labels.slice(q[k],current),k>=2,rules.two,rules.singleSet,rules.gameMode,rules.setBreak)
 if(court)hints.push('Serve '+court)
 if(data?.near)hints.push('Near '+data.near)
 const p=model?.combined??model?.video
 if(model?.forced)hints.push('Assumes score & period boundaries')
 else if(Number.isFinite(p)&&Math.abs(p-.5)>.05){
  const pct=(100*Math.max(p,1-p)).toFixed(1)
  hints.push((pick?'':'Est. '+(p>.5?'A ':'B '))+pct+'%'+(model.combined!=null?' incl. score':' video'))
 }
 $('hint').textContent=hints.join(' · ')
 $('scoreSummary').textContent=labels.filter(Boolean).length+' / '+clips.length+' labeled · '+
  periodNames.flatMap((name,i)=>q[i]<q[i+1]?[name+' '+score(i,q[i+1])]:[]).join(' · ')+
  (useReported&&!blind?' · Estimates assume A won 6–2, 6–3 and split the tiebreaks.':'')
}

// Reuse the export score sequence while reviewing a fully scored project.
let previewCards
function drawScorePreview(){
 if(skips||!$('includeScore').checked||!ready)return
 if(previewCards===undefined){
  try{previewCards=scoreCards(labelsForCuts(),boundaries(),rules,rules.firstServer)}
  catch{previewCards=null} // A partial score cannot yet be exported.
 }
 if(!previewCards)return
 const t=v.currentTime,i=clips.findIndex(([a,b])=>a<=t&&t<b)
 if(i<0)return
 const [a,b]=clips[i],duration=b-a
 const closing=i===clips.length-1&&t-a>=Math.max(.1,duration-Math.min(.8,duration*.18))
 const card=previewCards[i+Number(closing)]
 ctx.save();ctx.scale(1/3,1/3)
 function box(x,y,w,h,color){
  ctx.fillStyle=color;ctx.fillRect(x,y,w,h)
 }
 function label(value,x,y,size,color,width,center=false){
  ctx.font='bold '+size+'px Arial';ctx.textBaseline='middle'
  ctx.fillStyle=color;ctx.textAlign=center?'center':'left'
  ctx.fillText(value,x,y,width)
 }
 box(56,60,328,36,'#071a32');box(56,60,6,36,'#41e2db')
 label(card.caption,77,78,18,'#9cf6ee',296)
 for(let k=0;k<2;k++){
  const y=96+k*52
  box(56,y,328,52,k?'#102f53':'#0d2849')
  box(56,y,6,52,k?'#f1f5fe':'#419fff')
  box(249,y,60,52,'#1b446c');box(309,y,75,52,'#bdf943')
  label(card.names[k],78,y+26,26,'white',140)
  if(card.serve==='AB'[k])box(224,y+21,10,10,'#bdf943')
  label(card.games[k],279,y+26,29,'white',55,true)
  label(card.points[k],346,y+26,28,'#0a203b',68,true)
 }
 ctx.restore()
}
