# Pronote-iCal 0.2.0 — Tailscale + ntfy + iPhone

Projet neuf, autonome, sans dépendance au ZIP 0.1.0. Serveur Python 3.12, SQLite, Pronotepy 2.15.7, Docker Compose. Client iPhone JavaScript dans Scriptable, piloté par Raccourcis. Le calendrier iCal traditionnel reste disponible en secours. Aucun service cloud ne reçoit les cours.

## Comportement

- À 05:00 chaque jour (week-end compris), récupération et création de la référence du jour. Si le serveur était indisponible, la première synchronisation réussie après 05:00 sert de référence. Au tout premier démarrage, une référence est créée immédiatement.
- Lundi–vendredi : 00:00, 03:00, 05:00, 06:00, 07:00 à 17:00 chaque heure, 18:00 et 21:00. Samedi–dimanche : 05:00 et 10:00. Cela représente 89 cycles prévus/semaine, hors démarrage et déclenchements manuels. Les deux passages supplémentaires le week-end sont un choix pour conserver le principe de référence matinale quotidienne. Fuseau Europe/Paris.
- Uniquement la semaine civile courante et la suivante (lundi inclus à lundi +14 jours exclu). Les données anciennes ne sont pas publiées, ni archivées à long terme dans cette version. Le cache de référence conserve une seule journée.
- Tout changement est intégré au cache courant. Notification générique priorité 4 si ajout, annulation ou horaire modifié aujourd'hui avant la fin du cours; priorité 3 pour salle aujourd'hui ou changement important demain. Professeur seul et modifications plus lointaines silencieux. Les erreurs de synchronisation sont signalées aussi, une seule fois par type jusqu'à récupération réussie.
- L'iPhone conserve ses événements Apple hors ligne. Une reconnexion seule ne déclenche pas nécessairement un rafraîchissement; lancer le raccourci de synchronisation ou son automatisation horaire. Le serveur ne pousse pas de fichier vers l'iPhone.
- Si Pronote échoue, l'ancien cache est conservé. Le client refuse un cache signalé en erreur, périmé de plus de 36 heures ou hors fenêtre. Les deux semaines sont récupérées avant toute transaction. Une semaine précédemment non vide qui revient entièrement vide est bloquée par prudence; confirmer manuellement si c'est réellement une semaine sans cours. Une réponse partiellement tronquée mais non vide ne peut pas toujours être détectée.

## 1. Installation Arch Linux

Si nécessaire installer Docker (`sudo pacman -S docker docker-compose`) et démarrer le service (`sudo systemctl enable --now docker`). Tailscale doit déjà être connecté sur le serveur et l'iPhone. Utiliser un compte autorisé à exécuter Docker (le groupe docker est équivalent à root). Ne pas lancer le projet dans le dossier de l'ancienne version.

```sh
unzip pronote-ical-v2.zip
cd pronote-ical-v2
umask 077
mkdir -p data
chmod 700 data
printf 'HOST_UID=%s\nHOST_GID=%s\nDEMO=0\nNTFY_ENABLED=0\n' "$(id -u)" "$(id -g)" > .env
chmod 600 .env
docker compose build
docker compose run --rm pronote-ical python -m src.main init
```

Le jeton calendrier et le sujet ntfy sont créés aléatoirement dans `data/`. Ne pas partager les fichiers. Le port 8787 est lié à 127.0.0.1 uniquement. Le service tourne sans privilèges, avec 512 Mio RAM et 0,5 CPU. Ne pas utiliser Funnel.

## 2. Démonstration isolée

```sh
DEMO=1 docker compose run --rm pronote-ical python -m src.main once
DEMO=1 docker compose up -d
TOKEN=$(cat data/calendar-token)
curl -fsS -H "Authorization: Bearer $TOKEN" http://127.0.0.1:8787/api/snapshot
curl -fsS "http://127.0.0.1:8787/calendar/$TOKEN/pronote.ics"
```

