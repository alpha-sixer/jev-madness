// Reproduce Python random.Random(20261214).shuffle for repeatable pairs.
// MT19937 initialized from a single 32-bit word (the solver's integer seed).
function drawOrder(count){
 const mt=new Uint32Array(624)
 mt[0]=19650218
 const mix=(i,c)=>Math.imul(mt[i]^(mt[i]>>>30),c)
 for(let i=1;i<624;i++)mt[i]=mix(i-1,1812433253)+i
 let i=1
 for(const phase of [0,1]){
  for(let step=0;step<624-phase;step++){
   mt[i]=(mt[i]^mix(i-1,phase?1566083941:1664525))+(phase?-i:20261214)
   if(++i===624){mt[0]=mt[623];i=1}
  }
 }
 mt[0]=0x80000000
 let index=0
 function word(){
  const j=index++%624
  const x=(mt[j]&0x80000000)|(mt[(j+1)%624]&0x7fffffff)
  let y=mt[j]=mt[(j+397)%624]^(x>>>1)^((x&1)?0x9908b0df:0)
  y^=y>>>11;y^=(y<<7)&0x9d2c5680;y^=(y<<15)&0xefc60000
  return (y^(y>>>18))>>>0
 }
 const ids=Array.from({length:count},(_,j)=>j)
 for(let k=count;k>1;k--){
  let j
  do{j=word()>>>Math.clz32(k)}while(j>=k)
  ;[ids[k-1],ids[j]]=[ids[j],ids[k-1]]
 }
 return ids
}
// Identify bright or dark shapes relative to the dominant edge color.
function extract(img,ref){
 const w=img.naturalWidth,h=img.naturalHeight,n=w*h
 const canvas=document.createElement('canvas')
 canvas.width=w;canvas.height=h
 const ctx=canvas.getContext('2d')
 ctx.drawImage(img,0,0)
 const data=ctx.getImageData(0,0,w,h).data
 canvas.width=canvas.height=1
 const colors=new Map()
 function sample(i){
  const [r,g,b]=data.subarray(i*4,i*4+3),k=(r>>4)*256+(g>>4)*16+(b>>4)
  if(!colors.has(k))colors.set(k,[[],[],[]])
  const list=colors.get(k)
  list[0].push(r);list[1].push(g);list[2].push(b)
 }
 for(let x=0;x<w;x++){sample(x);sample(n-w+x)}
 for(let i=0;i<n;i+=w){sample(i);sample(i+w-1)}
 const [r,g,b]=[...colors.values()].sort((a,b)=>b[0].length-a[0].length)[0].map(arr=>arr.sort((a,b)=>a-b)[arr.length>>1])
 const mask=new Uint8Array(n),hist=new Uint32Array(256)
 let total=0
 for(let i=0;i<n;i++){
  const v=Math.max(Math.abs(data[4*i]-r),Math.abs(data[4*i+1]-g),Math.abs(data[4*i+2]-b))
  mask[i]=v;hist[v]++;total+=v
 }
 let count=0,sum=0,best=0,t=0
 for(let i=0;i<256;i++){
  count+=hist[i];sum+=i*hist[i]
  if(!count||count===n)continue
  const between=(sum*n-count*total)**2/(count*(n-count))
  if(between>best){best=between;t=i}
 }
 for(let i=0;i<n;i++)mask[i]=+(mask[i]>t)
 const trials=[],grown=mask.slice(),stack=new Int32Array(n)
 for(let gap=0;gap<=Math.min(24,Math.round(Math.sqrt(Math.min(w,h))));gap++){
  if(gap)for(let i=n-1;i>=0;i--){
   if(i%w)grown[i]|=grown[i-1]
   if(i>=w)grown[i]|=grown[i-w]|(i%w?grown[i-w-1]:0)
  }
  const seen=grown.slice(),boxes=[]
  for(let i=0;i<n;i++){
   if(!seen[i])continue
   let k=1,left=w,right=0,top=h,bottom=0
   seen[i]=0;stack[0]=i
   while(k){
    const p=stack[--k],x=p%w,y=(p/w)|0
    left=Math.min(left,x);top=Math.min(top,y);right=Math.max(right,x);bottom=Math.max(bottom,y)
    for(let row=Math.max(0,y-1);row<=Math.min(h-1,y+1);row++)
     for(let j=row*w+Math.max(0,x-1),end=row*w+Math.min(w-1,x+1);j<=end;j++)
      if(seen[j]){stack[k++]=j;seen[j]=0}
   }
   boxes.push([left,top,Math.max(1,right-left+1-gap),Math.max(1,bottom-top+1-gap)])
   if(boxes.length>30000)break
  }
  if(!boxes.length)return {boxes:[],dense:false}
  if(boxes.length>30000)continue
  const spans=boxes.map(b=>Math.max(b[2],b[3])).sort((a,b)=>a-b)
  const size=spans[Math.floor(.75*(spans.length-1))]
  const kept=boxes.filter(b=>Math.max(b[2],b[3])>=size*.35)
  trials.push(kept)
  if(kept.length<=1||gap>=size/4||(trials.length>2&&kept.length<trials.at(-2).length*.75))break
 }
 let boxes=trials[0],drift=Infinity
 for(let i=1;i<trials.length-1;i++){
  const d=Math.abs(trials[i+1].length-trials[i-1].length)/trials[i].length
  if(d<drift){boxes=trials[i];drift=d}
 }
 if(!boxes||boxes.length>1600)throw Error('Too many objects. Try a smaller section.')
 boxes=boxes.filter(([x,y,a,b],i)=>!boxes.some(([u,v,c,d],j)=>i!==j&&u<=x&&v<=y&&u+c>=x+a&&v+d>=y+b))
 // Match the two-row ordering of OpenCV's connected components.
 boxes.sort((a,b)=>(a[1]>>1)-(b[1]>>1)||(a[0]>>1)-(b[0]>>1))
 const views=boxes.slice(),ratio=Math.min(1.5,Math.max(.67,Math.sqrt(ref.naturalHeight/ref.naturalWidth)))
 for(const [x,y,a,b] of boxes){
  if(a*b<n/16)continue
  let changes=0
  for(let j=0;j<b;j++)for(let i=0;i<a;i++){
   const p=(j+y)*w+x+i
   if(i&&mask[p]!==mask[p-1])changes++
   if(j&&mask[p]!==mask[p-w])changes++
  }
  const detail=changes/(a+b),start=views.length
  if(detail<36)continue
  for(const zoom of detail>=60?[4,6,10]:[4,6]){
   const cw=Math.round(Math.min(a,b/ratio)/zoom),ch=Math.round(cw*ratio)
   if(Math.min(cw,ch)<12)break
   const cols=Math.round(2*a/cw)-1,rows=Math.round(2*b/ch)-1
   if(views.length+cols*rows>1200)break
   for(let row=0;row<rows;row++)for(let col=0;col<cols;col++)
    views.push([x+Math.round(col*(a-cw)/(cols-1)),y+Math.round(row*(b-ch)/(rows-1)),cw,ch])
  }
  if(views.length>start&&views[start][2]===views.at(-1)[2])views.length=start
 }
 return {boxes:views,dense:views.length>boxes.length,pixels:data}
}

