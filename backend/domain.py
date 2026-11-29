"""Pure domain functions; no network, authentication or storage dependencies."""
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from dataclasses import dataclass
import re

PARIS = ZoneInfo('Europe/Paris')
UTC = timezone.utc


def window(now: datetime):
    if now.tzinfo is None: raise ValueError('timezone required')
    day = now.astimezone(PARIS).date()
    monday = day - timedelta(days=day.weekday())
    return monday, monday + timedelta(days=14)


def scheduled(now: datetime) -> bool:
    if now.tzinfo is None: raise ValueError('timezone required')
    t = now.astimezone(PARIS)
    return t.minute == 0 and (t.hour in (5,10) if t.weekday() >= 5 else t.hour in (*range(7,18),0,3,5,6,18,21))

@dataclass(frozen=True)
class Event:
    uid: str
    subject: str
    start: datetime
    end: datetime
    room: str = ''
    canceled: bool = False

    def __post_init__(self):
        if not re.fullmatch(r'[A-Za-z0-9._@-]{1,200}', self.uid): raise ValueError('invalid UID')
        if not self.subject.strip() or self.start.tzinfo is None or self.end.tzinfo is None or self.end <= self.start: raise ValueError('invalid event')


def visible(events, now):
    a,b = window(now)
    seen=set(); result=[]
    for e in events:
        if e.uid in seen: raise ValueError('duplicate UID')
        seen.add(e.uid)
        if a <= e.start.astimezone(PARIS).date() < b and not e.canceled: result.append(e)
    return sorted(result,key=lambda e:(e.start,e.uid))


def escape(s):
    return s.replace('\\','\\\\').replace('\r\n','\n').replace('\r','\n').replace('\n','\\n').replace(';','\\;').replace(',','\\,')


def fold(line):
    parts=[]; chunk=''; length=0
    for c in line:
        n=len(c.encode('utf-8'))
        if length+n>75:
            parts.append(chunk); chunk=' ';length=1
        chunk+=c;length+=n
    return '\r\n'.join(parts+[chunk])


def ical(events, now, checked_at):
    stamp=lambda t:t.astimezone(UTC).strftime('%Y%m%dT%H%M%SZ')
    lines=['BEGIN:VCALENDAR','VERSION:2.0','PRODID:-//Pronote Calendar Sync Cloud//FR','CALSCALE:GREGORIAN','X-WR-CALNAME:Pronote']
    for e in visible(events,now):
        lines += ['BEGIN:VEVENT','UID:'+e.uid,'DTSTAMP:'+stamp(checked_at),'DTSTART:'+stamp(e.start),'DTEND:'+stamp(e.end),'SUMMARY:'+escape(e.subject),'LOCATION:'+escape(e.room),'END:VEVENT']
    return '\r\n'.join(map(fold,lines+['END:VCALENDAR']))+'\r\n'
