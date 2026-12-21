// Point evidence is separate from the likelihood of the reported set scores.
// An unknown clip represents one point. A dash contributes no points.
function winnerFeatures(row, duration) {
 const side=row?.near==='A'?1:row?.near==='B'?-1:0
 const serve=row?.serve?.[0]
 const p=row?.paths?.at(-1)
 const [f,x,y]=p?.[0]||[0,0,0], [g,u,v]=p?.at(-1)||[0,0,0]
 const tail=duration-g/30
 const seen=p && p.length>=7 && tail>=0 && tail<=2.3 && side
 const bounce=row?.outcome?.winner
 return [
   side, serve?side*(serve==='near'?1:-1):0,
   seen?side*Math.tanh((v-y)/60):0,
   seen?side*Math.tanh((v-250)/70):0,
   seen?side*Math.min(1,Math.abs(u-470)/230):0,
   seen?side*Math.min(1,tail/2.3):0,
   seen?side*Math.min(1,(g-f)/20):0,
   bounce==='A'?1:bounce==='B'?-1:0,
   row?.farEnd?.gap==null?0:side*Math.tanh((row.farEnd.gap-22)/15)
 ]
}
function pointEvidence(vision,cuts,labels){
 const features=cuts.map(([a,b],j)=>winnerFeatures(vision?.[j],b-a))
 const training=features.map((_,j)=>j).filter(j=>/^[AB]$/.test(labels[j])&&features[j][0])
 const a=training.filter(j=>labels[j]==='A').length
 const trained=a>=10&&training.length-a>=10&&training.length>=30
 const dot=(x,y)=>x.reduce((s,v,k)=>s+v*y[k],0)
 const weights=Array(9).fill(0)
 // A tentative terminal bounce receives a modest hand-set 2:1 likelihood ratio.
 weights[7]=Math.log(2)
 if(trained){
  // Regularized logistic regression. Fit only human-labeled, single-point clips.
  for(let step=0;step<120;step++){
   const gradient=weights.map((w,k)=>k===7?0:w*.08)
   for(const j of training){
    const err=1/(1+Math.exp(-dot(features[j],weights)))-Number(labels[j]==='A')
    for(let k=0;k<weights.length;k++)if(k!==7)gradient[k]+=err*features[j][k]/training.length
   }
   for(let k=0;k<weights.length;k++)weights[k]-=.5*gradient[k]
  }
 }
 return {trained,examples:training.length, probabilities:features.map((x,j)=>{
  if(labels[j])return null
  const logit=dot(x,weights)
  return 1/(1+Math.exp(-logit))
 })}
}

// Sum the probability mass of every legal point sequence. Missing labels
// branch into two possibilities. Confirmed winners are fixed observations.
function periodMass(labels,probs,losses,two,focus,choice,target){
 const tie=losses===null
 let frontier=new Map([['0,0,0,0',1]])
 for(let j=0;j<labels.length;j++){
  const next=new Map()
  const label=labels[j]|| (j===focus?choice:'')
  for(const [key,mass] of frontier){
   for(const word of label?[label==='-'?'':label]:['A','B']){
    const s=key.split(',').map(Number)
    let legal=true
    for(const player of word){
     if(tie?Math.max(s[2],s[3])>=10&&(Math.abs(s[2]-s[3])>=2):s[0]===6){legal=false;break}
     const k=player==='A'?0:1
     s[2+k]++
     if(!tie&&s[2+k]===4){
      s[k]++;s[2]=s[3]=0
      if(s[1]>losses||s[0]===6&&s[1]!==losses){legal=false;break}
     }
    }
    if(!legal)continue
    const weight=labels[j]?1:word==='A'?probs[j]:1-probs[j]
    const dest=s.join(',')
    next.set(dest,(next.get(dest)||0)+mass*weight)
   }
  }
  frontier=next
 }
 if(!tie)return frontier.get('6,'+losses+',0,0')||0
 let sum=0
 for(const [key,mass] of frontier){
  const [,,a,b]=key.split(',').map(Number)
  if(Math.max(a,b)>=10&&(Math.abs(a-b)>=2)&&(a>b?'A':'B')===target)sum+=mass
 }
 return sum
}
// Use the unrounded estimate. Keep suggestions separate from confirmed labels.
function suggestedWinner(model){
 const p=model?.combined??model?.video
 if(!Number.isFinite(p)||p<0||p>1)return ''
 return p>.90?'A':p<.10?'B':''
}
function winnerEstimate(vision,cuts,labels,q,k,i,two){
 if(!q||k<0||labels[i])return null
 const model=pointEvidence(vision,cuts,labels), probs=model.probabilities
 const result={video:probs[i],trained:model.trained,examples:model.examples,combined:null}
 if(k>=2&&q[3]===cuts.length)return result
 const mass=(period,choice,target)=>periodMass(labels.slice(q[period],q[period+1]),probs.slice(q[period],q[period+1]),
    period<2?period+2:null,two,i-q[period],choice,target)
 function conditional(w){
  if(k<2)return mass(k,w)
  const other=k===2?3:2
  return mass(k,w,'A')*mass(other,'','B')+mass(k,w,'B')*mass(other,'','A')
 }
 const a=conditional('A'),b=conditional('B')
 if(a+b>0)result.combined=a/(a+b)
 result.forced=a+b>0&&(a===0||b===0)
 return result
}
// Hold out contiguous groups so the same rally never supplies its own label.
// This checks the video component only. Set results are excluded.
function checkVideo(vision,cuts,labels){
 const chunks=4
 const trials=[]
 for(let fold=0;fold<chunks;fold++){
  const inFold=j=>Math.floor(j*chunks/cuts.length)===fold
  const fit=pointEvidence(vision,cuts,labels.map((v,j)=>inFold(j)?'':v))
  if(!fit.trained)continue
  for(let j=0;j<cuts.length;j++){
   if(!inFold(j)||!vision?.[j]?.near||!(/^[AB]$/.test(labels[j])))continue
   const p=fit.probabilities[j]
   trials.push((p-Number(labels[j]==='A'))**2)
  }
 }
 if(!trials.length)return null
 return {n:trials.length,brier:trials.reduce((a,b)=>a+b,0)/trials.length}
}
if(typeof module!=='undefined')module.exports={suggestedWinner,checkVideo,winnerEstimate,pointEvidence,periodMass}
