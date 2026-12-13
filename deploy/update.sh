#!/usr/bin/env bash
# Mise à jour automatique de Cloche sur le serveur.
#
# Lancé toutes les 5 minutes par cloche-update.timer (voir deploy/install.sh).
# Si la branche suivie a de nouveaux commits sur GitHub :
#   1. avance la copie locale (fast-forward uniquement, jamais de réécriture),
#   2. reconstruit et relance les conteneurs,
#   3. vérifie que le site répond ; sinon revient à la version précédente
#      (et ne réessaie pas cette version tant qu'un nouveau commit n'arrive pas).
# La version réellement en ligne est notée dans data/.deployed : un « git pull »
# fait à la main est donc quand même mis en ligne.
# Les données (data/) et le fichier .env ne sont jamais touchés.
set -euo pipefail

cd "$(dirname "$0")/.."
BRANCH="${CLOCHE_BRANCH:-develop/cloud}"
COMPOSE=(docker compose --profile tunnel)
STATE=data/.deployed           # dernière version mise en ligne avec succès
FAILED=data/.deploy-failed     # dernière version qui a échoué

exec 9>"/tmp/cloche-update.lock"
flock -n 9 || exit 0   # une mise à jour est déjà en cours

log() { echo "[cloche-update] $*"; }

healthy() {
    for _ in $(seq 1 30); do
        if curl -fsS --max-time 3 http://127.0.0.1:8080/api/info >/dev/null 2>&1; then
            return 0
        fi
        sleep 2
    done
    return 1
}

git fetch --quiet origin "$BRANCH"
current=$(git rev-parse HEAD)
target=$(git rev-parse "origin/$BRANCH")
deployed=$(cat "$STATE" 2>/dev/null || true)

# Rien de nouveau, et ce qui tourne est bien la version locale.
[ "$current" = "$target" ] && [ "$deployed" = "$current" ] && exit 0
# Version déjà essayée et en échec : on attend un nouveau commit.
[ "$(cat "$FAILED" 2>/dev/null || true)" = "$target" ] && exit 0

if [ "$current" != "$target" ]; then
    if ! git merge-base --is-ancestor "$current" "$target"; then
        log "refusé : l'historique de origin/$BRANCH a été réécrit. Mise à jour manuelle nécessaire."
        exit 1
    fi
    git merge --ff-only --quiet "origin/$BRANCH"
fi

# Version à rétablir en cas d'échec : la dernière qui a marché, sinon l'actuelle.
previous="$current"
if [ -n "$deployed" ] && git cat-file -e "$deployed^{commit}" 2>/dev/null; then
    previous="$deployed"
fi

log "mise en ligne ${target:0:7} (avant : ${deployed:0:7})"
if "${COMPOSE[@]}" up -d --build && healthy; then
    echo "$target" > "$STATE"
    rm -f "$FAILED"
    log "OK, version ${target:0:7} en ligne"
    docker image prune -f >/dev/null
    exit 0
fi

echo "$target" > "$FAILED"
log "ÉCHEC : le site ne répond pas, retour à ${previous:0:7} (${target:0:7} ne sera pas réessayée)"
git reset --hard --quiet "$previous"
"${COMPOSE[@]}" up -d --build
if healthy; then log "version ${previous:0:7} rétablie"; else log "ATTENTION : le site ne répond toujours pas"; fi
exit 1
