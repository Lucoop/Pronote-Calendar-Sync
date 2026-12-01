import logging
from urllib.error import HTTPError
import os,time,threading, argparse,fcntl,secrets,re
from pathlib import Path
from .core import Store,now,scheduled,active,window
from .provider import fetch,login,AuthError
from .notify import publish
from .server import make_server

log = logging.getLogger("pronote")

def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    os.umask(0o077);p=argparse.ArgumentParser();p.add_argument('command',choices=['serve','once','login','init','status']);p.add_argument('--allow-empty',action='store_true');args=p.parse_args()
    data=Path(os.getenv('DATA_DIR','data'));data.mkdir(parents=True,exist_ok=True)
    demo=os.getenv('DEMO','0')=='1'; store=Store(data/('demo.sqlite' if demo else 'calendar.sqlite'))
    if args.command=='init':
        for name in ('calendar-token','ntfy-topic'):
            try:
                with (data/name).open('x') as f: f.write(secrets.token_hex(32)+'\n')
            except FileExistsError: pass
        return
    if args.command=='status':
        s=store.get(); print({k:s[k] for k in ('version','checked_at','error')} if s else 'Aucune synchronisation');return
    lock=(data/'sync.lock').open('a');session=data/'session.json'
    if args.command=='login':
        fcntl.flock(lock,fcntl.LOCK_EX);login(session);log.info("Authentification enregistrée");return
    token=(data/'calendar-token').read_text().strip()
    if not re.fullmatch('[a-f0-9]{64}',token): raise ValueError('Invalid calendar token')
    def sync(reason):
        try: fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:
            log.warning("Synchronisation ignorée: verrou occupé");return False
        try:
            t=now(); started=time.monotonic(); previous=store.get()
            log.info("Synchronisation début motif=%s demo=%s fenêtre=%s",reason,demo,window(t))
            rows=fetch(session,t,demo)
            log.info("Récupération réussie lignes=%d",len(rows))
            state=store.apply(rows,t,args.allow_empty)
            log.info("Synchronisation OK cours=%d changements=%s référence_actualisée=%s notifications_en_attente=%d durée=%.2fs",len(active(state['events'])),not previous or previous['version']!=state['version'],not previous or previous['baseline']['date']!=state['baseline']['date'],len(store.pending()),time.monotonic()-started)
            return True
        except Exception as e:
            store.fail('auth' if isinstance(e,AuthError) else 'error');log.error('Synchronisation échouée; cache conservé catégorie=%s exception=%s', 'auth' if isinstance(e,AuthError) else 'error',type(e).__name__);return False
        finally: fcntl.flock(lock,fcntl.LOCK_UN)
    def flush():
        if demo or os.getenv('NTFY_ENABLED','0')!='1': return
        try:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError: return
        try:
            topic=(data/'ntfy-topic').read_text().strip(); secret=data/'ntfy-token'
            for id,priority,kind in store.pending():
                publish(topic,priority,kind,secret.read_text().strip() if secret.exists() else None);store.ack(id);log.info("Notification ntfy envoyée type=%s priorité=%d",kind,priority)
        except HTTPError as e: log.warning('ntfy indisponible; notification conservée statut_http=%s',e.code)
        except Exception as e: log.warning('ntfy indisponible; notification conservée exception=%s',type(e).__name__)
        finally: fcntl.flock(lock,fcntl.LOCK_UN)
    if args.command=='once':
        ok=sync("manuel");flush();raise SystemExit(0 if ok else 1)
    def worker():
        sync("démarrage");flush();last=now().strftime('%Y-%m-%d %H:%M');last_flush=time.monotonic()
        while True:
            time.sleep(10);t=now();key=t.strftime('%Y-%m-%d %H:%M')
            if scheduled(t) and key!=last: last=key;sync("planifié")
            if time.monotonic()-last_flush>=60: flush();last_flush=time.monotonic()
    server=make_server(store,token)
    log.info("API démarrée port=8787 demo=%s ntfy=%s",demo,os.getenv("NTFY_ENABLED","0")=="1")
    threading.Thread(target=worker,daemon=True).start();server.serve_forever()
if __name__=='__main__': main()
