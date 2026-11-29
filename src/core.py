import datetime as dt
import hashlib, json, sqlite3, uuid
from zoneinfo import ZoneInfo
TZ=ZoneInfo('Europe/Paris')
UTC=dt.timezone.utc

def now(): return dt.datetime.now(TZ)
def window(t):
    start=t.astimezone(TZ).date()-dt.timedelta(days=t.astimezone(TZ).weekday())
    return start,start+dt.timedelta(days=14)
def scheduled(t):
    t=t.astimezone(TZ)
    if t.minute!=0: return False
    return t.hour in ({5,10} if t.weekday()>=5 else {0,3,5,6,18,21,*range(7,18)})
def canonical(x): return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'))
def digest(x): return hashlib.sha256(canonical(x).encode()).hexdigest()
def normalize(rows,t):
    if not isinstance(rows,list): raise ValueError('invalid rows')
    a,b=window(t); out=[]; seen=set()
    for r in rows:
        start,end=[dt.datetime.fromisoformat(r[k]) for k in ('start','end')]
        if start.tzinfo is None or end.tzinfo is None or end<=start: raise ValueError('invalid dates')
        if not a<=start.astimezone(TZ).date()<b: raise ValueError('outside window')
        if not isinstance(r.get('canceled',False),bool): raise ValueError('invalid cancellation')
        e={k:str(r.get(k) or '') for k in ('subject','room','teacher','group')}
        if not e['subject']: raise ValueError('missing subject')
        e.update(start=start.astimezone(UTC).isoformat(),end=end.astimezone(UTC).isoformat(),canceled=r.get('canceled',False))
        h=digest(e)
        if h not in seen: out.append(e); seen.add(h)
    return out

def reconcile(old,rows):
    # Match exact subject/group/start first, then unambiguous same-day moves.
    pool=list(old); result=[]; pending=[]
    def key(e): return (e['subject'],e['group'],e['start'])
    for r in rows:
        matches=[e for e in pool if key(e)==key(r)]
        if len(matches)==1:
            e=matches[0]; pool.remove(e); result.append({**r,'uid':e['uid']})
        else: pending.append(r)
    def day(e): return dt.datetime.fromisoformat(e['start']).astimezone(TZ).date()
    for r in pending:
        matches=[e for e in pool if (e['subject'],e['group'],day(e))==(r['subject'],r['group'],day(r))]
        peers=[e for e in pending if (e['subject'],e['group'],day(e))==(r['subject'],r['group'],day(r))]
        if len(matches)==len(peers)==1:
            e=matches[0];pool.remove(e);uid=e['uid']
        else: uid=str(uuid.uuid4())
        result.append({**r,'uid':uid})
    return sorted(result,key=lambda e:(e['start'],e['uid']))
def active(rows): return [e for e in rows if not e['canceled']]
def importance(old,new,t):
    old={e['uid']:e for e in active(old)}; new={e['uid']:e for e in active(new)}; p=0
    for uid in old.keys()|new.keys():
        a,b=old.get(uid),new.get(uid)
        if a==b: continue
        major=not a or not b or any(a[k]!=b[k] for k in ('start','end','subject','group'))
        room=bool(a and b and a['room']!=b['room'])
        if not major and not room: continue
        for e in (a,b):
            if not e: continue
            d=dt.datetime.fromisoformat(e['start']).astimezone(TZ).date(); delta=(d-t.astimezone(TZ).date()).days
            if delta==0 and dt.datetime.fromisoformat(e['end'])>t: p=max(p,4 if major else 3)
            elif delta==1: p=max(p,3)
    return p

class Store:
    def __init__(self,path):
        self.path=path
        with self.connect() as c:
            c.executescript('PRAGMA journal_mode=WAL; CREATE TABLE IF NOT EXISTS state (id INTEGER PRIMARY KEY CHECK(id=1), body TEXT NOT NULL); CREATE TABLE IF NOT EXISTS outbox (id INTEGER PRIMARY KEY, priority INTEGER NOT NULL, kind TEXT NOT NULL); CREATE TABLE IF NOT EXISTS errors (id INTEGER PRIMARY KEY CHECK(id=1), kind TEXT NOT NULL);')
    def connect(self): return sqlite3.connect(self.path,timeout=10)
    def get(self,c=None):
        if c is None:
            with self.connect() as conn: return self.get(conn)
        r=c.execute('SELECT body FROM state WHERE id=1').fetchone();return json.loads(r[0]) if r else None
    def apply(self,rows,t,allow_empty=False):
        rows=normalize(rows,t); a,b=map(str,window(t))
        with self.connect() as c:
            c.execute('BEGIN IMMEDIATE'); prev=self.get(c); old=prev['events'] if prev else []
            overlap=[e for e in old if a<=str(dt.datetime.fromisoformat(e['start']).astimezone(TZ).date())<b]
            if not allow_empty:
                # A formerly populated week returning empty is suspicious. Confirm manually.
                def week(e): return (dt.datetime.fromisoformat(e['start']).astimezone(TZ).date()-dt.date.fromisoformat(a)).days//7
                if {week(e) for e in active(overlap)}-{week(e) for e in rows}: raise ValueError('unexpected empty week')
            events=reconcile(overlap,rows); version=digest([a,b,events]); changed=not prev or prev['version']!=version
            stamp=t.astimezone(UTC).isoformat(); baseline=prev.get('baseline') if prev else None
            if not baseline or (t.astimezone(TZ).hour>=5 and baseline['date']!=str(t.astimezone(TZ).date())):
                baseline={'date':str(t.astimezone(TZ).date()),'version':version,'events':events,'start':a,'end':b,'updated_at':stamp}
            state={'version':version,'events':events,'start':a,'end':b,'checked_at':stamp,'updated_at':stamp if changed else prev['updated_at'],'baseline':baseline,'error':None}
            c.execute('INSERT OR REPLACE INTO state VALUES(1,?)',(canonical(state),));c.execute('DELETE FROM errors')
            p=importance(overlap,events,t) if prev else 0
            if p: c.execute('INSERT INTO outbox(priority,kind) VALUES (?,?)',(p,'change'))
            return state
    def fail(self,kind):
        with self.connect() as c:
            c.execute('BEGIN IMMEDIATE'); s=self.get(c)
            previous=c.execute('SELECT kind FROM errors WHERE id=1').fetchone()
            if previous and previous[0]==kind: return
            c.execute('INSERT OR REPLACE INTO errors VALUES(1,?)',(kind,))
            if s: s['error']=kind;c.execute('UPDATE state SET body=? WHERE id=1',(canonical(s),))
            if not c.execute('SELECT 1 FROM outbox WHERE kind=?',(kind,)).fetchone(): c.execute('INSERT INTO outbox(priority,kind) VALUES(4,?)',(kind,))
    def pending(self):
        with self.connect() as c: return c.execute('SELECT id,priority,kind FROM outbox ORDER BY id').fetchall()
    def ack(self,id):
        with self.connect() as c: c.execute('DELETE FROM outbox WHERE id=?',(id,))
