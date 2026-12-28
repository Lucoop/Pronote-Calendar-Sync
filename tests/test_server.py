import datetime as dt
import json
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest.mock import patch

from cloche.db import Database
from cloche.engine import TZ
from cloche.pronote import (ENTS, AuthExpired, DemoProvider, LoginError, PronoteProvider, check_pronote_url,
                            check_qr, ent_function, ent_host, normalize_pronote_url)
from cloche.secrets_box import SecretBox
from cloche.server import App, HttpError, make_server
from cloche.sync import Syncer

WEB = Path(__file__).resolve().parent.parent / "web"
T = dt.datetime(2026, 11, 23, 7, tzinfo=TZ)


class Client:
    """Petit navigateur : garde le cookie et envoie l'Origin du site."""

    def __init__(self, base):
        self.base, self.cookie = base, None

    def request(self, path, body=None, origin=True):
        headers = {}
        if self.cookie:
            headers["Cookie"] = self.cookie
        data = None
        if body is not None:
            data = json.dumps(body).encode()
            headers["Content-Type"] = "application/json"
            if origin:
                headers["Origin"] = self.base
        req = urllib.request.Request(self.base + path, data=data, headers=headers)
        try:
            with urllib.request.urlopen(req) as r:
                status, raw, h = r.status, r.read(), r.headers
        except urllib.error.HTTPError as e:
            status, raw, h = e.code, e.read(), e.headers
        set_cookie = h.get("Set-Cookie")
        if set_cookie:
            self.cookie = set_cookie.split(";")[0]
        ctype = h.get("Content-Type", "")
        return status, (json.loads(raw) if ctype.startswith("application/json") else raw), h


