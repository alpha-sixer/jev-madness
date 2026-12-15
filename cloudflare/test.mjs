import {readFileSync} from 'node:fs'
import {DatabaseSync} from 'node:sqlite'
import assert from 'node:assert/strict'
import worker from './worker.js'
const db=new DatabaseSync(':memory:')
db.exec(readFileSync('schema.sql','utf8'))
const env={DB:{prepare(sql){let args=[];return {bind(...a){args=a;return this},async first(){return db.prepare(sql).get(...args)}}}},JEV_KEY:'fake',VISITOR_SALT:btoa('salt')}
let sent=0
globalThis.fetch=async (req)=>{
 assert.equal(req.redirect,"manual")
 sent++
 const form=await req.formData()
 const meta=JSON.parse(form.get('request'))
 assert.equal(meta.model,'jev-1.14.0')
 assert.equal(form.get('f0').type,'image/png')
 assert.equal(Object.keys(meta.questions).length,3)
 const item={probabilities:{left:.9,right:.01,neither:.09}}
 return Response.json({usage:{input_tokens:2345},answers:{target:{noul:.98},q0:item,q1:item}})
}
const origin='https://jev-madness.pages.dev'
const png=Buffer.alloc(40);png.writeBigUInt64BE(0x89504e470d0a1a0an);png.writeUInt32BE(280,16);png.writeUInt32BE(280,20)
const body=Buffer.concat([Buffer.from(new Uint32Array([40,40,40]).buffer),png,png,png])
const send=(ip='1.1.1.1',data=body)=>worker.fetch(new Request(origin+'/search',{method:'POST',headers:{origin,'x-count':'3','x-puzzle':'1','cf-connecting-ip':ip,'content-length':data.length+''},body:data}),env)
assert.equal((await send('1.1.1.1',Buffer.from('invalid'))).status,400)
const run=await send()
assert.equal(run.status,200)
assert.equal((await run.json()).remaining,99)
for(let i=0;i<4;i++)assert.equal((await send()).status,200)
assert.equal((await send()).status,429)
for(let i=0;i<93;i++)db.exec("insert into uses(ts,visitor) values(1,'old')")
const results=await Promise.all(Array.from({length:10},(_,i)=>send('1.1.1.'+(i+2))))
assert.equal(results.filter(r=>r.status===200).length,2)
assert.equal(sent,7)
console.log('Passed invalid upload, multipart, hourly and concurrent quota tests')