function consensus(items){
 const groups=new Map(),peaks=[],distinct=[]
 for(const item of items){
  const [x,y,w,h]=item.box
  item.x=x+w/2;item.y=y+h/2;item.size=w+'x'+h
  if(!groups.has(item.size))groups.set(item.size,[])
  groups.get(item.size).push(item)
 }
 for(const list of groups.values()){
  const mean=list.reduce((s,v)=>s+v.score,0)/list.length
  const sd=Math.sqrt(list.reduce((s,v)=>s+(v.score-mean)**2,0)/list.length)
  for(const v of list)v.vote=Math.max(0,(v.score-mean)/(sd+.01))
 }
 for(const v of items){
  if(v.score<=.5)break
  let other=false,support=0
  for(const q of items)if(Math.abs(v.x-q.x)<=q.box[2]/2&&Math.abs(v.y-q.y)<=q.box[3]/2){
   support+=q.vote
   if(q.score>.5&&q.size!==v.size)other=true
  }
  if(other&&support>0)peaks.push({...v,support})
 }
 for(const v of peaks.sort((a,b)=>b.support-a.support)){
  if(!distinct.some(q=>Math.abs(v.x-q.x)<=(q.box[2]+v.box[2])/2&&Math.abs(v.y-q.y)<=(q.box[3]+v.box[3])/2))distinct.push(v)
  if(distinct.length===16)break
 }
 return distinct
}

