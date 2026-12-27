const assert=require('node:assert/strict'), fs=require('fs'), path=require('path')
const read=name=>fs.readFileSync(path.join(__dirname,'../src',name),'utf8')
const html=read('editor.html'), ui=read('score_ui.js')
const section=(text,start,end)=>text.slice(text.indexOf(start),text.indexOf(end,text.indexOf(start)))
const simulate=Function('controls','clips','rules','current',`
const $=k=>controls[k]??=( {} ),key=c=>c.join(',')
let accepted=new Set(),decisions=new Map(),vision=new Map(),ready=true,blind=false,skips=false
let last=null, advances=0
function remember(){last={rules,accepted,decisions,current,vision:new Map(vision)}}
function stop(){}
function highlight(){}
function render(){}
function selectClip(i){current=i}
function advance(i){current=i;advances++}
function inTest(){return false}
function hasFormat(){return true}
function boundaries(){return [0,clips.length,clips.length,clips.length,clips.length]}
function labelsForCuts(){return manualLabels()}
${section(ui,'function tally','function hasFormat')}
${section(html,'const manualLabels=','function labelsForCuts')}
${section(html,'function acceptDecision(','function markAccepted')}
${section(ui,"$('fault').onclick","$('confirmPick').onclick")}
return {selectClip,restoreLegacyFaults,reviewCount,fault:controls.fault.onclick,acceptDecision,manualLabels,secondServe,
 state:()=>({current,advances,rules,decisions,vision}),undo:()=>{({rules,accepted,decisions,current,vision}=last)}}
`)
const opts={firstServer:'B',gameMode:'ad',formatConfirmed:true,setBreak:'7',two:true}
const clips=[[1,3],[6,9],[20,24],[27,30]]
const test=simulate({},clips,{...opts},0)
test.fault()
assert.deepEqual(test.manualLabels(),['-','','',''])
assert.equal(test.reviewCount(),3)
assert.equal(test.state().current,1)
assert.ok(test.secondServe(1))
assert.equal(test.state().rules.servePairs,undefined)
test.fault()
assert.deepEqual(test.manualLabels(),['-','A','',''])
assert.equal(test.state().vision.get('6,9').reviewedEnding,'Double fault')
assert.equal(test.state().advances,1)
assert.ok(!test.secondServe(2))
test.undo()
assert.ok(test.secondServe(1))
test.acceptDecision('B')
assert.deepEqual(test.manualLabels(),['-','B','',''])
test.selectClip(2)
test.acceptDecision('-')
test.fault()
assert.deepEqual(test.manualLabels(),['-','B','-','-'])
test.fault()
assert.deepEqual(test.manualLabels(),['-','B','-','-'])
const legacy=simulate({},clips,{...opts,servePairs:[['1,3','6,9']],secondServes:['6,9']},1)
legacy.state().decisions.set('1,3','-')
legacy.restoreLegacyFaults()
assert.ok(legacy.secondServe(1))
assert.equal(legacy.state().rules.servePairs,undefined)
legacy.fault()
assert.deepEqual(legacy.manualLabels(),['-','A','',''])
const boundary=simulate({},clips,{...opts,anchors:[5]},0)
boundary.fault()
assert.ok(!boundary.secondServe(1))
console.log('Independent fault scoring checks passed')
