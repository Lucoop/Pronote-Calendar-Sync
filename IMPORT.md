# Import sur develop/cloud

Depuis un dossier séparé (jamais le dossier Docker en production) :

```sh
git clone --branch develop/cloud https://github.com/Lucoop/Pronote-Calendar-Sync.git pronote-cloud-dev
cd pronote-cloud-dev
git branch --show-current
```

Vérifier que la branche affichée est `develop/cloud` et que `git status --short` est vide. Pour remplacer l'ancien projet sur cette branche uniquement :

```sh
git rm -r -- .
unzip /chemin/pronote-cloud-foundation.zip -d .
python -m unittest discover -s tests -v
git add -A
git diff --cached --stat
git diff --cached
git commit -m "Initialize independent cloud foundation without notifications"
git push origin develop/cloud
```

L'archive contient les fichiers directement à la racine. `git rm` retire seulement les fichiers suivis de cette copie de travail ; l'historique reste disponible. Ne pas merger vers main. Aucun push forcé.