async function prepareSearch(board,ref,update){
 const started=performance.now()
 await Promise.all([board.decode(),ref.decode()])
 update({stage:'extracting'})
 await new Promise(resolve=>setTimeout(resolve,30))
 const {boxes,dense,pixels}=extract(board,ref), count=boxes.length
 if(!count)return {count,top:[],tokens:0,seconds:(performance.now()-started)/1000}
 const order=drawOrder(count)
 update({stage:'pairing',count})
 const canvas=document.createElement('canvas')
 const ctx=canvas.getContext('2d',{willReadFrequently:true})
 canvas.width=Math.max(280,ref.naturalWidth);canvas.height=Math.max(280,ref.naturalHeight)
 ctx.fillRect(0,0,canvas.width,canvas.height)
 ctx.drawImage(ref,Math.floor((canvas.width-ref.naturalWidth)/2),Math.floor((canvas.height-ref.naturalHeight)/2))
 const encode=type=>new Promise((ok,fail)=>canvas.toBlob(b=>b?ok(b):fail(Error('Unable to encode image.')),type,.9))
 const parts=[await encode('image/png')]
 canvas.width=canvas.height=280
 ctx.imageSmoothingEnabled=dense
 ctx.imageSmoothingQuality='high'
 for(let i=0;i<count;i+=2){
  ctx.fillRect(0,0,280,280)
  for(let k=0;k<2&&i+k<count;k++){
   const [x,y,w,h]=boxes[order[i+k]], scale=124/Math.max(w,h)
   const a=Math.max(1,Math.round(w*scale)),b=Math.max(1,Math.round(h*scale))
   const left=70+140*k-(a>>1),top=140-(b>>1)
   if(dense)ctx.drawImage(board,x,y,w,h,left,top,a,b)
   else{
    // Match OpenCV's top-left nearest-neighbor sampling, even on mobile.
    const tile=ctx.createImageData(a,b),dest=tile.data
    for(let row=0;row<b;row++){
     const base=(y+Math.floor(row*h/b))*board.naturalWidth+x
     for(let col=0;col<a;col++){
      const pos=4*(base+Math.floor(col*w/a)),j=4*(row*a+col)
      dest[j]=pixels[pos];dest[j+1]=pixels[pos+1];dest[j+2]=pixels[pos+2];dest[j+3]=255
     }
    }
    ctx.putImageData(tile,left,top)
   }
  }
  parts.push(encode(dense?'image/jpeg':'image/png'))
  if(parts.length%16===0){
   await parts.at(-1)
   update({stage:'pairing',count,done:parts.length-1})
  }
 }
 const images=await Promise.all(parts),sizes=new Uint32Array(images.map(b=>b.size))
 const body=new Blob([sizes,...images],{type:'application/octet-stream'})
 if(body.size>24*1024*1024)throw Error('Image batch too large. Try a smaller area.')
 update({stage:'judging',count,preview:order.slice(0,4).map(i=>[i+1,boxes[i]])})
 const response=await fetch('/search',{method:'POST',headers:{'X-Puzzle':'1','X-Count':String(count),'X-Dense':dense?'1':'0'},body})
 if(!response.headers.get('content-type')?.includes('application/json'))throw Error('Service interrupted. Check the quota before trying again.')
 const result=await response.json()
 if(!response.ok)throw Object.assign(Error(result.error||'Search unavailable.'),{remaining:result.remaining})
 const items=order.map((j,i)=>({id:j+1,box:boxes[j],score:result.scores[i]})).sort((a,b)=>b.score-a.score||a.id-b.id)
 const top=result.target<=.5?[]:dense?consensus(items):items.slice(0,3)
 return {...result,top,boxes,order,count,dense,seconds:(performance.now()-started)/1000}
}
