"""Synchronisation des utilisateurs avec Pronote, et planification."""
import datetime as dt
import json
import logging
import threading
import time

from .engine import (UTC, active, changes, digest, normalize, now, reconcile,
                     scheduled, suspicious_empty_week, window, local_date)
from .pronote import AuthExpired

log = logging.getLogger("cloche.sync")

PAUSE_BETWEEN_USERS = 2  # secondes, pour ne pas solliciter Pronote d'un coup


class Syncer:
    def __init__(self, db, box, provider):
        self.db, self.box, self.provider = db, box, provider
        self._locks = {}
        self._locks_guard = threading.Lock()

    def _lock(self, user_id):
        with self._locks_guard:
            return self._locks.setdefault(user_id, threading.Lock())

    def creds(self, user):
        return json.loads(self.box.open(user["creds"], f"creds:{user['id']}"))

    def seal_creds(self, user_id, creds):
        return self.box.seal(json.dumps(creds).encode(), f"creds:{user_id}")

    def sync_user(self, user_id, t=None, allow_empty=False):
        """Une synchronisation complète d'un utilisateur. Renvoie True si réussie.
        Si Pronote échoue, les cours précédents sont conservés."""
        lock = self._lock(user_id)
        if not lock.acquire(blocking=False):
            return False  # déjà en cours pour cet utilisateur
        try:
            return self._sync(user_id, t or now(), allow_empty)
        finally:
            lock.release()

    def _error(self, user_id, t, summary, detail):
        self.db.add_logs(user_id, [dict(at=t.astimezone(UTC).isoformat(), type="sync_error",
                                        summary=summary, detail=detail)])

    def _sync(self, user_id, t, allow_empty):
        user = self.db.user(user_id)
        if not user or user["needs_login"]:
            return False
        started = time.monotonic()
        try:
            rows, new_creds = self.provider.fetch(self.creds(user), t)
            self.db.set_creds(user_id, self.seal_creds(user_id, new_creds))
            rows = normalize(rows, t)
        except AuthExpired:
            self.db.set_needs_login(user_id)
            self._error(user_id, t, "Reconnexion à Pronote nécessaire",
                        "La connexion a expiré : reconnecte-toi avec un nouveau QR code.")
            log.warning("Synchro utilisateur=%s : reconnexion nécessaire", user_id)
            return False
        except Exception as e:
            self._error(user_id, t, "Échec de la synchronisation", "Pronote n'a pas répondu correctement.")
            log.error("Synchro utilisateur=%s échouée : %s", user_id, type(e).__name__)
            return False

        a, b = window(t)
        prev = self.db.state(user_id)
        old = prev["events"] if prev else []
        overlap = [e for e in old if a <= local_date(e["start"]) < b]
        if not allow_empty and suspicious_empty_week(overlap, rows, a):
            self._error(user_id, t, "Synchronisation bloquée",
                        "Une semaine est revenue vide : cours précédents conservés par prudence.")
            return False

        events = reconcile(overlap, rows)
        version = digest([str(a), str(b), events])
        stamp = t.astimezone(UTC).isoformat()
        changed = not prev or prev["version"] != version
        state = dict(version=version, events=events, start=str(a), end=str(b), checked_at=stamp,
                     updated_at=stamp if changed else prev["updated_at"])

        logs = []
        if prev:  # pas de « modifications » lors de la toute première synchro
            # On ne compare que les jours connus des deux versions (pas la
            # nouvelle semaine qui apparaît le lundi).
            old_end = dt.date.fromisoformat(prev["end"])
            known = lambda e: local_date(e["start"]) < old_end
            for c in changes([e for e in overlap if known(e)], [e for e in events if known(e)], t):
                logs.append(dict(at=stamp, type="course_change",
                                 summary=f"{c['subject']} — {c['kind'].lower()}", change=c))
        n = len(active(events))
        logs.append(dict(at=stamp, type="sync_success", summary="Synchronisation réussie",
                         detail=f"{n} cours récupéré{'s' if n > 1 else ''} en {time.monotonic() - started:.1f} s".replace(".", ",")))
        self.db.save_state(user_id, state, logs)
        log.info("Synchro utilisateur=%s OK cours=%d modifications=%d", user_id, n, len(logs) - 1)
        return True

    def sync_all(self, reason):
        ids = self.db.users_to_sync()
        log.info("Synchro de %d utilisateur(s) motif=%s", len(ids), reason)
        for i, user_id in enumerate(ids):
            if i:
                time.sleep(PAUSE_BETWEEN_USERS)
            self.sync_user(user_id)

    def sync_soon(self, user_id):
        """Première synchro juste après la connexion, sans bloquer la page."""
        threading.Thread(target=self.sync_user, args=(user_id,), daemon=True).start()

    def run_forever(self):
        """Boucle de planification (89 passages par semaine)."""
        self.sync_all("démarrage")
        last = None
        while True:
            time.sleep(10)
            t = now()
            key = t.strftime("%Y-%m-%d %H:%M")
            if scheduled(t) and key != last:
                last = key
                self.sync_all("planifié")
