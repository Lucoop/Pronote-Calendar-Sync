"""Local demonstration only: deliberately no account or credential endpoints."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from datetime import datetime, timedelta, time
import json, hashlib
from .domain import Event, PARIS, window, visible, ical, scheduled, UTC

ROOT=Path(__file__).resolve().parents[1]/'demo_frontend'

def sample(now):
    a,_=window(now)
    return [Event(f'demo-{(a+timedelta(days=i)).isoformat()}-{j}@pronote-sync.invalid',subject,datetime.combine(a+timedelta(days=i),time(8+j),PARIS),datetime.combine(a+timedelta(days=i),time(9+j),PARIS),room) for i in range(14) if i%7<5 for j,(subject,room) in enumerate([('Mathématiques','B204'),('Anglais','A102'),('Physique-chimie','C108')])]

def statistics(now):
    a,b=window(now)
    t=now.astimezone(UTC).replace(second=0,microsecond=0)+timedelta(minutes=1)
    for _ in range(7*24*60):
        if scheduled(t): break
        t+=timedelta(minutes=1)
    return {'demo':True,'window_start':str(a),'window_end_inclusive':str(b-timedelta(days=1)),
            'event_count':len(visible(sample(now),now)), 'next_scheduled_at':t.isoformat(),
            'last_success_at':None,'connected':False,'scheduler_active':False}

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        now=datetime.now(PARIS); events=sample(now); path=self.path.split('?')[0]
        if path=='/api/demo':
            body=json.dumps(statistics(now)).encode(); kind='application/json'
        elif path=='/demo.ics':
            a,_=window(now); body=ical(events,now,datetime.combine(a,time(),PARIS)).encode();kind='text/calendar; charset=utf-8'
        elif path in ('/','/app.js','/style.css'):
            name={'/':'index.html','/app.js':'app.js','/style.css':'style.css'}[path];body=(ROOT/name).read_bytes();kind={'/':'text/html; charset=utf-8','/app.js':'text/javascript; charset=utf-8','/style.css':'text/css; charset=utf-8'}[path]
        else: self.send_error(404);return
        etag='"'+hashlib.sha256(body).hexdigest()+'"'
        self.send_response(304 if self.headers.get('If-None-Match')==etag else 200)
        self.send_header('Content-Type',kind);self.send_header('ETag',etag);self.send_header('Cache-Control','no-cache');self.send_header('X-Content-Type-Options','nosniff');self.send_header('Content-Security-Policy',"default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'")
        self.end_headers()
        if self.headers.get('If-None-Match')!=etag: self.wfile.write(body)

if __name__=='__main__':
    print('Demo: http://127.0.0.1:8080',flush=True)
    ThreadingHTTPServer(('127.0.0.1',8080),Handler).serve_forever()
