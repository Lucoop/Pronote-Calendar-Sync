// Scriptable, invoked by Shortcuts after Tailscale is connected.
async function sync(){
  const cfg=JSON.parse(Keychain.get('pronote-v2'));
  const request=new Request(cfg.url+'/api/snapshot');
  request.headers={Authorization:'Bearer '+cfg.token}; request.timeoutInterval=20;
  const s=await request.loadJSON();
  const now=Date.now();
  if(request.response.statusCode!==200 || s.schema!==1 || s.complete!==true || s.error || !Array.isArray(s.events) || !s.version || !Number.isFinite(Date.parse(s.checked_at)) || now-Date.parse(s.checked_at)>36*3600000 || Date.parse(s.checked_at)>now+300000) throw Error('Données indisponibles ou périmées; calendrier conservé');
  const a=Date.parse(s.start), b=Date.parse(s.end);
  if(!Number.isFinite(a)||b-a!==14*86400000||now<a-86400000||now>=b) throw Error('Fenêtre invalide');
  const ids=new Set();
  for(const e of s.events){
    const start=Date.parse(e.start),end=Date.parse(e.end);
    if(!/^[a-f0-9-]{36}$/.test(e.uid)||ids.has(e.uid)||!Number.isFinite(start)||!Number.isFinite(end)||start>=end||start<a-86400000||start>=b||typeof e.subject!=='string'||!e.subject||typeof e.room!=='string'||typeof e.teacher!=='string') throw Error('Événement invalide');
    ids.add(e.uid);
  }
  const cal=(await Calendar.forEvents()).find(c=>c.identifier===cfg.calendar&&c.allowsContentModifications&&!c.isSubscribed);
  if(!cal) throw Error('Calendrier dédié introuvable');
  const old=await CalendarEvent.between(new Date(now-730*86400000),new Date(now+60*86400000),[cal]);
  const managed=new Map(), duplicates=[];
  for(const e of old){
    const m=/^PRONOTE-V2:([a-f0-9-]{36})\n/.exec(e.notes||'');if(!m)continue;
    if(managed.has(m[1])) duplicates.push(e);else managed.set(m[1],e);
  }
  // Upsert first; only delete obsolete entries after every upsert succeeds.
  for(const row of s.events){
    const e=managed.get(row.uid)||new CalendarEvent();
    const notes='PRONOTE-V2:'+row.uid+'\n'+row.teacher;
    if(e.title===row.subject && e.location===row.room && e.notes===notes && +e.startDate===Date.parse(row.start)&&+e.endDate===Date.parse(row.end)) continue;
    e.calendar=cal;e.title=row.subject;e.location=row.room;e.notes=notes;e.startDate=new Date(row.start);e.endDate=new Date(row.end);e.timeZone='Europe/Paris';e.isAllDay=false;await e.save();
  }
  for(const [id,e] of managed) if(!ids.has(id)) await e.remove();
  for(const e of duplicates) await e.remove();
  return 'OK : '+s.events.length+' cours';
}
try { Script.setShortcutOutput(await sync()); } catch(e) { Script.setShortcutOutput('Échec : calendrier non actualisé ou partiellement actualisé. Relancer.'); }
Script.complete();
