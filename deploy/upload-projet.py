"""Exporte la page projet et l'envoie sur l'hébergement OVH (todomika.fr/projects/cloche/).

    python deploy/upload-projet.py            exporte, puis envoie dist/projects/cloche/
    python deploy/upload-projet.py --prune    pareil, et supprime du serveur les fichiers
                                              de ce dossier qui n'existent plus en local

Les accès sont dans .env.ftp, à la racine du dépôt (jamais dans Git, voir
.env.ftp.example). Le mot de passe n'est jamais affiché.

Toujours chiffré :
- port 22 (par défaut) : SFTP, par SSH. Il faut paramiko
  (pip install -r deploy/requirements-upload.txt), et la clé du serveur doit être
  connue (~/.ssh/known_hosts, par exemple avec ssh-keyscan) : une clé inconnue ou
  changée est refusée ;
- port 21 : FTPS (FTP chiffré), si l'hébergement le propose.
FTP_PLAIN=1 autorise le FTP simple sur le port 21, où le mot de passe passe en clair.

index.html est envoyé en dernier : la nouvelle page n'apparaît qu'une fois ses
images, son CSS et son JS en place.
"""

import ftplib
import importlib.util
import pathlib
import posixpath
import stat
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


class Sftp:
    """Envoi par SFTP (SSH)."""

    def __init__(self, env, port):
        try:
            import paramiko
        except ImportError:
            raise SystemExit("Il manque paramiko : pip install -r deploy/requirements-upload.txt") from None
        host = env["FTP_HOST"]
        self.ssh = paramiko.SSHClient()
        self.ssh.load_system_host_keys()
        self.ssh.set_missing_host_key_policy(paramiko.RejectPolicy())
        try:
            self.ssh.connect(host, port=port, username=env["FTP_USER"], password=env["FTP_PASSWORD"],
                             timeout=30, allow_agent=False, look_for_keys=False)
        except paramiko.BadHostKeyException:
            raise SystemExit(f"La clé SSH de {host} a changé : envoi annulé (vérifie avant de la remplacer).") from None
        except paramiko.SSHException as e:
            if "not found in known_hosts" in str(e):
                raise SystemExit(
                    f"Clé SSH de {host} inconnue. Ajoute-la une fois :\n"
                    f"  ssh-keyscan -p {port} {host} >> ~/.ssh/known_hosts"
                ) from None
            raise SystemExit(f"Connexion SFTP refusée par {host} : {e}") from None
        self.sftp = self.ssh.open_sftp()
        print(f"Connecté à {host} (SFTP).")

    def mkdir(self, path):
        try:
            self.sftp.stat(path)
        except FileNotFoundError:
            self.sftp.mkdir(path)

    def put(self, local, remote):
        self.sftp.put(str(local), remote)

    def listdir(self, path):
        """[(nom, est_un_dossier)] ou None si le dossier n'existe pas."""
        try:
            return [(a.filename, stat.S_ISDIR(a.st_mode)) for a in self.sftp.listdir_attr(path)]
        except FileNotFoundError:
            return None

    def delete(self, path):
        self.sftp.remove(path)

    def close(self):
        self.sftp.close()
        self.ssh.close()


class Ftp:
    """Envoi par FTPS (ou FTP simple si FTP_PLAIN=1)."""

    def __init__(self, env, port):
        host = env["FTP_HOST"]
        plain = env.get("FTP_PLAIN") == "1"
        self.ftp = ftp = ftplib.FTP(timeout=30) if plain else ftplib.FTP_TLS(timeout=30)
        ftp.connect(host, port)
        if not plain:
            try:
                ftp.auth()                # passe en TLS avant d'envoyer l'identifiant
            except Exception as e:        # FTPS refusé, certificat…
                raise SystemExit(
                    f"Connexion chiffrée impossible avec {host} ({e}).\n"
                    "Essaie le SFTP (FTP_PORT=22). En dernier recours, FTP_PLAIN=1 "
                    "autorise le FTP simple, où le mot de passe passe en clair."
                ) from None
        try:
            ftp.login(env["FTP_USER"], env["FTP_PASSWORD"])
        except ftplib.error_perm as e:
            raise SystemExit(f"Connexion refusée par {host} : {e}") from None
        if not plain:
            ftp.prot_p()                  # chiffre aussi les fichiers
        print(f"Connecté à {host} ({'FTP simple' if plain else 'FTPS'}).")

    def mkdir(self, path):
        try:
            self.ftp.mkd(path)
        except ftplib.error_perm:
            pass                          # existe déjà

    def put(self, local, remote):
        with open(local, "rb") as fh:
            self.ftp.storbinary(f"STOR {remote}", fh)

    def listdir(self, path):
        try:
            return [(n, f.get("type") == "dir") for n, f in self.ftp.mlsd(path, facts=["type"])
                    if n not in (".", "..") and f.get("type") in ("dir", "file")]
        except ftplib.error_perm:
            return None

    def delete(self, path):
        self.ftp.delete(path)

    def close(self):
        try:
            self.ftp.quit()
        except Exception:
            self.ftp.close()


def connect(env):
    port = int(env.get("FTP_PORT") or 22)
    return Sftp(env, port) if port == 22 else Ftp(env, port)


def ensure_dir(conn, path):
    """Crée path (et ses parents) s'il n'existe pas."""
    cur = ""
    for part in path.strip("/").split("/"):
        cur = f"{cur}/{part}" if cur else part
        conn.mkdir(cur)


def remote_files(conn, base):
    """Fichiers déjà présents sous base, en chemins relatifs."""
    found = []

    def walk(rel):
        entries = conn.listdir(posixpath.join(base, rel) if rel else base)
        for name, is_dir in entries or []:
            sub = posixpath.join(rel, name) if rel else name
            if is_dir:
                walk(sub)
            else:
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

    conn = connect(env)
    try:
        ensure_dir(conn, base)
        for rel in files:
            folder = posixpath.dirname(rel)
            if folder:
                ensure_dir(conn, posixpath.join(base, folder))
            conn.put(OUT / rel, posixpath.join(base, rel))
            print(f"  envoyé  {rel}")

        stale = sorted(set(remote_files(conn, base)) - set(files))
        for rel in stale:
            if prune:
                conn.delete(posixpath.join(base, rel))
                print(f"  supprimé  {rel}")
            else:
                print(f"  en trop sur le serveur (gardé, --prune pour supprimer)  {rel}")
    finally:
        conn.close()
    print(f"Page projet en ligne : {len(files)} fichiers envoyés dans /{base}.")


if __name__ == "__main__":
    main()
