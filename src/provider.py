import datetime as dt, json, os, getpass, uuid, tempfile
from pathlib import Path
from .core import TZ,window
class AuthError(Exception): pass

def save(path,client):
    fd,tmp=tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd,'w') as f: json.dump(client.export_credentials(),f);f.flush();os.fsync(f.fileno())
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)
def login(path):
    import pronotepy
    qr=json.loads(getpass.getpass('JSON du QR code : '));pin=getpass.getpass('PIN : ')
    client=pronotepy.Client.qrcode_login(qr,pin,str(uuid.uuid4()))
    if not client.logged_in: raise AuthError()
    save(path,client)
def fetch(path,t,demo=False):
    a,b=window(t)
    if demo:
        return [dict(subject='Mathématiques (démo)',start=dt.datetime.combine(a+dt.timedelta(days=i),dt.time(9),TZ).isoformat(),end=dt.datetime.combine(a+dt.timedelta(days=i),dt.time(10),TZ).isoformat(),room='B204',teacher='Démo') for i in range(14) if i%7<5]
    import pronotepy
    if not path.exists(): raise AuthError()
    client=pronotepy.Client.token_login(**json.loads(path.read_text()))
    if not client.logged_in: raise AuthError()
    save(path,client)
    def iso(d): return (d if d.tzinfo else d.replace(tzinfo=TZ)).isoformat()
    def names(l,plural,singular): return ', '.join(getattr(l,plural,[]) or []) or str(getattr(l,singular,'') or '')
    result=[]
    for offset in (0,7):
        monday=a+dt.timedelta(days=offset)
        for l in client.lessons(monday,monday+dt.timedelta(days=6)):
            result.append(dict(subject=l.subject.name if l.subject else 'Activité',start=iso(l.start),end=iso(l.end),room=names(l,'classrooms','classroom'),teacher=names(l,'teacher_names','teacher_name'),group=names(l,'group_names','group_name'),canceled=bool(l.canceled)))
        save(path,client)
    return result
