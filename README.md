# Pronote Calendar Sync Cloud — 0.2.0-dev

Réécriture indépendante du service self-hosted. Ce premier socle est une **démo locale**, pas un SaaS déployable avec de vrais comptes. Aucune notification, aucun ntfy, aucun Web Push.

## Démarrer

Python 3.11+. Installer les dépendances, notamment tzdata sous Windows. Depuis ce dossier :

```sh
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
python -m backend.demo
```

Ouvrir http://127.0.0.1:8080. Les données sont fictives. L'export iCal démo n'est pas un abonnement public. Le serveur écoute uniquement en local. Aucun secret à configurer.

## Architecture

- `backend/domain.py` : règles pures de fenêtre civile, horaires, événements et iCalendar.
- `backend/demo.py` : API et interface de démonstration, à remplacer par l'API cloud.
- `frontend/` : interface HTML/CSS/JS responsive, claire/sombre, inspirée d'Apple. Pas de dépendance npm pour ce socle.
- `supabase/001_draft.sql` : schéma proposé (10 slots uniques, sessions privées, jetons hachés, lecture RLS des snapshots). Non appliqué ni testé en PostgreSQL.
- `tests/` : tests unitaires des règles métier.

## Décisions validées

Bêta sur invitation, 10 utilisateurs, gratuité stricte, Magic Link, aucun système de notification. Fenêtre : lundi de la semaine en cours au lundi suivant les deux semaines (exclus). Europe/Paris. Référence 05h00 chaque jour ; en semaine 07–17h chaque heure et 00/03/06/18/21h ; week-end 10h en plus de 05h. 89 cycles hebdomadaires par utilisateur. Aucun rafraîchissement garanti à une heure précise sur les clients iCal.

## Suite avant toute ouverture

1. Valider un hébergement Python gratuit sans facturation automatique, avec planification fiable et usage autorisé. GitHub Actions n'est pas retenu comme service de production tant que ses conditions d'usage et le déclenchement hors branche principale n'ont pas été résolus. Cloudflare Pages/Workers et Supabase restent des candidats, pas des services configurés.
2. Mettre en place Supabase Auth Magic Link et SMTP gratuit, désactiver les inscriptions ouvertes ; invitation et attribution transactionnelle d'un slot côté serveur. Vérifier JWT (signature, issuer, audience, expiration) et appartenance bêta sur chaque requête.
3. Ajouter un adaptateur Pronotepy isolé, tester le renouvellement des sessions, valider strictement les destinations QR contre SSRF (y compris redirections et DNS), chiffrer les sessions avec AEAD et clé hors base. Aucun mot de passe EduConnect conservé. Ne jamais journaliser QR, PIN ou jetons.
4. Ajouter une file durable de travaux, verrou par compte, jitter, quotas et délais de reprise ; publier uniquement un snapshot complet en transaction ; préserver le dernier succès en cas de panne. UID stables lors de modifications à valider sur de vrais cours.
5. API privée, jetons iCal aléatoires révocables stockés hachés, cache privé, suppression complète du compte et sauvegardes. Éviter les secrets dans les logs HTTP/CDN. Tester l'isolation inter-utilisateur et les politiques SQL.
6. Remplacer la démo par le tableau de bord authentifié (React si utile), statistiques uniquement, activité et paramètres, administration des invitations. Vérifier les obligations de protection des données des élèves et les conditions Pronote avant la bêta.

## Import Git

Utiliser une copie de travail séparée de celle du serveur personnel. Voir `IMPORT.md`. Le dépôt main doit rester intact. Ne pas importer les sessions, bases ou secrets locaux.

## Interface 0.2.0

Accueil, Activité et Réglages. `/api/demo` ne renvoie que des statistiques, sans événements. `/demo.ics` reste un export fictif. La prochaine échéance est théorique ; aucun ordonnanceur ni compte réel ne fonctionne dans cette démo.
