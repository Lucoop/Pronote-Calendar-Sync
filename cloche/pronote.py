"""Accès à Pronote (Pronotepy) : connexion par QR code + PIN, lecture des cours.

Aucun mot de passe n'est demandé ni stocké : seul le jeton de reconnexion
renvoyé par Pronote est gardé (chiffré par l'appelant).
"""
import datetime as dt
import hashlib
import io
import ipaddress
import json
import random
import re
import socket
import uuid
from dataclasses import dataclass
from urllib.parse import urlparse

from .engine import TZ, weeks, window


class LoginError(Exception):
    """Erreur montrée telle quelle à l'utilisateur (message en français)."""


class NeedsAccountPin(LoginError):
    """Le compte Pronote a la double authentification : il faut son code personnel."""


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
            client = pronotepy.Client.qrcode_login(qr, pin, str(uuid.uuid4()),
                                                   account_pin=account_pin, device_name=DEVICE_NAME)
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
