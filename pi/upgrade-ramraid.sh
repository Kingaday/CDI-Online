#!/bin/sh
# Upgrade an existing Issue 02 SLIP gateway between calls.
set -eu
cd "$(dirname "$0")"
test -f /opt/cdi/gateway.py && test -f /etc/cdi.toml || {
    echo 'Existing Pi gateway required.' >&2
    exit 1
}
test -f ramraid-data/level009.map || { echo "Extract the Issue 02 files first." >&2; exit 1; }
python3 ramraid.py
python3 -m unittest
# Validate the nftables rules without touching the currently running gateway.
sed -n '/^table ip cdi_gateway {$/,/^}$/p' network | sed 's/table ip cdi_gateway /table ip cdi_upgrade_test /' | sudo nft --check -f -
backup=$(sudo mktemp -d /var/backups/cdi-ramraid-XXXXXXXX)
sudo cp -a /opt/cdi "$backup/"
echo "Original software saved in $backup/cdi"
sudo systemctl stop cdi.service
if sudo test -f /var/lib/cdi/ramraid.db; then
    sudo cp -a /var/lib/cdi "$backup/league"
    echo "League data saved in $backup/league"
fi
sudo install -m 755 network /opt/cdi/
sudo install -m 644 gateway.py ramraid.py league.py web.py dial.py tone.py /opt/cdi/
sudo install -d -o cdi -g cdi -m 700 /var/lib/cdi
sudo -u cdi python3 /opt/cdi/league.py
sh install-ramraid.sh
sudo systemctl start cdi.service
sudo systemctl is-active cdi.service
