"""Stockage SQLite : utilisateurs, sessions du site, état des cours, logs."""
import datetime as dt
import json
import sqlite3
import threading
from contextlib import contextmanager

from .engine import UTC, canonical

SCHEMA = """
PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS users (
    id          INTEGER PRIMARY KEY,
    identity    TEXT NOT NULL UNIQUE,      -- empreinte de (serveur Pronote, identifiant)
    name        TEXT NOT NULL,
    school      TEXT NOT NULL,
    creds       BLOB NOT NULL,             -- jeton Pronote, chiffré
    ical_hash   TEXT NOT NULL UNIQUE,      -- empreinte du jeton du lien iCal
    ical_token  BLOB NOT NULL,             -- jeton du lien iCal, chiffré (pour l'afficher)
    needs_login INTEGER NOT NULL DEFAULT 0,
    state       TEXT,                      -- cours de la fenêtre courante (JSON)
    created_at  TEXT NOT NULL,
    prefs       TEXT                       -- réglages d'affichage du calendrier (JSON)
);
CREATE TABLE IF NOT EXISTS sessions (
    hash        TEXT PRIMARY KEY,
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    expires_at  TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS logs (
    id          INTEGER PRIMARY KEY,
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    at          TEXT NOT NULL,
    type        TEXT NOT NULL CHECK (type IN ('sync_success','sync_error','course_change')),
    summary     TEXT NOT NULL,
    detail      TEXT NOT NULL DEFAULT '',
    change      TEXT
);
CREATE INDEX IF NOT EXISTS logs_user_at ON logs(user_id, at DESC);
CREATE TABLE IF NOT EXISTS feedback (          -- idées et bugs envoyés depuis le site
    id          INTEGER PRIMARY KEY,
    at          TEXT NOT NULL,
    kind        TEXT NOT NULL CHECK (kind IN ('idee','bug')),
    message     TEXT NOT NULL,
    contact     TEXT NOT NULL DEFAULT ''   -- facultatif, pour pouvoir répondre
);
"""

LOG_RETENTION_DAYS = 30
FEEDBACK_RETENTION_DAYS = 365


def utcnow():
    return dt.datetime.now(UTC)


