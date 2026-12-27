// Camera coordinates only. Never consume score, winners or manual fault tags.
// Keep one observation per cut, including non-scoring first attempts.
function serveSequences(clips, observations){
 const rows=observations.map(o=>({...o}))
 const adjacent=i=>clips[i+1]&&clips[i+1][0]>=clips[i][1]&&clips[i+1][0]-clips[i][1]<=35
 const same=(a,b)=>a&&b&&a.near===b.near&&a.right===b.right
 const isolated=s=>s.short&&!s.returned
 for(let i=0;i+1<rows.length;i++){
  const a=rows[i].serve,b=rows[i+1].serve,c=rows[i+2]?.serve
  if(!adjacent(i)||!same(a,b)||!isolated(a))continue
  // A let, a missing point, or a third attempt makes the pair ambiguous.
  if((i&&adjacent(i-1)&&same(rows[i-1].serve,a))||(adjacent(i+1)&&same(b,c)))continue
  if(!a.net&&!(a.margin<0))continue
  Object.assign(rows[i],{serveEvent:'first fault',serveReview:true})
  if(!isolated(b))continue
  const switched=adjacent(i+1)&&c&&c.near===b.near&&c.right!==b.right
  // A legal ace also changes service sides. Require a physical fault cue.
  // Close calls need a subsequent side switch as corroboration.
  if(!b.net&&!(b.margin<-.45||switched&&b.margin<-.2))continue
  const weight=(b.net||b.margin<-.45) ? .85 : .7
  Object.assign(rows[i+1],{serveEvent:'double fault',serveReview:true,
    reason:b.net?'serve stopped at net':'serve outside service box',
    nearWin:b.near?1-weight:weight})
  i++
 }
 return rows
}

// Hidden state is [set, games A/B, points A/B, initial near player].
// Cameras stay fixed. Service follows games, ends change after odd games.
function parseResult(text){
 const sets=text.trim().replace(/[–—]/g,'-').split(/[,\s]+/).map((word,k,all)=>{
  const m=/^(\d)-(\d)(?:\((\d{1,2})-(\d{1,2})\))?$/.exec(word)
  if(m){
   const a=+m[1],b=+m[2],w=Math.max(a,b),l=Math.min(a,b)
   if(w===6&&l===6&&k===all.length-1)return [a,b,+(m[3]||0),+(m[4]||0)]
   if(!m[3]&&(w===6&&l<=4||w===7&&[5,6].includes(l)))return [a,b]
  }
  throw Error('Use completed sets like 6-2 6-3 or end at 6-6(2-1). Enter A’s score first.')
 })
 if(sets.length>2)throw Error('Use one or two sets. Exclude post-match tiebreaks.')
 return sets
}

