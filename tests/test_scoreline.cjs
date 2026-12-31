const assert=require('node:assert/strict')
const {inferScoreline,parseResult}=require('../src/scoreline.js')
const cfg={gameMode:'ad',firstServer:'A',setBreak:'7'}
const run=(s,labels,c=cfg)=>inferScoreline(Array(labels.length).fill({}),parseResult(s),c,[...labels])
assert.throws(()=>parseResult('6-5'))
assert.throws(()=>parseResult('7-4'))
const tied='AAAABBBB'.repeat(6)
assert.equal(run('6-6(2-1)',tied+'ABA').at(-1).path,'A')
assert.throws(()=>run('6-6(2-1)',tied+'ABB'))
assert.equal(run('7-6',tied+'AAAAAAA').length,55)
const deuce='AAABBB'+'ABAA'+'A'.repeat(20)
assert.equal(run('6-0',deuce).at(-1).action,'fixed')
assert.throws(()=>run('6-0',deuce,{...cfg,gameMode:'no-ad'}))
const gap=run('6-0',Array(23).fill(''))
assert.equal(gap.map(r=>r.path).join(''),'A'.repeat(24))
assert.ok(gap.some(r=>r.action==='check'))
assert.throws(()=>run('6-0',Array(11).fill('')))
const two=run('6-0 0-6','A'.repeat(24)+'B'.repeat(24))
assert.equal(two[24].set,2)
const free=inferScoreline([{},{}],null,cfg)
assert.ok(free.every(r=>Math.abs(r.confidence-(1-r.gap)/2)<1e-8))
console.log('Scoreline tests passed')
const attempts=Array.from({length:25},()=>({}))
attempts[0]={serveReview:true,nearWin:.999,serverNear:.999}
assert.equal(inferScoreline(attempts,parseResult('6-0'),cfg)[0].action,'check')
assert.equal(run('6-0','-'+'A'.repeat(24))[0].path,'-')

const {serveSequences}=require('../src/scoreline.js')
const clips=[[0,4],[11,16],[23,28]]
const attempt={near:true,right:true,short:true,returned:false}
const sample=(b,c={right:false},a={net:true},cuts=clips)=>serveSequences(cuts,[a,b,c].map(s=>({nearWin:.6,serve:{...attempt,...s}})))
const pair=sample({margin:-.3})
assert.equal(pair[0].serveEvent,'first fault')
assert.equal(pair[1].serveEvent,'double fault')
assert.ok(pair[1].nearWin<.5)
assert.equal(pair.length,3)
assert.ok(sample({near:false,net:true},{near:false,right:false},{near:false,net:true})[1].nearWin>.5)
for(const b of [{margin:.8},{margin:-.05},{net:true,returned:true},{net:true,short:false},{right:false,net:true},{near:false,net:true},{}]){
 assert.equal(sample(b)[1].nearWin,.6)
}
assert.equal(sample({net:true},{right:true})[1].serveEvent,undefined)
assert.equal(sample({net:true},undefined,{margin:.7})[1].serveEvent,undefined)
assert.equal(sample({net:true},undefined,undefined,[[0,4],[60,65],[70,75]])[1].serveEvent,undefined)
assert.equal(sample({margin:-.3},{near:false})[1].serveEvent,undefined)
assert.equal(serveSequences(clips,[{}, {}, {}]).length,3)

// Ordinary games can change ends, or stay on one side for the recording.
for(const stay of [false,true]){
 const clips=Array.from({length:9},(_,i)=>({
  serverNear:(i<4||(!stay&&i<8)||(stay&&i>=8)) ? .01 : .99,
  even:i%2 ? .01 : .99,nearWin:.15
 }))
 const r=inferScoreline(clips,null,cfg,[...'AAAABBBB',''])
 assert.equal(r[8].stayProbability>.8,stay)
 assert.equal(r[8].pick,stay?'A':'B')
}
const openRun=words=>inferScoreline(Array.from(words,()=>({})),null,cfg,[...words])
assert.equal(openRun('A'.repeat(24)+'B').at(-1).set,2)
assert.equal(openRun(tied+'ABAB').at(-1).set,1)
assert.equal(openRun(tied+'AAAAAAAB').at(-1).set,2)
const sideRun=Array.from({length:5},(_,i)=>({serverNear:.02,even:i%2 ? .02 : .98,nearWin:.30}))
const before=inferScoreline(sideRun,null,cfg,[...'AAA','',''])
const after=inferScoreline(sideRun,null,cfg,[...'ABA','',''])
assert.notEqual(before[4].pick,after[4].pick)
assert.notEqual(before[4].confidence,after[4].confidence)
assert.equal(after[1].action,'fixed')
// The two-set editor cannot represent a third set during correction.
assert.throws(()=>openRun('A'.repeat(24)+'B'.repeat(24)+'A'),/No legal path/)
assert.equal(openRun('A'.repeat(24)+'B'.repeat(24)).at(-1).set,2)
