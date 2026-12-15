"""Single Mac + Cloudflare Tunnel. Start with an explicit, persistent quota file."""
import base64
import hashlib
import hmac
import ipaddress
import json
import os
import secrets
import sqlite3
import subprocess
import sys
import threading
import time
from contextlib import closing
from pathlib import Path

import requests
from flask import Flask, request
from waitress import serve

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from solver import rank, ask

LIMIT = 100
HOURLY = 5
MB = 1024*1024
app = Flask(__name__,static_folder=None)
app.config['MAX_CONTENT_LENGTH'] = 10*MB
slots = threading.BoundedSemaphore(2)


def initialize(path):
    # Exclusive creation prevents a second initialization from resetting usage.
    path.touch(mode=0o600, exist_ok=False)
    with closing(sqlite3.connect(path)) as db, db:
        db.execute('CREATE TABLE config(salt BLOB NOT NULL)')
        db.execute('INSERT INTO config VALUES(?)',(secrets.token_bytes(32),))
        db.execute('CREATE TABLE uses(id INTEGER PRIMARY KEY CHECK(id BETWEEN 1 AND 100), ts INTEGER, visitor TEXT)')


def quota(path, visitor=None, reserve=False):
    # Never recreate a missing database. Reserve before the only paid outbound call.
    with closing(sqlite3.connect(path.as_uri()+'?mode=rw',uri=True)) as db, db:
        db.execute('BEGIN IMMEDIATE')
        used = db.execute('SELECT count(*) FROM uses').fetchone()[0]
        if used >= LIMIT or not visitor:
            return max(0,LIMIT-used)
        salt = db.execute('SELECT salt FROM config').fetchone()[0]
        digest = hmac.digest(salt,visitor.encode(),'sha256').hex()
        now = int(time.time())
        recent = db.execute('SELECT count(*) FROM uses WHERE visitor=? AND ts>?',(digest,now-3600)).fetchone()[0]
        if recent >= HOURLY:
            return -1
        if reserve:
            db.execute('INSERT INTO uses(ts,visitor) VALUES(?,?)',(now,digest))
        return LIMIT-used


def prepare(data,size):
    job = subprocess.run([sys.executable,'-I','-B',str(ROOT/'mac/prepare.py'),str(size)],
                         input=data,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                         timeout=20,env={'OPENCV_IO_MAX_IMAGE_PIXELS':'4000000',
                         'OPENCV_IO_MAX_IMAGE_WIDTH':'4096','OPENCV_IO_MAX_IMAGE_HEIGHT':'4096'})
    if job.returncode or len(job.stdout)>30*MB:
        raise ValueError()
    return json.loads(job.stdout)


def configure(path,hostname,key):
    page=(ROOT/'index.html').read_text().replace('<title>', '<meta name="limited-demo"><title>')
    script=page.split('<script>')[1].split('</script>')[0]
    checksum=base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
    app.config.update(DB=path,HOSTNAME=hostname,HTML=page,KEY=key,HASH=checksum)
    app.config['TRUSTED_HOSTS']=[hostname]


@app.after_request
def headers(response):
    response.headers.update({
        'Cache-Control':'no-store','X-Content-Type-Options':'nosniff',
        'Referrer-Policy':'no-referrer','X-Frame-Options':'DENY',
        'Permissions-Policy':'camera=(),microphone=(),geolocation=()',
        'Content-Security-Policy':"default-src 'none'; base-uri 'none'; frame-ancestors 'none'; "
            "form-action 'none'; connect-src 'self'; img-src 'self' blob:; style-src 'unsafe-inline'; "
            "script-src 'sha256-"+app.config['HASH']+"'"})
    return response


@app.errorhandler(Exception)
def fail(error):
    code = getattr(error,'code',503)
    return {'error':'Upload too large.' if code==413 else 'Search unavailable. Try later.'}, code


@app.get('/')
@app.get('/live')
def home():
    return app.config['HTML']


@app.get('/availability')
def availability():
    return {'remaining':quota(app.config['DB'])}


def blocked(left):
    if left==0:
        return {'error':'All 100 demo searches have been used. Search is closed.', 'remaining':0},429
    if left<0:
        return {'error':'Five searches per network per hour. Please try later.'},429


@app.post('/search')
def search():
    start=time.monotonic()
    if (request.host!=app.config['HOSTNAME'] or request.headers.get('Origin')!='https://'+app.config['HOSTNAME']
        or request.headers.get('X-Puzzle')!='1' or not request.headers.get('CF-Connecting-IP')):
        return {'error':'Open the demo in your browser to search.'},403
    ip=ipaddress.ip_address(request.headers['CF-Connecting-IP'])
    visitor=str(ip if ip.version==4 else ipaddress.ip_network((ip,64),strict=False))
    db=app.config['DB']
    denial=blocked(quota(db,visitor))
    if denial:return denial
    if not slots.acquire(False):
        return {'error':'Two searches are running. Try again shortly.'},429
    try:
        size=request.headers.get('X-Reference-Bytes',type=int)
        if not size or not 0<size<=5*MB or not 0<(request.content_length or 0)-size<=5*MB:
            return {'error':'Choose two images of up to 5 MB each.'},400
        try:
            work=prepare(request.get_data(),size)
        except (ValueError,subprocess.TimeoutExpired):
            return {'error':'Use smaller JPG or PNG files with clear, separated objects.'},400
        if not work:
            return dict(top=[],count=0,tokens=0,seconds=time.monotonic()-start)
        boxes,order,payload=work
        denial=blocked(quota(db,visitor,reserve=True))
        if denial:return denial
        try:
            result=ask(payload,app.config['KEY'])
            answers=result['answers']
            target=answers['target']['noul']
            top=rank(boxes,order,answers)[:3] if target>.5 else []
            return dict(top=top,target=target,count=len(boxes),seconds=time.monotonic()-start,
                        tokens=result['usage']['input_tokens'],remaining=quota(db))
        except (requests.RequestException,KeyError,ValueError):
            return {'error':'Jev could not complete the search. This attempt counted toward the limit.'},502
    finally:
        slots.release()


if __name__=='__main__':
    os.umask(0o077)
    path=Path(sys.argv[1]).resolve()
    if sys.argv[2]=='init':
        initialize(path)
    else:
        import getpass
        secret=getpass.getpass('TypeSafe key: ') if sys.stdin.isatty() else sys.stdin.readline().strip()
        if not secret:sys.exit('Missing key')
        configure(path,sys.argv[2],secret)
        print('Remaining',quota(path),flush=True)
        serve(app,host='127.0.0.1',port=int(sys.argv[3]),threads=4,connection_limit=12,
              channel_timeout=35,max_request_header_size=16384,max_request_body_size=10*MB,
              inbuf_overflow=11*MB,clear_untrusted_proxy_headers=True)
