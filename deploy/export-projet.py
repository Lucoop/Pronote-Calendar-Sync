"""Exporte la page explicative pour todomika.fr/projects/cloche/.

La page est écrite une seule fois, dans web/projet.html. Ce script en fait
une copie autonome (page + CSS + JS + icônes) dont les liens pointent vers le site
Cloche en ligne, prête à être envoyée par FTP sur l'hébergement OVH :

    python deploy/export-projet.py            -> dist/projects/cloche/
    puis copier le dossier dist/projects/ à la racine du site (www/)
"""

import pathlib
import shutil
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from cloche.server import versioned  # noqa: E402  (?v= sur les liens JS/CSS)
WEB = ROOT / "web"
OUT = ROOT / "dist" / "projects" / "cloche"
APP = "https://cloche.todomika.fr"

# Liens relatifs au site Cloche -> adresses absolues.
LINKS = {
    'href="/#connexion"': f'href="{APP}/#connexion"',
    'href="/#avis"': f'href="{APP}/#avis"',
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
    shutil.copytree(WEB / "img", OUT / "img")
    html = versioned(html.encode("utf-8"), WEB).decode("utf-8")
    (OUT / "index.html").write_text(html, encoding="utf-8")
    for f in ("styles.css", "ios.css", "js/pixel-reveal.js", "js/pixel-blast.js",
              "js/background.js", "js/iphone.js", "js/ios-data.js", "js/ios-calendar.js",
              "js/ios-notification.js", "js/projet.js",
              "favicon.ico", "favicon.svg", "apple-touch-icon.png"):
        shutil.copy(WEB / f, OUT / f)
    print(f"Page exportée dans {OUT}")


if __name__ == "__main__":
    main()
