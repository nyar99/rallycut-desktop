const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict')
const source=fs.readFileSync(path.join(__dirname,'../src/score_ui.js'),'utf8')
const {tally,pointText,expectedCourt}=Function(source.split('function hasFormat')[0]+'return {tally,pointText,expectedCourt}')()
const game=(w,mode='ad',tb='open')=>tally(w,false,true,true,mode,tb)
const d='AAABBB'
assert.equal(pointText(game(d).p,'ad'),'Deuce')
assert.equal(pointText(game(d+'A').p,'ad'),'Advantage A')
assert.equal(pointText(game(d+'AB').p,'ad'),'Deuce')
assert.equal(pointText(game(d+'ABB').p,'ad'),'Advantage B')
assert.deepEqual(game(d+'ABBB').games,[0,1])
assert.deepEqual(game(d+'A','no-ad').games,[1,0])
assert.equal(expectedCourt([d],false,true,true,'ad'),'Right · even')
assert.equal(expectedCourt([d+'A'],false,true,true,'ad'),'Left · odd')
assert.equal(expectedCourt([d],false,true,true,'no-ad'),'Deciding point · either side')
const tied='AAAABBBB'.repeat(6)
assert.equal(game(tied+'A'.repeat(7),'ad','7').ended,true)
assert.equal(game(tied+'A'.repeat(7),'ad','10').ended,false)
assert.equal(game(tied+'A'.repeat(10)).ended,false)
assert.deepEqual(game(tied+'A'.repeat(8),'ad','none').games,[8,6])
assert.deepEqual(game(tied+'AB'.repeat(6)+'AA','ad','7').games,[7,6])
// A legacy false flag cannot turn a one-point lead into a tiebreak win.
for(const target of [7,10]){
 const tiedPoints='AB'.repeat(target-1)
 for(const standalone of target===10?[true,false]:[false]){
  const score=suffix=>tally((standalone?'':tied)+tiedPoints+suffix,standalone,false,true,'ad',String(target))
  assert.equal(score('A').ended,false)
  assert.equal(score('AB').ended,false)
  assert.equal(score('ABBB').ended,true)
 }
}
console.log('Match format checks passed')

const scoreCards=Function(source.split('function hasFormat')[0]+'return scoreCards')()
const rules={playerA:'Sam',playerB:'Taylor',formatConfirmed:true,gameMode:'ad',singleSet:true,setBreak:'open'}
const timeline=s=>scoreCards([...s],[0,s.length,s.length,s.length,s.length],rules,'A')
const opening=timeline('AAABBBABA-A')
assert.deepEqual(opening[0].names,['SAM','TAYLOR'])
assert.deepEqual(scoreCards(['A'],[0,1],{...rules,playerA:"O'Neil",playerB:'André'})[0].names,['O’NEIL','ANDRÉ'])
assert.deepEqual(opening[6].points,['40','40'])
assert.deepEqual(opening[7].points,['AD','40'])
assert.deepEqual(opening[8].points,['40','40'])
assert.deepEqual(opening[9],opening[10])
assert.deepEqual(opening.at(-1).games,['1','0'])
assert.equal(opening.at(-1).serve,'B')
const partial=timeline(tied+'BAA').slice(-4)
assert.deepEqual(partial.map(x=>x.serve),['A','B','B','A'])
assert.deepEqual(partial.at(-1).points,['2','1'])
assert.deepEqual(partial.at(-1).games,['6','6'])
assert.throws(()=>scoreCards([''],[0,1],rules))
assert.throws(()=>scoreCards(['A'],[0,1],{}))
const receiver=Function(source.split('function hasFormat')[0]+'return receiverAt')()
const attempts=[...'B-AB-B-BB-A']
const scoring={...rules,firstServer:'A'}
const q=[0,11,11,11,11]
assert.equal(receiver(attempts,q,scoring,5),'B')
assert.equal(receiver(attempts,q,scoring,10),'A')
assert.equal(receiver(['','-'],[0,2,2,2,2],scoring,1),'')
const cards=scoreCards(attempts,q,scoring,'A')
assert.deepEqual(cards[9],cards[10])
assert.deepEqual(cards[11].points,['15','15'])
assert.deepEqual(cards[11].games,['0','1'])

// Selecting a scored clip must exclude its result, even on game point.
const reviewScore=Function('labels','current','rules',`
 const configured=true,q=[0,labels.length],k=0,periodNames=['Set 1'],w=labels[current]
 const line={},$=()=>line
 ${source.split('function hasFormat')[0]}
 ${source.slice(source.indexOf(' function score(period,end)'),source.indexOf(' let model=null',source.indexOf(' function score(period,end)')))}
 return line.textContent
`)
assert.equal(reviewScore(['B'],0,rules),'Set 1 · 0–0 games · 0–0')
assert.equal(reviewScore(['AAA','-','A'],2,rules),'Set 1 · 0–0 games · 40–0')
assert.equal(reviewScore(['AAAA','B'],1,rules),'Set 1 · 1–0 games · 0–0')
assert.equal(reviewScore(['AAABBB',''],1,rules),'Set 1 · 0–0 games · Deuce')
