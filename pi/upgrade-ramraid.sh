#!/bin/sh
# Upgrade an existing Issue 02 SLIP gateway between calls.
set -eu
cd "$(dirname "$0")"
test -f /opt/cdi/gateway.py && test -f /etc/cdi.toml || {
    echo 'Existing Pi gateway required.' >&2
    exit 1
}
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
sudo install -d -m 755 /opt/cdi/ramraid-data
sudo install -m 644 ramraid-data/level00[0-5].map ramraid-data/chris.fce \
    ramraid-data/paulc.fce ramraid-data/level02.cai /opt/cdi/ramraid-data/
if test -f ramraid-data/victory.map; then
    sudo install -m 644 ramraid-data/victory.map /opt/cdi/ramraid-data/
elif test -f /opt/cdi/ramraid-data/victory.map; then
    sudo mv /opt/cdi/ramraid-data/victory.map "$backup/victory.map"
fi
sudo -u cdi python3 /opt/cdi/ramraid.py
sudo systemctl start cdi.service
sudo systemctl is-active cdi.service
