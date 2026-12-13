"""Sauvegardes chiffrées de la base.

Une sauvegarde est une copie cohérente de la base SQLite (faite pendant que
le serveur tourne), chiffrée en AES-256-GCM avec data/secret.key. Elle peut
donc être envoyée n'importe où (autre disque, Supabase…) sans exposer les
noms ni les emplois du temps : il faut la clé pour la relire.
"""
import datetime as dt
import sqlite3
from pathlib import Path

CONTEXT = "backup:v1"
MAGIC = b"CLOCHEB1"
OLD_MAGIC = b"SYNC" + b"PBK1"   # sauvegardes faites avant le 2026-12-13, encore relues


def make_backup(db_path, box, out_dir):
    """Écrit out_dir/cloche-AAAAMMJJ-HHMMSS.sqlite.enc et renvoie son chemin."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d-%H%M%S")
    tmp = out_dir / f".snapshot-{stamp}.sqlite"
    try:
        src = sqlite3.connect(db_path)
        dst = sqlite3.connect(tmp)
        try:
            src.backup(dst)  # copie cohérente, même pendant une synchro
        finally:
            dst.close()
            src.close()
        blob = MAGIC + box.seal(tmp.read_bytes(), CONTEXT)
    finally:
        tmp.unlink(missing_ok=True)
    target = out_dir / f"cloche-{stamp}.sqlite.enc"
    part = target.with_suffix(".part")
    part.write_bytes(blob)
    part.replace(target)
    return target


def decrypt_backup(src, box, dest):
    """Déchiffre une sauvegarde vers dest (une base SQLite normale)."""
    blob = Path(src).read_bytes()
    head = next((m for m in (MAGIC, OLD_MAGIC) if blob.startswith(m)), None)
    if not head:
        raise ValueError("ce fichier n'est pas une sauvegarde Cloche")
    data = box.open(blob[len(head):], CONTEXT)  # échoue si la clé n'est pas la bonne
    dest = Path(dest)
    if dest.exists():
        raise FileExistsError(f"{dest} existe déjà")
    dest.write_bytes(data)
    c = sqlite3.connect(dest)
    try:
        ok = c.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    finally:
        c.close()
    if not ok:
        raise ValueError("sauvegarde abîmée")
    return dest
