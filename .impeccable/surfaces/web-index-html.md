---
version: 1
slug: "web-index-html"
primary_target: "web/index.html"
related_targets: ["web/projet.html"]
---

Scope: application SyncP (web/index.html : accueil, profil, logs, connexion) et page projet (web/projet.html). Mode : Operate (app), Read/Persuade léger (projet.html).
Audience : élèves sur iPhone ; tâche : s'abonner au calendrier, puis vérifier une synchro ou un changement. Contraintes : sombre, palette confirmée, rail à droite / barre en haut sur mobile, footer, apparition pixels discrète, CSP 'self'.
Historique : la « Grille construite » a été construite puis rejetée par l'utilisateur au premier regard (2026-12-10) ; remplacée par le Tableau des départs, choisi sur images.

## Direction contract
THESIS: les horaires de SyncP se lisent comme le panneau des départs d'une gare : une heure en très grand, puis des lignes en colonnes (heure, cours, état) où chaque changement de cours est un « train » avec son état en capitales. Refuse le tableau de bord de cartes à libellés gris.
OWN-WORLD: fond #0B0E13 uni ; panneaux #111823 arrondis 12 px, filet #293548, lignes séparées par un filet #1b2433 ; heures en chiffres à chasse fixe, lavande #A5A4FF dans la colonne HEURE ; en-têtes de colonnes en petites capitales espacées #8995A8 ; états en capitales grasses colorés (SUPPRIMÉ/ANNULÉ #FB7185, RÉTABLI/AJOUTÉ #4ADE80, SALLE/HORAIRE/PROF lavande) ; police système (SF Pro sur iPhone), graisse 600–700 pour les chiffres.
STORY: l'élève voit d'un coup d'œil l'heure de la dernière synchro et si elle a réussi, puis les derniers changements de cours ; il trouve son lien de calendrier dans Profil et l'ajoute en un geste ; il se connecte en deux étapes numérotées.
FIRST VIEWPORT: accueil iPhone : barre d'icônes en haut ; « 14:00 » en 56–64 px gras à gauche, dessous « Dernière synchronisation, aujourd'hui · ● Réussie » ; puis le panneau « Changements de cours » : en-tête HEURE | COURS | ÉTAT, jusqu'à 3 lignes (heure du cours en lavande, matière + « jeu. 11 · B204 → C110 », état coloré). L'action principale (« Ajouter au calendrier de l'iPhone ») est en tête de Profil.
FORM: IMPECCABLE’S PICK « Tableau des départs », grounded #1 ; seed:d1d601909792d091. Geste signature : les logs et les changements en lignes de tableau de gare, états en capitales ; apparition en cases lavande discrète sur chaque panneau.
FINISH: unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance
