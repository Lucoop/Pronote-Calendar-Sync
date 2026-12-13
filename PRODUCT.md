# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users
Élèves (collège, lycée) qui utilisent Pronote, surtout sur iPhone. Ils viennent une fois pour se connecter et ajouter le calendrier, puis reviennent rarement : vérifier qu'une synchronisation a marché, voir un changement de cours, se reconnecter quand Pronote le demande.

## Product Purpose
Cloche (« edt dans ton calendrier ») donne à chaque élève un lien de calendrier (iCal/webcal) à ajouter en abonnement sur iOS : l'emploi du temps Pronote apparaît dans l'app Calendrier et se met à jour tout seul. Le but est que ce processus soit le plus simple et le plus rapide possible. Réussite : l'élève est abonné en une ou deux minutes et n'a plus besoin de revenir.

## Positioning
Pas d'app à installer, pas de mot de passe : connexion par le QR code de Pronote + code à 4 chiffres, puis un seul bouton « Ajouter à mon calendrier » (le lien marche aussi dans Google Agenda et les autres agendas, mais l'iPhone reste la cible). Les changements (cours annulé, salle, remplaçant) se répercutent dans le calendrier natif.

## Operating Context
- Connexion : sur un ordinateur, Pronote affiche un QR code ; l'élève le prend en photo, en capture ou le colle, et tape son code.
- Abonnement : lien `webcal://` ouvert sur iPhone. La fréquence de rafraîchissement est décidée par iOS, pas par Cloche.
- Synchronisation côté serveur : 89 passages par semaine (Europe/Paris), fenêtre : tout le mois en cours en semaines entières, et au moins la semaine courante + la suivante.

## Capabilities and Constraints
- Site : HTML/CSS/JS natifs, aucun framework, une seule page (`#accueil`, `#profil`, `#logs`, `#connexion`) + page `projet.html`. Servi par le serveur Python avec une CSP stricte (`default-src 'self'`, pas de script inline, pas de police externe).
- Pages : Accueil (dernière synchro + dernière modification de cours, rien d'autre), Profil (élève connecté, calendrier, affichage du calendrier avec aperçu en direct, fuseau horaire, compte), Logs (historique par jour), Connexion.
- Navigation : barre d'icônes flottante verticale à droite sur ordinateur ; sur mobile, logo et menu-pilule flottent en haut, sans barre (le logo se cache en descendant) ; ordre Accueil / Profil / Logs ; infobulles.
- Footer : Cloche (→ page projet) · todomika.fr · GitHub.
- Interface en français uniquement.

## Brand Commitments
- Nom : Cloche, slogan « edt dans ton calendrier ».
- Thème sombre uniquement, palette actuelle conservée : fond `#0B0E13`, surfaces `#111823`, bordures `#293548`, texte `#F1F4FA`, texte secondaire `#8995A8`, accent lavande `#A5A4FF`, succès `#4ADE80`, erreur `#FB7185` (confirmé le 2026-12-10).
- Animation d'apparition en pixels lumineux : gardée, mais plus discrète (confirmé le 2026-12-10).
- Ton : tutoiement, phrases courtes et concrètes.

## Evidence on Hand
Aucun témoignage, chiffre d'utilisation ni logo d'établissement : ne pas en inventer. Le dépôt est public sur GitHub (Lucoop/Pronote-Calendar-Sync).

## Product Principles
- Le plus court chemin vers « abonné » : chaque écran sert une seule action.
- Dire la vérité sur ce que Cloche contrôle (la synchro) et ne contrôle pas (le rafraîchissement d'iOS).
- Rien de décoratif sur l'accueil : deux informations, lisibles d'un coup d'œil.
- Données minimales, expliquées simplement.

## Accessibility & Inclusion
Contraste suffisant, focus clavier visible, `aria-label` sur les icônes, ne jamais signaler un état par la couleur seule, cibles tactiles confortables sur iPhone.