class Server(unittest.TestCase):
    def setUp(self):
        # T est une date fixe : sans ça, ses logs seraient purgés 30 jours plus tard
        keep = patch("cloche.db.LOG_RETENTION_DAYS", 36500)
        keep.start()
        self.addCleanup(keep.stop)
        self.tmp = tempfile.TemporaryDirectory()
        data = Path(self.tmp.name)
        self.db = Database(data / "db.sqlite")
        self.box = SecretBox.from_file(data / "secret.key")
        self.provider = DemoProvider()
        self.syncer = Syncer(self.db, self.box, self.provider)
        self.syncer.sync_soon = lambda user_id: None  # synchro lancée à la main dans les tests
        app = self.app = App(self.db, self.box, self.provider, self.syncer, WEB, "http://127.0.0.1")
        self.server = make_server(app, "127.0.0.1", 0)
        base = f"http://127.0.0.1:{self.server.server_port}"
        app.public_url = app.origin = base  # port choisi par le système
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.client = Client(base)

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.tmp.cleanup()

    def login(self, client=None, qr="{}"):
        return (client or self.client).request("/api/login", {"pin": "0000", "qrText": qr})

    def test_site_served(self):
        status, body, h = self.client.request("/")
        self.assertEqual(status, 200)
        self.assertIn(b"<title>Cloche</title>", body)
        self.assertIn("default-src 'self'", h["Content-Security-Policy"])
        self.assertEqual(self.client.request("/../cloche/db.py")[0], 404)

    def test_assets_versioned(self):
        """Les liens JS/CSS portent l'empreinte du fichier : une mise à jour change l'adresse."""
        import hashlib, re
        _, body, _ = self.client.request("/")
        links = re.findall(rb'(?:src|href)="((?:js/)?[\w.-]+\.(?:js|css))\?v=(\w+)"', body)
        names = {name for name, _ in links}
        self.assertIn(b"styles.css", names)
        self.assertIn(b"js/app.js", names)
        for name, v in links:
            digest = hashlib.sha256((WEB / name.decode()).read_bytes()).hexdigest()[:10]
            self.assertEqual(v.decode(), digest)
        self.assertEqual(self.client.request("/js/app.js?v=abc")[0], 200)

    def test_anonymous_refused(self):
        self.assertEqual(self.client.request("/api/me")[:2], (200, None))
        self.assertEqual(self.client.request("/api/logs")[0], 401)

    def test_post_requires_origin(self):
        status, _, _ = self.client.request("/api/login", {"pin": "0000", "qrText": "{}"}, origin=False)
        self.assertEqual(status, 403)

    def test_login_wrong_pin(self):
        status, data, _ = self.client.request("/api/login", {"pin": "1234", "qrText": "{}"})
        self.assertEqual(status, 400)
        self.assertIn("0000", data["error"])

    def test_login_account_pin(self):
        qr = '{"mfa": 1}'
        status, data, _ = self.client.request("/api/login", {"pin": "0000", "qrText": qr})
        self.assertEqual(status, 400)
        self.assertTrue(data["needsAccountPin"])
        status, data, _ = self.client.request("/api/login", {"pin": "0000", "qrText": qr, "accountPin": "9999"})
        self.assertEqual(status, 400)
        self.assertTrue(data["needsAccountPin"])
        status, data, _ = self.client.request("/api/login", {"pin": "0000", "qrText": qr, "accountPin": "1 2"})
        self.assertTrue(data["needsAccountPin"])
        status, me, _ = self.client.request("/api/login", {"pin": "0000", "qrText": qr, "accountPin": "1234"})
        self.assertEqual(status, 200)

    def test_relogin_keeps_account_and_link(self):
        _, first, _ = self.login()
        _, second, _ = self.login()
        self.assertEqual(first["icalUrl"], second["icalUrl"])
        self.assertEqual(len(self.db.users_to_sync()), 1)

    def test_pronotepy_logs_off(self):
        """Dans un processus neuf, comme au démarrage du serveur : pas d'identifiant dans les logs."""
        code = ("import logging, cloche.__main__; logging.basicConfig(level=logging.INFO); import pronotepy;"
                "print(logging.getLogger('pronotepy.pronoteAPI').isEnabledFor(logging.INFO))")
        out = subprocess.run([sys.executable, "-c", code], cwd=WEB.parent, capture_output=True, text=True)
        self.assertEqual(out.stdout.strip(), "False", out.stderr)

    def test_full_flow(self):
        status, me, _ = self.login()
        self.assertEqual(status, 200)
        self.assertEqual(me["name"], "Élève de démonstration")
        self.assertTrue(me["webcalUrl"].startswith("webcal://"))
        user_id = self.db.users_to_sync()[0]

        # calendrier vide avant la première synchro, puis rempli
        path = me["icalUrl"].split("127.0.0.1", 1)[1].split("/", 1)[1]
        self.assertNotIn(b"BEGIN:VEVENT", self.client.request("/" + path)[1])
        self.assertTrue(self.syncer.sync_user(user_id, T))
        self.assertTrue(self.syncer.sync_user(user_id, T + dt.timedelta(minutes=1)))
        status, body, h = self.client.request("/" + path)
        self.assertEqual(status, 200)
        self.assertIn("text/calendar", h["Content-Type"])
        self.assertIn(b"BEGIN:VEVENT", body)

        status, logs, _ = self.client.request("/api/logs")
        types = [l["type"] for l in logs]
        self.assertEqual(types.count("sync_success"), 2)
        self.assertIn("course_change", types)  # la démo modifie un cours à la 2e synchro

        # le même compte Pronote retrouve le même lien
        other = Client(self.client.base)
        self.assertEqual(self.login(other)[1]["icalUrl"], me["icalUrl"])

        # nouveau lien : l'ancien ne marche plus
        status, me2, _ = self.client.request("/api/ical/rotate", {})
        self.assertNotEqual(me2["icalUrl"], me["icalUrl"])
        self.assertEqual(self.client.request("/" + path)[0], 404)

        # déconnexion puis suppression
        self.assertEqual(self.client.request("/api/logout", {})[0], 200)
        self.assertIsNone(self.client.request("/api/me")[1])
        self.assertEqual(other.request("/api/account/delete", {})[0], 200)
        self.assertIsNone(self.db.user(user_id))

    def test_display_prefs(self):
        _, me, _ = self.login()
        self.assertEqual(me["prefs"]["alarm"], 0)
        user_id = self.db.users_to_sync()[0]
        self.assertTrue(self.syncer.sync_user(user_id, T))
        status, lessons, _ = self.client.request("/api/lessons")
        self.assertEqual(status, 200)
        self.assertTrue(lessons and {"subject", "start", "canceled", "status"} <= lessons[0].keys())

        status, me, _ = self.client.request("/api/prefs", {"prefs": {"alarm": 10, "room": "oui"}})
        self.assertEqual((status, me["prefs"]["alarm"], me["prefs"]["room"]), (200, 10, False))
        path = "/" + me["icalUrl"].split("/", 3)[3]
        self.assertIn(b"TRIGGER:-PT10M", self.client.request(path)[1])
        self.assertEqual(Client(self.client.base).request("/api/prefs", {"prefs": {}})[0], 401)

    def test_prefs_from_two_devices_merged(self):
        self.login()
        phone = Client(self.client.base)
        self.login(phone)
        self.client.request("/api/prefs", {"prefs": {"alarm": 10}})
        _, me, _ = phone.request("/api/prefs", {"prefs": {"room": True}})   # n'écrase pas l'alerte
        self.assertEqual((me["prefs"]["alarm"], me["prefs"]["room"]), (10, True))
        _, me, _ = phone.request("/api/prefs", {"prefs": {"alarm": 7}})     # valeur invalide ignorée
        self.assertEqual(me["prefs"]["alarm"], 10)

    def test_users_isolated(self):
        a, b = Client(self.client.base), Client(self.client.base)
        me_a = self.login(a, '{"x":1}')[1]
        me_b = self.login(b, '{"x":2}')[1]
        self.assertNotEqual(me_a["icalUrl"], me_b["icalUrl"])
        ids = self.db.users_to_sync()
        self.syncer.sync_user(ids[0], T)
        self.assertEqual(len(a.request("/api/logs")[1]), 1)
        self.assertEqual(b.request("/api/logs")[1], [])

    def test_ent_login(self):
        ent = {"method": "ent", "url": "https://0123456a.index-education.net/pronote/", "ent": "monbureaunumerique",
               "username": "eleve", "password": "faux"}
        status, data, _ = self.client.request("/api/login", ent)
        self.assertEqual(status, 400)
        status, data, _ = self.client.request("/api/login", {**ent, "ent": "inconnu", "password": "demo"})
        self.assertEqual(status, 400)
        status, me, _ = self.client.request("/api/login", {**ent, "password": "demo"})
        self.assertEqual(status, 200)
        self.assertIn("/ical/", me["icalUrl"])

    def test_ent_found_from_address(self):
        ent = {"method": "ent", "url": "https://0123456a.index-education.net/pronote/", "username": "eleve", "password": "demo"}
        self.assertEqual(self.client.request("/api/login", ent)[0], 200)
        status, data, _ = self.client.request("/api/login", {**ent, "url": "https://inconnu.index-education.net/"})
        self.assertEqual((status, data.get("needsEnt")), (400, True))
        self.assertEqual(self.client.request("/api/login", {**ent, "url": "https://inconnu.index-education.net/",
                                                           "ent": "ent_hdf"})[0], 200)

    def test_ent_login_account_pin(self):
        ent = {"method": "ent", "url": "x", "username": "mfa", "password": "demo"}
        status, data, _ = self.client.request("/api/login", ent)
        self.assertEqual((status, data.get("needsAccountPin")), (400, True))
        status, me, _ = self.client.request("/api/login", {**ent, "accountPin": "1234"})
        self.assertEqual(status, 200)

    def test_ent_detect_and_list(self):
        _, info, _ = self.client.request("/api/info")
        self.assertEqual(info["ents"][0], {"id": "", "label": "Pas d'ENT : identifiant Pronote"})
        status, res, _ = self.client.request("/api/ent/detect", {"url": "https://0123456a.index-education.net/pronote/"})
        self.assertEqual((status, res["ents"]), (200, ["monbureaunumerique"]))
        self.assertEqual(self.client.request("/api/ent/detect", {"url": "  "})[0], 400)

    def test_feedback(self):
        """Idée ou bug, sans être connecté ; message vérifié ; nombre limité."""
        ok = {"kind": "idee", "message": "Un mode sombre pour le calendrier", "contact": " moi@exemple.fr "}
        self.assertEqual(self.client.request("/api/feedback", ok)[:2], (200, {"ok": True}))
        self.assertEqual(self.client.request("/api/feedback", ok, origin=False)[0], 403)
        for bad in ({"kind": "spam", "message": "x" * 20}, {"kind": "bug", "message": "court"},
                    {"kind": "bug", "message": "x" * 2001}, {"kind": "bug", "message": "x" * 20, "contact": "c" * 201},
                    {"kind": "bug", "message": 42}):
            with self.assertRaises(HttpError, msg=bad) as e:
                self.app.add_feedback(bad)
            self.assertEqual(e.exception.status, 400)
        self.assertEqual(self.client.request("/api/feedback", {"kind": "bug", "message": "court"})[0], 400)
        items = self.db.feedback()
        self.assertEqual(len(items), 1)
        self.assertEqual((items[0]["kind"], items[0]["contact"]), ("idee", "moi@exemple.fr"))
        for _ in range(3):
            self.client.request("/api/feedback", {"kind": "bug", "message": "Le bouton ne marche pas"})
        self.assertEqual(self.client.request("/api/feedback", ok)[0], 429)

    def test_rate_limit(self):
        for _ in range(10):
            self.client.request("/api/login", {"pin": "1234", "qrText": "{}"})
        self.assertEqual(self.client.request("/api/login", {"pin": "0000", "qrText": "{}"})[0], 429)

    def test_expired_pronote_session(self):
        self.login()
        user_id = self.db.users_to_sync()[0]
        with patch.object(self.provider, "fetch", side_effect=AuthExpired()):
            self.assertFalse(self.syncer.sync_user(user_id, T))
        self.assertTrue(self.client.request("/api/me")[1]["needsLogin"])
        self.assertEqual(self.db.users_to_sync(), [])
        self.login()  # reconnexion
        self.assertEqual(self.db.users_to_sync(), [user_id])

    def test_pronote_failure_keeps_courses(self):
        self.login()
        user_id = self.db.users_to_sync()[0]
        self.syncer.sync_user(user_id, T)
        before = self.db.state(user_id)
        with patch.object(self.provider, "fetch", side_effect=OSError()):
            self.assertFalse(self.syncer.sync_user(user_id, T))
        self.assertEqual(self.db.state(user_id), before)
        self.assertEqual(self.client.request("/api/logs")[1][0]["type"], "sync_error")

    def test_creds_encrypted(self):
        self.login()
        raw = self.db.user(self.db.users_to_sync()[0])["creds"]
        self.assertNotIn(b"demo", raw)


