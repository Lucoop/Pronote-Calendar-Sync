# Cloche — 0.4.0-dev (branche `develop/cloud`)

**Cloche — edt dans ton calendrier** (anciennement SyncP ; le code, le dossier `syncp/` et les noms techniques gardent l'ancien nom). En ligne sur https://cloche.todomika.fr.

Ton emploi du temps Pronote en abonnement calendrier, pour plusieurs élèves. Pensé pour l'iPhone, le lien marche aussi dans Google Agenda et les autres agendas.
Tout tourne sur un ordinateur de la maison ; aucun service payant.

## Comment ça marche

1. L'élève ouvre le site, prend en photo le QR code « application mobile » de Pronote et tape son code à 4 chiffres.
2. Le serveur se connecte à Pronote avec ce QR code. **Aucun mot de passe n'est demandé ni stocké** : seul le jeton de reconnexion renvoyé par Pronote est gardé, chiffré.
3. Le site affiche un lien iCal personnel (`webcal://…/ical/<jeton>.ics`). Sur iPhone : « S'abonner ».
   Sur la page Profil, l'élève règle l'affichage (cours annulés gardés ou non, étiquettes des cours spéciaux, majuscules, salle dans le titre, alertes) avec un aperçu d'une journée ; le fichier `.ics` suit ces réglages.
4. Le serveur récupère l'emploi du temps 89 fois par semaine (semaine courante + suivante) et met le calendrier à jour. iOS vient le relire quand il le décide.

Le compte Pronote sert de connexion au site : pas d'email, pas de Supabase.

## Lancer en local (Windows, mode démo)

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
$env:DEMO = '1'; .venv\Scripts\python -m syncp serve
```

Ouvrir http://localhost:8080. En démo : « Je ne peux pas prendre de photo », écrire `{}`, code `0000`.
`python -m syncp once` lance une synchro tout de suite (les cours de démo changent un peu à chaque fois).

Tests : `.venv\Scripts\python -m unittest discover -s tests -t .`

## Installation sur le serveur (Docker)

```sh
cp .env.example .env          # puis remplir PUBLIC_URL et TUNNEL_TOKEN
mkdir -p data && chmod 700 data
docker compose --profile tunnel up -d --build
docker compose logs --tail=30 syncp
```

- `data/syncp.sqlite` : comptes, cours, logs. `data/secret.key` : clé de chiffrement. **Sauvegarder les deux, séparément** : sans la clé, les jetons Pronote sont illisibles (il suffit alors que chacun se reconnecte).
- Le site n'écoute que sur `127.0.0.1:8080`. L'accès depuis internet passe par Cloudflare Tunnel (service `cloudflared`), sans ouvrir de port sur la box.
- Dans Cloudflare Zero Trust > Networks > Tunnels : créer un tunnel, copier son jeton dans `.env`, puis ajouter l'adresse publique `cloche.todomika.fr` → `http://syncp:8080` (et garder `syncp.todomika.fr`, l'ancienne adresse, pour les liens déjà abonnés : `OLD_HOSTS` dans `.env`). **Ne pas** ajouter de règle Cloudflare Access (chaque connexion Access compte dans la limite gratuite de 50).

## Branches et mise à jour automatique

- **`develop/cloud`** = la version en ligne. Le serveur la suit tout seul.
- **`dev`** = la branche de travail. On la fusionne dans `develop/cloud` quand une version est prête.

Installation, une fois sur le serveur (dans le dossier du projet) :

```sh
bash deploy/install.sh
```

Toutes les 5 minutes, `deploy/update.sh` regarde si `develop/cloud` a de nouveaux commits sur GitHub, ou si la version en ligne (`data/.deployed`) n'est pas celle du dossier (après un `git pull` à la main). Si oui : `git merge --ff-only`, reconstruction des conteneurs, puis vérification que le site répond. Si le site ne répond pas dans la minute, retour automatique à la dernière version qui marchait ; la version en échec n'est pas réessayée tant qu'un nouveau commit n'arrive pas. `data/` et `.env` ne sont jamais touchés. Un historique réécrit (push forcé) est refusé.

```sh
journalctl -u syncp-update -n 30          # dernières mises à jour
sudo systemctl start syncp-update         # vérifier tout de suite
sudo systemctl disable --now syncp-update.timer   # couper la mise à jour automatique
```

Commandes utiles :

```sh
docker compose exec syncp python -m syncp users                 # liste des comptes
docker compose exec syncp python -m syncp once                  # synchro de tout le monde
docker compose exec syncp python -m syncp once --user 3 --allow-empty   # semaine réellement vide
```

## Sauvegardes

Chaque nuit à 4 h 15 (`syncp-backup.timer`, installé par `deploy/install.sh`), `deploy/backup.sh` :

1. fait une copie cohérente de la base, **chiffrée** avec `data/secret.key` (`python -m syncp backup`) ;
2. la copie dans `BACKUP_DIR` (autre disque) et y garde 30 jours ;
3. si `SUPABASE_URL` et `SUPABASE_SECRET_KEY` sont remplis, l'envoie dans le bucket privé `SUPABASE_BUCKET` : 7 fichiers tournants `syncp-Mon.sqlite.enc` … `syncp-Sun.sqlite.enc`.

Les sauvegardes sont illisibles sans `data/secret.key`, qui n'est **jamais** copiée par le script. Il faut la garder une fois pour toutes à part (gestionnaire de mots de passe) : `base64 data/secret.key`.

```sh
sudo systemctl start syncp-backup                 # sauvegarder tout de suite
sudo journalctl -u syncp-backup -n 20             # résultat
```

Restaurer :

```sh
docker compose stop syncp
docker compose run --rm syncp python -m syncp decrypt-backup /data/backups/FICHIER.sqlite.enc /data/restored.sqlite
# vérifier, puis remplacer data/syncp.sqlite par data/restored.sqlite (supprimer aussi syncp.sqlite-wal et -shm)
docker compose start syncp
```

## Variables

| Variable | Rôle | Défaut |
| --- | --- | --- |
| `PUBLIC_URL` | adresse publique (sert aux liens iCal et à la protection des formulaires) | `http://localhost:8080` |
| `DATA_DIR` | dossier des données | `data` |
| `HOST` / `PORT` | écoute | `127.0.0.1` / `8080` |
| `TRUST_PROXY` | `1` derrière Cloudflare (lit l'IP réelle) | `0` |
| `PRONOTE_HOSTS` | domaines Pronote autorisés, séparés par des virgules | `index-education.net` |
| `DEMO` | `1` = faux Pronote, base `demo.sqlite` séparée | `0` |

## Sécurité

- Jetons Pronote et liens iCal chiffrés (AES-256-GCM), clé dans un fichier à part.
- Lien iCal = 256 bits aléatoires ; on peut le régénérer depuis Profil (l'ancien cesse de marcher).
- Le serveur ne contacte que des serveurs Pronote publics (`PRONOTE_HOSTS`, https, adresses IP publiques) : un QR code piégé ne peut pas lui faire visiter le réseau de la maison.
- Session du site : cookie HttpOnly, SameSite=Lax, Secure en https, 30 jours. Formulaires refusés si l'Origin n'est pas `PUBLIC_URL`.
- Connexion limitée à 10 essais / 15 min par adresse (60 au total).
- Les adresses demandées ne sont jamais journalisées (elles contiennent les liens secrets).
- « Supprimer mon compte » efface tout (compte, cours, logs, sessions).
- Si Pronote échoue, les cours précédents sont conservés ; une semaine qui revient entièrement vide est bloquée par prudence.

## Limites connues

- Comptes avec double authentification Pronote : pas encore pris en charge.
- Seuls les serveurs `*.index-education.net` sont autorisés par défaut (ajouter un domaine dans `PRONOTE_HOSTS` si un établissement héberge Pronote ailleurs).
- Pas de notifications.
- Si l'ordinateur ou internet est coupé, les calendriers ne se mettent plus à jour (les iPhone gardent la dernière version).

## Structure

| Chemin | Rôle |
| --- | --- |
| `syncp/engine.py` | fenêtre de 2 semaines, planning, rapprochement des cours, détection des modifications |
| `syncp/pronote.py` | connexion Pronote (QR + PIN), lecture des cours, lecture du QR sur une photo, mode démo |
| `syncp/sync.py` | synchronisation par utilisateur et planification |
| `syncp/db.py` | base SQLite |
| `syncp/secrets_box.py` | chiffrement |
| `syncp/ical.py` | fichier .ics |
| `syncp/server.py` | site, API, calendriers |
| `web/` | le site Cloche |
| `tests/` | tests |

La version mono-utilisateur précédente (Pronote-iCal 0.2.0, ntfy, Scriptable) reste sur la branche `main`.