La démonstration utilise `demo.sqlite`, distincte de `calendar.sqlite`, et ne publie jamais de notifications ntfy. Les cours fictifs ne doivent pas être importés dans ton calendrier réel; utilise un calendrier de test ou efface les événements démo via la première synchronisation réelle réussie. Arrêter la démo : `docker compose down`.

## 3. Connexion réelle Pronote / EduConnect

Connecte-toi au portail habituel dans ton navigateur, puis génère le QR de configuration de l'application mobile Pronote depuis ton compte. Ce QR est distinct de l'export iCal. Si l'établissement désactive aussi le QR, cette version ne dispose pas d'autre mécanisme d'authentification. Aucun contournement de l'authentification ni stockage du mot de passe EduConnect.

Décode le QR **localement** (par exemple avec `zbarimg --raw image.png` sur Arch après installation de zbar). Ne le téléverse pas sur un site de décodage. Le contenu doit être un objet JSON. Garde le PIN choisi lors de la génération du QR. Supprime ensuite la capture du QR et évite de laisser sa valeur dans l'historique du terminal.

```sh
docker compose run --rm pronote-ical python -m src.main login
# Coller le JSON et le PIN aux invites masquées.
docker compose run --rm pronote-ical python -m src.main once
docker compose up -d
docker compose logs --tail=30 pronote-ical
```

`data/session.json` contient un identifiant et un jeton de reconnexion sensibles. Le jeton est renouvelé et enregistré atomiquement. Si une reconnexion est requise, refaire la commande `login` puis `once`. En cas de PIN de sécurité supplémentaire, le parcours n'est pas implémenté dans cette version. Les commandes partagent un verrou de fichier pour empêcher l'utilisation concurrente du jeton.

Si une semaine réellement vide est bloquée par la protection, confirmer dans Pronote puis exécuter `docker compose exec pronote-ical python -m src.main once --allow-empty`. Ne pas utiliser cette option systématiquement.

## 4. HTTPS privé Tailscale

```sh
sudo tailscale serve status
sudo tailscale serve --bg --https=8443 http://127.0.0.1:8787
sudo tailscale serve status
```

Si le port est déjà utilisé, choisir un autre port HTTPS pris en charge. Active HTTPS/MagicDNS dans l'administration Tailscale si demandé. Limite les ACL/grants du tailnet aux appareils autorisés. Utilise le nom HTTPS exact indiqué par `serve status`, par exemple `https://serveur.example.ts.net:8443`. Ce nom peut figurer dans les journaux publics de certificats; ne pas y mettre de données personnelles. Le contenu demeure privé.

Test depuis Safari sur l'iPhone avec Tailscale activé : `https://...:8443/calendar/JETON/pronote.ics` (attention, cette URL contient un secret). Pour le client Scriptable, le jeton passe dans un en-tête Authorization et non dans l'URL. Ne jamais activer Tailscale Funnel pour ce projet.

## 5. ntfy sans VPN

Installe ntfy sur iPhone, puis abonne-toi au sujet donné par `cat data/ntfy-topic`, serveur `https://ntfy.sh`. Il est aléatoire sur 256 bits. Sur ntfy.sh un sujet gratuit non réservé est un secret difficile à deviner, **pas** une ACL; quiconque le connaît peut écouter ou publier. Si tu as un sujet réservé et un jeton d'accès, place le jeton dans `data/ntfy-token` (mode 600). Le projet ne transmet que des messages génériques, jamais les noms des cours, horaires, identifiants, IP ou URL du calendrier. Le fournisseur reçoit les métadonnées de publication. Cache ntfy désactivé; les messages ne sont pas récupérables via l'historique du serveur ntfy, et une notification push manquée peut donc rester manquée.

Active la publication en modifiant `NTFY_ENABLED=1` dans `.env`, puis :

