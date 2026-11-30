"""Local Supabase adapter. No privileged key, no client-controlled upstream URL."""
import json, os, re
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.error import HTTPError, URLError

class AuthFailure(Exception):
    def __init__(self,status): self.status=status

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs): return None

class Supabase:
    def __init__(self,url,key):
        if not re.fullmatch(r'https://[a-z0-9-]+\.supabase\.co',url): raise ValueError('SUPABASE_URL must be the project HTTPS URL, without trailing slash')
        if not key.startswith('sb_publishable_') or not re.fullmatch(r'[A-Za-z0-9_-]+',key): raise ValueError('Use the publishable key only')
        self.url=url; self.key=key; self.opener=build_opener(NoRedirect())
    @classmethod
    def from_env(cls): return cls(os.getenv('SUPABASE_URL',''),os.getenv('SUPABASE_PUBLISHABLE_KEY',''))
    def call(self,path,token=None,data=None):
        headers={'apikey':self.key,'Accept':'application/json'}
        if token: headers['Authorization']='Bearer '+token
        if data is not None: headers['Content-Type']='application/json'
        req=Request(self.url+path,data=None if data is None else json.dumps(data).encode(),headers=headers)
        try:
            with self.opener.open(req,timeout=12) as res:
                raw=res.read(1024*1024+1)
                if len(raw)>1024*1024: raise AuthFailure(502)
                return json.loads(raw) if raw else None
        except HTTPError as e:
            raise AuthFailure(e.code if e.code in (400,401,403,422,429) else 502) from None
        except (URLError,TimeoutError,ValueError,OSError): raise AuthFailure(502) from None
    def request_link(self,email):
        return self.call('/auth/v1/otp',data={'email':email,'create_user':False})
    def verify(self,token_hash,kind):
        return self.call('/auth/v1/verify',data={'token_hash':token_hash,'type':kind})
    def dashboard(self,token):
        # Auth service verifies token; PostgREST independently verifies it and applies RLS.
        user=self.call('/auth/v1/user',token)
        members=self.call('/rest/v1/cloud_members?select=slot',token)
        if not isinstance(members,list) or len(members)!=1: raise AuthFailure(403)
        rows=self.call('/rest/v1/cloud_status?select=connected,event_count,change_count,window_start,window_end_exclusive,last_success_at,next_scheduled_at,state',token)
        activity=self.call('/rest/v1/cloud_activity?select=started_at,outcome,event_count,change_count&order=started_at.desc&limit=20',token)
        if not isinstance(rows,list) or len(rows)>1 or not isinstance(activity,list): raise AuthFailure(502)
        allowed=('connected','event_count','change_count','window_start','window_end_exclusive','last_success_at','next_scheduled_at','state')
        status={k:rows[0].get(k) for k in allowed} if rows else {'connected':False,'event_count':0,'change_count':0,'state':'disconnected'}
        return {'email':user.get('email',''),'status':status,'activity':[{k:r.get(k) for k in ('started_at','outcome','event_count','change_count')} for r in activity]}