class Validation(unittest.TestCase):
    QR = {"login": "ab12", "jeton": "cd34", "url": "https://0123456a.index-education.net/pronote/eleve.html"}

    def test_private_or_foreign_hosts_refused(self):
        for url in ("http://0123456a.index-education.net/pronote/", "https://127.0.0.1/pronote/",
                    "https://evil.example/pronote/", "https://index-education.net.evil.example/",
                    "https://user:pw@0123456a.index-education.net/"):
            with self.assertRaises(LoginError, msg=url):
                check_pronote_url(url, ["index-education.net"])

    def test_resolving_to_private_ip_refused(self):
        with patch("socket.getaddrinfo", return_value=[(0, 0, 0, "", ("192.168.1.10", 443))]):
            with self.assertRaises(LoginError):
                check_pronote_url(self.QR["url"], ["index-education.net"])

    def test_valid_qr(self):
        with patch("socket.getaddrinfo", return_value=[(0, 0, 0, "", ("93.184.216.34", 443))]):
            self.assertEqual(check_qr(self.QR, "1234", ["index-education.net"]), "0123456a.index-education.net")
            with self.assertRaises(LoginError):
                check_qr(self.QR, "12a4", ["index-education.net"])
            with self.assertRaises(LoginError):
                check_qr({**self.QR, "jeton": "not-hex"}, "1234", ["index-education.net"])



