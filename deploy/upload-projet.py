"""Exporte la page projet et l'envoie sur l'hébergement OVH (todomika.fr/projects/cloche/).

    python deploy/upload-projet.py            exporte, puis envoie dist/projects/cloche/
    python deploy/upload-projet.py --prune    pareil, et supprime du serveur les fichiers
                                              de ce dossier qui n'existent plus en local

Les accès FTP sont dans .env.ftp, à la racine du dépôt (jamais dans Git, voir
.env.ftp.example). Le mot de passe n'est jamais affiché.

La connexion est chiffrée (FTPS). Si l'hébergement ne le permet pas, FTP_PLAIN=1
dans .env.ftp autorise le FTP simple, où le mot de passe passe en clair.

index.html est envoyé en dernier : la nouvelle page n'apparaît qu'une fois ses
images, son CSS et son JS en place.
"""

import ftplib
import importlib.util
import pathlib
import posixpath
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
ENV = ROOT / ".env.ftp"
OUT = ROOT / "dist" / "projects" / "cloche"


def load_env():
    if not ENV.exists():
        raise SystemExit(
            f"Il manque {ENV.name} : copie .env.ftp.example en .env.ftp et remplis-le."
        )
    env = {}
    for line in ENV.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            env[key.strip()] = value.strip().strip('"').strip("'")
    missing = [k for k in ("FTP_HOST", "FTP_USER", "FTP_PASSWORD") if not env.get(k)]
    if missing:
        raise SystemExit(f"{ENV.name} : à remplir : {', '.join(missing)}")
    return env


def export():
    spec = importlib.util.spec_from_file_location("export_projet", ROOT / "deploy" / "export-projet.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.main()


def connect(env):
    host, port = env["FTP_HOST"], int(env.get("FTP_PORT") or 21)
    plain = env.get("FTP_PLAIN") == "1"
    ftp = ftplib.FTP(timeout=30) if plain else ftplib.FTP_TLS(timeout=30)
    ftp.connect(host, port)
    if not plain:
        try:
            ftp.auth()                    # passe en TLS avant d'envoyer l'identifiant
        except Exception as e:            # FTPS refusé, certificat…
            raise SystemExit(
                f"Connexion chiffrée impossible avec {host} ({e}).\n"
                "Si ton hébergement n'a pas de FTPS, mets FTP_PLAIN=1 dans .env.ftp "
                "(le mot de passe passera alors en clair)."
            ) from None
    try:
        ftp.login(env["FTP_USER"], env["FTP_PASSWORD"])
    except ftplib.error_perm as e:
        raise SystemExit(f"Connexion refusée par {host} : {e}") from None
    if not plain:
        ftp.prot_p()                      # chiffre aussi les fichiers, pas seulement le mot de passe
    print(f"Connecté à {host} ({'FTP simple' if plain else 'FTPS'}).")
    return ftp


def ensure_dir(ftp, path):
    """Crée path (et ses parents) s'il n'existe pas."""
    cur = ""
    for part in path.strip("/").split("/"):
        cur = f"{cur}/{part}" if cur else part
        try:
            ftp.mkd(cur)
        except ftplib.error_perm:
            pass                          # existe déjà


def remote_files(ftp, base):
    """Fichiers déjà présents sous base, en chemins relatifs."""
    found = []

    def walk(rel):
        here = posixpath.join(base, rel) if rel else base
        try:
            entries = list(ftp.mlsd(here, facts=["type"]))
        except ftplib.error_perm:
            return
        for name, facts in entries:
            if name in (".", ".."):
                continue
            sub = posixpath.join(rel, name) if rel else name
            if facts.get("type") == "dir":
                walk(sub)
            elif facts.get("type") == "file":
                found.append(sub)

    walk("")
    return found


def main():
    prune = "--prune" in sys.argv[1:]
    env = load_env()
    base = (env.get("FTP_DIR") or "www/projects/cloche").strip("/")

    export()
    files = sorted(p.relative_to(OUT).as_posix() for p in OUT.rglob("*") if p.is_file())
    files.sort(key=lambda f: f == "index.html")       # index.html en dernier

    ftp = connect(env)
    try:
        ensure_dir(ftp, base)
        for rel in files:
            folder = posixpath.dirname(rel)
            if folder:
                ensure_dir(ftp, posixpath.join(base, folder))
            with open(OUT / rel, "rb") as fh:
                ftp.storbinary(f"STOR {posixpath.join(base, rel)}", fh)
            print(f"  envoyé  {rel}")

        stale = sorted(set(remote_files(ftp, base)) - set(files))
        for rel in stale:
            if prune:
                ftp.delete(posixpath.join(base, rel))
                print(f"  supprimé  {rel}")
            else:
                print(f"  en trop sur le serveur (garde, --prune pour supprimer)  {rel}")
    finally:
        try:
            ftp.quit()
        except Exception:
            ftp.close()
    print(f"Page projet en ligne : {len(files)} fichiers envoyés dans /{base}.")


if __name__ == "__main__":
    main()