function inferScoreline(input,targets,config,labels=[]){
 const ad=config.gameMode==='ad', first=config.firstServer
 const tieTo=config.setBreak==='10'?10:7
 const free=!targets
 if(!['ad','no-ad'].includes(config.gameMode)||!['A','B'].includes(first))throw Error('Choose the scoring format and first server.')
 if(!free&&targets.some(([a,b])=>Math.min(a,b)===6)&&config.setBreak==='none')throw Error('Check the tiebreak format.')
 const known=labels.length?labels:input.map(()=>'')
 if(known.length!==input.length||known.some(w=>!/^(-|[AB]{0,30})$/.test(w)))throw Error('Invalid point labels.')
 const cache=new Map(), layers=[]
 const state=s=>{
  const key=s.join(',')
  if(cache.has(key))return cache.get(key)
  const [k,a,b,x,y,initial]=s
  const goal=targets?.[k]
  const done=!free&&!goal
  const prior=targets?.slice(0,k)||[]
  const games=prior.reduce((n,g)=>n+g[0]+g[1],a+b)
  const changes=prior.reduce((n,g)=>n+Math.ceil((g[0]+g[1])/2),Math.ceil((a+b)/2))
  const tie=!free&&a===6&&b===6
  const turn=games+(tie?Math.floor((x+y+1)/2):0)
  const serverA=(first==='A')===(turn%2===0)
  const nearA=Boolean(initial)===((changes+(tie?Math.floor((x+y)/6):0))%2===0)
  const s0={s,key,done,nearA,serverA,serverNear:serverA===nearA,even:(x+y)%2===0,
   choice:!tie&&!ad&&x===3&&y===3,terminal:done||Boolean(goal?.length===4&&tie&&x===goal[2]&&y===goal[3])}
  cache.set(key,s0)
  return s0
 }
 function advance(node,w){
  if(!node||node.terminal)return null
  if(w in node)return node[w]
  let [k,a,b,x,y,initial]=node.s
  if(w==='A')x++;else y++
  const tie=!free&&a===6&&b===6
  const goal=targets?.[k]
  let next
  if(tie&&goal.length===4){
   if(x<=goal[2]&&y<=goal[3]&&(config.setBreak==='open'||Math.max(x,y)<tieTo||Math.abs(x-y)<2))
    next=state([k,a,b,x,y,initial])
  }else{
   if(tie ? Math.max(x,y)>=tieTo&&Math.abs(x-y)>=2 :
       Math.max(x,y)>=4&&(!ad||Math.abs(x-y)>=2)){
    if(x>y)a++;else b++
    x=y=0
   }else if(!tie&&Math.min(x,y)>3){
    // Equivalent advantage-game deuce states have the same service parity.
    const extra=Math.min(x,y)-3
    x-=extra;y-=extra
   }
   if(free){
    // Score-free control follows ordinary games, with a four-game end cycle.
    next=state([0,(a+b)%4,0,x,y,initial])
   }else if(a<=goal[0]&&b<=goal[1]){
    if(goal.length===2&&a===goal[0]&&b===goal[1])next=state([k+1,0,0,0,0,initial])
    else if(Math.max(a,b)<6||Math.abs(a-b)<2)next=state([k,a,b,x,y,initial])
   }
  }
  return node[w]=next||null
 }
 const mass=new Map()
 for(const initial of [0,1])mass.set(state([0,0,0,0,0,initial]),{sum:.5,best:.5})
 let frontier=mass
 for(let i=0;i<input.length;i++){
  const obs=input[i]||{}, fixed=known[i], next=new Map(), edges=[]
  const prob=(p,on)=>Number.isFinite(p)?Math.max(.001,Math.min(.999,on?p:1-p)):.5
  function add(src,from,dest,word,weight,period){
   if(!dest||!weight)return
   let to=next.get(dest)
   if(!to){to={sum:0,best:0};next.set(dest,to)}
   to.sum+=from.sum*weight
   if(from.best*weight>to.best){
    to.best=from.best*weight
    to.path={parent:from.path,word,period}
   }
   edges.push({from,to,word,weight})
  }
  const skipPrior=obs.serveEvent==='first fault' ? .9 : obs.serveEvent==='double fault' ? .01 : obs.serveReview ? .25 : .003*.25
  const pointPrior=obs.serveEvent ? 1-skipPrior : obs.serveReview ? .5 : .991
  for(const [src,from] of frontier){
   if(!fixed||fixed==='-')add(src,from,src,'-',fixed?1:skipPrior,src.s[0])
   if(src.terminal||fixed==='-')continue
   function score(node,prefix,prior){
    if(!node||node.terminal)return
    const pose=prob(obs.serverNear,node.serverNear)*(node.choice?.5:prob(obs.even,node.even))
    for(const w of fixed?[fixed]:['A','B']){
     const dest=w.length===1?advance(node,w):[...w].reduce(advance,node)
     if(!dest)continue
     // The observed rally is the final letter of a gap hypothesis.
     const p=prob(obs.nearWin,node.nearA)
     const likelihood=fixed?1:w==='A'?p:1-p
     add(src,from,dest,prefix+w,prior*pose*likelihood,node.s[0])
    }
   }
   if(fixed)score(src,'',1)
   else{
    score(src,'',pointPrior)
    // A missing point immediately before the recorded rally. Never fill
    // a gap silently. A review can supply a longer sequence explicitly.
    for(const w of ['A','B'])score(advance(src,w),w,.003)
   }
  }
  const total=[...next.values()].reduce((s,v)=>s+v.sum,0)
  if(!total)throw Error('No legal path at clip '+(i+1)+'. Check the result or missing points.')
  for(const v of next.values()){v.sum/=total;v.best/=total}
  layers.push(edges)
  frontier=next
 }
 let best=null
 for(const [node,v] of frontier){
  v.back=Number(free||node.terminal)
  if(v.back&&(!best||v.best>best.best))best=v
 }
 if(!best)throw Error('Score unreachable. Check the clip count, rules and missing points.')
 let path=best.path
 const result=[]
 for(let i=input.length-1;i>=0;i--){
  let a=0,b=0,gap=0,total=0
  for(const {from,to,word,weight} of layers[i]){
   const suffix=weight*(to.back||0)
   from.back=(from.back||0)+suffix
   const value=from.sum*suffix
   total+=value
   if(word==='A')a+=value
   else if(word==='B')b+=value
   else gap+=value
  }
  for(const {from} of layers[i])if(from.back!==undefined&&!from.scaled){from.back/=total;from.scaled=true}
  const pick=a>=b?'A':'B', confidence=Math.max(a,b)/total
  const action=known[i]?'fixed':input[i]?.serveReview?'check':path.word.length!==1||path.word==='-'||gap/total>.1?'check':
    confidence>=.95&&path.word===pick?'auto':confidence>=.75?'confirm':'choose'
  result[i]={pick,confidence,action,path:path.word,set:path.period+1,gap:gap/total}
  path=path.parent
 }
 return result
}
if(typeof module!=='undefined')module.exports={inferScoreline,parseResult,serveSequences}
