"""Accès à Pronote (Pronotepy) : connexion par QR code + PIN ou par l'ENT, lecture des cours.

Aucun mot de passe n'est demandé ni stocké : seul le jeton de reconnexion
renvoyé par Pronote est gardé (chiffré par l'appelant).
"""
import datetime as dt
import hashlib
import io
import ipaddress
import json
import logging
import os
import random
import re
import secrets
import socket
import uuid
from dataclasses import dataclass
from urllib.parse import urljoin, urlparse

from .engine import TZ, weeks, window


class LoginError(Exception):
    """Erreur montrée telle quelle à l'utilisateur (message en français)."""


class NeedsAccountPin(LoginError):
    """Le compte Pronote a la double authentification : il faut son code personnel."""


class NeedsEnt(LoginError):
    """L'ENT du lycée n'a pas été reconnu : l'élève doit le choisir dans la liste."""


class WrongPassword(LoginError):
    """Identifiant ou mot de passe refusé (on peut essayer l'ENT suivant)."""


ACCOUNT_PIN_RE = re.compile(r"[0-9A-Za-z]{4,16}")
DEVICE_NAME = "Cloche"


def check_account_pin(account_pin):
    if account_pin is None:
        return None
    if not isinstance(account_pin, str) or not ACCOUNT_PIN_RE.fullmatch(account_pin):
        raise NeedsAccountPin("Code personnel invalide : vérifie-le et réessaie.")
    return account_pin


class AuthExpired(Exception):
    """Le jeton Pronote n'est plus valide : l'utilisateur doit se reconnecter."""


@dataclass
class Account:
    identity: str     # empreinte stable de (serveur Pronote, identifiant)
    name: str
    school: str
    creds: dict       # à chiffrer avant stockage


# ---------- QR code ----------

MAX_IMAGE_BYTES = 8 * 1024 * 1024


def decode_qr_image(data: bytes) -> dict:
    """Lit le QR code Pronote dans une photo ou une capture d'écran."""
    if len(data) > MAX_IMAGE_BYTES:
        raise LoginError("Image trop lourde (8 Mo maximum).")
    from PIL import Image, ImageOps
    import zxingcpp

    Image.MAX_IMAGE_PIXELS = 40_000_000
    try:
        img = Image.open(io.BytesIO(data))
        if img.format not in {"JPEG", "PNG", "WEBP", "GIF", "BMP"}:
            raise LoginError("Format d'image non pris en charge (JPEG ou PNG).")
        img = ImageOps.exif_transpose(img).convert("L")
        img.thumbnail((2000, 2000))
    except LoginError:
        raise
    except Exception:
        raise LoginError("Image illisible.")
    found = zxingcpp.read_barcodes(img, formats=zxingcpp.BarcodeFormat.QRCode)
    if not found:
        raise LoginError("Aucun QR code trouvé sur l'image. Cadre le QR code de plus près.")
    return parse_qr_text(found[0].text)


def parse_qr_text(text: str) -> dict:
    try:
        qr = json.loads(text)
    except (TypeError, ValueError):
        raise LoginError("Ce QR code n'est pas un QR code de connexion Pronote.")
    if not isinstance(qr, dict):
        raise LoginError("Ce QR code n'est pas un QR code de connexion Pronote.")
    return qr


# ---------- Validation (le serveur ne contacte que de vrais serveurs Pronote) ----------

def check_pronote_url(url: str, allowed_suffixes):
    """Refuse toute adresse qui n'est pas un serveur Pronote public autorisé,
    pour qu'un QR code piégé ne fasse pas contacter le réseau local."""
    u = urlparse(url)
    host = (u.hostname or "").lower()
    if u.scheme != "https" or not host or u.username or u.password or u.port not in (None, 443):
        raise LoginError("Adresse Pronote invalide.")
    if not any(host == s.lstrip(".") or host.endswith("." + s.lstrip(".")) for s in allowed_suffixes):
        raise LoginError("Ce serveur Pronote n'est pas pris en charge pour l'instant.")
    try:
        addresses = {ai[4][0] for ai in socket.getaddrinfo(host, 443, proto=socket.IPPROTO_TCP)}
    except OSError:
        raise LoginError("Serveur Pronote introuvable.")
    if not addresses or not all(ipaddress.ip_address(a.split("%")[0]).is_global for a in addresses):
        raise LoginError("Adresse Pronote invalide.")
    return host


