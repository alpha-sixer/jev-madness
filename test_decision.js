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
