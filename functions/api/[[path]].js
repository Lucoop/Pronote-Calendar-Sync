const ORIGIN = 'https://pronote-calendar-sync.pages.dev';
const COOKIE = '__Host-pronote_session';
const tokenOK = v => typeof v === 'string' && /^[A-Za-z0-9_.-]{1,3800}$/.test(v);
class Failure extends Error { constructor(status){super('request failed');this.status=status;} }
const cookie = (v='',age=0) => `${COOKIE}=${v}; Path=/; Secure; HttpOnly; SameSite=Strict; Max-Age=${age}`;
function reply(status,data,session){const headers=new Headers({'Content-Type':'application/json; charset=utf-8','Cache-Control':'no-store','Referrer-Policy':'no-referrer','X-Content-Type-Options':'nosniff'});if(session)headers.set('Set-Cookie',session);return new Response(JSON.stringify(data),{status,headers});}
function pick(obj,keys){return Object.fromEntries(keys.map(k=>[k,obj[k]??null]));}
async function body(req){if(req.headers.get('content-type')?.split(';')[0]!=='application/json')throw new Failure(415);const reader=req.body?.getReader();if(!reader)throw new Failure(400);let size=0;const chunks=[];while(true){const {done,value}=await reader.read();if(done)break;size+=value.length;if(size>4096){await reader.cancel();throw new Failure(413);}chunks.push(value);}try{const bytes=new Uint8Array(size);let offset=0;for(const c of chunks){bytes.set(c,offset);offset+=c.length;}const x=JSON.parse(new TextDecoder().decode(bytes));if(!x||typeof x!=='object'||Array.isArray(x))throw Error();return x;}catch{throw new Failure(400);}}
export function handler(fetcher=fetch){return async ({request:req,env})=>{
 const url=new URL(req.url),path=url.pathname;
 if(url.origin!==ORIGIN)return reply(403,{error:'origin'});
 if(path==='/api/health'&&req.method==='GET')return reply(200,{version:'0.3.1-dev',configured:env.SUPABASE_URL==='https://woytellblarxuvwfflnf.supabase.co'&&/^sb_publishable_[A-Za-z0-9_-]+$/.test(env.SUPABASE_PUBLISHABLE_KEY||'')});
 const post=['/api/login','/api/verify','/api/logout'].includes(path);
 if(!post&&path!=='/api/dashboard')return reply(404,{error:'not_found'});
 if(req.method!==(post?'POST':'GET'))return reply(405,{error:'method'});
 if(post&&req.headers.get('Origin')!==ORIGIN)return reply(403,{error:'origin'});
 let token=req.headers.get('Cookie')?.split(';').map(x=>x.trim()).find(x=>x.startsWith(COOKIE+'='))?.slice(COOKIE.length+1);
 if(!tokenOK(token))token=null;
 async function call(p,t,data){const key=env.SUPABASE_PUBLISHABLE_KEY;if(env.SUPABASE_URL!=='https://woytellblarxuvwfflnf.supabase.co'||!/^sb_publishable_[A-Za-z0-9_-]+$/.test(key||''))throw new Failure(503);const headers={apikey:key,Accept:'application/json'};if(t)headers.Authorization='Bearer '+t;if(data!==undefined)headers['Content-Type']='application/json';let r;try{r=await fetcher(env.SUPABASE_URL+p,{method:data===undefined?'GET':'POST',headers,body:data===undefined?undefined:JSON.stringify(data),redirect:'error',signal:AbortSignal.timeout(10000)});}catch{throw new Failure(502);}if(!r.ok)throw new Failure([400,401,403,422,429].includes(r.status)?r.status:502);if(r.status===204)return null;try{const text=await r.text();return text?JSON.parse(text):null;}catch{throw new Failure(502);}}
 async function dashboard(t){const u=await call('/auth/v1/user',t);if(!u?.id)throw new Failure(401);const filter='&user_id=eq.'+encodeURIComponent(u.id);const m=await call('/rest/v1/cloud_members?select=slot'+filter,t);if(!Array.isArray(m)||m.length!==1)throw new Failure(403);const keys=['connected','event_count','change_count','window_start','window_end_exclusive','last_success_at','next_scheduled_at','state'];const akeys=['started_at','outcome','event_count','change_count'];const [s,a]=await Promise.all([call('/rest/v1/cloud_status?select='+keys.join(',')+filter,t),call('/rest/v1/cloud_activity?select='+akeys.join(',')+filter+'&order=started_at.desc&limit=20',t)]);if(!Array.isArray(s)||s.length>1||!Array.isArray(a))throw new Failure(502);return {email:u.email||'',status:s.length?pick(s[0],keys):{connected:false,event_count:0,change_count:0,state:'disconnected'},activity:a.map(x=>pick(x,akeys))};}
 try{
 if(!post){if(!token)throw new Failure(401);return reply(200,await dashboard(token));}
 const data=await body(req);
 if(path==='/api/logout'){return reply(200,{ok:true},cookie());}
 if(path==='/api/login'){if(typeof data.email!=='string'||data.email.length>254||!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(data.email))throw new Failure(400);try{await call('/auth/v1/otp?redirect_to='+encodeURIComponent(ORIGIN+'/'),null,{email:data.email,create_user:false});}catch(e){if(![400,401,403,422].includes(e.status))throw e;}return reply(200,{ok:true});}
 if(typeof data.token_hash!=='string'||!/^[A-Za-z0-9_-]{20,512}$/.test(data.token_hash)||!['email','invite'].includes(data.type))throw new Failure(400);
 const session=await call('/auth/v1/verify',null,{token_hash:data.token_hash,type:data.type});if(!tokenOK(session?.access_token))throw new Failure(502);await dashboard(session.access_token);const age=Math.min(3600,Math.floor(Number(session.expires_in)));if(!Number.isFinite(age)||age<=0)throw new Failure(401);return reply(200,{ok:true},cookie(session.access_token,age));
 }catch(e){const status=e instanceof Failure?e.status:502;return reply(status,{error:status===429?'rate_limit':status>=500?'service_unavailable':'access_denied'},!post&&[401,403].includes(status)?cookie():undefined);}
};}
export const onRequest = handler();
