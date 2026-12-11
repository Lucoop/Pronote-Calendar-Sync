"""Exporte la page explicative pour todomika.fr/projects/syncp/.

La page est écrite une seule fois, dans web/projet.html. Ce script en fait
une copie autonome (page + CSS + JS + icônes) dont les liens pointent vers le site
SyncP en ligne, prête à être envoyée par FTP sur l'hébergement OVH :

    python deploy/export-projet.py            -> dist/projects/syncp/
    puis copier le dossier dist/projects/ à la racine du site (www/)
"""

import pathlib
import shutil

ROOT = pathlib.Path(__file__).resolve().parent.parent
WEB = ROOT / "web"
OUT = ROOT / "dist" / "projects" / "syncp"
APP = "https://syncp.todomika.fr"

# Liens relatifs au site SyncP -> adresses absolues.
LINKS = {
    'href="/#connexion"': f'href="{APP}/#connexion"',
    'href="/"': f'href="{APP}/"',
}


def main():
    html = (WEB / "projet.html").read_text(encoding="utf-8")
    for old, new in LINKS.items():
        if old not in html:
            raise SystemExit(f"Lien introuvable dans projet.html : {old}")
        html = html.replace(old, new)

    if OUT.exists():
        shutil.rmtree(OUT)
    (OUT / "js").mkdir(parents=True)
    (OUT / "index.html").write_text(html, encoding="utf-8")
    for f in ("styles.css", "js/pixel-reveal.js", "js/pixel-blast.js",
              "js/background.js", "js/projet.js",
              "favicon.ico", "favicon.svg", "apple-touch-icon.png"):
        shutil.copy(WEB / f, OUT / f)
    print(f"Page exportée dans {OUT}")


if __name__ == "__main__":
    main()
