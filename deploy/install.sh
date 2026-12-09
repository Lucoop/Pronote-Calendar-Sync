#!/usr/bin/env bash
# Installe la mise à jour automatique (timer systemd, toutes les 5 minutes).
# À lancer une fois sur le serveur, depuis le dossier du projet :
#   bash deploy/install.sh
set -euo pipefail

dir="$(cd "$(dirname "$0")/.." && pwd)"
user="$(id -un)"

if ! docker info >/dev/null 2>&1; then
    echo "L'utilisateur $user doit pouvoir lancer docker sans sudo (groupe docker)." >&2
    exit 1
fi
if ! git -C "$dir" fetch --quiet origin; then
    echo "git fetch échoue : le serveur doit pouvoir lire le dépôt GitHub sans mot de passe." >&2
    echo "Voir « Mise à jour automatique » dans README.md (clé de déploiement)." >&2
    exit 1
fi
chmod +x "$dir/deploy/update.sh"

sudo tee /etc/systemd/system/syncp-update.service >/dev/null <<EOF
[Unit]
Description=Mise à jour automatique de SyncP
After=network-online.target docker.service
Wants=network-online.target

[Service]
Type=oneshot
User=$user
WorkingDirectory=$dir
ExecStart=$dir/deploy/update.sh
EOF

sudo tee /etc/systemd/system/syncp-update.timer >/dev/null <<EOF
[Unit]
Description=Vérifie les mises à jour de SyncP toutes les 5 minutes

[Timer]
OnBootSec=2min
OnUnitActiveSec=5min

[Install]
WantedBy=timers.target
EOF

sudo systemctl daemon-reload
sudo systemctl enable --now syncp-update.timer
echo "Installé. Suivre les mises à jour : journalctl -u syncp-update -f"
