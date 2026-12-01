# Pronote Calendar Sync — version auto-hébergée

Retrouve automatiquement ton emploi du temps Pronote dans ton application de calendrier, sans ouvrir Pronote.

Le serveur récupère les cours, les conserve dans SQLite et publie un calendrier iCalendar (.ics) privé. Les cours ajoutés, déplacés ou annulés sont pris en compte lors des actualisations. Aucune application iPhone spécifique n'est nécessaire.

## Comment ça marche ?

```text
Pronote → Docker / Python → SQLite → iCalendar → Tailscale → Calendrier
                                   └→ ntfy (facultatif)
```

- iPhone, iPad, Mac : Calendrier Apple.
- Android : application compatible avec les abonnements ICS, par exemple ICSx⁵.
- Windows / Linux : client compatible, par exemple Thunderbird.
- Scriptable et Raccourcis restent disponibles comme mode avancé facultatif.

Un abonnement est en lecture seule : les changements de Pronote sont appliqués automatiquement, mais tu ne peux pas éditer les cours à la main. Le client choisit la fréquence de téléchargement. La synchronisation du serveur et celle du téléphone sont deux opérations distinctes.

## 1. Installer le serveur

Prérequis : Linux, Docker avec Compose v2, Git, et Tailscale sur le serveur et les appareils clients. Sur Debian, installe Docker selon sa [documentation officielle](https://docs.docker.com/engine/install/debian/). Sur Arch, les paquets sont `docker` et `docker-compose`. Démarre Docker avec `sudo systemctl enable --now docker`. Utilise un compte autorisé à accéder à Docker (le groupe docker donne des privilèges équivalents à root).

```bash
git clone https://github.com/Lucoop/Pronote-Calendar-Sync.git pronote-calendar-sync
cd pronote-calendar-sync
umask 077
mkdir -p data
chmod 700 data
printf 'HOST_UID=%s\nHOST_GID=%s\nDEMO=0\nNTFY_ENABLED=0\n' "$(id -u)" "$(id -g)" > .env
chmod 600 .env
docker compose build
docker compose run --rm pronote-ical python -m src.main init
```

Ces commandes concernent une **nouvelle installation**. Pour une installation existante, conserve absolument `.env` et `data/`.

### Compatibilité Pronotepy

La version PyPI 2.15.7 est la valeur par défaut historique. Elle a échoué sur un établissement lors des tests de décembre 2026 ; une révision GitHub a fonctionné sur le serveur personnel. Le SHA exact testé n'est pas connu dans ce dépôt. Si tu as déjà une image fonctionnelle ou un Dockerfile personnalisé, conserve-les jusqu'à avoir renseigné le SHA validé.

Pour construire avec une révision GitHub que tu as testée, ajoute dans `.env` :

```dotenv
PRONOTEPY_COMMIT=REMPLACER_PAR_LE_SHA_COMPLET_DE_40_CARACTERES
```

Puis lance `docker compose build`. Sans cette variable, la version PyPI historique est utilisée. Ne sélectionne pas une branche mouvante en production.

## 2. Connecter Pronote

1. Dans ton espace Pronote habituel, génère le QR code de configuration de l'application mobile et choisis son PIN.
2. Décode le QR **localement**, par exemple avec `zbarimg --raw qr.png` (paquet zbar sur Linux). Le résultat doit être un objet JSON. Ne téléverse jamais le QR sur un site externe et ne le partage pas.
3. Lance :

```bash
docker compose run --rm pronote-ical python -m src.main login
```

Colle le JSON et le PIN aux invites masquées. Utilise un QR neuf en cas d'échec. Supprime ensuite la capture. La session est sauvegardée dans `data/session.json` et renouvelée automatiquement ; aucun mot de passe EduConnect n'est stocké.

```bash
docker compose run --rm pronote-ical python -m src.main once
docker compose up -d
docker compose logs --tail=30 pronote-ical
```

Attends un résultat « Synchronisation OK ». Si Pronote interdit le QR mobile ou exige un PIN de sécurité supplémentaire, ce parcours n'est pas pris en charge.

## 3. Rendre le calendrier accessible en privé

Tailscale doit être connecté sur le serveur et sur le client. Active MagicDNS et HTTPS dans l'administration Tailscale si nécessaire.

```bash
sudo tailscale serve --bg --https=8443 http://127.0.0.1:8787
sudo tailscale serve status
cat data/calendar-token
```

Le port 8443 est un exemple : s'il est déjà utilisé, choisis un autre port HTTPS pris en charge. Recopie **l'adresse et le port exacts** de Serve.

Ton URL d'abonnement est :

```text
https://TON-SERVEUR.TON-TAILNET.ts.net:8443/calendar/TON-JETON/pronote.ics
```

Remplace les valeurs par les tiennes. Le jeton de 64 caractères est un secret : ne partage pas cette URL. Le port Docker 8787 reste lié à localhost. Ne configure pas Tailscale Funnel et n'ouvre pas le port Docker sur Internet. Limite l'accès au tailnet aux appareils autorisés.

## 4. Ajouter le calendrier

### iPhone / iPad

1. Active Tailscale.
2. Ouvre Calendrier → Calendriers → Ajouter un calendrier → Ajouter un calendrier avec abonnement.
3. Colle l'URL HTTPS complète et valide l'abonnement.
4. Si un emplacement local est proposé, utilise-le de préférence. Un service iCloud distant ne peut pas nécessairement atteindre une URL privée Tailscale.

### Android

Active Tailscale, installe un client d'abonnements ICS (par exemple [ICSx⁵](https://icsx5.bitfire.at/)), ajoute l'URL et autorise l'accès au calendrier. Choisis ensuite ce calendrier dans ton application habituelle. Les menus et fréquences dépendent du client.

### Ordinateur

Connecte Tailscale et ajoute un calendrier réseau par URL dans un client compatible, par exemple Thunderbird ou Calendrier sur Mac. Ne fais pas une simple importation de fichier : elle ne suivrait pas les mises à jour.

### Vérifier

Sur le serveur :

```bash
docker compose logs -f pronote-ical
```

Lorsqu'un client récupère le calendrier, le journal affiche `HTTP route=pronote.ics statut=200` (ou 304 si inchangé). Sans jeton, l'API renvoie volontairement 404. L'iPhone ou Android doit pouvoir atteindre le tailnet lors des actualisations ; le dernier cache du client peut rester visible hors connexion. La fréquence de rafraîchissement et la conservation hors connexion dépendent du client.

### Migrer depuis Scriptable

Désactive les automatisations Raccourcis et masque l'ancien calendrier « Pronote privé » pour éviter les doublons. Teste le nouvel abonnement avant de supprimer l'ancien calendrier. Le serveur, les données et le jeton ne changent pas. Le mode [Scriptable historique](shortcuts/INSTALLATION.md) reste disponible si tu veux une actualisation contrôlée manuellement.

## 5. Notifications (facultatif)

Les notifications ntfy signalent une modification importante ou une erreur, sans envoyer les détails des cours.

- Installe ntfy et abonne-toi sur `https://ntfy.sh` au sujet affiché par `cat data/ntfy-topic`.
- Mets `NTFY_ENABLED=1` dans `.env`, puis lance `docker compose up -d`.
- Pour un sujet réservé, place le jeton d'accès dans `data/ntfy-token` (mode 600).

Un sujet gratuit non réservé est un secret difficile à deviner, pas un contrôle d'accès. Le cache distant est désactivé ; une notification manquée peut ne pas être récupérable. Les notifications en attente sont conservées dans SQLite et réessayées. Une livraison peut être dupliquée en cas de perte de réponse réseau. Les notifications ne déclenchent pas une actualisation iCal immédiate.

Test sans jeton d'accès :

```bash
curl -sS -o /dev/null -w 'HTTP %{http_code}\n' -H 'Title: Test calendrier' -H 'Cache: no' -d 'Notification de test' "https://ntfy.sh/$(cat data/ntfy-topic)"
```

## 6. Maintenance

Toutes les commandes suivantes s'exécutent depuis le dossier du projet.

| Action | Commande |
| --- | --- |
| Démarrer | `docker compose up -d` |
| Arrêter | `docker compose stop` |
| Redémarrer | `docker compose restart` |
| État | `docker compose exec pronote-ical python -m src.main status` |
| Synchronisation immédiate | `docker compose exec pronote-ical python -m src.main once` |
| Journaux | `docker compose logs -f pronote-ical` |

### Reconnecter Pronote

```bash
docker compose stop pronote-ical
docker compose run --rm pronote-ical python -m src.main login
docker compose run --rm pronote-ical python -m src.main once
docker compose up -d
```

Génère un nouveau QR et saisis le JSON et le PIN pendant login. Une reconnexion réussie remplace la session ; ne supprime pas l'ancienne à l'avance.

### Dépannage

| Symptôme | Vérification |
| --- | --- |
| Docker permission denied | Utilise un compte autorisé ou sudo. |
| Serveur introuvable | Vérifie Tailscale, MagicDNS et le domaine exact. |
| Connexion refusée | Vérifie le port HTTPS et `sudo tailscale serve status`. |
| 404 avec URL complète | Vérifie le jeton, le port et la route. |
| 503 | Lance une synchronisation réussie avant de t'abonner. |
| Cours non actualisés | Vérifie `status`, puis le rafraîchissement du client. |
| Authentification échouée | QR neuf, PIN correspondant, révision Pronotepy compatible. |
| ntfy HTTP 400/401/403/429 | Vérifie le code HTTP, l'autorisation ou les limites du service. |

Si une semaine réellement vide est bloquée, confirme dans Pronote puis lance `docker compose exec pronote-ical python -m src.main once --allow-empty`. Ne l'utilise pas systématiquement.

### Sauvegarde et mise à jour

Arrête le conteneur avant de sauvegarder `data/` et `.env` dans un emplacement chiffré. Conserve la révision Pronotepy validée. Pour mettre à jour le code, vérifie d'abord `git status` et sauvegarde tes modifications locales, notamment le Dockerfile, avant `git pull --ff-only` et `docker compose up -d --build`. Ne supprime pas `data/`. Si le jeton calendrier fuit, régénère-le avec `openssl rand -hex 32 > data/calendar-token`, redémarre et remplace l'abonnement. Même principe pour le sujet ntfy.

## 7. Fonctionnement technique

- Fenêtre : semaine civile courante et suivante, en Europe/Paris.
- 89 synchronisations prévues par semaine : lundi–vendredi 00h, 03h, 05h, 06h, chaque heure de 07h à 17h, 18h et 21h ; week-end 05h et 10h. Synchronisation également au démarrage.
- Les deux semaines sont récupérées avant la transaction SQLite. En cas d'échec, le dernier cache valide est conservé. Le flux ICS continue à servir ce cache, même s'il est ancien ; consulte l'état serveur pour connaître sa fraîcheur.
- Les cours annulés sont retirés du flux. Les identifiants sont conservés quand la correspondance est non ambiguë ; certains déplacements peuvent être traités comme suppression et ajout.
- Notifications : priorité 4 pour changement important aujourd'hui avant la fin du cours ; 3 pour changement de salle aujourd'hui ou changement important demain. Les modifications de professeur seules sont silencieuses.
- API existante : `/api/status`, `/api/snapshot`, `/api/baseline`, `/pronote.ics` ; authentification Bearer ou préfixe `/calendar/JETON/`. Les routes JSON restent disponibles pour le diagnostic et Scriptable.

```text
src/
  main.py       Démarrage, planification, commandes
  provider.py   Authentification et récupération Pronote
  core.py       SQLite, comparaison et notifications en attente
  calendar.py   Génération iCalendar
  server.py     API HTTP privée
  notify.py     Publication ntfy
shortcuts/      Client iPhone facultatif
tests/          Tests automatisés
```

## 8. Tests

```bash
python3 -m unittest discover -s tests -v
node --test tests/iphone.test.cjs
```

Les tests sont locaux et utilisent des données fictives. Ils ne valident pas la connexion à un établissement réel, le rafraîchissement iOS/Android ni la livraison réelle ntfy. Une réponse Pronote partiellement tronquée mais non vide peut échapper aux protections.

Mode démo isolé : sur une installation de test initialisée, `DEMO=1 docker compose run --rm pronote-ical python -m src.main once`, puis `DEMO=1 docker compose up -d`. La démo utilise `demo.sqlite` et ne publie pas de notifications. Ne l'abonne pas à ton calendrier réel. Arrête-la avant de revenir au mode réel avec `docker compose up -d`.

La version cloud est développée séparément sur `develop/cloud`.