class Database:
    def __init__(self, path):
        self.path = str(path)
        self._write = threading.Lock()
        with self.connect() as c:
            c.executescript(SCHEMA)
            # bases créées avant les réglages d'affichage (2026-12-13)
            if "prefs" not in {r["name"] for r in c.execute("PRAGMA table_info(users)")}:
                c.execute("ALTER TABLE users ADD COLUMN prefs TEXT")

    @contextmanager
    def connect(self):
        """Connexion validée (commit) à la fin du bloc, puis toujours fermée."""
        c = sqlite3.connect(self.path, timeout=15)
        try:
            c.row_factory = sqlite3.Row
            c.execute("PRAGMA foreign_keys=ON")
            with c:
                yield c
        finally:
            c.close()

    def _run(self, sql, args=()):
        with self._write, self.connect() as c:
            c.execute(sql, args)

    # ---------- Utilisateurs ----------

    def upsert_user(self, identity, name, school, ical_hash):
        """Crée le compte, ou met à jour un compte existant (son lien iCal
        est conservé). Renvoie (id, créé ?). Le jeton Pronote et le lien
        iCal chiffrés sont enregistrés ensuite (le chiffrement dépend de l'id)."""
        with self._write, self.connect() as c:
            row = c.execute("SELECT id FROM users WHERE identity=?", (identity,)).fetchone()
            if row:
                c.execute("UPDATE users SET name=?, school=? WHERE id=?", (name, school, row["id"]))
                return row["id"], False
            cur = c.execute(
                "INSERT INTO users(identity,name,school,creds,ical_hash,ical_token,created_at)"
                " VALUES (?,?,?,?,?,?,?)",
                (identity, name, school, b"", ical_hash, b"", utcnow().isoformat()),
            )
            return cur.lastrowid, True

    def user(self, user_id):
        with self.connect() as c:
            return c.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()

    def user_by_ical(self, ical_hash):
        with self.connect() as c:
            return c.execute("SELECT * FROM users WHERE ical_hash=?", (ical_hash,)).fetchone()

    def users_to_sync(self):
        with self.connect() as c:
            return [r["id"] for r in c.execute("SELECT id FROM users WHERE needs_login=0 ORDER BY id")]

    def set_creds(self, user_id, creds, relogin=False):
        if relogin:
            self._run("UPDATE users SET creds=?, needs_login=0 WHERE id=?", (creds, user_id))
        else:
            self._run("UPDATE users SET creds=? WHERE id=?", (creds, user_id))

    def set_needs_login(self, user_id):
        self._run("UPDATE users SET needs_login=1 WHERE id=?", (user_id,))

    def set_ical(self, user_id, ical_hash, ical_token):
        self._run("UPDATE users SET ical_hash=?, ical_token=? WHERE id=?", (ical_hash, ical_token, user_id))

    def state(self, user_id):
        row = self.user(user_id)
        return json.loads(row["state"]) if row and row["state"] else None

    def save_state(self, user_id, state, logs):
        """Enregistre les cours et les logs associés en une seule transaction."""
        with self._write, self.connect() as c:
            c.execute("UPDATE users SET state=? WHERE id=?", (canonical(state), user_id))
            self._insert_logs(c, user_id, logs)

    def prefs(self, user_id):
        row = self.user(user_id)
        return json.loads(row["prefs"]) if row and row["prefs"] else {}

    def set_prefs(self, user_id, prefs):
        self._run("UPDATE users SET prefs=? WHERE id=?", (canonical(prefs), user_id))

    def delete_user(self, user_id):
        self._run("DELETE FROM users WHERE id=?", (user_id,))

    # ---------- Logs ----------

    def add_logs(self, user_id, logs):
        with self._write, self.connect() as c:
            self._insert_logs(c, user_id, logs)

    @staticmethod
    def _insert_logs(c, user_id, logs):
        for log in logs:
            c.execute(
                "INSERT INTO logs(user_id,at,type,summary,detail,change) VALUES (?,?,?,?,?,?)",
                (user_id, log["at"], log["type"], log["summary"], log.get("detail", ""),
                 json.dumps(log["change"], ensure_ascii=False) if log.get("change") else None),
            )
        limit = (utcnow() - dt.timedelta(days=LOG_RETENTION_DAYS)).isoformat()
        c.execute("DELETE FROM logs WHERE user_id=? AND at<?", (user_id, limit))

    def logs(self, user_id, limit=300):
        with self.connect() as c:
            rows = c.execute(
                "SELECT id,at,type,summary,detail,change FROM logs WHERE user_id=?"
                " ORDER BY at DESC, id DESC LIMIT ?",
                (user_id, limit),
            ).fetchall()
        out = []
        for r in rows:
            item = {"id": r["id"], "type": r["type"], "at": r["at"], "summary": r["summary"], "detail": r["detail"]}
            if r["change"]:
                item["change"] = json.loads(r["change"])
            out.append(item)
        return out

    # ---------- Idées et bugs ----------

    def add_feedback(self, kind, message, contact=""):
        with self._write, self.connect() as c:
            limit = (utcnow() - dt.timedelta(days=FEEDBACK_RETENTION_DAYS)).isoformat()
            c.execute("DELETE FROM feedback WHERE at<?", (limit,))
            c.execute("INSERT INTO feedback (at, kind, message, contact) VALUES (?,?,?,?)",
                      (utcnow().isoformat(), kind, message, contact))

    def feedback(self, limit=200):
        with self.connect() as c:
            rows = c.execute("SELECT id, at, kind, message, contact FROM feedback"
                             " ORDER BY at DESC, id DESC LIMIT ?", (limit,)).fetchall()
        return [dict(r) for r in rows]

    # ---------- Sessions du site ----------

    def add_session(self, session_hash, user_id, expires_at):
        with self._write, self.connect() as c:
            c.execute("DELETE FROM sessions WHERE expires_at<?", (utcnow().isoformat(),))
            c.execute("INSERT INTO sessions VALUES (?,?,?)", (session_hash, user_id, expires_at.isoformat()))

    def session_user(self, session_hash):
        with self.connect() as c:
            row = c.execute(
                "SELECT user_id FROM sessions WHERE hash=? AND expires_at>?",
                (session_hash, utcnow().isoformat()),
            ).fetchone()
        return row["user_id"] if row else None

    def delete_session(self, session_hash):
        self._run("DELETE FROM sessions WHERE hash=?", (session_hash,))