def check_qr(qr: dict, pin: str, allowed_suffixes):
    if not all(isinstance(qr.get(k), str) for k in ("login", "jeton", "url")):
        raise LoginError("Ce QR code n'est pas un QR code de connexion Pronote.")
    if not re.fullmatch(r"[0-9a-fA-F]{2,2048}", qr["login"]) or not re.fullmatch(r"[0-9a-fA-F]{2,4096}", qr["jeton"]):
        raise LoginError("Ce QR code n'est pas un QR code de connexion Pronote.")
    if not isinstance(pin, str) or not re.fullmatch(r"\d{4}", pin):
        raise LoginError("Le code PIN doit contenir 4 chiffres.")
    return check_pronote_url(qr["url"], allowed_suffixes)


def identity_of(pronote_url: str, username: str) -> str:
    u = urlparse(pronote_url)
    return hashlib.sha256(f"{u.hostname}|{username}".encode()).hexdigest()


# ---------- Connexion par l'ENT ----------
# Le mot de passe ne sert qu'à ouvrir une session Pronote le temps de demander
# un QR code de connexion : la suite est exactement la connexion par QR code,
# et seul le jeton de reconnexion est gardé. Le mot de passe n'est jamais stocké.

# (identifiant, nom affiché) — identifiants = fonctions de pronotepy.ent.
# "" = pas d'ENT : identifiant et mot de passe Pronote.
ENTS = (
    ("", "Pas d'ENT : identifiant Pronote"),
    ("bordeaux", "ÉduConnect, directement depuis Pronote"),
    ("cas_agora06", "Agora 06 (Alpes-Maritimes) · ÉduConnect"),
    ("cas_arsene76_edu", "Arsène 76 (Seine-Maritime) · ÉduConnect"),
    ("cas_arsene76", "Arsène 76 (Seine-Maritime) · compte ENT"),
    ("atrium_sud", "Atrium Sud (Provence-Alpes-Côte d'Azur)"),
    ("cas_cybercolleges42_edu", "Cybercollèges 42 (Loire) · ÉduConnect"),
    ("ecollege_haute_garonne_edu", "eCollège 31 (Haute-Garonne) · ÉduConnect"),
    ("ent_ecollege78", "eCollège 78 (Yvelines)"),
    ("eclat_bfc", "Eclat-BFC (Bourgogne-Franche-Comté) · ÉduConnect"),
    ("ent_elyco", "e-lyco (Pays de la Loire)"),
    ("ent77", "ENT 77 (Seine-et-Marne)"),
    ("ent_94", "ENT 94 (Val-de-Marne) · ÉduConnect"),
    ("cas_ent27", "ENT 27 (Eure)"),
    ("ent_auvergnerhonealpe", "ENT Auvergne-Rhône-Alpes · ÉduConnect"),
    ("ent_creuse_educonnect", "ENT Creuse · ÉduConnect"),
    ("ent_creuse", "ENT Creuse · compte ENT"),
    ("ent_hdf", "ENT Hauts-de-France · ÉduConnect"),
    ("ent_mayotte", "ENT Mayotte"),
    ("occitanie_montpellier_educonnect", "ENT Occitanie, Montpellier · ÉduConnect"),
    ("occitanie_montpellier", "ENT Occitanie, Montpellier · compte ENT"),
    ("occitanie_toulouse_edu", "ENT Occitanie, Toulouse · ÉduConnect"),
    ("cas_kosmos", "Kosmos Éducation"),
    ("l_normandie", "L'Educ de Normandie · ÉduConnect"),
    ("laclasse_educonnect", "Laclasse (Lyon) · ÉduConnect"),
    ("laclasse_lyon", "Laclasse (Lyon) · compte ENT"),
    ("lyceeconnecte_edu", "Lycée connecté (Nouvelle-Aquitaine) · ÉduConnect"),
    ("lyceeconnecte_aquitaine", "Lycée connecté (Nouvelle-Aquitaine) · compte ENT"),
    ("monbureaunumerique", "Mon Bureau Numérique (Grand Est) · ÉduConnect"),
    ("ent_essonne", "Mon collège Essonne"),
    ("val_de_marne", "Mon collège Val-de-Marne · ÉduConnect"),
    ("val_doise", "Mon collège Val-d'Oise"),
    ("ent_var", "Mon collège Var · ÉduConnect"),
    ("ile_de_france", "Monlycée.net (Île-de-France)"),
    ("ac_orleans_tours", "NetO'Centre (Orléans-Tours) · ÉduConnect"),
    ("neoconnect_guadeloupe", "Néoconnect (Guadeloupe)"),
    ("paris_classe_numerique", "Paris Classe Numérique"),
    ("ac_poitiers", "Académie de Poitiers · ÉduConnect"),
    ("ac_reunion", "Académie de La Réunion · ÉduConnect"),
)
ENT_IDS = {k for k, _ in ENTS}
HUB_EDUCONNECT_HOST = "hubeduconnect.index-education.net"


