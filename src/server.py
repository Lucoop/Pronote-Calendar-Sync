import logging
import hmac,json,hashlib
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from email.utils import format_datetime
from datetime import datetime
from .core import active
from .calendar import ical

log = logging.getLogger("pronote.http")

def make_server(store,token,port=8787,host='0.0.0.0'):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args): pass # URLs contain secrets
        def log_request(self,code="-",size="-"):
            log.info("HTTP route=%s statut=%s",getattr(self,"safe_route","refusée"),code)
        def do_GET(self):
            prefix='/calendar/'+token+'/'
            path=self.path.split('?')[0]
            if not (hmac.compare_digest(self.headers.get('Authorization',''),'Bearer '+token) or path.startswith(prefix)):
                self.send_error(404);return
            route=path[len(prefix):] if path.startswith(prefix) else path.lstrip('/')
            s=store.get()
            if route not in ('pronote.ics','api/snapshot','api/baseline','api/status'): self.send_error(404);return
            self.safe_route=route
            if not s: self.send_error(503);return
            if route=='pronote.ics': body=ical(s);typ='text/calendar; charset=utf-8'
            else:
                if route=='api/baseline': data=dict(s['baseline']);data['events']=active(data['events'])
                elif route=='api/status': data={k:s[k] for k in ('version','checked_at','updated_at','error','start','end')}
                else: data={k:s[k] for k in ('version','start','end','updated_at','checked_at','error')};data['events']=active(s['events']);data['schema']=1;data['complete']=True
                body=json.dumps(data,ensure_ascii=False).encode();typ='application/json; charset=utf-8'
            etag='"'+hashlib.sha256(body).hexdigest()+'"'; match=self.headers.get('If-None-Match')==etag
            self.send_response(304 if match else 200);self.send_header('ETag',etag);self.send_header('Cache-Control','private, no-cache');self.send_header('Content-Type',typ)
            self.send_header('Last-Modified',format_datetime(datetime.fromisoformat(s['updated_at']),usegmt=True));self.send_header('Content-Length',str(0 if match else len(body)));self.end_headers()
            if not match: self.wfile.write(body)
            if route=="api/snapshot" and not match: log.info("Snapshot transmis cours=%d version=%s",len(active(s["events"])),s["version"][:12])
    return ThreadingHTTPServer((host,port),Handler)
