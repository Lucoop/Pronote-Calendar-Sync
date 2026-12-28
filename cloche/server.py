"""Serveur web : le site, l'API du site et les calendriers .ics.

Routes :
  GET  /                       site (dossier web/)
  GET  /ical/<jeton>.ics       calendrier (lien secret, sans connexion)
  GET  /api/info               mode démo, version
  GET  /api/me                 compte connecté (null sinon)
  GET  /api/logs               historique (30 jours)
  GET  /api/lessons            cours enregistrés (aperçu du calendrier)
  POST /api/login              {pin, qrText | image (data URL)} ou
                               {method: "ent", url, username, password, [ent]} -> cookie de session
  POST /api/ent/detect         {url} -> adresse Pronote normalisée + ENT probable(s)
  POST /api/logout
  POST /api/ical/rotate        nouveau lien iCal (l'ancien cesse de marcher)
  POST /api/prefs              réglages d'affichage du calendrier (seuls ceux envoyés changent)
  POST /api/account/delete     supprime le compte et toutes ses données
  POST /api/feedback           {kind: "idee" | "bug", message, [contact]} (sans connexion)
"""
import base64
import datetime as dt
import hashlib
import json
import logging
import mimetypes
import re
import threading
import time
from collections import defaultdict, deque
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

from . import __version__
from .ical import clean_prefs, ical, merge_prefs
from .pronote import LoginError, NeedsAccountPin, NeedsEnt, decode_qr_image, ent_list, parse_qr_text
from .secrets_box import new_token, token_hash

log = logging.getLogger("cloche.http")

mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("text/css", ".css")
mimetypes.add_type("image/webp", ".webp")

COOKIE = "cloche_session"
SESSION_DAYS = 30
MAX_BODY = 12 * 1024 * 1024
ICAL_ROUTE = re.compile(r"^/ical/([A-Za-z0-9_-]{43})\.ics$")


class HttpError(Exception):
    def __init__(self, status, message=""):
        super().__init__(message)
        self.status, self.message = status, message


class RateLimiter:
    """Limite les tentatives de connexion (par adresse et au total)."""

    def __init__(self, per_ip=10, total=60, period=900):
        self.per_ip, self.total, self.period = per_ip, total, period
        self.hits = defaultdict(deque)
        self.lock = threading.Lock()

    def allow(self, ip):
        t = time.monotonic()
        with self.lock:
            for key, limit in ((ip, self.per_ip), ("*", self.total)):
                q = self.hits[key]
                while q and q[0] < t - self.period:
                    q.popleft()
                if len(q) >= limit:
                    return False
            self.hits[ip].append(t)
            self.hits["*"].append(t)
            return True


