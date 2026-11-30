"""Local auth integration server (loopback only); not a production HTTP server."""
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from http.cookies import SimpleCookie,CookieError
from pathlib import Path
import json,re,time,threading
from .auth import Supabase,AuthFailure
ROOT=Path(__file__).resolve().parents[1]/'frontend'
ORIGIN='http://127.0.0.1:8080'
COOKIE='pronote_session'
class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args): pass # Never log URLs, tokens or email addresses.
    def reply(self,status,data,kind='application/json; charset=utf-8',cookie=None):
        body=json.dumps(data,ensure_ascii=False).encode() if kind.startswith('application/json') else data
        self.send_response(status);self.send_header('Content-Type',kind);self.send_header('Content-Length',str(len(body)))
        self.send_header('Cache-Control','no-store');self.send_header('Referrer-Policy','no-referrer');self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Content-Security-Policy',"default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'")
        if cookie:self.send_header('Set-Cookie',cookie)
        self.end_headers();self.wfile.write(body)
    def token(self):
        try:
            c=SimpleCookie(self.headers.get('Cookie',''));v=c[COOKIE].value
            return v if re.fullmatch(r'[A-Za-z0-9_.-]{1,3800}',v) else None
        except (CookieError,KeyError):return None
    def cookie(self,value='',age=0): return f'{COOKIE}={value}; Path=/; HttpOnly; SameSite=Strict; Max-Age={age}'
    def do_GET(self):
        if self.headers.get('Host')!='127.0.0.1:8080':return self.reply(403,{'error':'host'})
        path=self.path.split('?')[0]
        if path in ('/','/style.css','/app.js'):
            name,kind={'/':('index.html','text/html'),'/style.css':('style.css','text/css'),'/app.js':('app.js','text/javascript')}[path]
            return self.reply(200,(ROOT/name).read_bytes(),kind+'; charset=utf-8')
        if path!='/api/dashboard':return self.reply(404,{'error':'not_found'})
        token=self.token()
        if not token:return self.reply(401,{'error':'session_required'})
        try:return self.reply(200,self.server.auth.dashboard(token))
        except AuthFailure as e:return self.reply(e.status,{'error':'access_denied' if e.status in (401,403) else 'service_unavailable'},cookie=self.cookie() if e.status in (401,403) else None)
    def do_POST(self):
        if self.headers.get('Host')!='127.0.0.1:8080' or self.headers.get('Origin')!=ORIGIN:return self.reply(403,{'error':'origin'})
        if self.headers.get('Content-Type','').split(';')[0]!='application/json':return self.reply(415,{'error':'content_type'})
        try:
            size=int(self.headers.get('Content-Length','0'))
            if not 0<size<=4096:raise ValueError()
            data=json.loads(self.rfile.read(size));assert isinstance(data,dict)
        except (ValueError,AssertionError):return self.reply(400,{'error':'invalid_request'})
        path=self.path
        if path=='/api/logout':return self.reply(200,{'ok':True},cookie=self.cookie())
        if path not in ('/api/login','/api/verify'):return self.reply(404,{'error':'not_found'})
        # Local guard only; production needs distributed rate limiting.
        with self.server.guard:
            t=time.monotonic();self.server.attempts=[x for x in self.server.attempts if t-x<60]
            if len(self.server.attempts)>=10:return self.reply(429,{'error':'rate_limit'})
            self.server.attempts.append(t)
        try:
            if path=='/api/login':
                email=data.get('email','')
                if not isinstance(email,str) or len(email)>254 or not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',email):return self.reply(400,{'error':'email'})
                try:self.server.auth.request_link(email)
                except AuthFailure as e:
                    if e.status not in (400,401,403,422):raise
                return self.reply(200,{'ok':True}) # generic answer avoids account enumeration
            hash_=data.get('token_hash');kind=data.get('type')
            if not isinstance(hash_,str) or not re.fullmatch(r'[A-Za-z0-9_-]{20,512}',hash_) or kind not in ('email','invite'):return self.reply(400,{'error':'invalid_link'})
            session=self.server.auth.verify(hash_,kind);token=session.get('access_token','')
            if not isinstance(token,str) or not re.fullmatch(r'[A-Za-z0-9_.-]{1,3800}',token):raise AuthFailure(502)
            self.server.auth.dashboard(token) # membership gate before setting cookie
            age=min(3600,int(session.get('expires_in',3600)))
            if age<=0:raise AuthFailure(401)
            return self.reply(200,{'ok':True},cookie=self.cookie(token,age))
        except AuthFailure as e:return self.reply(e.status,{'error':'access_denied' if e.status in (400,401,403,422) else 'service_unavailable'})
        except (ValueError,TypeError,AttributeError):return self.reply(502,{'error':'service_unavailable'})

def make_server(auth,port=8080):
    server=ThreadingHTTPServer(('127.0.0.1',port),Handler);server.auth=auth;server.guard=threading.Lock();server.attempts=[];return server
if __name__=='__main__':
    try:auth=Supabase.from_env()
    except ValueError as e:raise SystemExit(str(e))
    print('Auth locale : '+ORIGIN,flush=True);make_server(auth).serve_forever()
