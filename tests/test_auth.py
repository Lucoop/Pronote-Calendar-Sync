import json, threading, unittest
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from backend.auth import Supabase, AuthFailure
from backend.app import make_server, ORIGIN

class FakeSupabase(Supabase):
    def __init__(self): self.calls=[]
    def call(self,path,token=None,data=None):
        self.calls.append((path,token,data))
        if path=='/auth/v1/otp':
            if data['email']=='absent@example.invalid':raise AuthFailure(422)
            return {}
        if path=='/auth/v1/verify':return {'access_token':'valid.a.token' if data['token_hash']=='a'*64 else 'outsider.token','expires_in':3600}
        if token not in ('valid.a.token','valid.b.token','outsider.token'):raise AuthFailure(401)
        if path=='/auth/v1/user':return {'email':('a' if token=='valid.a.token' else 'b')+'@example.invalid'}
        if path.startswith('/rest/v1/cloud_members'):return [] if token=='outsider.token' else [{'slot':1 if token=='valid.a.token' else 2}]
        if path.startswith('/rest/v1/cloud_status'):return [{'connected':False,'event_count':34 if token=='valid.a.token' else 9,'state':'disconnected','events':['should never appear']}]
        if path.startswith('/rest/v1/cloud_activity'):return []
        raise AssertionError(path)

class AuthTests(unittest.TestCase):
    def setUp(self):
        self.auth=FakeSupabase(); self.server=make_server(self.auth,0); self.thread=threading.Thread(target=self.server.serve_forever,daemon=True); self.thread.start();self.base='http://127.0.0.1:'+str(self.server.server_port)
    def tearDown(self):self.server.shutdown();self.server.server_close();self.thread.join()
    def req(self,path,body=None,cookie=None,origin=ORIGIN,host='127.0.0.1:8080'):
        h={'Host':host,'Origin':origin}
        if cookie:h['Cookie']=cookie
        if body is not None:h['Content-Type']='application/json'
        req=Request(self.base+path,data=None if body is None else json.dumps(body).encode(),headers=h)
        try:r=urlopen(req,timeout=5)
        except HTTPError as e:r=e
        with r:return r.status,r.headers,json.loads(r.read())
    def test_requires_cookie(self):self.assertEqual(self.req('/api/dashboard')[0],401)
    def test_invalid_cookie(self):self.assertEqual(self.req('/api/dashboard',cookie='pronote_session=invalid')[0],401)
    def test_login_no_signup(self):
        self.assertEqual(self.req('/api/login',{'email':'a@example.invalid'})[0],200)
        self.assertEqual(self.auth.calls[-1][2]['create_user'],False)
        self.assertEqual(self.req('/api/login',{'email':'absent@example.invalid'})[2],{'ok':True})
    def test_verify_cookie(self):
        code,h,body=self.req('/api/verify',{'token_hash':'a'*64,'type':'email'})
        self.assertEqual(code,200);self.assertEqual(body,{'ok':True});self.assertIn('HttpOnly',h['Set-Cookie']);self.assertIn('SameSite=Strict',h['Set-Cookie']);self.assertEqual(h['Cache-Control'],'no-store')
    def test_invite(self):self.assertEqual(self.req('/api/verify',{'token_hash':'a'*64,'type':'invite'})[0],200)
    def test_outsider(self):
        code,h,_=self.req('/api/verify',{'token_hash':'b'*64,'type':'email'});self.assertEqual(code,403);self.assertIsNone(h.get('Set-Cookie'))
    def test_outsider_dashboard(self):self.assertEqual(self.req('/api/dashboard',cookie='pronote_session=outsider.token')[0],403)
    def test_two_accounts_mock(self):
        a=self.req('/api/dashboard?user_id=b',cookie='pronote_session=valid.a.token')[2];b=self.req('/api/dashboard',cookie='pronote_session=valid.b.token')[2]
        self.assertEqual(a['status']['event_count'],34);self.assertEqual(b['status']['event_count'],9);self.assertNotIn('events',a['status']);self.assertNotIn('user_id',a)
    def test_cross_origin(self):self.assertEqual(self.req('/api/login',{'email':'a@example.invalid'},origin='https://evil.invalid')[0],403)
    def test_wrong_host(self):self.assertEqual(self.req('/api/dashboard',host='evil.invalid')[0],403)
    def test_invalid_type(self):self.assertEqual(self.req('/api/verify',{'token_hash':'a'*64,'type':'recovery'})[0],400)
    def test_logout(self):
        code,h,_=self.req('/api/logout',{});self.assertEqual(code,200);self.assertIn('Max-Age=0',h['Set-Cookie'])
    def test_rate_limit(self):
        for _ in range(10):self.assertEqual(self.req('/api/login',{'email':'a@example.invalid'})[0],200)
        self.assertEqual(self.req('/api/login',{'email':'a@example.invalid'})[0],429)
    def test_config(self):
        with self.assertRaises(ValueError):Supabase('http://127.0.0.1','sb_publishable_fake')
        with self.assertRaises(ValueError):Supabase('https://abc.supabase.co','sb_secret_fake')
