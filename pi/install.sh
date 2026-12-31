# SPDX-FileCopyrightText: 2026 Maarten Borms
# SPDX-License-Identifier: GPL-3.0-only

# Shared by setup.sh and upgrade.sh. Run those scripts from a normal Pi account.
# Fixed, space-separated paths shared by source checks and installation.
gateway_files='LICENSE NOTICE.md gateway.py web.py ramraid_web.py ramraid.py league.py mail.py news.py
    dial.py tone.py preflight.py editor_server.py'
editor_files='editor/__init__.py editor/maps.py editor/mazes.html editor/mazes.js
    editor/model.js editor/patrol.js editor/play_ai.js editor/play.js editor/play_view.js
    editor/play_audio.js editor/league.js editor/native.js'
game_files='ramraid-data/chris.fce ramraid-data/paulc.fce ramraid-data/level02.cai'
for digit in 0 1 2 3 4 5 6 7 8 9; do
    game_files="$game_files ramraid-data/level00$digit.map"
done

check_sources() {
    for file in network cdi.service cdi-editor.service $gateway_files $editor_files; do
        test -f "$file" || { echo "Missing $file. Copy the complete pi/ folder." >&2; exit 1; }
    done
    if [ -d ramraid-data ]; then
        for file in $game_files; do
            test -f "$file" || {
                echo "Missing $file. Repeat extraction on your computer." >&2
                exit 1
            }
        done
        python3 ramraid.py
    fi
    if [ -n "${CDI_EDITOR_IP:-}" ]; then
        python3 -c 'from ipaddress import IPv4Address; import sys; IPv4Address(sys.argv[1])' "$CDI_EDITOR_IP"
    fi
    python3 -m unittest
}

install_gateway() {
    sudo install -d -m 755 /opt/cdi/editor
    sudo install -m 644 $gateway_files /opt/cdi/
    sudo install -m 644 $editor_files /opt/cdi/editor/
    sudo install -m 755 network /opt/cdi/
    sudo install -m 644 cdi.service /etc/systemd/system/
    sudo install -d -o cdi -g cdi -m 700 /var/lib/cdi
    if [ -d ramraid-data ]; then
        sudo install -d -m 755 /opt/cdi/ramraid-data
        sudo install -m 644 $game_files /opt/cdi/ramraid-data/
        for file in ramraid-data/graphics.json ramraid-data/victory.map \
                    ramraid-data/effects.json ramraid-data/track[0-6].mp3; do
            if test -f "$file"; then
                sudo install -m 644 "$file" /opt/cdi/ramraid-data/
            fi
        done
    fi
    sudo -u cdi python3 /opt/cdi/league.py
    if [ -f /opt/cdi/ramraid-data/level009.map ]; then
        install_editor
    fi
    sudo systemctl daemon-reload
}

install_editor() {
    sudo install -d -o cdi -g cdi -m 700 /var/lib/cdi/maps
    sudo install -m 644 cdi-editor.service /etc/systemd/system/
    if ! sudo test -e /etc/cdi-editor.password; then
        sudo python3 -c 'import os, secrets
with os.fdopen(os.open("/etc/cdi-editor.password", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
    print(secrets.token_urlsafe(18), file=f)'
    fi
    if [ -n "${CDI_EDITOR_IP:-}" ]; then
        printf 'CDI_EDITOR_IP=%s\n' "$CDI_EDITOR_IP" | sudo tee /etc/cdi-editor.env >/dev/null
    fi
}

start_editor() {
    if [ -f /opt/cdi/ramraid-data/level009.map ]; then
        if [ "$1" = new ]; then
            sudo systemctl enable cdi-editor.service
        fi
        if [ "$1" != stopped ]; then
            sudo systemctl start cdi-editor.service
            echo 'RAM RAID editor login is editor. Show its password with sudo cat /etc/cdi-editor.password'
            echo 'Check the address with sudo journalctl -u cdi-editor.service -n 10 --no-pager'
        fi
    fi
}
