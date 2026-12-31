#!/bin/sh
# SPDX-FileCopyrightText: 2026 Maarten Borms
# SPDX-License-Identifier: GPL-3.0-only
# Upgrade an existing Issue 02 SLIP gateway between calls.
set -eu
cd "$(dirname "$0")"
test -f /opt/cdi/gateway.py && test -f /etc/cdi.toml || {
    echo 'Existing Pi gateway required.' >&2
    exit 1
}
. ./install.sh
check_sources
sudo -u cdi cat /etc/cdi.toml | python3 -c '
import sys, tomllib, gateway, mail, news
cfg = tomllib.load(sys.stdin.buffer)
if not all(section in cfg for section in ("modem", "mail", "sites", "news")):
    sys.exit("Check config sections against example.toml before upgrading")
news.Settings.from_config(cfg)
gateway.Addresses(cfg)
if cfg["mail"].get("smtp_host") and not mail.smtp_configured(cfg["mail"]):
    sys.exit("Check SMTP settings before upgrading")
'
# Validate the nftables rules without touching the currently running gateway.
sed -n '/^table ip cdi_gateway {$/,/^}$/p' network | sed 's/table ip cdi_gateway /table ip cdi_upgrade_test /' | sudo nft --check -f -
backup=$(sudo mktemp -d /var/backups/cdi-XXXXXXXX)
echo "Backup directory: $backup"
sudo cp -a /etc/cdi.toml /etc/systemd/system/cdi.service "$backup/"
editor=new
if [ -f /etc/systemd/system/cdi-editor.service ]; then
    editor=stopped
    if sudo systemctl is-active --quiet cdi-editor.service; then
        editor=running
    fi
    sudo cp -a /etc/systemd/system/cdi-editor.service "$backup/"
fi
for file in /etc/cdi-editor.env /etc/cdi-editor.password; do
    if sudo test -f "$file"; then sudo cp -a "$file" "$backup/"; fi
done
sudo cp -a /opt/cdi "$backup/"
sudo systemctl stop cdi.service
if [ "$editor" != new ]; then sudo systemctl stop cdi-editor.service; fi
if sudo test -d /var/lib/cdi; then
    sudo cp -a /var/lib/cdi "$backup/league"
fi
install_gateway
sudo cmp /etc/cdi.toml "$backup/cdi.toml"
start_editor "$editor"
sudo systemctl start cdi.service
sudo systemctl is-active cdi.service