class Ent(unittest.TestCase):
    PUBLIC = [(0, 0, 0, "", ("93.184.216.34", 443))]

    def test_every_ent_exists(self):
        for ent_id, _ in ENTS:
            if ent_id:
                self.assertTrue(callable(ent_function(ent_id)), ent_id)
                self.assertTrue(ent_host(ent_id), ent_id)

    def test_2fa_recheck_only_when_enabled(self):
        from cloche.pronote import needs_2fa_check

        class C:
            def __init__(self, data):
                self.data = data

            def post(self, *a, **k):
                if isinstance(self.data, Exception):
                    raise self.data
                return {"dataSec": {"data": self.data}}
        self.assertFalse(needs_2fa_check(C({"securisation": {"mode": 1, "modesPossibles": {"V": "[1]"}}})))
        self.assertTrue(needs_2fa_check(C({"securisation": {"mode": 3}})))
        self.assertTrue(needs_2fa_check(C({})))
        self.assertTrue(needs_2fa_check(C(OSError())))

    def test_hint_skips_detection(self):
        provider = PronoteProvider()
        with patch("socket.getaddrinfo", return_value=self.PUBLIC), \
                patch.object(provider, "detect_ent") as detect, \
                patch.object(provider, "_ent_login", side_effect=lambda url, e, *r: e):
            self.assertEqual(provider.ent_login("https://0123456a.index-education.net/pronote/", None, "a", "b",
                                                hint=["inconnu", "lyceeconnecte_edu"]), "lyceeconnecte_edu")
            detect.assert_not_called()

    def test_pronote_url_normalized(self):
        with patch("socket.getaddrinfo", return_value=self.PUBLIC):
            for url in ("0123456a.index-education.net/pronote/", "https://0123456a.index-education.net/pronote",
                        "https://0123456a.index-education.net/pronote/eleve.html?identifiant=x",
                        "https://0123456a.index-education.net/pronote/mobile.eleve.html"):
                self.assertEqual(normalize_pronote_url(url, ["index-education.net"]),
                                 "https://0123456a.index-education.net/pronote/eleve.html", url)
            with self.assertRaises(LoginError):
                normalize_pronote_url("https://evil.example/pronote/", ["index-education.net"])
            with self.assertRaises(LoginError):
                normalize_pronote_url("", ["index-education.net"])

    def test_detect_reads_redirect_only(self):
        class Resp:
            def __init__(self, location):
                self.headers = {"Location": location} if location else {}
                self.is_redirect = bool(location)

        provider = PronoteProvider()
        url = "https://0123456a.index-education.net/pronote/"
        with patch("socket.getaddrinfo", return_value=self.PUBLIC):
            with patch("requests.get", return_value=Resp("https://cas.monbureaunumerique.fr/login?service=x")) as get:
                self.assertEqual(provider.detect_ent(url)["ents"], ["monbureaunumerique"])
                self.assertFalse(get.call_args.kwargs["allow_redirects"])
            with patch("requests.get", return_value=Resp(None)):
                self.assertEqual(provider.detect_ent(url)["ents"], [""])
            with patch("requests.get", return_value=Resp("https://inconnu.example/login")):
                self.assertEqual(provider.detect_ent(url)["ents"], [])
            # plusieurs ENT sur le même serveur : essayés l'un après l'autre
            from cloche.pronote import WrongPassword
            tried = []

            def one(url, ent_id, *rest):
                tried.append(ent_id)
                if ent_id == "occitanie_montpellier_educonnect":
                    raise WrongPassword("non")
                return ent_id
            with patch("requests.get", return_value=Resp("https://cas.mon-ent-occitanie.fr/login")), \
                    patch.object(provider, "_ent_login", side_effect=one):
                self.assertEqual(provider.ent_login(url, None, "eleve", "mdp"), "occitanie_montpellier")
                self.assertEqual(tried, ["occitanie_montpellier_educonnect", "occitanie_montpellier",])
            # redirection sur le même serveur, puis vers l'ENT
            answers = iter([Resp("/pronote/eleve.html?fd=1"), Resp("https://enthdf.fr/auth/login")])
            with patch("requests.get", side_effect=lambda *a, **k: next(answers)):
                self.assertEqual(provider.detect_ent(url)["ents"], ["ent_hdf"])


