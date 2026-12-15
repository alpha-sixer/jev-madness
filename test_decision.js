// Test the same decision function used by the page. No browser or API key required.
const assert = require('node:assert/strict')
const html = require('node:fs').readFileSync('index.html','utf8')
const decide = require('node:vm').runInNewContext(html.slice(html.indexOf('function decide('),html.indexOf('function show('))+';decide')
for(const [scores,expected,count] of [
  [[.29,.18,.12],'No match',0], [[.50,.49],'No match',0],
  [[.91,.34,.22],'Match found',1], [[.86,.26,.26],'Match found',1],
  [[.62,.30,.30],'Match found',1], [[.96,.60,.53],'Match found',1],
  [[.75,.68,.21],'Uncertain',2]
]){
  const result=decide(scores.map((score,id)=>({score,id})))
  assert.equal(result.picks.length,count)
  assert.ok(result.message.startsWith(expected))
}
const falsePositives=[.80,.78,.73].map((score,id)=>({score,id}))
assert.deepEqual([...decide(falsePositives,.07).picks],[])
assert.ok(decide([],.07).message.startsWith('No match'))
console.log('9 decision checks passed')
const vm=require('node:vm')
const bracket=vm.runInNewContext(html.slice(html.indexOf('function bracket('),html.indexOf('function team('))+';bracket',{decide})
for(const count of [1,2,3,5,8,10,15,16,17,1455,1600]){
  const order=Array.from({length:count},(_,i)=>count-1-i)
  const scores=order.map(i=>i===0?.9:.05)
  const draw={order,scores,boxes:order,target:.9,top:[{id:1,score:.9}],neither:Array(Math.ceil(count/2)).fill(.8)}
  const rounds=bracket(draw)
  assert.equal(rounds[0].games.length,Math.ceil(count/2))
  assert.equal(rounds[0].games.at(-1).win.id,1)
  assert.equal(rounds.at(-1).games[0].win.id,1)
  if(count>2){
    assert.equal(rounds[0].games[0].win,null)
    scores[0]=.86
    draw.top.push({id:count,score:.86})
    assert.equal(bracket(draw).at(-1).games[0].win,null)
  }
  assert.equal(bracket({...draw,top:[],target:.1}).length,1)
}
console.log('Bracket checks passed')
const areas=[{id:1,score:.6,support:25},{id:2,score:.9,support:15}]
assert.equal(decide(areas,.9).picks[0].id,1)
assert.equal(decide(areas,.9).picks.length,1)
assert.equal(decide(areas,.1).picks.length,0)
areas[1].support=22
assert.equal(decide(areas,.9).picks.length,2)
console.log('Overlapping region decisions passed')
