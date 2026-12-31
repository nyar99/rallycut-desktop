// Run the assembled editor with a fixed-height queue, without a browser dependency.
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict')
const read=file=>fs.readFileSync(path.join(__dirname,'../src',file),'utf8')
let html=read('editor.html')
for(const [token,file] of Object.entries({SCORELINE:'scoreline',WINNER_MODEL:'winner',BALL_UI:'ball_ui',SCORE_UI:'score_ui'}))
 html=html.replace('/* '+token+' */',()=>read(file+'.js'))
assert.doesNotMatch(html,/Detection settings/)
const script=html.split('<script>')[1].split('</script>')[0]
class Element {
 children=[];dataset={};style={};value='';options=[{},{},{}]
 scrollTop=0;clientHeight=100;offsetHeight=20;currentTime=0;readyState=1
 classList={add(){},remove(){},toggle:(name,value)=>{this[name]=value}}
 set innerHTML(text){this.children=Array.from(text.matchAll(/<button/g),()=>new Element())}
 replaceChildren(){this.children=[];this.scrollTop=0}
 append(el){el.offsetTop=this.children.length*20;this.children.push(el)}
 querySelector(){} before(){} setAttribute(){} add(){} getContext(){} pause(){}
 async play(){}
 showModal(){this.open=true}
 close(){this.open=false;this.onclose()}
}
function editor(state){
 const elements=Object.fromEntries([...html.matchAll(/ id="([\w-]+)"/g)].map(([,id])=>[id,new Element()]))
 const document={body:new Element(),getElementById:id=>elements[id],createElement:()=>new Element()}
 const fetch=async()=>({json:async()=>state})
 const init=Function('document','window','matchMedia','Option','fetch',
  script.replace('buttons();tick();poll()',`
   processJob=(path,data)=>data
   return {poll,highlight,render,labels:manualLabels,project:()=>({rules,current,clips})}
  `))
 return {...init(document,{},()=>({}),class {},fetch),...elements,body:document.body}
}
async function test(){
 const clips=Array.from({length:30},(_,i)=>[4*i+1,4*i+3])
 const state={stage:'ready',rate:6,duration:120,initial:clips,serveReviews:[clips[0]]}
 const e=editor(state)
 await e.poll()
 assert.ok(e.formatDialog.open)
 e.formatCancel.onclick()
 assert.ok(e.body['review-only'])
 assert.ok(e.project().rules.reviewOnly)
 e.includeScore.checked=e.includeSpeed.checked=true
 assert.deepEqual(e.export.onclick(),{clips,cards:null,speeds:null})
 e.list.scrollTop=320
 e.highlight()
 assert.equal(e.list.scrollTop,320)
 await e.poll()
 assert.equal(e.list.scrollTop,320)
 e.skips.onclick()
 assert.equal(e.list.scrollTop,0)
 e.list.scrollTop=140
 e.kept.onclick()
 assert.equal(e.list.scrollTop,320)
 e.list.children[17].children[2].onclick()
 assert.equal(e.list.scrollTop,320)
 assert.equal(e.project().current,0)
 e.skips.onclick()
 assert.equal(e.list.scrollTop,140)
 e.kept.onclick()
 e.accept.onclick()
 assert.equal(e.project().current,1)
 assert.equal(e.list.scrollTop,20)
 e.enableScore.onclick()
 e.gameMode.value='ad';e.setBreak.value='7'
 e.formatForm.onsubmit({preventDefault(){}})
 assert.equal(e.body['review-only'],false)
 e.winA.onclick()
 assert.equal(e.labels()[1],'A')
 assert.equal(e.project().current,2)
 const saved=editor({...state,restored:true,current:19,accepted:[0],position:77,rules:{anchors:[],reviewOnly:true}})
 await saved.poll()
 assert.ok(!saved.formatDialog.open)
 assert.deepEqual(saved.project().clips,clips)
 assert.equal(saved.list.scrollTop,300)
 assert.equal(saved.v.currentTime,77)
 console.log('Queue and review checks passed')
}
test().catch(error=>{console.error(error);process.exitCode=1})
