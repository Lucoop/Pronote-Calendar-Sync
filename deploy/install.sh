#!/usr/bin/env bash
# Installe les tâches automatiques (timers systemd) :
#   - syncp-update : mise à jour depuis GitHub, toutes les 5 minutes
#   - syncp-backup : sauvegarde chiffrée, chaque nuit à 4 h 15
# À lancer sur le serveur, depuis le dossier du projet :
#   bash deploy/install.sh
# Peut être relancé sans risque (par exemple après une mise à jour de ce script).
set -euo pipefail

dir="$(cd "$(dirname "$0")/.." && pwd)"
user="$(id -un)"

if ! docker info >/dev/null 2>&1; then
    echo "L'utilisateur $user doit pouvoir lancer docker sans sudo (groupe docker)." >&2
    exit 1
fi
if ! git -C "$dir" fetch --quiet origin; then
    echo "git fetch échoue : le serveur doit pouvoir lire le dépôt GitHub sans mot de passe." >&2
    exit 1
fi
chmod +x "$dir/deploy/update.sh" "$dir/deploy/backup.sh"

# install_unit NOM CONTENU : écrit /etc/systemd/system/NOM
install_unit() {
    printf '%s\n' "$2" | sudo tee "/etc/systemd/system/$1" >/dev/null
}

install_unit syncp-update.service "[Unit]
Description=Mise à jour automatique de SyncP
After=network-online.target docker.service
Wants=network-online.target

[Service]
Type=oneshot
User=$user
WorkingDirectory=$dir
ExecStart=$dir/deploy/update.sh"

install_unit syncp-update.timer "[Unit]
Description=Vérifie les mises à jour de SyncP toutes les 5 minutes

[Timer]
OnBootSec=2min
OnUnitActiveSec=5min

[Install]
WantedBy=timers.target"

install_unit syncp-backup.service "[Unit]
Description=Sauvegarde chiffrée de SyncP
After=docker.service

[Service]
Type=oneshot
User=$user
WorkingDirectory=$dir
ExecStart=$dir/deploy/backup.sh"

install_unit syncp-backup.timer "[Unit]
Description=Sauvegarde de SyncP chaque nuit

[Timer]
OnCalendar=*-*-* 04:15
Persistent=true

[Install]
WantedBy=timers.target"

sudo systemctl daemon-reload
sudo systemctl enable --now syncp-update.timer syncp-backup.timer
echo "Installé."
echo "  Mises à jour : sudo journalctl -u syncp-update -n 30"
echo "  Sauvegardes  : sudo journalctl -u syncp-backup -n 30"
