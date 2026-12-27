const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict')
const source=fs.readFileSync(path.join(__dirname,'../src/ball_ui.js'),'utf8')
const key=c=>c.join(','), vision=new Map(), decisions=new Map()
const clips=[[0,4]], el={value:'mph',add(){}}
const api=Function('$','Option','key','vision','decisions','clips','rules',
 source+'\nreturn {reviewHits,speedExport}')(()=>el,class {},key,vision,decisions,clips,{})
const ball={origin:0,hits:[{frame:5,end:'near',stroke:{kind:'unknown'}},
 {frame:45,end:'far',stroke:{kind:'forehand',overlay:true}}],
 speeds:[{hit:5,end:'near',launchMps:30,method:'timing'}]}
vision.set(key(clips[0]),{ball})
const alerts=()=>api.speedExport()?.rows[0].map(r=>r.slice(2))
assert.deepEqual(alerts(),[[null,'Serve'],[null,'Forehand']])
ball.hits[0].correction='backhand'
assert.deepEqual(alerts(),[[null,'Backhand'],[null,'Forehand']])
ball.hits[0].correction='miss'
assert.deepEqual(alerts(),[[null,'Serve']])
decisions.set(key(clips[0]),'-')
assert.deepEqual(alerts(),[[null,'Forehand']])
if(process.argv[2]){
 const project=JSON.parse(fs.readFileSync(process.argv[2]))
 clips.splice(0,1,...project.clips)
 clips.forEach((c,i)=>{
  vision.set(key(c),project.vision[i])
  decisions.set(key(c),project.winners[i])
 })
 const speeds=api.speedExport()
 assert(speeds.rows.every(r=>r[0]?.[3]==='Serve'))
 console.log(speeds.rows.length,'opening serves')
 const plan=JSON.parse(fs.readFileSync(process.argv[3]))
 assert.deepEqual(plan.clips,clips)
 const numbers=s=>s.rows.map(rows=>rows.filter(r=>r[2]!=null).map(r=>r.slice(0,3)))
 assert.deepEqual(numbers(speeds),numbers(plan.speeds))
 fs.writeFileSync(process.argv[4],JSON.stringify({...plan,speeds}))
}
