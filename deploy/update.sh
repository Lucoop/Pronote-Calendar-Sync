#!/usr/bin/env bash
# Mise à jour automatique de SyncP sur le serveur.
#
# Lancé toutes les 5 minutes par syncp-update.timer (voir deploy/install.sh).
# Si la branche suivie a de nouveaux commits sur GitHub :
#   1. avance la copie locale (fast-forward uniquement, jamais de réécriture),
#   2. reconstruit et relance les conteneurs,
#   3. vérifie que le site répond ; sinon revient à la version précédente.
# Les données (data/) et le fichier .env ne sont jamais touchés.
set -euo pipefail

cd "$(dirname "$0")/.."
BRANCH="${SYNCP_BRANCH:-develop/cloud}"
COMPOSE=(docker compose --profile tunnel)

exec 9>"/tmp/syncp-update.lock"
flock -n 9 || exit 0   # une mise à jour est déjà en cours

log() { echo "[syncp-update] $*"; }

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
[ "$current" = "$target" ] && exit 0

if ! git merge-base --is-ancestor "$current" "$target"; then
    log "refusé : l'historique de origin/$BRANCH a été réécrit. Mise à jour manuelle nécessaire."
    exit 1
fi

log "mise à jour ${current:0:7} -> ${target:0:7}"
git merge --ff-only --quiet "origin/$BRANCH"

if "${COMPOSE[@]}" up -d --build && healthy; then
    log "OK, version ${target:0:7} en ligne"
    docker image prune -f >/dev/null
    exit 0
fi

log "ÉCHEC : le site ne répond pas, retour à ${current:0:7}"
git reset --hard --quiet "$current"
"${COMPOSE[@]}" up -d --build
healthy && log "version ${current:0:7} rétablie" || log "ATTENTION : le site ne répond toujours pas"
exit 1