```sh
docker compose up -d --force-recreate
# Notification générique de test, depuis le serveur :
curl -fsS -H 'Title: Test calendrier' -H 'Cache: no' \
  -d 'Notification de test' "https://ntfy.sh/$(cat data/ntfy-topic)"
```

Désactive Tailscale sur l'iPhone et vérifie que le test arrive. Si tu utilises un sujet protégé, ajoute l'autorisation appropriée à curl. Les notifications importantes sont mises en file SQLite et réessayées toutes les 60 secondes si ntfy échoue. Une livraison peut être dupliquée si ntfy reçoit le message mais que la réponse réseau se perd; aucune garantie exactement-une-fois. Après une panne prolongée plusieurs messages peuvent arriver. La réception dépend d'iOS et des réglages de notification.

## 6. iPhone : synchronisation réelle hors connexion

Voir [shortcuts/INSTALLATION.md](shortcuts/INSTALLATION.md). Le client est un script réellement fourni, pas un fichier .shortcut signé. Il faut assembler les trois actions Raccourcis sur l'iPhone. Aucun abonnement iCal n'est nécessaire pour cette méthode; ne pas ajouter simultanément l'abonnement iCal et les événements locaux, sinon affichage en double.

## 7. Exploitation et API

```sh
docker compose exec pronote-ical python -m src.main status
docker compose exec pronote-ical python -m src.main once
docker compose logs -f pronote-ical
docker compose down
```

Toutes les routes nécessitent `Authorization: Bearer <jeton>` ou préfixe `/calendar/<jeton>/`.

| Route | Contenu |
|---|---|
| `/api/snapshot` | Dernier instantané complet, événements actifs, version, fraîcheur, erreur |
| `/api/baseline` | Référence quotidienne, non modifiée par les changements ultérieurs |
| `/api/status` | Version et état de la dernière récupération |
| `/pronote.ics` | iCalendar courant, avec ETag et Last-Modified |

Le client iPhone interroge toujours l'instantané complet, puis compare les UID dans son calendrier pour ne modifier que les événements nécessaires. Un changement ambigu de matière, groupe ou jour peut être traité comme suppression + ajout; la source ne fournit pas ici d'identifiant garanti stable pour chaque cours. Les modifications faites manuellement sur un cours géré sont écrasées au prochain passage. Les événements non marqués ne sont pas touchés.

Pour sauvegarder la base et la session, arrêter le service avant de copier `data/` vers une sauvegarde chiffrée, puis redémarrer. Les journaux n'affichent pas les secrets. Si l'URL fuit, régénérer le fichier `calendar-token` avec `openssl rand -hex 32`, redémarrer et reconfigurer Scriptable. Si le sujet ntfy fuit, régénérer `ntfy-topic`, se réabonner et redémarrer.

## 8. Tests et limites

```sh
python -m unittest discover -s tests -v
node --test tests/iphone.test.cjs
```

Les tests utilisent des données fictives, sans compte scolaire ni publication ntfy réelle. Le moteur serveur n'a besoin que de la bibliothèque standard Python pour les tests. Le client Scriptable est testé sous Node avec des objets simulés. Docker, EduConnect/QR réel, ntfy réel et l'exécution iOS restent à valider sur ton matériel. Les actions Raccourcis peuvent être interrompues par iOS, notamment téléphone verrouillé; aucun déclencheur universel de connexion VPN n'est garanti. Les mises à jour Apple ne sont pas transactionnelles : si une opération échoue après des ajouts, relancer le script; il réconcilie les identifiants. Le serveur n'envoie pas de commande à l'iPhone, et ne peut pas savoir si le calendrier a effectivement été actualisé.

Documentation : https://pronotepy.readthedocs.io/en/stable/api/clients.html ; https://docs.ntfy.sh/publish/ ; https://tailscale.com/docs/features/mac-ios-shortcuts ; https://docs.scriptable.app/calendarevent/ .