class App:
    def __init__(self, db, box, provider, syncer, web_dir, public_url, trust_proxy=False):
        self.db, self.box, self.provider, self.syncer = db, box, provider, syncer
        self.web_dir = Path(web_dir).resolve()
        self.public_url = public_url.rstrip("/")
        self.origin = "{0.scheme}://{0.netloc}".format(urlparse(self.public_url))
        self.secure = self.public_url.startswith("https://")
        self.trust_proxy = trust_proxy
        self.limiter = RateLimiter()
        self.detect_limiter = RateLimiter(per_ip=20, total=120)
        self.feedback_limiter = RateLimiter(per_ip=5, total=60, period=3600)

    # ---------- Idées et bugs ----------

    def add_feedback(self, data):
        kind = data.get("kind")
        message = data.get("message")
        contact = data.get("contact") or ""
        if kind not in ("idee", "bug"):
            raise HttpError(400, "Choisis « Une idée » ou « Un bug ».")
        if not isinstance(message, str) or not isinstance(contact, str):
            raise HttpError(400)
        message = message.strip().replace("\r\n", "\n")
        contact = " ".join(contact.split())
        if len(message) < 10:
            raise HttpError(400, "Écris un peu plus (10 caractères au moins).")
        if len(message) > 2000:
            raise HttpError(400, "Message trop long (2 000 caractères au plus).")
        if len(contact) > 200:
            raise HttpError(400, "Contact trop long (200 caractères au plus).")
        self.db.add_feedback(kind, message, contact)
        log.info("Avis reçu : %s", "idée" if kind == "idee" else "bug")

    # ---------- Comptes ----------

    def ical_url(self, user):
        token = self.box.open(user["ical_token"], f"ical:{user['id']}").decode()
        return f"{self.public_url}/ical/{token}.ics"

    def me(self, user):
        url = self.ical_url(user)
        return dict(
            name=user["name"],
            detail=user["school"],
            needsLogin=bool(user["needs_login"]),
            icalUrl=url,
            webcalUrl=re.sub(r"^https?://", "webcal://", url),
            prefs=clean_prefs(self.db.prefs(user["id"])),
            demo=self.provider.demo,
        )

    def lessons(self, user_id):
        state = self.db.state(user_id)
        keys = ("subject", "room", "teacher", "status", "start", "end", "canceled", "uid")
        return [{k: e.get(k, "") for k in keys} for e in (state["events"] if state else [])]

    def login(self, data):
        account_pin = data.get("accountPin") or None
        if data.get("method") == "ent":
            # Le mot de passe sert seulement à cette connexion : jamais stocké ni journalisé.
            ent = data.get("ent") if "ent" in data else None   # absent : trouvé depuis l'adresse
            hint = data.get("hint") if isinstance(data.get("hint"), list) else None
            started = time.monotonic()
            account = self.provider.ent_login(data.get("url"), ent, data.get("username"),
                                              data.get("password"), account_pin, hint)
            log.info("Connexion ENT en %.1f s", time.monotonic() - started)
        else:
            account = self.qr_login(data, account_pin)
        return self.save_account(account)

    def qr_login(self, data, account_pin):
        pin = data.get("pin")
        if isinstance(data.get("image"), str):
            m = re.fullmatch(r"data:image/[a-z+.-]+;base64,([A-Za-z0-9+/=\s]+)", data["image"])
            if not m:
                raise LoginError("Image illisible.")
            qr = decode_qr_image(base64.b64decode(m.group(1)))
        elif isinstance(data.get("qrText"), str) and len(data["qrText"]) < 10000:
            qr = parse_qr_text(data["qrText"].strip())
        else:
            raise LoginError("Ajoute le QR code Pronote.")
        return self.provider.login(qr, pin, account_pin)

    def save_account(self, account):
        ical_token = new_token()
        # Le jeton iCal est chiffré avec l'id du compte : on le chiffre après création.
        user_id, created = self.db.upsert_user(account.identity, account.name, account.school,
                                               token_hash(ical_token))
        self.db.set_creds(user_id, self.syncer.seal_creds(user_id, account.creds), relogin=True)
        if created:
            self.db.set_ical(user_id, token_hash(ical_token), self.box.seal(ical_token.encode(), f"ical:{user_id}"))
        self.syncer.sync_soon(user_id)
        return user_id

    def rotate_ical(self, user_id):
        token = new_token()
        self.db.set_ical(user_id, token_hash(token), self.box.seal(token.encode(), f"ical:{user_id}"))

    def new_session(self, user_id):
        token = new_token()
        expires = dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=SESSION_DAYS)
        self.db.add_session(token_hash(token), user_id, expires)
        return self.cookie(token, SESSION_DAYS * 86400)

    def cookie(self, value, max_age):
        secure = "; Secure" if self.secure else ""
        return f"{COOKIE}={value}; Path=/; HttpOnly; SameSite=Lax; Max-Age={max_age}{secure}"


ASSET_LINK = re.compile(rb'(src|href)="((?:js/)?[\w.-]+\.(?:js|css))"')


def versioned(html: bytes, root: Path) -> bytes:
    """Ajoute ?v=<empreinte du fichier> aux liens JS et CSS d'une page.

    Les navigateurs (et Cloudflare) gardent ces fichiers plusieurs heures : sans
    numéro de version, une mise à jour mélangerait page neuve et anciens scripts.
    L'empreinte change dès que le fichier change, donc l'adresse aussi.
    """
    def add(m):
        f = root / m.group(2).decode()
        if not f.is_file():
            return m.group(0)
        v = hashlib.sha256(f.read_bytes()).hexdigest()[:10].encode()
        return m.group(1) + b'="' + m.group(2) + b"?v=" + v + b'"'
    return ASSET_LINK.sub(add, html)


