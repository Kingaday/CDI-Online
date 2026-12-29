#!/bin/sh
# Fresh Raspberry Pi OS installation. Run as the normal login user.
set -eu
cd "$(dirname "$0")"
[ "$(uname -s)" = Linux ] && [ "$(id -u)" != 0 ] || {
    echo 'Run sh setup.sh from a normal Pi login, without sudo.' >&2
    exit 1
}
for target in /opt/cdi /etc/cdi.toml /etc/systemd/system/cdi.service; do
    if [ -e "$target" ]; then
        echo "Existing $target found. Use the manual instructions in README.md." >&2
        exit 1
    fi
done
if getent passwd cdi >/dev/null || getent group cdi >/dev/null; then
    echo 'Existing cdi account or group. Use manual installation.' >&2
    exit 1
fi
sudo apt update
sudo apt install python3-serial nftables iproute2 usbutils
/usr/bin/python3 -m unittest -v
sudo adduser --system --group --no-create-home cdi
sudo adduser cdi dialout
sudo install -d -m 755 /opt/cdi
sudo install -m 644 gateway.py web.py ramraid.py league.py mail.py news.py dial.py tone.py preflight.py /opt/cdi/
sudo install -d -o cdi -g cdi -m 700 /var/lib/cdi
sudo -u cdi python3 /opt/cdi/league.py
sh install-ramraid.sh
sudo install -m 755 network /opt/cdi/
sudo install -m 644 cdi.service /etc/systemd/system/
sudo install -o root -g cdi -m 640 example.toml /etc/cdi.toml
sudo systemctl daemon-reload
lsusb
/usr/bin/python3 -m serial.tools.list_ports -v
echo 'Check the Dell serial device. Leave mail host empty.'
sudoedit /etc/cdi.toml
sudo -u cdi /usr/bin/python3 /opt/cdi/preflight.py
echo 'Ready for the first isolated call. Run sudo systemctl start cdi.service'