class EduConnect(unittest.TestCase):
    def test_intermediate_page_and_csrf(self):
        from cloche.educonnect import educonnect

        class R:
            def __init__(self, url, text):
                self.url, self.text, self.status_code = url, text, 200

        base = "https://educonnect.education.gouv.fr/idp/profile/SAML2/Unsolicited/SSO"
        ls = R(base + "?execution=e1s1", '<form action="/idp/x?execution=e1s1" method="post">'
               '<input type="hidden" name="csrf_token" value="t1" /><input name="shib_idp_ls_supported" type="hidden" />'
               '<input name="_eventId_proceed" type="hidden" /></form>')
        login = R(base + "?execution=e1s2", '<form id="validerAuth" action="/idp/x?execution=e1s2" method="post">'
                  '<input type="hidden" name="csrf_token" value="t2" /><input name="j_username" />'
                  '<input name="j_password" type="password" /></form>')
        saml = R("https://ent.example/acs", '<form action="https://ent.example/acs"><input name="SAMLResponse" value="ok" />'
                 '<input name="RelayState" value="r" /></form>')
        after = R(base + "?execution=e1s3", '<form action="/idp/x?execution=e1s3" method="post">'
                  '<input type="hidden" name="csrf_token" value="t3" />'
                  '<input name="shib_idp_ls_success.shib_idp_session_ss" type="hidden" value="true" /></form>')
        done = R("https://ent.example/", "")
        posts = []

        class Session:
            def get(self, url, **k):
                return ls

            def post(self, url, data=None, **k):
                posts.append((url, dict(data)))
                return {1: login, 2: after, 3: saml, 4: done}[len(posts)]

        self.assertIs(educonnect(Session(), "eleve", "mdp", ls.url), done)
        self.assertEqual(posts[0][1]["shib_idp_ls_supported"], "true")
        self.assertEqual(posts[1][1], {"csrf_token": "t2", "j_username": "eleve", "j_password": "mdp", "_eventId_proceed": ""})
        self.assertEqual(posts[2][1], {"csrf_token": "t3", "shib_idp_ls_success.shib_idp_session_ss": "true",
                                       "_eventId_proceed": ""})
        self.assertEqual(posts[3][1], {"SAMLResponse": "ok", "RelayState": "r"})


class QrImage(unittest.TestCase):
    def test_photo_decoded(self):
        import io
        import zxingcpp
        from PIL import Image
        from cloche.pronote import decode_qr_image

        content = json.dumps(Validation.QR)
        img = Image.fromarray(zxingcpp.create_barcode(content, zxingcpp.BarcodeFormat.QRCode).to_image(scale=8))
        img = img.convert("RGB").rotate(90, expand=True)  # photo tournée
        buf = io.BytesIO()
        img.save(buf, "JPEG")
        self.assertEqual(decode_qr_image(buf.getvalue()), Validation.QR)

    def test_bad_images(self):
        from cloche.pronote import decode_qr_image
        with self.assertRaises(LoginError):
            decode_qr_image(b"not an image")
        import io
        from PIL import Image
        buf = io.BytesIO()
        Image.new("RGB", (200, 200), "white").save(buf, "PNG")
        with self.assertRaises(LoginError):
            decode_qr_image(buf.getvalue())


if __name__ == "__main__":
    unittest.main()