def make_server(app: App, host="127.0.0.1", port=8080):
    class Handler(BaseHTTPRequestHandler):
        server_version = "Cloche"
        sys_version = ""

        def log_message(self, *args):
            pass  # les adresses contiennent des secrets (liens iCal)

        # ---------- Utilitaires ----------

        def client_ip(self):
            if app.trust_proxy and self.headers.get("CF-Connecting-IP"):
                return self.headers["CF-Connecting-IP"]
            return self.client_address[0]

        def session_token(self):
            try:
                c = SimpleCookie(self.headers.get("Cookie", ""))
            except CookieError:
                return None
            v = c.get(COOKIE)
            return v.value if v and re.fullmatch(r"[A-Za-z0-9_-]{43}", v.value) else None

        def current_user(self):
            token = self.session_token()
            user_id = token and app.db.session_user(token_hash(token))
            user = user_id and app.db.user(user_id)
            if not user:
                raise HttpError(401, "Non connecté")
            return user

        def send(self, status, body=b"", ctype="application/json; charset=utf-8", headers=None):
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Content-Security-Policy",
                             "default-src 'self'; img-src 'self' data: blob:; object-src 'none'; "
                             "base-uri 'none'; frame-ancestors 'none'; form-action 'self'")
            for k, v in (headers or {}).items():
                self.send_header(k, v)
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

        def json(self, status, data, headers=None):
            h = {"Cache-Control": "no-store", **(headers or {})}
            self.send(status, json.dumps(data, ensure_ascii=False).encode(), headers=h)

        def read_json(self):
            if self.headers.get("Origin") != app.origin:
                raise HttpError(403, "Origine refusée")
            if (self.headers.get("Content-Type") or "").split(";")[0] != "application/json":
                raise HttpError(415)
            try:
                size = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                raise HttpError(400)
            if size > MAX_BODY:
                raise HttpError(413, "Envoi trop lourd")
            try:
                data = json.loads(self.rfile.read(size) or b"{}")
            except ValueError:
                raise HttpError(400)
            if not isinstance(data, dict):
                raise HttpError(400)
            return data

        # ---------- Routes ----------

        def do_HEAD(self):
            self.do_GET()

        def do_GET(self):
            path = self.path.split("?")[0]
            try:
                m = ICAL_ROUTE.match(path)
                if m:
                    return self.calendar(m.group(1))
                if path == "/api/info":
                    return self.json(200, {"demo": app.provider.demo, "version": __version__, "ents": ent_list()})
                if path == "/api/me":  # null si personne n'est connecté (pas d'erreur 401)
                    try:
                        user = self.current_user()
                    except HttpError:
                        return self.json(200, None)
                    return self.json(200, app.me(user))
                if path == "/api/logs":
                    return self.json(200, app.db.logs(self.current_user()["id"]))
                if path == "/api/lessons":
                    return self.json(200, app.lessons(self.current_user()["id"]))
                if path.startswith("/api/"):
                    raise HttpError(404)
                return self.static(path)
            except HttpError as e:
                self.json(e.status, {"error": e.message or "Erreur"})

        def do_POST(self):
            path = self.path.split("?")[0]
            try:
                data = self.read_json()
                if path == "/api/login":
                    return self.login(data)
                if path == "/api/ent/detect":
                    if not app.detect_limiter.allow(self.client_ip()):
                        raise HttpError(429, "Trop de tentatives. Réessaie dans quelques minutes.")
                    try:
                        return self.json(200, app.provider.detect_ent(data.get("url")))
                    except LoginError as e:
                        raise HttpError(400, str(e))
                if path == "/api/logout":
                    token = self.session_token()
                    if token:
                        app.db.delete_session(token_hash(token))
                    return self.json(200, {"ok": True}, {"Set-Cookie": app.cookie("", 0)})
                if path == "/api/feedback":
                    if not app.feedback_limiter.allow(self.client_ip()):
                        raise HttpError(429, "Beaucoup de messages d'un coup : réessaie dans une heure.")
                    app.add_feedback(data)
                    return self.json(200, {"ok": True})
                user = self.current_user()
                if path == "/api/ical/rotate":
                    app.rotate_ical(user["id"])
                    return self.json(200, app.me(app.db.user(user["id"])))
                if path == "/api/prefs":
                    # seuls les réglages envoyés changent : un autre appareil resté ouvert
                    # avec d'anciennes valeurs n'écrase pas ce qui a été réglé ailleurs
                    app.db.set_prefs(user["id"], merge_prefs(app.db.prefs(user["id"]), data.get("prefs")))
                    return self.json(200, app.me(app.db.user(user["id"])))
                if path == "/api/account/delete":
                    app.db.delete_user(user["id"])
                    log.info("Compte supprimé utilisateur=%s", user["id"])
                    return self.json(200, {"ok": True}, {"Set-Cookie": app.cookie("", 0)})
                raise HttpError(404)
            except HttpError as e:
                self.json(e.status, {"error": e.message or "Erreur"})

        def login(self, data):
            if not app.limiter.allow(self.client_ip()):
                raise HttpError(429, "Trop de tentatives. Réessaie dans quelques minutes.")
            try:
                user_id = app.login(data)
            except NeedsAccountPin as e:
                return self.json(400, {"error": str(e), "needsAccountPin": True})
            except NeedsEnt as e:
                return self.json(400, {"error": str(e), "needsEnt": True})
            except LoginError as e:
                raise HttpError(400, str(e))
            log.info("Connexion utilisateur=%s", user_id)
            self.json(200, app.me(app.db.user(user_id)), {"Set-Cookie": app.new_session(user_id)})

        def calendar(self, token):
            user = app.db.user_by_ical(token_hash(token))
            if not user:
                raise HttpError(404, "Calendrier introuvable")
            body = ical(app.db.state(user["id"]), "Pronote", app.db.prefs(user["id"]))
            etag = '"' + hashlib.sha256(body).hexdigest()[:32] + '"'
            if self.headers.get("If-None-Match") == etag:
                return self.send(304, headers={"ETag": etag})
            self.send(200, body, "text/calendar; charset=utf-8",
                      {"ETag": etag, "Cache-Control": "private, no-cache"})

        def static(self, path):
            if path == "/":
                path = "/index.html"
            target = (app.web_dir / path.lstrip("/")).resolve()
            if app.web_dir not in target.parents or not target.is_file():
                raise HttpError(404, "Page introuvable")
            ctype = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
            if ctype.startswith("text/") or ctype.endswith("javascript"):
                ctype += "; charset=utf-8"
            body = target.read_bytes()
            if target.suffix == ".html":
                body = versioned(body, target.parent)
            self.send(200, body, ctype, {"Cache-Control": "no-cache"})

    return ThreadingHTTPServer((host, port), Handler)
