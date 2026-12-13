#!/usr/bin/env bash
# Sauvegarde chiffrée de Cloche (lancée chaque nuit par cloche-backup.timer).
#
#   1. Cloche fait une copie cohérente de la base, chiffrée avec data/secret.key
#   2. copie vers BACKUP_DIR (autre disque) : 30 jours gardés
#   3. envoi vers Supabase Storage si configuré : 7 fichiers tournants (lun…dim)
#
# Réglages dans .env : BACKUP_DIR, SUPABASE_URL, SUPABASE_SECRET_KEY, SUPABASE_BUCKET.
# data/secret.key n'est JAMAIS copiée ici : la garder à part (gestionnaire de
# mots de passe), sinon les sauvegardes sont illisibles.
set -euo pipefail

cd "$(dirname "$0")/.."
log() { echo "[cloche-backup] $*"; }

env_value() {  # lit une variable de .env sans exécuter le fichier
    sed -n "s/^$1=//p" .env 2>/dev/null | tail -n 1 | sed 's/^["'\'']//; s/["'\'']$//'
}
BACKUP_DIR="${BACKUP_DIR:-$(env_value BACKUP_DIR)}"
SUPABASE_URL="${SUPABASE_URL:-$(env_value SUPABASE_URL)}"
SUPABASE_SECRET_KEY="${SUPABASE_SECRET_KEY:-$(env_value SUPABASE_SECRET_KEY)}"
SUPABASE_BUCKET="${SUPABASE_BUCKET:-$(env_value SUPABASE_BUCKET)}"
SUPABASE_BUCKET="${SUPABASE_BUCKET:-cloche-backups}"

container_path=$(docker compose exec -T cloche python -m cloche backup | tail -n 1)
file="data/backups/$(basename "$container_path")"
[ -s "$file" ] || { log "ÉCHEC : sauvegarde introuvable ($container_path)"; exit 1; }
log "sauvegarde créée : $(basename "$file") ($(du -h "$file" | cut -f1))"

# On ne garde que les 3 dernières dans data/ (les vraies copies sont ailleurs).
ls -1t data/backups/cloche-*.sqlite.enc | tail -n +4 | xargs -r rm -f

failed=0

if [ -n "$BACKUP_DIR" ]; then
    if [ -d "$BACKUP_DIR" ] && [ -w "$BACKUP_DIR" ]; then
        cp "$file" "$BACKUP_DIR/"
        find "$BACKUP_DIR" -maxdepth 1 -name 'cloche-*.sqlite.enc' -mtime +30 -delete
        log "copiée sur l'autre disque : $BACKUP_DIR"
    else
        log "ÉCHEC : $BACKUP_DIR absent ou non accessible en écriture (disque débranché ?)"
        failed=1
    fi
fi

if [ -n "$SUPABASE_URL" ] && [ -n "$SUPABASE_SECRET_KEY" ]; then
    name="cloche-$(LC_ALL=C date +%a).sqlite.enc"   # cloche-Mon … cloche-Sun
    auth=(-H "apikey: $SUPABASE_SECRET_KEY")
    case "$SUPABASE_SECRET_KEY" in eyJ*) auth+=(-H "Authorization: Bearer $SUPABASE_SECRET_KEY") ;; esac
    status=$(curl -sS -o /tmp/cloche-backup-upload.txt -w '%{http_code}' --max-time 120 \
        -X POST "${SUPABASE_URL%/}/storage/v1/object/$SUPABASE_BUCKET/$name" \
        "${auth[@]}" -H "x-upsert: true" -H "Content-Type: application/octet-stream" \
        --data-binary "@$file" || echo 000)
    if [ "$status" = 200 ]; then
        log "envoyée sur Supabase : $SUPABASE_BUCKET/$name"
    else
        log "ÉCHEC Supabase (HTTP $status) : $(head -c 300 /tmp/cloche-backup-upload.txt 2>/dev/null)"
        failed=1
    fi
    rm -f /tmp/cloche-backup-upload.txt
fi

[ -z "$BACKUP_DIR" ] && [ -z "$SUPABASE_URL" ] && log "ATTENTION : ni BACKUP_DIR ni Supabase configurés, la sauvegarde reste dans data/"
exit "$failed"