def ent_list():
    return [{"id": k, "label": label} for k, label in ENTS]


def check_ent(ent_id):
    if not isinstance(ent_id, str) or ent_id not in ENT_IDS:
        raise LoginError("Choisis ton ENT dans la liste.")
    return ent_id


def check_user_password(username, password):
    if not isinstance(username, str) or not 1 <= len(username.strip()) <= 200:
        raise LoginError("Entre ton identifiant.")
    if not isinstance(password, str) or not 1 <= len(password) <= 200:
        raise LoginError("Entre ton mot de passe.")


def ent_function(ent_id):
    if not check_ent(ent_id):
        return None
    from pronotepy import ent
    from .educonnect import install
    install()
    return getattr(ent, ent_id)


def ent_host(ent_id):
    """Serveur de connexion de l'ENT (pour reconnaître l'ENT d'un lycée)."""
    if ent_id == "bordeaux":
        return HUB_EDUCONNECT_HOST
    fn = ent_function(ent_id)
    kw = getattr(fn, "keywords", {}) or {}
    return (urlparse(kw.get("url") or kw.get("domain") or "").hostname or "").lower()


def normalize_pronote_url(url, allowed_suffixes):
    """Adresse collée par l'élève (page de connexion, lien de l'ENT…) →
    https://<serveur>/pronote/eleve.html, après vérification du serveur."""
    if not isinstance(url, str) or not url.strip() or len(url) > 2000:
        raise LoginError("Colle l'adresse de ta page Pronote.")
    url = url.strip()
    if not re.match(r"^[a-z]+://", url, re.I):
        url = "https://" + url
    u = urlparse(url)
    host = check_pronote_url(f"https://{u.hostname or ''}/", allowed_suffixes)
    m = re.match(r"^(.*?/pronote)(?:/|$)", u.path, re.I)
    base = m.group(1) if m else "/pronote"
    return f"https://{host}{base}/eleve.html"


def ent_login_error(e):
    """Traduit les erreurs de double authentification de pronotepy."""
    if "PIN is required" in str(e):
        return NeedsAccountPin("Ton compte Pronote est protégé par un code personnel : entre-le pour continuer.")
    if "Invalid PIN" in str(e):
        return NeedsAccountPin("Code personnel incorrect.")
    return LoginError("Pronote a refusé la double authentification.")


# ---------- Fournisseur réel ----------

def _iso(d):
    return (d if d.tzinfo else d.replace(tzinfo=TZ)).isoformat()


def _names(lesson, plural, singular):
    return ", ".join(getattr(lesson, plural, []) or []) or str(getattr(lesson, singular, "") or "")


def _status(lesson):
    """Étiquette affichée par Pronote sur le cours (« Sortie pédagogique »,
    « Cours exceptionnel », « Prof. absent »…), ou "" pour un cours normal."""
    status = str(getattr(lesson, "status", "") or "").strip()
    if not status and getattr(lesson, "outing", False):
        status = "Sortie pédagogique"
    return status


log = logging.getLogger("cloche.pronote")
# pronotepy écrit l'identifiant de l'élève à chaque connexion (synchros comprises)
logging.getLogger("pronotepy").setLevel(logging.WARNING)


