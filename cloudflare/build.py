from pathlib import Path
from hashlib import sha256
from base64 import b64encode
root=Path(__file__).resolve().parent
page=(root.parent/'index.html').read_text().replace('<title>', '<meta name="limited-demo"><title>')
i=page.index(" update({stage:'upload'})")
j=page.index('// The opening draw',i)
page=page[:i]+''' return {update,stop(){active=false;clearInterval(interval);arena.className=''}}
}

'''+page[j:]
page=page.replace("function track(ticket){","function track(){").replace('let active=true,phase=-1,timeout','let active=true,phase=-1').replace('if(i<=phase)return', 'if(i===2&&data.done){$("sub").textContent=data.done+" of "+Math.ceil(data.count/2)+" pairs ready";return}\n  if(i<=phase)return')
i=page.index(' const ticket=crypto.randomUUID()')
j=page.index('  arena.hidden=true',i)
page=page[:i]+''' const progress=track()
 try{
  const data=await prepareSearch(board,$('preview'),progress.update)
  availability(data.remaining)
  progress.stop()
'''+page[j:]
page=page.replace('}catch(e){hideDraw();note.textContent=e.message}finally{stop?.();lock(false)}','}catch(e){availability(e.remaining);hideDraw();note.textContent=e.message}finally{progress.stop();lock(false)}')
page=page.replace("<script>","<script>\n"+(root/'search.js').read_text()+"\n").replace('Jev is judging','Sending pairs to Jev').replace('First draw preview · Waiting for all scores.','First draw preview · Uploading and waiting for scores.')
script=page.split('<script>')[1].split('</script>')[0]
checksum=b64encode(sha256(script.encode()).digest()).decode()
(root/'public/index.html').write_text(page)
(root/'public/_headers').write_text(f"""/*
  Cache-Control: no-store
  Referrer-Policy: no-referrer
  X-Content-Type-Options: nosniff
  X-Frame-Options: DENY
  Permissions-Policy: camera=(),microphone=(),geolocation=()
  Content-Security-Policy: default-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'; connect-src 'self'; img-src 'self' blob:; style-src 'unsafe-inline'; script-src 'sha256-{checksum}'
""")
(root/'public/_worker.js').write_bytes((root/'worker.js').read_bytes())
