#!/bin/sh
# SPDX-FileCopyrightText: 2026 Maarten Borms
# SPDX-License-Identifier: GPL-3.0-only
# Fresh Raspberry Pi OS installation. Run as the normal login user.
set -eu
cd "$(dirname "$0")"
[ "$(uname -s)" = Linux ] && [ "$(id -u)" != 0 ] || {
    echo 'Run sh setup.sh from a normal Pi login, without sudo.' >&2
    exit 1
}
for target in /opt/cdi /etc/cdi.toml /etc/systemd/system/cdi.service; do
    if [ -e "$target" ]; then
        echo "Existing $target found. For a working gateway, use sh upgrade.sh." >&2
        exit 1
    fi
done
if getent passwd cdi >/dev/null || getent group cdi >/dev/null; then
    echo 'Existing cdi account or group. Use manual installation.' >&2
    exit 1
fi
sudo apt update
sudo apt install python3-serial nftables iproute2 usbutils
. ./install.sh
check_sources
sudo adduser --system --group --no-create-home cdi
sudo adduser cdi dialout
install_gateway
sudo install -o root -g cdi -m 640 example.toml /etc/cdi.toml
start_editor new
lsusb
/usr/bin/python3 -m serial.tools.list_ports -v
echo 'Check the modem serial device. Leave mail host empty.'
sudoedit /etc/cdi.toml
sudo -u cdi /usr/bin/python3 /opt/cdi/preflight.py
echo 'Ready for the first isolated call. Run sudo systemctl start cdi.service'
