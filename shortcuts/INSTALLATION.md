# Installation iPhone (Tailscale + Scriptable + Raccourcis)

## Préparation

1. Installer Tailscale, ntfy et Scriptable depuis l'App Store. Raccourcis et Calendrier sont les applications Apple.
2. Dans Calendrier > Calendriers > Ajouter un calendrier, créer un calendrier modifiable nommé **Pronote privé**. Choisir un compte local « Sur mon iPhone » si disponible. Si seul iCloud est proposé, les cours pourront être stockés/synchronisés chez Apple : c'est un choix de confidentialité distinct. Ils restent consultables hors connexion après synchronisation.
3. Dans Réglages, donner à Scriptable l'accès complet aux calendriers, pas uniquement l'ajout, si iOS propose ce choix.
4. Copier le contenu de `Configuration.js` dans un nouveau script Scriptable nommé `Configuration Pronote`. Exécuter depuis Scriptable. Saisir l'adresse HTTPS Tailscale et le contenu du fichier `data/calendar-token`. Le jeton reste dans le trousseau Keychain, pas dans le code. Le script sélectionne le calendrier par identifiant stable.
5. Copier le contenu de `Synchroniser.js` dans un second script nommé `Synchroniser Pronote`. Activer Tailscale et exécuter ce script depuis Scriptable. Vérifier les cours dans Calendrier. Le script ne modifie que les entrées portant son marqueur PRONOTE-V2, dans le calendrier dédié. Ne pas supprimer le marqueur des notes.

## Raccourci manuel : synchroniser au moment où tu actives le VPN

Dans Raccourcis, créer `Pronote actualiser` avec :

1. Action Tailscale **Connecter** (Set connection / Connect, selon la langue). Si tu as déjà activé le VPN manuellement, cette action est facultative.
2. Action **Attendre** 3 secondes.
3. Action Scriptable **Run Script / Exécuter le script**, choisir `Synchroniser Pronote`, désactiver l'ouverture de l'application si l'action propose ce réglage.
4. Facultatif : afficher le résultat du script (OK ou Échec).

Ajouter ce raccourci à l'écran d'accueil ou au Centre de contrôle. Quand ntfy signale un changement, lancer le raccourci. Il récupère la version la plus récente, même après plusieurs modifications. Ce raccourci ne désactive pas le VPN : il respecte le cas où tu voulais l'activer pour un autre usage.

## Automatisation matinale, 05:05

Créer un deuxième raccourci `Pronote matin` : Connecter Tailscale, Attendre 3 secondes, Exécuter `Synchroniser Pronote`, puis Déconnecter Tailscale **uniquement si tu acceptes qu'il soit coupé après ce raccourci**. Sinon omettre la déconnexion. Il n'existe pas ici de détection fiable et testée de l'état VPN initial. Si une action échoue avant la dernière étape, le VPN peut rester actif : le vérifier manuellement. Le script attrape les erreurs ordinaires et renvoie un texte d'échec pour que la déconnexion puisse se poursuivre.

Dans Raccourcis > Automatisation > Nouvelle automatisation > Heure de la journée, choisir 05:05, chaque jour, exécution immédiate si disponible, et lancer `Pronote matin`. Le serveur tente sa synchronisation à 05:00; 05:05 est une marge proposée, pas une garantie. Si la récupération est encore en cours ou la version en erreur, relancer après le retour de Pronote. Le script consulte toujours la version courante, pas la référence figée, afin de ne pas revenir en arrière.

Tester au préalable à une heure proche, iPhone verrouillé puis déverrouillé. Certaines permissions ou restrictions iOS exigent une interaction. Ne pas considérer la synchronisation matinale comme garantie avant ce test.

## Vérification

- Désactiver Tailscale : les événements restent visibles dans Calendrier Apple.
- Tester une notification ntfy générique sans VPN.
- Activer Tailscale puis lancer `Pronote actualiser` : le calendrier doit s'actualiser sans doublons.
- Tester un changement réel et une annulation lorsqu'ils se produisent naturellement. Ne pas modifier le compte scolaire pour provoquer un test.
- Si iOS ne permet pas l'automatisation souhaitée, garder le raccourci manuel. L'alternative d'abonnement `.ics` reste possible mais son actualisation est contrôlée par Apple et non garantie immédiatement.

ntfy ne lance pas silencieusement le raccourci à la réception d'une notification. Aucune automatisation « à chaque connexion VPN » n'est fournie, car son déclencheur universel n'est pas garanti sur iOS.