class _TraceRequests:
    """CLOCHE_TRACE_ENT=1 (en local seulement) : écrit chaque requête de la
    connexion ENT — méthode, serveur, chemin, code de réponse — sans paramètres,
    sans contenu, donc sans identifiant ni mot de passe."""

    def __enter__(self):
        import requests
        self.original = original = requests.Session.request

        def request(session, method, url, *a, **k):
            r = original(session, method, url, *a, **k)
            for step in list(r.history) + [r]:
                u = urlparse(step.url)
                log.info("ENT %s %s%s -> %s", method, u.hostname, u.path, step.status_code)
            if "educonnect" in (urlparse(r.url).hostname or "") and method.upper() == "POST":
                m = re.search(r'class="fr-alert[^"]*"[^>]*>(.*?)</div>', r.text or "", re.S)
                if m:
                    log.info("ENT message ÉduConnect : %s", re.sub(r"<[^>]+>|\s+", " ", m.group(1)).strip()[:200])
            return r
        requests.Session.request = request
        return self

    def __exit__(self, *exc):
        import requests
        requests.Session.request = self.original


def needs_2fa_check(client) -> bool:
    """Mode de sécurité du compte (PageInfosPerso) : 1 = sans double
    authentification. Au moindre doute, on vérifie comme pronotepy."""
    try:
        data = client.post("PageInfosPerso", onglet=49)["dataSec"]["data"]
        mode = int((data.get("securisation") or {}).get("mode", 0))
    except Exception:
        return True
    return mode != 1


