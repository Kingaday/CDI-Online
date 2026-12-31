# CD-i gateway setup and operations

Start with the [wiring and first-call guide](../README.md) if you have the full repository. The instructions work from the installer folder on the Pi. To see the screenshots, read this guide in the full repository on your computer. Commands run on the Pi unless marked otherwise.

[Install](#raspberry-pi-quick-start) · [Upgrade](#upgrading-an-existing-gateway) · [Settings](#configuration) · [Modem](#1-check-the-physical-link-first) · [News](#usenet-settings) · [RAM RAID](#ram-raid-downloads) · [Editor](#league-maze-editor) · [Web](#frogfind-search-and-reader) · [Mail](#receiving-email)

## Raspberry Pi quick start

Use a fresh Raspberry Pi OS Lite card with Python 3.11+, a normal SSH login with sudo access and a free USB serial port. For the default setup, connect a compatible CD-i modem to a Linux-supported USB voice modem through a private line voltage inducer. See [physical checks](#1-check-the-physical-link-first) for alternatives. Anyone with access to the modem line can use the enabled services.

For RAM RAID, first [extract the disc assets on your computer](../README.md#3-prepare-the-files-on-your-computer) and copy the entire prepared `pi/` folder. A plain Git checkout can run the web, mail and news gateway without disc assets.

If you copied the folder to your home directory, run `cd ~/pi`.

For a new installation, run `sh setup.sh` as your normal user. The script installs dependencies, runs tests, creates the service account, installs the gateway and lists serial ports. Membership in `dialout` gives the service serial access for incoming calls. With extracted maps present, it also starts the [LAN editor](#league-maze-editor).

When `sudoedit` opens `/etc/cdi.toml`, check the modem port, leave both mail hosts empty and set `post_as = ""` for read-only news. Save and exit. The installer checks routes and TUN support, then sends ATZ and the configured initialization string. It leaves the modem gateway stopped. If the check fails, correct settings with `sudoedit /etc/cdi.toml` and rerun `sudo -u cdi python3 /opt/cdi/preflight.py` with the gateway stopped.

After `Modem ready`, set the [Issue 02 profile](#version-2-profile) and [start the first call](#3-first-aberdeen-call). Skip the manual installation.

## Upgrading an existing gateway

Finish your call, save editor work and use a fresh copy of the complete `pi/` folder. See the [transfer commands](../README.md#updating-an-existing-pi). Include `ramraid-data/` when adding the game, Victory Lane, graphics or preview audio. An upgrade without that folder keeps installed assets. Older installations need the [news settings](#usenet-settings) before upgrading.

From the copied folder, run the following as your normal login user.

```sh
sh upgrade.sh
sudo journalctl -fu cdi.service
```

The script tests the sources, checks the installed configuration and checks the firewall rules before stopping services. It saves the previous software, configuration, service files and any editor credentials under a private `/var/backups/cdi-XXXXXXXX/` directory. It stops the gateway and installed editor before copying `/var/lib/cdi/` to `league/` in that backup.

The upgrade migrates the league to schema 7, applies the [unique ownership rules](#ram-raid-league) to older leagues and installs all gateway modules and the editor code together. It checks that `/etc/cdi.toml` is unchanged and starts the gateway. A newly installed editor starts automatically with the game files present. Existing editors retain their boot setting and resume if they were running. Reload the editor page after upgrading.

Keep the printed backup path private. It contains provider credentials. If the upgrade fails, inspect the output before retrying. Services may still be stopped. Check for the dial tone and follow the [first call procedure](#3-first-aberdeen-call) with your existing configuration.

### Configuration

Edit `/etc/cdi.toml` with `sudoedit /etc/cdi.toml`. Keep all four section headings, even when `[sites]` is empty.

| Section | What to keep |
|---|---|
| `[modem]` | Serial device, answer mode, timing, dial tone and SLIP settings. |
| `[mail]` | Provider `host`, `user`, `password` and optional `smtp_host`. Keep the provider password on the Pi. |
| `[sites]` | Any direct sites you use. FrogFind works with an empty table. |
| `[news]` | Server, group pattern, favorites, size limit and public sender. Keep `post_as = ""` for read-only access. |

After a successful call, remove the obsolete `[local]` section and its contents, plus `local_user` and `local_password` under `[mail]`. The gateway ignores those settings. Remove `example.org` and `neverssl.com` only if you no longer use them as direct sites. The CD-i can keep its existing dummy values.

Check the section names without displaying passwords. Expect `modem`, `mail`, `sites` and `news`. Parsing TOML checks syntax only. Restart between calls and check the journal for configuration errors.

```sh
sudo -u cdi python3 -c "import tomllib; print(list(tomllib.load(open('/etc/cdi.toml', 'rb'))))" &&
sudo systemctl restart cdi.service
sudo journalctl -fu cdi.service
```

### Rollback

**The software and database must be compatible.** Schema 7 stores movement settings for all mazes and tracks retired players. Releases that only understand earlier schemas cannot open this database. For a downgrade to such a release, restore the matching pre-upgrade league and software together. Scores, registrations and edits made after that snapshot will remain in the saved copy of the newer league.

Finish the call and close the editor. On the Pi, use the exact backup path printed by `upgrade.sh`. Set `restore_league=yes` to restore the matching snapshot. Choose `no` only if the previous software supports the current database. The commands retain the current TOML and editor credentials. They stop if the selected backup is missing required files or has already been used for this rollback.

```sh
backup=/var/backups/cdi-XXXXXXXX
restore_league=yes
(
    set -eu
    sudo test -f "$backup/cdi/gateway.py"
    sudo test -f "$backup/cdi.service"
    sudo test ! -e "$backup/upgraded"
    if [ "$restore_league" = yes ]; then
        sudo test -f "$backup/league/ramraid.db"
        sudo test ! -e "$backup/upgraded-league"
    fi
    sudo systemctl stop cdi.service
    if test -f /etc/systemd/system/cdi-editor.service; then
        sudo systemctl stop cdi-editor.service
    fi
    sudo mv /opt/cdi "$backup/upgraded"
    sudo cp -a "$backup/cdi" /opt/cdi
    sudo cp -a "$backup/cdi.service" /etc/systemd/system/
    if sudo test -f "$backup/cdi-editor.service"; then
        sudo cp -a "$backup/cdi-editor.service" /etc/systemd/system/
    elif test -f /etc/systemd/system/cdi-editor.service; then
        sudo systemctl disable cdi-editor.service
        sudo mv /etc/systemd/system/cdi-editor.service "$backup/upgraded-editor.service"
    fi
    if [ "$restore_league" = yes ]; then
        sudo mv /var/lib/cdi "$backup/upgraded-league"
        sudo cp -a "$backup/league" /var/lib/cdi
    fi
    sudo systemctl daemon-reload
    sudo systemctl start cdi.service
)
```

If the previous installation had no league database, skip the database restore only when rolling back to software that does not use a league. If you previously ran the editor, start it with `sudo systemctl start cdi-editor.service`. Check the service journal before dialing.

## 1. Check the physical link first

**Tested example** — A Raspberry Pi 3 B+, Dell/Lenovo RD02-D400 (reported as Lenovo USB Modem `17ef:7000` on `/dev/ttyACM0`), original Philips CD-i modem and CD-i 450 were used for the Issue 02 tests. Other models can work. Check the following before substituting equipment.

- **Pi** — Choose an OS image and power supply for the board. The installer uses Python 3.11+, systemd, Linux TUN, nftables and a serial device accessible to the `dialout` group.
- **CD-i** — Check that the player runs the DVC edition of Issue 02, supports the modem connection and can tone dial. If settings disappear after power-off, check the player's saved memory before investigating redial failures.
- **USB modem** — Check the Linux driver and command set. For the [DreamPi-style direct link](https://dreamcastlive.net/dreampi-tutorial/), use `answer = "tone"`. For an isolated PBX that rings the answering modem, use `answer = "ring"`. Both require data answer mode. Only tone mode needs the voice commands below. Stop any other program using the modem, including DreamPi.

The default tone mode follows the [DreamPi modem approach](https://github.com/Kazade/dreampi/blob/master/dreampi.py). The Pi generates 8 kHz unsigned PCM in voice mode, watches for DLE plus a keypad digit, stops the tone, leaves voice mode and waits eight seconds before ATA. Select tone dialing on the CD-i. Use the profile test below. Avoid numbers shorter than five digits. The default 350 + 440 Hz tone is configurable. Try tone_hz = [425] if the CD-i expects a single European tone. Set answer_delay in seconds so the CD-i finishes dialing before ATA. The modem must support class 8, VLS=1, VSM=1 at 8000 Hz, VTX and DTMF events. The basic probe alone does not check these. Voice mode requires 115200 baud or higher. If it hangs at “Sending dial tone”, check DTMF events and line audio. If it fails after detection, check the modem's voice termination response.

An alternative is two isolated analog ports on a telephone line simulator or analog PBX. Configure one extension to call the other. A DC loop supply by itself provides neither dial tone nor ringing. In manual mode without generated tone, the originating modem must already support dialing without waiting for tone and the Pi operator must initiate ATA while the CD-i calls. The disc builds its own modem setup string, so check that blind dialing actually survives setup. Do not connect a powered test loop to a public line or another powered port. [Example equipment and functions](https://vikingelectronics.com/products/dle-200b/).

On the Pi, use Raspberry Pi OS with Python 3.11 or newer. Copy the contents of this folder to the Pi, then run these commands from that folder.

```sh
python3 --version
sudo apt update
sudo apt install python3-serial nftables iproute2 usbutils
lsusb
/usr/bin/python3 -m serial.tools.list_ports -v
/usr/bin/python3 -m unittest -v
```

Set `[modem].device` in `/etc/cdi.toml` to the serial port that Linux assigned. Prefer a stable `/dev/serial/by-id/` path when available. If the modem appears in `lsusb` but has no serial port, check driver support. Check that no terminal, ModemManager session or getty is using the port.

### Version 2 profile

Select the first number **01224418025** (Aberdeen) on the CD-i, using tone dialing on the isolated line. The Pi answers on detection of dialing and does not check the number. The disc maps this entry to Pipex, provider 0. Enter any subscriber ID and password the player accepts, for example **12345** and **DDDDD**. The Pi discards the password. The league recognises a registered profile by a hash of the dial-in name. Use dummy values because the modem link carries them in plain text. If protocol selection is available choose SLIP. This profile was verified on Issue 02 hardware. Saved settings could change the protocol.

**Access control.** Anyone who can call the modem can read and permanently delete mail, send messages and post to Usenet when those services are configured. Keep the line private, including on a PBX.

## 2. Install and configure

**Manual alternative to `setup.sh`.** Skip this section if you ran the installer. Start in the copied source directory after the dependency and test commands above.

Use a dedicated Pi with no conflicting 10.77.0.1 or 10.77.0.2 address, cdi0 interface or cdi_gateway nft table. Commands assume a fresh installation. Network setup runs as root. The gateway runs as the cdi user. Keep /opt/cdi and the config writable only by root.

```sh
. ./install.sh
check_sources &&
sudo adduser --system --group --no-create-home cdi &&
sudo adduser cdi dialout &&
install_gateway
sudo test -e /etc/cdi.toml || sudo install -o root -g cdi -m 640 example.toml /etc/cdi.toml
start_editor new
sudoedit /etc/cdi.toml
sudo -u cdi python3 /opt/cdi/preflight.py
```

The preflight modem probe sends ATZ and the configured initialization string. It resets the active modem settings. Expect “Modem ready”. If the combined command returns ERROR check the modem manual for supported DTR and carrier settings. Port speed is the USB serial rate, independent of the negotiated telephone speed.

Leave both mail hosts empty on the first test and set `post_as = ""` for read-only news. Keep `answer = "tone"` and select the correct modem serial device. The dummy dial-in password travels over the isolated line in clear text.

## 3. First Aberdeen call

```sh
sudo systemctl start cdi.service
sudo journalctl -fu cdi.service
```

Wait for “Sending dial tone” before dialing. The gateway expects login, password and protocol responses. If “Expected SLIP” appears, check the player's saved protocol. If the player stalls at the protocol prompt, try protocol_prompt = false in /etc/cdi.toml and restart cdi.service. For optional packet summaries, install tcpdump with `sudo apt install tcpdump` and run `sudo tcpdump -ni cdi0 -tttt ip` while the service is running.

Read the journal from the top. Timestamps are seconds from process startup. `Carrier connected` confirms modem negotiation only. An unanswered prompt points to the login exchange. “Dial-in prompts complete, switching to SLIP” means the Pi sent the SLIP banner. “First inbound SLIP IPv4 packet” confirms the player sent IP data, and a DNS, HTTP or POP3 event confirms the request reached a local handler. DCD low means the modem reported loss of carrier. “Pi dropping DTR” is local cleanup, including after a timeout. The first packet event shows the protocol and, for TCP or UDP, the destination port.

Use 10.77.0.2 for the player, 10.77.0.1 for DNS and mail where editable. The Pi intercepts UDP 53 and TCP ports 25, 80, 110 and 119 even with fixed provider addresses. The SMTP listener only starts when configured. Linux answers the redirected pings to 194.130.212.34 and 194.130.212.35. Check that your firewall permits this traffic.

Open http://10.77.0.1/ or http://www.cd-online.co.uk/ on the player. Both open the FrogFind homepage. Enter a search term and select **Go**. On failure compare packet summaries to logs. No packets after login suggests a serial prompt, address, carrier or framing issue. Do not share raw captures or mail contents.

Press **Ctrl+C** to exit the log view. After a successful call, [enable answering at boot](#5-automatic-answering). The LAN editor has its own service.

### Sharing logs safely

Share only the few events around a problem. The editor prints its own LAN address on startup so you can connect. Remove that address, your Pi hostname and any personal information before posting a log. Logs from older installations may still contain client addresses, URLs and maze titles. Upgrading does not erase existing journal entries.

The editor skips successful access logs and reports HTTP errors by status code. The gateway reports DNS categories, protocol commands and outcomes. It omits login values, direct site names, mail counts and message sizes, Usenet article ranges and maze titles. RAM RAID diagnostics still show numeric maze IDs, fragment counts and six-byte protocol headers. Manual checks such as `--check-web` and `news.py` can still display hostnames. Keep packet captures, configuration files and backups private.

## Usenet settings

If an older configuration lacks `[news]`, copy that section from [example.toml](example.toml) before starting the gateway. Preserve your existing favorites and sender if you already have this section.

The standalone check requires at least one favorite. It requests the first group, checks up to 20 recent article numbers and reads one article. It never posts. Pass the TOML file explicitly, for example `python3 news.py example.toml` from the package directory. To test the installed configuration, run `sudo -u cdi python3 /opt/cdi/news.py /etc/cdi.toml`.

Use the [news section in example.toml](example.toml) to configure the service. All five settings are required. The gateway checks these keys before opening the modem. Restart the service between calls after editing `/etc/cdi.toml`.

| Setting | Meaning |
| --- | --- |
| `host` | Hostname for anonymous reading and posting with verified TLS on port 563. |
| `group` | Python regular expression matched against the entire group name. Names are limited to 100 ASCII letters, digits, dots, underscores, plus signs and hyphens. |
| `favorites` | Ordered group names for the picker. Each must match the pattern. An empty array leaves manual entry only. |
| `limit` | Maximum incoming post or reader response size in bytes. Use `131072` for 128 KiB. |
| `post_as` | Public sender address. Set an empty string for read-only access. The picker adds Post links when a sender is set. |

By default, the Pi connects anonymously to news.mixmin.net over verified TLS on port 563. Leave the Aberdeen news settings unchanged. The local reader allows GROUP, XOVER (up to 200 numbers) and ARTICLE. It defaults to a response limit of 128 KiB and status lines to 8192 bytes. It blocks credentials. A nonempty `post_as` enables posting. The default is read-only. Mixmin sees group and article requests. Articles retain their original encoding.

The FrogFind homepage has no Usenet shortcut. Use Goto to open `http://10.77.0.1/news.htm`. Select a favorite or enter a group name, press Go and follow the generated link. The original disc menu also works as a source of links. Try rec.games.video.classic first. Look for NNTP GROUP 211, XOVER 224 and ARTICLE 220 in the journal. A 411 means the server lacks that group. `NNTP XOVER 224 empty group` means the gateway recognized empty article bounds. If web links do nothing, try the same group from the disc's rec menu.

On the disc, **Newsgroups** opens a list of categories. Choose a group and confirm **OK** if prompted to log on. Once the subjects appear, select one to read the article.

| The disc asks for a connection | An article list in misc.test |
|---|---|
| ![Prompt asking to log on before reading News, with OK selected](../screenshots/guide/news-logon.webp) | ![Article list in misc.test with Greetings from a Philips CD-I in 2026 selected](../screenshots/guide/news-articles.webp) |

### Optional public posting

In `sudoedit /etc/cdi.toml`, edit only the post_as line in the existing [news] section. Use an address you are willing to publish. Set `post_as = ""` for read-only access.

```toml
post_as = "reader@example.invalid"
```

Restart `cdi.service` between calls. Open `http://10.77.0.1/news.htm` and choose **Post** beside **misc.test** for a public test. The disc also has its own post and reply controls. The local form links use the disc's `post:` scheme. The player must select the group via NNTP GROUP before POST. Mixmin accepted a post from the physical CD-i in `misc.test`. Usenet replies have not been verified separately.

Sending makes the subject, message and configured address public. Mixmin may add identifying headers. The gateway replaces the CD-i From field, preserves reply References and accepts one selected group per message. Use plain ASCII text. The default maximum incoming article size is 128 KiB with lines up to 998 characters before dot stuffing. Omit lines containing only a period if the player does not escape them.

The Pi collects the message locally, then opens a new verified TLS connection. `NNTP POST 340 awaiting article` means the gateway is ready for the CD-i. `NNTP POST result 240` means Mixmin accepted the article. Propagation and moderation can delay visibility. If the journal reports an unknown outcome, check the group before sending again. The gateway never automatically resubmits an article. For reading, it can reconnect once after a lost connection before receiving a status reply and reselect the group when needed. The standalone `python3 news.py example.toml` check remains read-only.

## RAM RAID downloads

On your computer, put the raw Issue 02 ISO in the project root. Run `python3 -m research.extract_ramraid` there. Python 3.9+ and Node.js 18+ are required on that computer. The script builds [Victory Lane](#victory-lane) and extracts the sound effects automatically. Install FFmpeg with libmp3lame on the extraction computer for music. No FFmpeg installation is needed on the Pi.

Copy the full `pi/` folder including `ramraid-data/` to the Pi. Keep these extracted assets private. Run `sh setup.sh` for a new installation or [upgrade the existing gateway](#upgrading-an-existing-gateway). If the assets are already installed, go to [testing on the CD-i](#test-on-the-cd-i).

Check for `RAM RAID league layouts ready 7` and the dial tone. The startup count covers built-in layouts only. If you see six, check the journal for a missing layout or Victory Lane. For an older installation missing `victory.map`, repeat extraction and upgrade with the full folder. If the
assets are absent or fail verification, the browser and
other gateway services are still available. Run
`sudo -u cdi python3 /opt/cdi/ramraid.py` to check the installed files.

### League maze editor

The [RAM RAID installation](#ram-raid-downloads) includes the editor. Open it in a modern browser on your LAN.

With the maps installed, **cdi-editor.service** starts automatically at
boot, independently of the modem. Find the address and password on your Pi.

```sh
sudo journalctl -u cdi-editor.service -n 10 --no-pager
sudo cat /etc/cdi-editor.password
```

Open the logged URL on the same trusted LAN, for example
[http://10.0.9.126:8765/](http://10.0.9.126:8765/). Sign in as `editor`
with that password. Your browser can remember it. No SSH tunnel is needed.
HTTP sends credentials and content without encryption. Never reuse this
password or forward the port to the Internet.

The editor selects the first available private IPv4 address outside the
modem link. To pin it to one LAN, use `CDI_EDITOR_IP=10.0.9.126 sh upgrade.sh`
during installation, substituting your Pi's address. This saves the choice
in `/etc/cdi-editor.env`. Reserve the address in your router. If it changes,
edit that file and run `sudo systemctl restart cdi-editor.service`. An empty
file restores automatic selection. To turn the editor off, run
`sudo systemctl disable --now cdi-editor.service`. Use `sudo systemctl enable --now cdi-editor.service` to turn it back on.

Use **Inspect** to identify an object. Scroll the placement palette on the right to reach ammunition, keys, health and power. Select a tool in the palette to place that object.

![Placement palette showing enemies, ammunition, keys, health and power beside the maze](../screenshots/guide/editor-palette.webp)

**Create and assign a maze**

1. Start with **New blank maze**, **Use disc template…** or **Open file**. Native imports use supported geometry and objects. Rebuilding geometry may change AI and visibility data.
2. Include a start, a face token and enough reachable power. In hardware tests, each smiley gave 10 power. The editor cannot guarantee a win is possible. **Download… → Save project (.json)** keeps an editable copy. **Export .map** compiles the game file. Either opens as a draft without league settings.
3. Choose **Add to league…**. Use a unique title of up to 32 ASCII characters. Start with a letter or digit. Spaces, periods, apostrophes, hyphens and underscores are also allowed after the first character. Choose any computer or registered player and set a value from 100 to 999. Tick **Stationary face** to keep the target still. Moving is the default. Refresh the editor after new registrations or transfers to see the latest names and owners.
4. Choose **Add maze**. The owner gains that value immediately. The Pi allocates a new network ID starting at 0107. The maze is independent of the design you started with. Reopen the owner's profile from a different account to challenge it.

#### Browser playtest

Choose **▶ Playtest** to explore the current design, including unsaved edits. For a moving face, the editor asks the Pi for its route at launch. Stationary faces and drafts without a face skip this request. The simulation runs in your browser. It leaves the draft, undo history, league scores and ownership intact. The browser uses schematic graphics if the artwork is absent. Turn speed is available even without audio files.

| Controls | Action |
|---|---|
| W / S or ↑ / ↓ | Walk forward or backward |
| A / D, ← / →, Shift | Strafe, turn, hold to run |
| E | Activate a nearby switch in any direction |
| 1 / 2 / 3 | Select gun, grenades or missiles |
| Space | Shoot at the crosshair |
| M, P, R, Esc | Toggle overhead map, pause or resume, restart, return to editor |

| Original graphics with the yellow pointer | Schematic view with the crosshair |
|---|---|
| ![Original graphics view with the cockpit, weapon and yellow aiming pointer](../screenshots/guide/playtest-original.webp) | ![Schematic graphics view with a crosshair and numeric health and power](../screenshots/guide/playtest-schematic.webp) |

Press **M** to check where the face, enemies and pickups are relative to the player. The legend on the right distinguishes open and closed passages. Press **M** again to return to the same run.

![Overhead playtest map with the player, face, enemy, item and door legend](../screenshots/guide/playtest-map.webp)

**Turn speed** — Tap **←** or **→** for a small adjustment. Hold for more than 100 ms to turn continuously. The slider below the viewport adjusts both, from 10% to 100%. The default 50% gives a 1° tap. Try 25% for 0.5° taps. At 100%, held turns reach the original speed. Your browser remembers the setting when local storage is available.

Press **G** or click **Use schematic** / **Use original** to switch graphics without restarting. The footer shows the current style. **Issue 02 graphics** includes the scrolling skyline, sky and floor colours, wall textures, enemies, smileys, keys, ammunition, medikits and portraits. The face starts with the maze owner's portrait. Drafts use Chris. **Challenger · Auto** selects the other portrait for the playtest. Choose Chris or Paul to override it locally. If the graphics switch or cockpit is missing, or the original view still has a blue floor with lines, rerun [extraction](#ram-raid-downloads) on your computer, upgrade with the resulting `ramraid-data/graphics.json` and reload the editor.

**Original cockpit** — A small yellow arrow above the gun marks the firing direction. Its shape and position are approximate. Schematic mode uses a single centred crosshair. The 4:3 view shows health and power on the left, then weapon, ammunition and collected keys on the right. The target and coordinates appear below the preview. Switch weapons with **1** (gun), **2** (grenades) and **3** (missiles). The gun starts with 50 rounds. Pickups add 20 rounds, 3 grenades or 10 missiles. Each shot consumes one unit. An empty weapon clicks and shows a warning. Switch weapons or find a pickup to continue firing.

| Weapon | Damage | Behaviour in the preview |
|---|---:|---|
| Gun | 10 | Hits the first shootable object straight ahead. Hold Space to repeat. |
| Grenade | 80 | Bounces off walls, stops on contact with a target and explodes after about two seconds. |
| Missile | 40 | Explodes near a target or on hitting a wall. |

Keep clear of explosions. Both weapons can hurt you within four tiles. Medikit pickups restore 30 health, up to 100. Mines trigger nearby and can set off other mines. You can destroy smileys and skulls by shooting them.

**Preview audio** — Adjust **Effects** and **Music** independently. Choose **Off** to stop music. Game 1–4 and Extra 1–3 are local labels for the seven disc streams. The selected track loops. **P** and **M** suspend audio, and **Esc** stops it. The first track may take a moment to load over Wi-Fi. Some sound triggers are approximations, including enemy hits and player damage.

If controls are missing, rerun extraction and upgrade with `effects.json` and `track0.mp3` through `track6.mp3` in `pi/ramraid-data/`. The browser fetches these files through the editor on your LAN.

Try **Victory Lane** with its stationary face. Walk straight through the 16 yellow smileys until power reads 160. Stop near X = 40 and fire ten gun hits at the face. Release **Space** when the face is defeated to avoid wasting ammunition. Wait for the portrait to change and the result screen to show **Target reached**. Avoid firing down the lane before collecting the smileys. Existing mazes use their saved target and face setting. Drafts use 100 power and a moving face when a route is available. You can also explore a draft without a face.

**Face behaviour** — A moving face follows the patrol even when hit. A stationary face can still hurt you. Within half a tile on each axis it can inflict 30 damage and push you away. Stay clear during the roughly four-second portrait change, even after the last shot. The game checks contact throughout that sequence. You can still move and collect power. The preview compares your final power with the maze target and replays the change in close-up. The replay is harmless. Press **R** to try again.

**Doors and switches** — Move within one tile of the centre of a switch on both axes. The **E** prompt appears even if the switch is behind you. Press **E** once. Press **M** to check the passage on the map. Amber means closed and green means open.

- Regular switches open the passage assigned with **Link passage**, which may be elsewhere in the maze.
- Blue, yellow and red switches require the matching key. Power switches require at least 100 power. You keep the key or power.
- Purple switches (type 51) make their own wall passable. Walk through the changed surface. No separate link is needed.

Switches stay open until you restart or leave the playtest.

**Enemy behaviour** — Both graphic modes use the enemy decision routines from your extracted `level02.cai`. The route overlay shows planned turns. During play, an enemy can interrupt its patrol to attack. Try a Drone patrol behind a wall, then step into view. For a ranged test, place Girl facing you down a corridor and compare with a wall across it. Press **M** to inspect positions and **R** to restart. Victory Lane has no enemies to test.

The original graphics mode uses the animation selected by each enemy. The schematic view uses symbols.

The preview shows all placements and uses league health and damage values. Timing, movement, line of sight, knockback, projectile collisions, sprite angles, lighting and the appearance of activated passages remain approximate. Unrecognised wall materials use schematic artwork. Confirm final gameplay on the CD-i.

#### Face and enemy patrols

1. Open a maze. In **Inspect**, click a sprite or choose its name and starting coordinates under **Patrols**. **Find selected** zooms to it. The selected route is gold. Uncheck **Show all** to hide other routes. The **Patrols** checkbox toggles the entire overlay.
2. Select **Draw patrol**. The first point is the selected sprite. Click grid intersections to add horizontal, vertical or 45° diagonal segments. **Undo** removes the last change. The game shares one navigation grid between sprites. Two paths can cross straight through a point, but they cannot require different turns there.
3. Click the starting point or **Close loop** to finish. For a shuttle, click one endpoint and close the loop. **Reset route** removes the selected custom route. Use it before moving the sprite. Erasing a sprite also removes its custom route.
4. Save using **Save league changes** or **Add to league…**. JSON keeps unfinished routes. Compiling a native map requires closing every loop. **Stationary face** pauses only the face. The overlay still shows its planned route.

**Bug, Crash, Boy, Girl, Surfer and Drone** support custom routes. Mines and Viruses have no confirmed patrol callback. Arrows show the base route. Combat and conditional turns can change actual movement. Some original Bugs, Boys and Girls wait in place. Drawing a route clears their wait flag on export. If the editor finds no safe loop, draw one explicitly. Only the face gets an automatic fallback.

**Inspect an original route** — Open Digital Fortress. Select **Drone · 39, 30**, then **Find selected**. To try a shorter route, choose **Draw patrol**, click (38,30) and **Close loop**. Use **Add as new maze…** to test a copy.

**Test two enemy routes on your CD-i** — Open an unmodified Victory Lane layout. Keep the smileys and place the following enemies using the palette. For each one, choose **Draw patrol**, click its turns in order and choose **Close loop**.

| Enemy | Place at | Turns before closing |
|---|---|---|
| Bug | (29,31) | (29,33) |
| Drone | (35,31) | (37,31) → (37,33) → (35,33) |

Choose **Add as new maze…** and name the copy **Patrol Lab**. Choose an opponent, 100 power and **Stationary face**. Reload the page and reopen the saved copy. Verify both routes, then challenge the owner on the CD-i. Watch from the start before approaching. The Bug should shuttle across the corridor and the Drone should follow a square. See the [initial hardware observations](#hardware-result-for-issue-02).

**Face test on your CD-i** — Use a copy of Victory Lane with the face at (42,32). Click (43,32), (43,31), (42,31) and **Close loop**. Check the coordinates below the canvas while hovering. Publish, refresh the editor and reopen the maze to verify the square. Raid it from a different account. From the start, watch the face move away, sideways, back and sideways again.

For a moving face the Pi keeps an existing safe route. If a custom layout lacks one, it tries a short patrol on the download copy and logs `RAM RAID face patrol added`. If there is no safe space, it logs `RAM RAID no safe patrol, using stationary face`. Leave a clear grid point on each side of the face. This automatic fallback only changes the download. Hand-drawn routes are saved with the design.

#### Update a maze

Open a league maze to see its ID, owner, power and face movement. Slot 0100 is Victory Lane. Slots 0101–0106 are disc layouts.

- **Edit maze settings** changes the title, owner, power and face movement on any slot, including 0100. **Save settings** keeps the layout and its unsaved edits separate. A change expires outstanding raids on that maze and updates both owners’ standings immediately.
- **Save league changes** publishes your edits for the next download. **Discard edits** reloads the saved design. **Reset design** removes a published edit and returns to the first design.
- **Add as new maze…** creates a separate maze from the current design. Choose its own title, owner, power and face movement.
- To use a draft in an existing slot, select **Replace league maze…** and confirm the destination. Replacing or resetting a design keeps the title, owner, power and face movement.
- **Delete maze…** removes the maze and its power from the league immediately. Pending raids expire. The Pi retains its title, ID, design, edits and history. **Restore deleted maze…** returns it to its last owner with the same power. The [Victory Lane reset command](#victory-lane) can also bring back slot 0100.

#### Manage players

Open **Manage players** between calls. Choose **+ Add player** or select an existing name. New players start at zero power. Give each a unique name of 1–12 letters or digits and choose Chris or Paul. The player type stays fixed after creation.

- **Computer opponent** requires no login. Give the opponent a maze through **Edit maze settings**.
- **CD-i player** uses the Aberdeen subscriber ID, for example `12345`. Enter it exactly as on the CD-i. The Pi adds the `cdo` prefix and stores only a digest. Leave the field empty when editing to keep the current ID. Replacing it moves profile access and invalidates outstanding challenges by that player. Use dummy IDs on this private network.
- **Delete player…** permanently removes the profile from play and frees the name and subscriber ID. Select a recipient for all active and recoverable mazes first. Only active mazes count towards power. Historical results retain the old league ID. Keep at least one player.

The form below is set to **+ Add player**. For an existing player, select their name in the first dropdown before changing any fields.

![Manage Players dialog with Add player, type, name and face controls](../screenshots/guide/editor-players.webp)

#### Back up the league

Between calls, close the editor and stop both services before copying the entire `/var/lib/cdi/` directory. It contains the database with added mazes and their original designs, plus `maps/` with published edits. The disc originals remain under `/opt/cdi/ramraid-data/`. For a gateway with both services running, use these commands on the Pi.

```sh
snapshot=$(sudo mktemp -d /var/backups/cdi-league-XXXXXXXX) &&
sudo systemctl stop cdi.service cdi-editor.service &&
sudo cp -a /var/lib/cdi "$snapshot/league" &&
echo "$snapshot/league"
sudo systemctl start cdi-editor.service cdi.service
```

This manual snapshot covers the league only. The upgrade script also backs up the software, configuration and editor credentials.

### RAM RAID league

The installer creates a private directory for
`/var/lib/cdi/ramraid.db`. The upgrade script backs up this directory alongside the old software. The league stores ownership separately from the TOML settings.
The database stays on the Pi across calls, reboots and upgrades.

#### Open the league

Use your usual CD-i subscriber ID. Select **The Game** on the main menu and scroll down past the introduction. The **RAM RAID** link appears before the practice options.

| 1. Open Game Options | 2. Scroll down to RAM RAID |
|---|---|
| ![Game Options introduction on the Issue 02 disc](../screenshots/guide/game-options.webp) | ![RAM RAID link below the introductory text](../screenshots/guide/game-intro.webp) |

| 3. Choose RAM RAID for network play | 4. Open the league on the Pi |
|---|---|
| ![Game menu with RAM RAID, Practice Arena and More Practice](../screenshots/guide/game-links.webp) | ![RAM RAID league home offering Register now and League table](../screenshots/guide/league-home.webp) |

You can also enter `http://10.77.0.1/ram.htm` in **Goto**. **League table** lets you inspect the current standings before registering. An asterisk marks a computer player. The example below shows an existing league, so its totals differ from the starting values.

<details>
<summary>View an example league table</summary>

![Example league table showing rank, raider, power and maze count](../screenshots/guide/league-table.webp)

</details>

#### Register a player

Choose **Register now**. Enter a unique name of 1–12 ASCII letters or digits, choose **Chris** or **Paul**, then select **Create raider**. Names must be unique regardless of case. The six regular league layouts use the selected player and owner faces. Slot 0100 uses fixed faces and defaults to a stationary target.

| Choose a name and a face | Check the welcome page and open League table |
|---|---|
| ![Register a RAM Raider form with the name, face choices and Create raider button](../screenshots/guide/league-register.webp) | ![New raider welcome page showing zero mazes and zero power](../screenshots/guide/league-welcome.webp) |

The Pi assigns an ID automatically, starting at `ra001` for the first additional player created here or in the editor. All new players start with zero power and no mazes. Redial with the same subscriber ID to recover your profile. Anyone using the same dial-in name shares the profile, regardless of password.

Return to **RAM RAID home** to see **My mazes** or **League table**. Select a raider to see their holdings. Equal totals share a rank. A fresh installation starts with these five computer players.

| Computer | Initial mazes | Power |
|---|---|---:|
| MAINFRAME | Data Prison, Digital Fortress, Victory Lane | 340 |
| BITMASTER | Memory Bank | 110 |
| CYBERMAN | Circuit Breaker | 110 |
| PHANTOM | Silicon Valley | 100 |
| MATRIX | System Failure | 110 |

**Existing leagues** keep one active owner per layout. The most recent recorded winner who still owns a copy takes priority. Tied timestamps use the higher challenge ID. Without a recorded winner, an existing human owner takes priority. Otherwise the Pi keeps an existing computer owner, preferring the initial assignment for Memory Bank and Circuit Breaker. Remaining ties use the earliest holding ID. If nobody owned Silicon Valley, PHANTOM receives it. Extra copies are retired and their reports retained. Existing owners can therefore have different totals from a fresh install.

Power is the sum of all owned maze values, including zero for players
without mazes. Practice games on the disc remain
unranked. To check the installed database between calls, run
`sudo -u cdi python3 /opt/cdi/league.py`. This prints the raider count,
including computer players.

### Challenge an opponent

With the game assets installed, look for
`RAM RAID league layouts ready 7`. Log in with your registered subscriber
ID. Go to **League table**, select **MAINFRAME**, then **Digital Fortress**.
The confirmation page shows the current owner, maze power and your
league power. Select **Start Raid** within 180 seconds or choose **Cancel**
to clear the redial. If a link expires, reopen the opponent profile.

For the original layout, the journal should show `RAM RAID challenge armed 0102`
and, on the second call, `RAM RAID challenge map 0102 ready 32 fragments`.
Expect two fragments
per face and 40 SBL fragments. The face moves by default in slots 0101–0106. Custom layouts can change the fragment count.

After winning, choose **Register Victory** and follow the [report link](#ram-raid-report) with the same
subscriber ID before selecting another challenge. Reach at least the
maze value (minimum 100) to take ownership. Digital Fortress requires
110. Even a run worth 160 transfers exactly 110 league power from its
owner to you. A lower score leaves ownership unchanged. Refreshing a
reported result cannot award it again. Attempts from before scoring was introduced remain unranked.

Ranked reports log `RAM RAID league maze transferred` or
`RAM RAID league below target`.

### Victory Lane

The first time the Pi finds a verified `victory.map`, MAINFRAME receives the maze. Reinstalling or restarting preserves the current owner, including a player who won the earlier temporary ranked version.

**1. Select the maze.** In **League table**, open **MAINFRAME** and choose **Victory Lane**. If it has changed hands, open the current owner's profile instead. On the confirmation page, **Need** is the required rating and **League** is your current league power.

| Choose the 110-power maze | Check the target before Start Raid |
|---|---|
| ![MAINFRAME profile listing Data Prison, Digital Fortress and Victory Lane](../screenshots/guide/raid-opponent.webp) | ![Victory Lane confirmation showing Need 110, League 0 and Start Raid](../screenshots/guide/raid-confirm.webp) |

**2. Let the game redial.** Choose **Start Raid** within 180 seconds. The browser disconnects and the game calls the Pi. Wait for all four progress bars. The modem normally disconnects before you start moving. If the download stalls, [compare the screen with the journal](#test-on-the-cd-i).

![RAM-RAID Initiated download with progress bars for the map, enemy movement, other users and user data](../screenshots/guide/raid-download.webp)

**3. Capture the face.** Walk down the corridor and collect all 16 smileys. The first image shows 150 power with one smiley still ahead. At 160, stop short of the stationary face and fire until the portrait changes. Wait for the animation to finish.

| Collect the last smiley | The portrait changes after capture |
|---|---|
| ![Stationary face beyond the last smiley in Victory Lane with 150 power](../screenshots/guide/raid-face.webp) | ![Changed portrait after capture with 160 power on the HUD](../screenshots/guide/raid-capture.webp) |

**4. Register the result.** Choose **Register Victory** to return to the browser. **Replay Level** starts another attempt. On the report page, scroll down and follow the **here** link to submit your rating.

| Register Victory | Scroll down the RAM RAID Report |
|---|---|
| ![Positive User Access Acquired with Register Victory and Replay Level buttons](../screenshots/guide/raid-register.webp) | ![RAM RAID Report congratulating the player on completing the raid](../screenshots/guide/raid-report.webp) |

| Select the underlined here link | Check for Maze conquered! |
|---|---|
| ![Report text with the here link for submitting the power rating](../screenshots/guide/raid-submit.webp) | ![Maze conquered result showing a rating of 160, target of 110 and league gain of 110](../screenshots/guide/raid-result.webp) |

**5. Verify the transfer.** The 160-point run clears the target of 110. The maze is worth 110 league power, so the new owner goes from 0 to 110 and MAINFRAME drops from 340 to 230. Open **League table** and select your name, or choose **My mazes** from the league home page.

| The new owner shares third place in this league | Victory Lane appears under Mazes owned |
|---|---|
| ![Updated league table with the new owner tied for third at 110 power](../screenshots/guide/league-updated.webp) | ![Player profile showing Victory Lane under Mazes owned](../screenshots/guide/league-holdings.webp) |

**To repeat the demo**, run this on the Pi between calls.

```sh
sudo -u cdi python3 /opt/cdi/league.py --reset-victory
```

Resetting slot 0100 assigns 110 power to its original owner (ID `zz001`), even if renamed. If that player was deleted, the Pi chooses the first remaining computer by ID, then the first remaining human if needed. The title, movement and layout stay as edited. Pending Victory Lane challenges expire, and previous reports cannot transfer it again. Other holdings, profiles, report history and published maps stay intact. Reopen the new owner’s profile to get a fresh link. To undo edits to the maze itself, use **Reset design** for slot 0100 in the LAN editor.

| Maze | Disc layout | Network ID | Fragments |
| --- | --- | --- | --- |
| Victory Lane | Generated | 0100 | 7 |
| Silicon Valley | 000 | 0101 | 49 |
| Digital Fortress | 001 | 0102 | 32 |
| Memory Bank | 002 | 0103 | 37 |
| Data Prison | 003 | 0104 | 35 |
| Circuit Breaker | 004 | 0105 | 40 |
| System Failure | 005 | 0106 | 43 |

Only registered raiders can challenge other owners. You cannot challenge
your own holdings. Each maze belongs to exactly one owner. A missing disc layout appears offline. Profiles show eight mazes at a time. Added mazes have variable fragment counts.

### Test on the CD-i

Connect normally, then follow the disc's online RAM RAID link. The original
`http://www.cd-online.co.uk/maze/homepage.html` and the short Goto address
`http://10.77.0.1/ram.htm` both open the local launch page. FrogFind remains
the default login page. No TOML changes are needed.

Look for `RAM RAID homepage /maze/homepage.html` or `RAM RAID homepage /ram.htm`
in the service journal. For **Practice Arena** and **More Practice**, use
the disc's RAM RAID menu. Both games launch locally.

On the CD-i, choose the [Victory Lane challenge](#victory-lane). On the Pi, watch the journal. Check for
`RAM RAID next call armed for 180 seconds` before selecting **Start Raid**.
Use **Cancel** if you change your mind. The hint applies to the next answer
attempt, even if it fails. If you see the old page, reopen `http://10.77.0.1/ram.htm` in Goto.

The browser hangs up and the game calls back. The normal service restart
between the calls is expected. In tone mode, look for `RAM RAID answer delay
4 seconds` before the answer. Only armed calls cap the configured delay at
four seconds. Install `dial.py` and `tone.py` together because the delay moved
from the tone listener into the call handler. Look for `RAM RAID redial login`, then
`RAM RAID address sent`, the first SLIP packet and `RAM RAID UDP request header`.
For the original Victory Lane, look for `RAM RAID sent map 0100 fragment 1/7` through `7/7`. Expect two
fragments per face and 40 SBL fragments. The counts in the journal start
at one. A repeat means the player requested that fragment again. If the
first UDP header appears without a sent fragment, check the installed
assets and nftables rules. The player normally hangs up before gameplay.
A hangup shortly after `RAM RAID sent SBL 001 fragment 40/40` is expected.

If it stalls, save the journal from the last map fragments
through carrier loss. `RAM RAID skipped queued retry` marks a duplicate
with a newer request waiting. For faces and SBL, `RAM RAID SLIP in` shows
the request before Linux handles it and `RAM RAID SLIP out` shows a reply
written to the modem. Neither confirms receipt on the player.

### RAM RAID Report

After a network game, select **here** on the report screen while the Pi
is ready to answer another call. A zero result can return directly to
the homepage. For a recognised `/cgi-bin/gamend.pl` query the Pi displays
the power rating locally. The journal records the route, query length
and whether a rating was recognised. A valid ranked report can transfer the challenged maze and update standings.
On the CD-i 450, a Victory Lane win produced a 36-character report and the browser displayed power rating 160.

## FrogFind search and reader

### Open a URL from Goto

Enter `http://example.org/` directly in **Goto** and select **Continue** if FrogFind asks. Leave `[sites]` empty to use the reader for ordinary public hostnames. No configuration change or restart is needed for each new site. Use `http://` on the player, or paste a full HTTPS URL into the FrogFind homepage form. The player cannot make a modern TLS connection itself.

The Pi sends the hostname, path and query to FrogFind over HTTPS, including for links to unlisted sites from direct pages. Use only public URLs. Keep private links, passwords and tokens out of Goto. IP addresses, single names and common local suffixes such as `.local` are outside this automatic route. Built-in CD-Online addresses still work locally. Entries in `[sites]` bypass the reader.

The Goto editor accepts up to 100 single-byte characters, including the scheme. Use the homepage form for longer public URLs. The Pi accepts form input up to 800 characters, but the player may impose its own limit.

### Search and navigation

The login homepage contains the FrogFind logo, a search field, **Go** and the original credits. Enable Images to see the logo. To reopen the form, enter `http://10.77.0.1/frog.htm` in Goto. Type search terms or a complete public HTTP or HTTPS address. Choose **Continue** if FrogFind asks.

The Pi sends queries to FrogFind over HTTPS. It strips scripts, styles, images and forms from the returned article or search results. **Next** within an article opens another page of text already on the Pi. A search result labeled **Next Page** can fetch more results. Use **Back** to return to the previous page.

| Next continues the results on the Pi | A linked article in the reader |
|---|---|
| ![FrogFind results for cdi with page 1 of 2 and a Next link](../screenshots/guide/web-results.webp) | ![CD-i article in the reader with links to Philips and related topics](../screenshots/guide/web-article.webp) |

### Which links get shortened?

Issue 02 hardware accepted a **158-character** test link and truncated one at 159. The Pi measures the complete ASCII address it will send, including `http://`, the hostname, encoded path and query.

- Ordinary public links up to 158 bytes keep the website address. For HTTPS destinations the player sees HTTP and the Pi remembers the original FrogFind target.
- Longer addresses become local links such as `http://10.77.0.1/f1234abcd.htm`.
- Search navigation, confirmation screens and destinations that would conflict with another route can use a local action URL. The same length rule applies to these actions. **Next** within a split article always opens a stored page.

The Pi shares 2,048 cache entries between reader mappings, short links and stored pages. A new call clears them. If a link expires, repeat the search to recover the original HTTPS destination or confirmation parameters. Direct sites in `[sites]` serve their own HTML without this processing.

### Reading the web journal

Run `sudo journalctl -fu cdi.service` while browsing. These examples show how to read the log. Counts vary with the upstream content.

| Event | Meaning |
|---|---|
| `DNS reader` | The Pi supplied a temporary address for the reader. A cached hostname may skip DNS. |
| `DNS local` or `DNS direct` | A built-in service or a configured direct site matched. `DNS unknown` means the gateway could not assign an address. |
| `Goto via FrogFind` | The Pi matched a reader hostname. Both typed addresses and ordinary article links can take this route. |
| `FrogFind search` or `FrogFind reader` | The Pi started a request to FrogFind. A local confirmation or shortened link can reach this step without a Goto event. |
| `FrogFind response 114 links 1 shortened 5 pages` | The response yielded 114 distinct link targets, one shortened target and five text pages. These are counts for the response, not the link you just clicked. |
| `Direct HTTP fetch` | Direct fetch. Remove the entry from `[sites]` and restart between calls if you intended to use FrogFind. |
| `HTTP 200 written` | The Pi wrote the response. A cached **Next** page can produce this log without an upstream request. Check the screen for successful rendering. |
| `HTTP error 403` | The destination or request path did not match an allowed route. After reconnecting, retry once the player's cached DNS entry expires. |
| `FrogFind failed` or `Fetch failed`, then `HTTP error 502` | Read the preceding reason. An expired link needs a fresh search. For DNS or TLS errors, check the Pi's network and clock. |

For a quick check, open `http://example.org/`, then `http://en.wikipedia.org/wiki/CD-i` and follow an article link. Try **Next** and **Back**. A page with many external links such as `http://news.ycombinator.com/` may exercise shortening. Zero shortened links is normal when all addresses fit. The journal does not identify a specific shortened link click.

## Testing the Pi web connection without dialing

The `--check-web` command tests a configured direct site only. For an optional test, add `"example.org" = "https"` under `[sites]` in `/etc/cdi.toml`. Remove that line after the check to keep example.org on the automatic FrogFind route for future calls.

Run `sudo -u cdi python3 /opt/cdi/gateway.py /etc/cdi.toml --check-web example.org`. The process checks a configured origin with the same fetch function as the live gateway. It leaves the serial device and service alone. For DNS errors check the Pi's resolver and Internet connection. For certificate errors compare the printed UTC time to the correct time and check the Pi's CA certificates. Keep TLS verification enabled. A successful result verifies the Pi can fetch the page. The journal separately reports successful writes to the player and failures.

## 4. Enable real mail and web access

**Upgrading from the earlier read-only mailbox?** The CD-i Bin can delete messages from the provider on sync. Use a dedicated test mailbox and check the provider’s retention settings first.

### Receiving email

Enable POP3 access at the provider. Keep the original mail server settings on the CD-i and use dummy login values. Edit the existing `[mail]` section in `/etc/cdi.toml` on the Pi. Keep provider credentials out of the repository and off the player.

| Setting | Value |
| --- | --- |
| `host` | POP3 hostname, e.g. `mail.eclipso.de`. Leave empty for a simulated empty mailbox. |
| `user` | Provider login. Use the full email address for eclipso and for SMTP. |
| `password` | Password accepted by the provider for mail clients. |
| `smtp_host` | Optional [outgoing mail server](#sending-email). |

The Pi connects using verified TLS on port 995 and POP3 USER/PASS. OAuth-only accounts require an adapter. Restart `cdi.service` between calls after changing settings.

From **E-mail**, select **Update mail**. Once the count appears, select **In Box**, highlight a message and choose **Read**.

| Update mail checks the mailbox | The In Box shows the new count |
|---|---|
| ![Electronic Mail with Update mail selected and no incoming count yet](../screenshots/guide/mail-overview.webp) | ![Updated In Box showing two messages](../screenshots/guide/mail-updated.webp) |

### Deleting mail on the server

The CD-i Bin acts on the real POP3 mailbox. No separate storage or configuration is required. Refresh the inbox before selecting a message, especially after an upgrade or after changing mail in webmail. POP3 numbers can change across sessions. For the first test use a disposable message and check the result in webmail.

The Pi forwards each DELE to the provider and logs `POP3 provider marked for deletion`. A successful QUIT from the player commits pending deletions and the gateway logs `POP3 provider confirmed deletions`. RSET cancels the pending changes. If the player disconnects before QUIT, the Pi closes the provider connection without committing. If confirmation is lost after sending QUIT, check webmail before attempting another deletion. The gateway does not retry automatically. Do not rely on a recoverable Trash copy.

### Message display and replies

**Known limitation.** Issue 02 can still show “letter truncated” even when the visible message is short. Use webmail to check the full text. The journal records LIST, TOP, RETR and compact letter events without message content.

The gateway decodes quoted-printable and base64 plain text. It prefers the inline plain-text part of multipart mail and passes through HTML-only mail. Converted text uses Latin-1 with question marks for unsupported characters. Full-message retrieval is limited to 256 KiB. For TOP, the Pi caps the requested preview at 100 body lines.

On LIST, the Pi checks up to ten messages between 4,096 bytes and 256 KiB for a shorter plain-text version. It keeps compact copies in memory for that POP3 session only. Longer or incomplete messages retain their original listing size. STAT reports the provider total.

The CD-i stores only 60 characters of the sender and alters angle brackets. The gateway simplifies single From and Reply-To fields to bare mailboxes. Check the recipient on the CD-i before sending. A cached letter may retain the original sender. SMTP response logs omit addresses and message content.

| Highlight the message and select Read | Check the sender before choosing Reply |
|---|---|
| ![First message highlighted with the pointer on Read](../screenshots/guide/mail-selected.webp) | ![Read Message with the test message and Reply button](../screenshots/guide/mail-read.webp) |

### Sending email

Run `sudoedit /etc/cdi.toml`. Set the following key inside the existing `[mail]` section for [eclipso](https://www.eclipso.eu/pop3-imap-smtp-settings/). Keep the existing POP3 settings. Other providers need authenticated implicit TLS on port 465 with the same login for both services. The username must be the full sender address. Leave smtp_host empty or omit it to disable sending.

```toml
smtp_host = "mail.eclipso.de"
```

Test the provider login without submitting mail. After a successful check, restart the service to enable the SMTP listener.

```sh
sudo -u cdi python3 /opt/cdi/gateway.py /etc/cdi.toml --check-smtp &&
sudo systemctl restart cdi.service
sudo journalctl -fu cdi.service
```

Keep the original CD-i server settings and use dummy credentials. Keep the modem on an isolated cable accessible only to trusted users. On that link the player submits plain text without separate SMTP authentication. Anyone with dial-in access can send as the configured account. The Pi rebuilds the message with your actual email address as From and sends to one ASCII recipient. It treats the CD-i subject and body as Latin-1, converts to UTF-8 and limits incoming message data to 256 KiB. No attachments or additional recipients are supported.

When replying, the player fills in the recipient and quotes the original message. Type your reply, select **OK** and run **Update mail** to send messages waiting in **Out Box**.

![Compose Message with the recipient, reply subject and quoted text](../screenshots/guide/mail-reply.webp)

For a first test, compose a short plain-text message addressed to yourself. Look for `SMTP provider accepted message` and check webmail for delivery. If the journal reports an unknown outcome, check delivery before retrying. The Pi has no outbound queue and never retries automatically. Provider acceptance does not guarantee delivery.

### Web access

For direct access from Goto without FrogFind, add up to 254 trusted lowercase hostnames to `[sites]` using the example format. Use `"http"` or `"https"` and restart the service between calls. Always type http:// on the CD-i. The Pi uses the configured upstream scheme per host, validates HTTPS certificates, and serves the result to the player over the private cleartext link. The local DNS server gives each configured origin a distinct 198.18.1.x address. Linux SO_ORIGINAL_DST recovers this address after translation, even for HTTP/1.0 requests without Host. Other eligible hostnames use the [automatic reader](#open-a-url-from-goto). Only GET is supported.

The Pi accepts HTML, plain text, JPEG and GIF responses up to 256 KiB before and after gzip decoding. The Pi accepts same-host redirects on standard ports, including HTTP to HTTPS upgrades. It rejects HTTPS downgrades and stops after five fetch attempts. Cross-host redirects, JS rendering, HTTPS links on the player, forms, cookies, headers for authentication and modern page conversion are outside this prototype. Avoid entering sensitive information or visiting untrusted sites on this legacy browser.

## 5. Automatic answering

Use `answer = "tone"` for the DreamPi wiring or `"ring"` for a PBX. The `"manual"` setting needs an interactive terminal and cannot answer under this service. Set `carrier = true` after verifying that the modem drops DCD on disconnect. The service recreates the interface and starts a fresh process five seconds after each call. Check logs for configuration errors before leaving it running.

```sh
sudo systemctl enable --now cdi.service
systemctl is-enabled cdi.service
systemctl is-active cdi.service
```

The gateway and editor have separate boot settings. If you installed RAM RAID and want both services available after reboot, also run the following.

```sh
sudo systemctl enable --now cdi-editor.service
systemctl is-enabled cdi-editor.service
systemctl is-active cdi-editor.service
```

Expect `enabled` for startup and `active` for the running service. You only need to enable each service once. After a reboot, use `sudo journalctl -b -u cdi.service -u cdi-editor.service -n 40 --no-pager` to check the current boot for modem readiness and the LAN editor address.

Restart with `sudo systemctl restart cdi` after edits. Stop automatic answering with `sudo systemctl disable --now cdi`. The service removes its own interface and nft table. Do not run manual mode and the service together. If a separate firewall manager reloads its rules, check `sudo nft list table ip cdi_gateway` before using the gateway.

## Hardware result for Issue 02

These observations describe the tested setup. They do not establish which other models are compatible.

The Raspberry Pi 3 B+ and RD02-D400 on `/dev/ttyACM0` established SLIP using the Aberdeen profile. The first logged IPv4 packet went to the original mail server at `194.130.212.34:110`. The player displayed the FrogFind homepage and logo. Usenet reading worked and Mixmin accepted a post to `misc.test` with status 240.

The gateway was tested on the same hardware after upgrading and again after removing the obsolete credentials and sample site entries. The working configuration retained `[modem]`, `[mail]`, `[sites]` and `[news]`.

The cleanup upgrade also worked on the existing Pi installation. It required no new TOML entries, database changes or disc extraction for a system already running the browser playtest.

A later hardware check reported normal browsing with automatic Goto routing and hybrid links. The separate boundary test confirmed 158 characters passed and 159 were truncated. The diagnostic pages have since been removed.

With eclipso, the player reported new mail, displayed sender and subject, opened messages and stopped showing literal quoted-printable line markers after decoding. Composing, replying and deleting a message on the server worked on hardware. The “letter truncated” warning persists.

The CD-i 450 launched both practice games. The first network experiment served Practice Arena in slot 0100. That slot now holds Victory Lane. Registration, a Digital Fortress challenge and a ranked Victory Lane transfer worked. The LAN editor was reachable from a modern computer. The player also ran the automatic and hand-drawn face patrols.

**Initial enemy patrol check** — The first look at the two-enemy Patrol Lab test on the 450 was positive. More testing is needed across all six enemy types, especially when combat interrupts a route and when an enemy returns to patrol. The initial check did not establish a full ranked playthrough of Patrol Lab.

Run `python3 -m unittest -v` from the `pi` directory for offline tests. These use simulated mailboxes and do not send or delete real mail.

## Licence and notices

Copyright © 2026 Maarten Borms. The original gateway, league, editor and documentation are distributed under [GNU GPL version 3 only](LICENSE), without warranty. See the [third-party notices](NOTICE.md) for disc content, screenshots and software credits.

Both setup and upgrade install `/opt/cdi/LICENSE` and `/opt/cdi/NOTICE.md`. You can also read them from the links below the maze editor. The generated editor page includes data from your disc. Keep it private along with `ramraid-data/`.

<!--
SPDX-FileCopyrightText: 2026 Maarten Borms
SPDX-License-Identifier: GPL-3.0-only
-->
