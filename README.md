# Pronote Calendar Sync Cloud — 0.3.1-dev

Version locale de développement avec Supabase réel pour l'authentification et les statistiques. Pas encore un service de production. Aucun compte Pronote connecté, aucun iCal individuel réel, aucune notification. Interface de configuration uniquement.

## Windows (PowerShell)

Depuis le dépôt sur `develop/cloud`, installer `py -3.12 -m pip install -r requirements.txt` et exécuter `py -3.12 -m unittest discover -s tests -v`. Le mode fictif reste accessible avec `py -3.12 -m backend.demo`. Arrêter celui-ci avant de démarrer le mode authentifié.

## Supabase : installation initiale

1. Utiliser un projet de développement gratuit neuf. Si `001_draft.sql` a été exécuté auparavant, ne pas appliquer cette migration avant audit : l'ancien `public.cloud_snapshots` pouvait exposer des événements à leur propriétaire. Ne pas supprimer de tables existantes à l'aveugle.
2. Dans SQL Editor, exécuter **supabase/migrations/001_cloud_auth.sql** une seule fois. Cette migration transactionnelle crée les tables, les politiques RLS et les privilèges. Le fichier `supabase/001_draft.sql` est obsolète.
3. Sur un projet jetable dont les slots sont libres, exécuter `supabase/tests/isolation.sql` en entier, avec le rôle postgres. Le script utilise trois utilisateurs fictifs, vérifie les lectures A/B, les refus d'écriture et les limites de slots, puis annule la transaction. En cas d'erreur, vérifier la cause et faire `ROLLBACK;`. Ne pas le lancer sur une base remplie. Ce script n'a pas été exécuté par le développeur dans PostgreSQL.
4. Authentication : désactiver les inscriptions ouvertes et anonymes, activer Email. Site URL `http://127.0.0.1:8080`, ajouter cette même adresse avec `/` aux redirect URLs. Dans Authentication > Email Templates, configurer Magic Link et Invite User avec les modèles ci-dessous. Désactiver le tracking de clics du SMTP lorsqu'il sera configuré.

