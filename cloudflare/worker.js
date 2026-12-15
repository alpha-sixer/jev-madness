const host='jev-madness.pages.dev'
const reply=(data,status=200)=>Response.json(data,{status,headers:{'Cache-Control':'no-store','X-Content-Type-Options':'nosniff'}})
const error=(message,status)=>reply({error:message},status)
async function available(db){
 const result=await db.prepare("SELECT 100 - COUNT(*) AS n FROM uses").first()
 return Math.max(0,result.n)
}
function network(ip){
 if(!ip.includes(':'))return ip
 const [l,r='']=ip.split('::'), a=l?l.split(':'):[], b=r?r.split(':'):[]
 const words=[...a,...Array(8-a.length-b.length).fill('0'),...b].slice(0,4).map(v=>parseInt(v,16).toString(16))
 const canonical=new URL('https://['+words.join(':')+'::]').hostname
 return canonical.slice(1,-1)+'/64'
}
async function visitorId(ip,secret){
 const key=await crypto.subtle.importKey('raw',Uint8Array.from(atob(secret),c=>c.charCodeAt(0)),{name:'HMAC',hash:'SHA-256'},false,['sign'])
 const sig=await crypto.subtle.sign('HMAC',key,new TextEncoder().encode(network(ip)))
 return Array.from(new Uint8Array(sig),v=>v.toString(16).padStart(2,'0')).join('')
}
function prepare(bytes,n,dense){
 const buffer=new DataView(bytes),images=[],assets={},questions={}
 const names=['ref-8bc571ab']
 questions.target={type:'noul',instructions:'Is there one clear, isolated visual target in the reference, such as a logo, card, face, or object, possibly with text? Reject general scenes without a clear target. Ignore incidental icons in a scene, photograph of equipment, or interface.'}
 const prompt=dense?'Which side shows the same specific subject as the reference? Look for matching colors, distinctive patterns and details. Reject lookalikes.':'Which item, if any, matches the reference design, allowing for blur? Require distinctive details.'
 let offset=4*(n+1)
 if(bytes.byteLength<offset)return
 for(let i=0;i<=n;i++){
  const length=buffer.getUint32(i*4,true),jpg=dense&&i>0
  if(length<32||length>(i?300000:5242880)||offset+length>bytes.byteLength)return
  if(jpg){
   if(buffer.getUint16(offset)!==0xffd8||buffer.getUint16(offset+length-2)!==0xffd9)return
  }else{
   if(buffer.getUint32(offset)!==0x89504e47||buffer.getUint32(offset+4)!==0x0d0a1a0a)return
   for(const pos of [16,20]){
    const side=buffer.getUint32(offset+pos)
    if(side<280||side>(i?280:1200))return
   }
  }
  const name=i?'img-e743-'+String(i-1).padStart(5,'0'):names[0]
  assets[name]={type:'image',part:'f'+i}
  if(i)questions['q'+(i-1)]={type:'choice',instructions:prompt+' '+name,criteria:{left:'Left item',right:'Right item',neither:'Neither is a match'}}
  images.push(new Uint8Array(bytes,offset,length))
  offset+=length
 }
 if(offset!==bytes.byteLength)return
 const boundary='jev'+crypto.randomUUID().replaceAll('-','')
 const body=['--'+boundary+'\r\nContent-Disposition: form-data; name="request"\r\nContent-Type: application/json\r\n\r\n',
 JSON.stringify({model:'jev-1.14.0',state:{reference:names[0]},questions,assets})]
 images.forEach((data,i)=>{
  const fmt=i&&dense?'jpeg':'png'
  body.push('\r\n--'+boundary+'\r\nContent-Disposition: form-data; name="f'+i+'"; filename="f'+i+'.'+fmt+'"\r\nContent-Type: image/'+fmt+'\r\n\r\n',data)
 })
 body.push('\r\n--'+boundary+'--\r\n')
 return {body:new Blob(body),boundary}
}
async function handle(request,env){
 const url=new URL(request.url)
 if(!['/search','/availability'].includes(url.pathname))return env.ASSETS.fetch(request)
 if(url.hostname!==host)return error('Use the main site.',403)
 const db=env.DB
 if(request.method==='GET'&&url.pathname==='/availability')return reply({remaining:await available(db),version:4})
 const ip=request.headers.get('CF-Connecting-IP')
 if(request.method!=='POST'||url.pathname!=='/search'||request.headers.get('Origin')!=='https://'+host||request.headers.get('X-Puzzle')!=='1'||!ip)return error('Use the search page.',403)
 if(!env.JEV_KEY||!env.VISITOR_SALT||!db)return error('Live search unavailable.',503)
 const count=Number(request.headers.get('X-Count')), length=Number(request.headers.get('Content-Length'))
 if(!Number.isInteger(count)||count<1||count>1600||length<=0||length>24*1024*1024)return error('Invalid size or object count.',400)
 const visitor=await visitorId(ip,env.VISITOR_SALT)
 const stats=await db.prepare("SELECT count(*) AS used, count(*) FILTER (WHERE visitor=? AND ts>unixepoch()-3600) AS recent FROM uses").bind(visitor).first()
 if(stats.used>=100)return reply({error:'Demo closed.',remaining:0},429)
 if(stats.recent>=5)return error('Five searches per network per hour. Try later.',429)
 const n=Math.ceil(count/2)
 const form=prepare(await request.arrayBuffer(),n,request.headers.get('X-Dense')==='1')
 if(!form)return error('Invalid batch. Choose smaller images.',400)
 const jevRequest=new Request('https://api.typesafe.ai/v1/systemone',{method:'POST',redirect:'manual',
   headers:{'Authorization':'Bearer '+env.JEV_KEY,'Content-Type':'multipart/form-data; boundary='+form.boundary,'TypeSafe-Danger-Zone-Images':'true','TypeSafe-Danger-Zone-Long-Context':'true'},body:await form.body.arrayBuffer()})
 // Reserve atomically before the one paid dispatch, including concurrent requests.
 const row=await db.prepare(`INSERT INTO uses(ts,visitor) SELECT unixepoch(),?1
 WHERE (SELECT count(*) FROM uses)<100
 AND (SELECT count(*) FROM uses WHERE visitor=?1 AND ts>unixepoch()-3600)<5 RETURNING id`).bind(visitor).first()
 if(!row)return reply({error:'Search limit reached.',remaining:await available(db)},429)
 const remaining=100-row.id
 let stage="connection"
 try{
  const upstream=await fetch(jevRequest)
  if(!upstream.ok)return reply({error:'Jev could not score this search ('+upstream.status+'). The attempt counted.',remaining},502)
  stage='response'
  const {answers,usage}=await upstream.json(),scores=[],neither=[]
  stage="scores"
  for(let i=0;i<n;i++){
   const p=answers['q'+i].probabilities
   scores.push(p.left,p.right);neither.push(p.neither)
  }
  stage="result"
  return reply({scores:scores.slice(0,count),neither,target:answers.target.noul,tokens:usage.input_tokens,remaining})
 }catch(e){return reply({error:'Jev was unavailable at '+stage+' ('+e.name+'). This attempt counted.',remaining},502)}
}
export default {async fetch(request,env){
 try{return await handle(request,env)}catch{return error('Service unavailable. Try later.',503)}
}}
