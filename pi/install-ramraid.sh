#!/bin/sh
# Shared by fresh installations and the private upgrade archive.
set -eu
cd "$(dirname "$0")"
sudo install -d -m 755 /opt/cdi/editor
sudo install -m 644 editor_server.py /opt/cdi/
sudo install -m 644 editor/*.js editor/*.html editor/*.py /opt/cdi/editor/
if test -d ramraid-data; then
    sudo install -d -m 755 /opt/cdi/ramraid-data
    sudo install -m 644 ramraid-data/level00[0-9].map ramraid-data/chris.fce \
        ramraid-data/paulc.fce ramraid-data/level02.cai /opt/cdi/ramraid-data/
    if test -f ramraid-data/victory.map; then
        sudo install -m 644 ramraid-data/victory.map /opt/cdi/ramraid-data/
    fi
    sudo -u cdi python3 /opt/cdi/ramraid.py
fi
if test -f ramraid-data/level009.map; then
    sudo install -d -o cdi -g cdi -m 700 /var/lib/cdi/maps
    sudo install -m 644 cdi-editor.service /etc/systemd/system/
    if ! sudo test -e /etc/cdi-editor.password; then
        sudo python3 -c 'import os, secrets
with os.fdopen(os.open("/etc/cdi-editor.password", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
    print(secrets.token_urlsafe(18), file=f)'
    fi
    if [ -n "${CDI_EDITOR_IP:-}" ]; then
        python3 -c 'from ipaddress import IPv4Address; import sys; IPv4Address(sys.argv[1])' "$CDI_EDITOR_IP"
        printf 'CDI_EDITOR_IP=%s\n' "$CDI_EDITOR_IP" | sudo tee /etc/cdi-editor.env >/dev/null
    fi
    sudo systemctl daemon-reload
    sudo systemctl enable cdi-editor.service
    sudo systemctl restart cdi-editor.service
    echo 'RAM RAID editor login is editor. Show its password with sudo cat /etc/cdi-editor.password'
    echo 'Check the address with sudo journalctl -u cdi-editor.service -n 10 --no-pager'
fi