Magic Link :
```html
<h2>Connexion Pronote Sync</h2>
<p><a href="{{ .SiteURL }}/#token_hash={{ .TokenHash }}&amp;type=email">Se connecter</a></p>
```
Invite User :
```html
<h2>Invitation Pronote Sync</h2>
<p><a href="{{ .SiteURL }}/#token_hash={{ .TokenHash }}&amp;type=invite">Accepter l'invitation</a></p>
```
Le fragment n'est pas envoyé au serveur HTTP; le navigateur le retire de l'adresse et exige une confirmation avant de transmettre le jeton à l'API locale. Ne pas utiliser l'ancien email d'invitation après changement du modèle; demander un nouveau Magic Link ou une nouvelle invitation selon l'état du compte. Ouvrir le lien sur le même PC (127.0.0.1 désigne l'appareil courant).

5. Dans Authentication > Users, créer/inviter le compte test. Copier son UUID (pas son JWT). L'administrateur lui attribue explicitement un slot via SQL Editor :
```sql
insert into public.cloud_members(user_id, slot)
values ('UUID-DE-L-UTILISATEUR', 1);
```
Remplacer le texte par le vrai UUID. Un compte Auth sans slot ne peut pas accéder au dashboard. Slots uniques 1–10 ; aucun utilisateur ne peut s'en attribuer lui-même. Ne pas confondre membres de l'organisation Supabase et utilisateurs de l'application. Le SMTP intégré est limité aux adresses de l'équipe Supabase ; SMTP externe nécessaire pour de vrais bêta-testeurs.

## Démarrer l'application authentifiée

```powershell
$env:SUPABASE_URL = 'https://VOTRE-PROJET.supabase.co'
$env:SUPABASE_PUBLISHABLE_KEY = 'sb_publishable_VOTRE_CLE'
py -3.12 -m backend.app
```
Ouvrir http://127.0.0.1:8080 (pas localhost). Entrer l'email invité, ouvrir le lien dans le navigateur sur le PC et cliquer Me connecter. Le tableau de bord authentifié affiche initialement 0 cours, connexion inactive, aucun historique. Le serveur ne réclame jamais de clé secrète/service_role. Les variables PowerShell ne persistent que dans la session courante. Pour se déconnecter, Réglages > Se déconnecter de ce navigateur. La session locale expire au plus tard après une heure (pas de refresh token conservé). La déconnexion efface le cookie local, pas les autres sessions ni les JWT déjà émis. Un nouveau Magic Link est nécessaire ensuite.

## Administration et données

Pour retirer l'accès, supprimer la ligne `public.cloud_members` correspondante (cascade vers données applicatives) puis supprimer l'utilisateur dans Authentication > Users si demandé. Cette opération est manuelle pour cette version. Ne jamais donner de droits d'écriture aux utilisateurs. Les données détaillées et sessions futures sont dans `sync_private`, non exposé ; les statistiques et l'activité seules sont lisibles avec RLS. Les tables privées ne stockent actuellement aucune donnée réelle. Le chiffrement des sessions sera réalisé dans la version moteur, non dans cette migration.

## Architecture et limites

- `backend/auth.py` : Auth REST et PostgREST via clé publique et JWT utilisateur. Aucun identifiant de compte fourni par le navigateur pour les requêtes de statistiques.
- `backend/app.py` : serveur local uniquement, cookie HttpOnly/SameSite Strict, validation Host/Origin, no-store et rate limit local. Ne pas exposer sur Internet : HTTPS, cookie Secure, renouvellement sécurisé, protection anti-abus distribuée, journalisation et déploiement Worker restent à faire.
- `frontend/` : connexion par Magic Link, Accueil/Activité/Réglages, statistiques uniquement.
- `backend/demo.py`, `demo_frontend/` : démonstration fictive séparée.
- `supabase/migrations/` et `supabase/tests/` : migration initiale et test SQL transactionnel.
- `tests/` : tests unitaires et HTTP avec Supabase simulé. Ils ne prouvent pas la sécurité réelle de la base ni l'envoi d'emails.

Prochaines étapes : valider RLS sur Supabase et Magic Link réel ; choisir un hébergement Python gratuit autorisé ; adapter le flux à HTTPS et Cloudflare ; connecter Pronotepy (validation QR/SSRF, chiffrement AEAD, renouvellement), planifier et publier les calendriers iCal révocables. Bêta fermée tant que ces points et obligations de confidentialité/conditions Pronote ne sont pas validés. Fenêtre de deux semaines civiles et planning 89 cycles/semaine conservés dans le domaine. Aucun système de notification.

## Cloudflare Pages — 0.3.1-dev

The public site is https://pronote-calendar-sync.pages.dev/ (production only). API uses Pages Functions, no Python server necessary for authentication. Keep the existing Python code for local development and the future Pronotepy worker. Do not reapply SQL if already installed.

1. In Pages project > Settings > Variables and Secrets, Production: set `SUPABASE_URL` to `https://woytellblarxuvwfflnf.supabase.co` and `SUPABASE_PUBLISHABLE_KEY` to the project's publishable key. Never use service_role or secret keys. Redeploy after editing variables.
2. Git integration: branch `develop/cloud`, repository root, no build command, output directory `frontend`. Pages automatically bundles the root `functions/` folder. Disable preview deployments for authentication. Set Functions failure mode to fail closed if available. Deploy from the latest commit.
3. In Supabase Authentication > URL Configuration, set Site URL to `https://pronote-calendar-sync.pages.dev` (no trailing slash), add exact redirect `https://pronote-calendar-sync.pages.dev/`. Keep local redirect only for development. Disable public signup and anonymous sign-ins. Keep Email enabled. Use Magic Link and Invite templates above; they use SiteURL and a fragment. A new email is required after changes.
4. Open `/api/health`: expect `{"version":"0.3.1-dev","configured":true}`. `/api/dashboard` without a session must return HTTP 401 JSON, not HTML. Open the home page, request a link for the already authorized email, open it and explicitly confirm. Expect 0 courses and no Pronote connection. Test logout and reload.
5. Run `node --test cloud-tests/auth.test.mjs` with Node.js 22+ (no npm install). Existing local Python tests are separate.

Cloud session: host-only Secure/HttpOnly/SameSite=Strict cookie, maximum one hour; no automatic renewal yet. Logout removes the local cookie only. Auth service checks the JWT and PostgREST RLS on each dashboard request. All POSTs require the exact production Origin; request size capped. Supabase Auth rate limits are relied on for now; add distributed abuse protection before inviting external beta testers, and verify SMTP delivery and RLS end-to-end. No real Pronote data yet. Static headers restrict referrers and external scripts. The production origin and Supabase project URL are deliberately pinned to avoid preview-origin and upstream substitution risks. Update both deliberately if migrating domains or projects. No paid plans required by this code.