class PronoteProvider:
    demo = False

    def __init__(self, allowed_suffixes=("index-education.net",)):
        self.allowed = tuple(allowed_suffixes)

    def login(self, qr: dict, pin: str, account_pin: str = None) -> Account:
        """Double authentification : si le compte a un code personnel, Pronote le
        demande une fois pour enregistrer Cloche comme appareil de confiance (son
        identifiant est gardé dans creds). Le code lui-même n'est pas conservé."""
        import pronotepy
        from pronotepy.exceptions import QRCodeDecryptError, MFAError

        host = check_qr(qr, pin, self.allowed)
        account_pin = check_account_pin(account_pin)
        try:
            # skip_2fa : pronotepy rouvrirait une 2e session (token_login) pour tout
            # compte dont il lit le mode de sécurité, même sans double authentification.
            # On ne le fait que si la double authentification est active (mode > 1).
            client = pronotepy.Client.qrcode_login(qr, pin, str(uuid.uuid4()), account_pin=account_pin,
                                                   device_name=DEVICE_NAME, skip_2fa=True)
            if needs_2fa_check(client):
                client = pronotepy.Client.token_login(**client.export_credentials(), account_pin=account_pin,
                                                      device_name=DEVICE_NAME)
        except QRCodeDecryptError:
            raise LoginError("Code PIN incorrect.")
        except MFAError as e:
            if "PIN is required" in str(e):
                raise NeedsAccountPin("Ton compte Pronote est protégé par un code personnel : entre-le pour continuer.")
            if "Invalid PIN" in str(e):
                raise NeedsAccountPin("Code personnel incorrect.")
            raise LoginError("Pronote a refusé la double authentification. Réessaie avec un nouveau QR code.")
        except Exception:
            raise LoginError("Connexion à Pronote impossible. Le QR code a peut-être expiré : génères-en un nouveau.")
        if not client.logged_in:
            raise LoginError("Connexion à Pronote refusée.")
        creds = client.export_credentials()
        name = getattr(client.info, "name", "") or "Élève"
        school = getattr(client.info, "establishment", "") or host
        return Account(identity_of(creds["pronote_url"], creds["username"]), name, school, creds)

    def detect_ent(self, url) -> dict:
        """Devine l'ENT d'un lycée : la page Pronote d'un lycée avec ENT renvoie
        vers le serveur de connexion de l'ENT. Seul le serveur Pronote (vérifié)
        est contacté ; l'adresse de redirection est seulement lue."""
        import requests

        url = normalize_pronote_url(url, self.allowed)
        host = urlparse(url).hostname
        target = url
        for _ in range(3):
            try:
                r = requests.get(target, allow_redirects=False, timeout=8,
                                 headers={"User-Agent": "Mozilla/5.0 (Cloche)"})
            except requests.RequestException:
                raise LoginError("Pronote ne répond pas à cette adresse.")
            location = r.headers.get("Location") if r.is_redirect else None
            if not location:
                return {"url": url, "ents": [""]}   # page de connexion de Pronote : pas d'ENT
            target = urljoin(target, location)
            where = (urlparse(target).hostname or "").lower()
            if where != host:
                return {"url": url, "ents": [k for k, _ in ENTS if k and ent_host(k) == where]}
        return {"url": url, "ents": []}

    def ent_login(self, url, ent_id, username, password, account_pin=None, hint=None) -> Account:
        """hint : ENT trouvés par la page (vérifiés contre la liste). ent_id None : l'ENT est trouvé depuis l'adresse Pronote. Si plusieurs ENT
        partagent le même serveur de connexion (ÉduConnect ou compte ENT), ils sont
        essayés l'un après l'autre."""
        check_user_password(username, password)
        account_pin = check_account_pin(account_pin)
        hinted = [e for e in (hint or []) if isinstance(e, str) and e in ENT_IDS and e][:3]
        if ent_id is None and hinted:
            # ENT déjà trouvé par la page pendant la saisie de l'adresse : pas de 2e détection
            url, candidates = normalize_pronote_url(url, self.allowed), hinted
        elif ent_id is None:
            found = self.detect_ent(url)
            url, candidates = found["url"], found["ents"]
            if not candidates:
                raise NeedsEnt("ENT non reconnu : choisis-le dans la liste.")
        else:
            url, candidates = normalize_pronote_url(url, self.allowed), [check_ent(ent_id)]
        for i, candidate in enumerate(candidates):
            try:
                if os.getenv("CLOCHE_TRACE_ENT") == "1":
                    with _TraceRequests():
                        return self._ent_login(url, candidate, username, password, account_pin)
                return self._ent_login(url, candidate, username, password, account_pin)
            except WrongPassword:
                if i == len(candidates) - 1:
                    raise

    def _ent_login(self, url, ent_id, username, password, account_pin) -> Account:
        import pronotepy
        from pronotepy.exceptions import CryptoError, ENTLoginError, MFAError

        ent = ent_function(ent_id)
        try:
            client = pronotepy.Client(url, username, password, ent=ent,
                                      account_pin=account_pin, device_name=DEVICE_NAME)
        except MFAError as e:
            raise ent_login_error(e)
        except (ENTLoginError, CryptoError) as e:
            log.warning("Connexion ENT %s refusée : %s", ent_id, type(e).__name__)
            raise WrongPassword("Identifiant ou mot de passe incorrect.")
        except Exception as e:
            log.warning("Connexion ENT %s impossible : %s", ent_id, type(e).__name__)
            raise LoginError("Connexion impossible : vérifie l'adresse de ta page Pronote.")
        if not client.logged_in:
            log.warning("Connexion ENT %s : Pronote n'a pas ouvert de session", ent_id)
            raise WrongPassword("Identifiant ou mot de passe incorrect.")
        pin = f"{secrets.randbelow(10000):04d}"
        try:
            qr = client.request_qr_code_data(pin)
        except Exception:
            raise LoginError("Pronote n'a pas pu créer de connexion pour Cloche. Réessaie dans un moment.")
        finally:
            client.password = ""
            del client
        return self.login(qr, pin, account_pin)

    def fetch(self, creds: dict, t):
        """Renvoie (cours de la fenêtre, nouveau jeton à enregistrer)."""
        import pronotepy
        from pronotepy.exceptions import CryptoError, MFAError

        try:
            client = pronotepy.Client.token_login(**creds)
        except (CryptoError, MFAError):
            raise AuthExpired()
        if not client.logged_in:
            raise AuthExpired()
        rows = []
        for monday in weeks(t):
            for l in client.lessons(monday, monday + dt.timedelta(days=6)):
                rows.append(dict(
                    subject=l.subject.name if l.subject else "Activité",
                    start=_iso(l.start), end=_iso(l.end),
                    room=_names(l, "classrooms", "classroom"),
                    teacher=_names(l, "teacher_names", "teacher_name"),
                    group=_names(l, "group_names", "group_name"),
                    canceled=bool(l.canceled),
                    status=_status(l),
                ))
        return rows, client.export_credentials()


# ---------- Fournisseur de démonstration (DEMO=1) ----------

