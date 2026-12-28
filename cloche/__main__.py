"""Point d'entrée : python -m cloche [serve | once | users | avis | backup | decrypt-backup]

Variables d'environnement :
  DATA_DIR       dossier des données (base + clé)         défaut : data
  HOST / PORT    adresse d'écoute                           défaut : 127.0.0.1 / 8080
  PUBLIC_URL     adresse publique du site                   défaut : http://localhost:8080
  TRUST_PROXY    1 si derrière Cloudflare Tunnel            défaut : 0
  PRONOTE_HOSTS  domaines Pronote autorisés (virgules)      défaut : index-education.net
  DEMO           1 = faux Pronote, base séparée             défaut : 0
"""
import argparse
import datetime as dt
import logging
import os
import socket
import threading
from pathlib import Path

from .backup import decrypt_backup, make_backup
from .db import Database
from .engine import TZ
from .pronote import DemoProvider, PronoteProvider
from .secrets_box import SecretBox
from .server import App, make_server
from .sync import Syncer

WEB_DIR = Path(__file__).resolve().parent.parent / "web"


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    parser = argparse.ArgumentParser(prog="cloche")
    parser.add_argument("command", nargs="?", default="serve",
                        choices=["serve", "once", "users", "avis", "backup", "decrypt-backup"])
    parser.add_argument("files", nargs="*", help="decrypt-backup : SAUVEGARDE.enc SORTIE.sqlite")
    parser.add_argument("--user", type=int, help="once : un seul utilisateur")
    parser.add_argument("--allow-empty", action="store_true",
                        help="once --user N : accepter une semaine réellement vide")
    args = parser.parse_args()

    os.umask(0o077)
    socket.setdefaulttimeout(30)  # aucune requête Pronote ne peut bloquer indéfiniment
    demo = os.getenv("DEMO", "0") == "1"
    data = Path(os.getenv("DATA_DIR", "data"))
    data.mkdir(parents=True, exist_ok=True)
    db_path = data / ("demo.sqlite" if demo else "cloche.sqlite")
    box = SecretBox.from_file(data / "secret.key")

    if args.command == "backup":
        if not db_path.exists():
            raise SystemExit("Aucune base à sauvegarder.")
        print(make_backup(db_path, box, data / "backups"))
        return
    if args.command == "decrypt-backup":
        if len(args.files) != 2:
            raise SystemExit("Usage : python -m cloche decrypt-backup SAUVEGARDE.enc SORTIE.sqlite")
        print(decrypt_backup(args.files[0], box, args.files[1]))
        return

    db = Database(db_path)
    hosts = [h.strip() for h in os.getenv("PRONOTE_HOSTS", "index-education.net").split(",") if h.strip()]
    provider = DemoProvider() if demo else PronoteProvider(hosts)
    syncer = Syncer(db, box, provider)

    if args.command == "users":
        with db.connect() as c:
            for r in c.execute("SELECT id, name, school, needs_login, created_at FROM users ORDER BY id"):
                flag = "  (reconnexion nécessaire)" if r["needs_login"] else ""
                since = dt.datetime.fromisoformat(r["created_at"]).astimezone(TZ).strftime("%d/%m/%Y %H:%M")
                print(f"{r['id']:>4}  inscrit le {since}  {r['name']} — {r['school']}{flag}")
        return
    if args.command == "avis":
        items = db.feedback()
        if not items:
            print("Aucune idée ni aucun bug reçu.")
        for f in reversed(items):
            at = dt.datetime.fromisoformat(f["at"]).astimezone(TZ).strftime("%d/%m/%Y %H:%M")
            kind = "IDÉE" if f["kind"] == "idee" else "BUG "
            contact = f"  (contact : {f['contact']})" if f["contact"] else ""
            print(f"#{f['id']:<4} {at}  {kind}{contact}")
            print("      " + f["message"].replace("\n", "\n      "))
        return
    if args.command == "once":
        if args.user:
            ok = syncer.sync_user(args.user, allow_empty=args.allow_empty)
            raise SystemExit(0 if ok else 1)
        syncer.sync_all("manuel")
        return

    port = int(os.getenv("PORT", "8080"))
    app = App(db, box, provider, syncer, WEB_DIR,
              os.getenv("PUBLIC_URL", f"http://localhost:{port}"),
              trust_proxy=os.getenv("TRUST_PROXY", "0") == "1")
    server = make_server(app, os.getenv("HOST", "127.0.0.1"), port)
    threading.Thread(target=syncer.run_forever, daemon=True).start()
    logging.getLogger("cloche").info("Cloche démarré sur %s (démo=%s)", app.public_url, demo)
    server.serve_forever()


if __name__ == "__main__":
    main()
