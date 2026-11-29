import datetime as dt
from .core import active

def escape(s): return str(s).replace('\\','\\\\').replace('\r\n','\n').replace('\r','\n').replace('\n','\\n').replace(';','\\;').replace(',','\\,')
def fold(line):
    out=[]; part=''
    for ch in line:
        if len((part+ch).encode())>75: out.append(part);part=' '
        part+=ch
    return '\r\n'.join(out+[part])
def stamp(s): return dt.datetime.fromisoformat(s).astimezone(dt.timezone.utc).strftime('%Y%m%dT%H%M%SZ')
def ical(s):
    lines=['BEGIN:VCALENDAR','VERSION:2.0','PRODID:-//Pronote-iCal//FR','CALSCALE:GREGORIAN','X-WR-CALNAME:Pronote']
    for e in active(s['events']):
        lines+=['BEGIN:VEVENT','UID:'+e['uid']+'@pronote-ical','DTSTAMP:'+stamp(s['updated_at']),'DTSTART:'+stamp(e['start']),'DTEND:'+stamp(e['end']),'SUMMARY:'+escape(e['subject']),'LOCATION:'+escape(e['room']),'DESCRIPTION:'+escape(e['teacher']),'END:VEVENT']
    return ('\r\n'.join(map(fold,lines+['END:VCALENDAR']))+'\r\n').encode()