DEMO_WEEK = [  # (jour, heure, durée, matière, salle, enseignant)
    (0, 8, 1, "Mathématiques", "B204", "M. Martin"), (0, 10, 2, "Physique-chimie", "Labo 2", "Mme Roux"),
    (0, 14, 1, "Anglais", "C101", "Mme Laurent"), (1, 9, 1, "Français", "A008", "M. Bernard"),
    (1, 10, 1, "Histoire-géographie", "A112", "Mme Petit"), (1, 14, 2, "SVT", "Labo 4", "M. Moreau"),
    (2, 8, 2, "Mathématiques", "B204", "M. Martin"), (2, 10, 1, "Anglais", "C101", "Mme Laurent"),
    (3, 9, 1, "Philosophie", "A010", "M. Girard"), (3, 13, 2, "EPS", "Gymnase", "Mme Fontaine"),
    (4, 8, 1, "Français", "A008", "M. Bernard"), (4, 10, 2, "Histoire-géographie", "A112", "Mme Petit"),
]


class DemoProvider:
    """Faux Pronote : n'importe quel QR code et le PIN 0000 fonctionnent.
    Les cours changent un peu d'une synchro à l'autre pour voir les logs."""
    demo = True

    def login(self, qr: dict, pin: str, account_pin: str = None) -> Account:
        if pin != "0000":
            raise LoginError("Mode démo : le code PIN est 0000.")
        # Double authentification simulée : QR {"mfa": 1}, code personnel 1234.
        if qr.get("mfa"):
            account_pin = check_account_pin(account_pin)
            if account_pin is None:
                raise NeedsAccountPin("Ton compte Pronote est protégé par un code personnel : entre-le pour continuer.")
            if account_pin != "1234":
                raise NeedsAccountPin("Code personnel incorrect.")
        key = json.dumps(qr, sort_keys=True)
        return Account(hashlib.sha256(key.encode()).hexdigest(), "Élève de démonstration",
                       "Lycée de démonstration", {"demo": True, "n": 0})

    def detect_ent(self, url) -> dict:
        if not isinstance(url, str) or not url.strip():
            raise LoginError("Colle l'adresse de ta page Pronote.")
        if "inconnu" in url:
            return {"url": url.strip(), "ents": []}
        return {"url": url.strip(), "ents": ["" if "sans-ent" in url else "monbureaunumerique"]}

    def ent_login(self, url, ent_id, username, password, account_pin=None, hint=None) -> Account:
        """Mode démo : n'importe quel identifiant, mot de passe « demo ».
        L'identifiant « mfa » simule la double authentification (code 1234).
        Une adresse contenant « inconnu » simule un ENT non reconnu."""
        check_user_password(username, password)
        if ent_id is None:
            if "inconnu" in str(url):
                raise NeedsEnt("ENT non reconnu : choisis-le dans la liste.")
        else:
            check_ent(ent_id)
        if password != "demo":
            raise LoginError("Identifiant ou mot de passe incorrect. (Mode démo : le mot de passe est demo.)")
        if username.strip() == "mfa":
            account_pin = check_account_pin(account_pin)
            if account_pin is None:
                raise NeedsAccountPin("Ton compte Pronote est protégé par un code personnel : entre-le pour continuer.")
            if account_pin != "1234":
                raise NeedsAccountPin("Code personnel incorrect.")
        key = f"ent|{url}|{username.strip()}"
        return Account(hashlib.sha256(key.encode()).hexdigest(), "Élève de démonstration",
                       "Lycée de démonstration", {"demo": True, "n": 0})

    def fetch(self, creds: dict, t):
        n = int(creds.get("n", 0)) + 1
        rnd = random.Random(n)
        rows = []
        for monday in weeks(t):
            for day, hour, length, subject, room, teacher in DEMO_WEEK:
                d = monday + dt.timedelta(days=day)
                start = dt.datetime.combine(d, dt.time(hour), TZ)
                rows.append(dict(subject=subject, start=start.isoformat(),
                                 end=(start + dt.timedelta(hours=length)).isoformat(),
                                 room=room, teacher=teacher, group="", canceled=False))
        if n > 1:  # à partir de la 2e synchro, une petite modification au hasard
            upcoming = [r for r in rows if dt.datetime.fromisoformat(r["start"]) > t] or rows
            r = upcoming[rnd.randrange(len(upcoming))]   # un cours à venir : les logs ignorent le passé
            choice = rnd.choice(["room", "cancel", "teacher", "outing"])
            if choice == "room":
                r["room"] = rnd.choice(["A112", "B310", "C007"])
            elif choice == "cancel":
                r["canceled"] = True
            elif choice == "outing":
                r["canceled"] = True
                r["status"] = "Sortie pédagogique"
            else:
                r["teacher"] = "M. Remplaçant"
        return rows, {**creds, "n": n}
