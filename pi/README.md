# CD-i gateway setup and operations

Start with the [wiring and first-call guide](../README.md) if you have the full repository. This reference also works from the installer folder on the Pi. Commands run on the Pi unless marked otherwise.

[Install](#raspberry-pi-3-b-quick-start) · [Upgrade](#updating-a-working-slip-installation-with-mail-and-news) · [Settings](#configuration) · [Modem](#1-check-the-physical-link-first) · [News](#usenet-settings) · [RAM RAID](#ram-raid-downloads) · [Editor](#league-maze-editor) · [Web](#frogfind-search-and-reader) · [Mail](#receiving-email)

## Raspberry Pi 3 B+ quick start

Use a fresh Raspberry Pi OS Lite card with Python 3.11+, a normal SSH login with sudo access and a free USB serial port. Connect the original CD-i modem to the RD02-D400 USB voice modem through a private line voltage inducer. See [physical checks](#1-check-the-physical-link-first) for alternatives. Anyone with access to the modem line can use the enabled services.

For RAM RAID, first [extract the disc assets on your computer](../README.md#3-prepare-the-files-on-your-computer) and copy the entire prepared `pi/` folder. A plain Git checkout can run the web, mail and news gateway without disc assets.

| What you copied | Where to start on the Pi |
|---|---|
| Source folder copied to your home directory | `cd ~/pi` |
| Basic `cdi-pi.zip` from a committed revision | Install `unzip` if needed, then run `unzip ~/cdi-pi.zip -d ~/cdi-pi && cd ~/cdi-pi` |
| Private `cdi-ramraid*.zip` | [Upgrade an existing gateway](#ram-raid-downloads). These archives omit the fresh installer. |

For a new installation, run `sh setup.sh` as your normal user. The script installs dependencies, runs tests, creates the service account, installs the gateway and lists serial ports. Membership in `dialout` gives the service serial access for incoming calls. With extracted maps present, it also starts the [LAN editor](#league-maze-editor).

When `sudoedit` opens `/etc/cdi.toml`, check the modem port, leave both mail hosts empty and set `post_as = ""` for read-only news. Save and exit. The installer checks routes and TUN support, then sends ATZ and the configured initialization string. It leaves the modem gateway stopped. If the check fails, correct settings with `sudoedit /etc/cdi.toml` and rerun `sudo -u cdi python3 /opt/cdi/preflight.py` with the gateway stopped.

After `Modem ready`, set the [Issue 02 profile](#version-2-profile) and [start the first call](#3-first-aberdeen-call). Skip the manual installation.

## Updating a working SLIP installation with mail and news

Use this procedure between calls for the **base gateway**. Run the commands from a fresh copy of the complete `pi/` source folder or an unpacked `cdi-pi.zip`. For an editor or game asset update, use the [RAM RAID installer](#ram-raid-downloads) separately. It leaves `mail.py`, `news.py` and `preflight.py` untouched. Skip `setup.sh` on upgrades. The commands back up the installed software and configuration, install the matching Python modules including `web.py`, and verify that `/etc/cdi.toml` is unchanged.

Install `gateway.py` and `web.py` together from the same revision. The DNS and web handlers share routing information. No new TOML key is required for automatic browsing. The current SLIP service unit works unchanged for this update. If your installation predates news support, add the [news settings](#usenet-settings) before starting the update.

**Check the modem connection first.** The Pi accepts any dial-in and POP3 credentials. Anyone with access to the line can use the configured services, including deleting real mail. Keep the modems directly connected on a private line.

```sh
python3 -m unittest -v &&
backup=$(sudo mktemp -d /var/backups/cdi-XXXXXXXX) &&
echo "Backup saved in $backup" &&
sudo systemctl stop cdi.service &&
sudo cp -a /opt/cdi /etc/cdi.toml "$backup/" &&
sudo install -m 755 network /opt/cdi/ &&
sudo install -m 644 web.py ramraid.py league.py mail.py news.py dial.py tone.py preflight.py gateway.py /opt/cdi/ &&
sudo install -d -o cdi -g cdi -m 700 /var/lib/cdi &&
sudo -u cdi python3 /opt/cdi/league.py &&
sudo cmp /etc/cdi.toml "$backup/cdi.toml" &&
sudo -u cdi /usr/bin/python3 /opt/cdi/preflight.py &&
sudo systemctl start cdi.service
```

Save the backup path. The backup includes your provider credentials. Keep it private. If a command fails, check its output before continuing. Follow [the first call procedure](#3-first-aberdeen-call) to check the updated gateway with your existing configuration.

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

These commands apply only to the base gateway backup above. They restore installed code and TOML, leaving league data and editor settings alone. The RAM RAID upgrade has a different backup layout. In the same shell, use the backup from the base upgrade. In a new shell, first set `backup` to the saved directory path. This restores the previous software and replaces any configuration edits made since the backup.

```sh
test -n "${backup:-}" &&
sudo test -f "$backup/cdi/gateway.py" &&
sudo test -f "$backup/cdi.toml" &&
sudo systemctl stop cdi.service &&
sudo cp -a "$backup/cdi/." /opt/cdi/ &&
sudo cp -a "$backup/cdi.toml" /etc/cdi.toml &&
sudo systemctl start cdi.service
```

## 1. Check the physical link first

For the [DreamPi hardware setup](https://dreamcastlive.net/dreampi-tutorial/), keep the USB voice modem and line voltage inducer. Start with a clean Raspberry Pi OS Lite card. The original DreamPi daemon and this service cannot share the serial device. The tutorial lists Dell/Lenovo RD02-D400. Check the actual model.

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

The Dell needs a Linux driver exposing a usable serial modem with AT commands and data answer mode. A USB listing alone is insufficient. Prefer the stable /dev/serial/by-id path. A software modem that requires an unavailable driver needs a different modem. Check that no terminal, ModemManager session or getty is using the port.

### Version 2 profile

Select the first number **01224418025** (Aberdeen) on the CD-i, using tone dialing on the isolated line. The Pi answers on detection of dialing and does not check the number. The disc maps this entry to Pipex, provider 0. Enter any subscriber ID and password the player accepts, for example **12345** and **DDDDD**. The Pi discards the password. The league recognises a registered profile by a hash of the dial-in name. Use dummy values because the modem link carries them in plain text. If protocol selection is available choose SLIP. This profile was verified on Issue 02 hardware. Saved settings could change the protocol.

**Access control.** Anyone who can call the modem can read and permanently delete mail, send messages and post to Usenet when those services are configured. Keep the line private, including on a PBX.

## 2. Install and configure

**Manual alternative to `setup.sh`.** Skip this section if you ran the installer. Start in the copied source directory after the dependency and test commands above.

Use a dedicated Pi with no conflicting 10.77.0.1 or 10.77.0.2 address, cdi0 interface or cdi_gateway nft table. Commands assume a fresh installation. Network setup runs as root. The gateway runs as the cdi user. Keep /opt/cdi and the config writable only by root.

```sh
sudo adduser --system --group --no-create-home cdi
sudo adduser cdi dialout
sudo install -d -m 755 /opt/cdi
sudo install -m 644 gateway.py web.py ramraid.py league.py mail.py news.py dial.py tone.py preflight.py /opt/cdi/
sudo install -d -o cdi -g cdi -m 700 /var/lib/cdi
sudo -u cdi python3 /opt/cdi/league.py
sh install-ramraid.sh
sudo install -m 755 network /opt/cdi/
sudo install -m 644 cdi.service /etc/systemd/system/
sudo test -e /etc/cdi.toml || sudo install -o root -g cdi -m 640 example.toml /etc/cdi.toml
sudo systemctl daemon-reload
sudoedit /etc/cdi.toml
sudo -u cdi python3 /opt/cdi/preflight.py
```

The preflight modem probe sends ATZ and the configured initialization string. It resets the active modem settings. Expect “Modem ready”. If the combined command returns ERROR check the modem manual for supported DTR and carrier settings. Port speed is the USB serial rate, independent of the negotiated telephone speed.

Leave both mail hosts empty on the first test and set `post_as = ""` for read-only news. Keep `answer = "tone"` and select the correct Dell serial device. The dummy dial-in password travels over the isolated line in clear text.

## 3. First Aberdeen call

```sh
sudo systemctl start cdi.service
sudo journalctl -fu cdi.service
```

Wait for “Sending dial tone” before dialing. The gateway expects login, password and protocol responses. If “Expected SLIP” appears, check the player's saved protocol. If the player stalls at the protocol prompt, try protocol_prompt = false in /etc/cdi.toml and restart cdi.service. For optional packet summaries, install tcpdump with `sudo apt install tcpdump` and run `sudo tcpdump -ni cdi0 -tttt ip` while the service is running.

Read the journal from the top. Timestamps are seconds from process startup. `Carrier connected` confirms modem negotiation only. An unanswered prompt points to the login exchange. “Dial-in prompts complete, switching to SLIP” means the Pi sent the SLIP banner. “First inbound SLIP IPv4 packet” confirms the player sent IP data, and a DNS, HTTP or POP3 event confirms the request reached a local handler. DCD low means the modem reported loss of carrier. “Pi dropping DTR” is local cleanup, including after a timeout. The gateway omits login values. RAM RAID diagnostics include packet headers. Treat logs and captures as private. Share just the timestamped events if troubleshooting.

Use 10.77.0.2 for the player, 10.77.0.1 for DNS and mail where editable. The Pi intercepts UDP 53 and TCP ports 25, 80, 110 and 119 even with fixed provider addresses. The SMTP listener only starts when configured. Linux answers the redirected pings to 194.130.212.34 and 194.130.212.35. Check that your firewall permits this traffic.

Open http://10.77.0.1/ or http://www.cd-online.co.uk/ on the player. Both open the FrogFind homepage. Enter a search term and select **Go**. On failure compare packet summaries to logs. No packets after login suggests a serial prompt, address, carrier or framing issue. Do not share raw captures or mail contents.

Press **Ctrl+C** to exit the log view. After a successful call, [enable answering at boot](#5-automatic-answering). The LAN editor has its own service.

## Usenet settings

If an older configuration lacks `[news]`, copy that section from [example.toml](example.toml) and clear the prefilled `post_as` value before starting the gateway. Preserve your existing favorites and sender if you already have this section.

The standalone check requires at least one favorite. It requests the first group, checks up to 20 recent article numbers and reads one article. It never posts. Pass the TOML file explicitly, for example `python3 news.py example.toml` from the package directory. To test the installed configuration, run `sudo -u cdi python3 /opt/cdi/news.py /etc/cdi.toml`.

Use the [news section in example.toml](example.toml) to configure the service. All five settings are required. The gateway checks these keys before opening the modem. Restart the service between calls after editing `/etc/cdi.toml`.

| Setting | Meaning |
| --- | --- |
| `host` | Hostname for anonymous reading and posting with verified TLS on port 563. |
| `group` | Python regular expression matched against the entire group name. Names are limited to 100 ASCII letters, digits, dots, underscores, plus signs and hyphens. |
| `favorites` | Ordered group names for the picker. Each must match the pattern. An empty array leaves manual entry only. |
| `limit` | Maximum incoming post or reader response size in bytes. Use `131072` for 128 KiB. |
| `post_as` | Public sender address. Set an empty string for read-only access. The picker adds Post links when a sender is set. |

By default, the Pi connects anonymously to news.mixmin.net over verified TLS on port 563. Leave the Aberdeen news settings unchanged. The local reader allows GROUP, XOVER (up to 200 numbers) and ARTICLE. It defaults to a response limit of 128 KiB and status lines to 8192 bytes. It blocks credentials. A nonempty `post_as` enables posting. Replace the prefilled example sender before posting. Mixmin sees group and article requests. Articles retain their original encoding.

The FrogFind homepage has no Usenet shortcut. Use Goto to open `http://10.77.0.1/news.htm`. Select a favorite or enter a group name, press Go and follow the generated link. The original disc menu also works as a source of links. Try rec.games.video.classic first. Look for NNTP GROUP 211, XOVER 224 and ARTICLE 220 in the journal. A 411 means the server lacks that group. `NNTP XOVER 224 empty group` means the gateway recognized empty article bounds. If web links do nothing, try the same group from the disc's rec menu.

### Optional public posting

Keep `gateway.py`, `web.py`, `mail.py` and `news.py` together in the installed directory. In `sudoedit /etc/cdi.toml`, edit only the post_as line in the existing [news] section. Use an address you are willing to publish. Set `post_as = ""` for read-only access.

```toml
post_as = "reader@example.invalid"
```

Restart `cdi.service` between calls. Open `http://10.77.0.1/news.htm` and choose **Post** beside **misc.test** for a public test. The disc also has its own post and reply controls. The local form links use the disc's `post:` scheme. The player must select the group via NNTP GROUP before POST. Mixmin accepted a post from the physical CD-i in `misc.test`. Usenet replies have not been verified separately.

Sending makes the subject, message and configured address public. Mixmin may add identifying headers. The gateway replaces the CD-i From field, preserves reply References and accepts one selected group per message. Use plain ASCII text. The default maximum incoming article size is 128 KiB with lines up to 998 characters before dot stuffing. Omit lines containing only a period if the player does not escape them.

The Pi collects the message locally, then opens a new verified TLS connection. `NNTP POST 340 awaiting article` means the gateway is ready for the CD-i. `NNTP POST result 240` means Mixmin accepted the article. Propagation and moderation can delay visibility. If the journal reports an unknown outcome, check the group before sending again. The gateway never automatically resubmits an article. For reading, it can reconnect once after a lost connection before receiving a status reply and reselect the group when needed. The standalone `python3 news.py example.toml` check remains read-only.

## RAM RAID downloads

**Existing gateway only.** If you installed the extracted assets with `setup.sh`, skip to [testing on the CD-i](#test-on-the-cd-i). To update from prepared sources, run `sh upgrade-ramraid.sh` from the copied folder containing `ramraid-data/`. The ZIP procedure below is an alternative.

**On your computer**, place the raw Issue 02 ISO beside the top-level README. Run these commands from the repository root, replacing the login and address.

```sh
python3 -m research.package_ramraid
scp dist/cdi-ramraid.zip piuser@10.0.9.126:~/
```

The private archive includes all ten disc maps, two faces, one AI file and the editor. Keep it out of Git and public releases. For [Victory Lane](#victory-lane-test-for-maze-0100), add `--victory` and substitute `cdi-ramraid-victory.zip` in both transfer and extraction commands.

**On the Pi**, finish any call and save editor work. Install `unzip` if necessary. Run these commands as your normal login user. The installer tests the archive, backs up `/opt/cdi` and existing league data under `/var/backups/cdi-ramraid-*/`, then starts both services. It leaves `/etc/cdi.toml` alone. Keep the printed backup paths.

```sh
work=$(mktemp -d) &&
unzip -q ~/cdi-ramraid.zip -d "$work" &&
sh "$work/upgrade-ramraid.sh" &&
sudo journalctl -n 25 -fu cdi.service
```

Check for `RAM RAID league layouts ready 6` and the dial tone. Slot 0100 has 49 fragments with Practice Arena or seven when Victory Lane is present. A standard upgrade preserves an installed Victory Lane. If the
assets are absent or fail verification the browser, practice links and
other gateway services are still available. Run
`sudo -u cdi python3 /opt/cdi/ramraid.py` to check the installed files.

### League maze editor

From the repository root on your computer, run `python3 -m research.package_ramraid --extract`
with the raw Issue 02 ISO there. Add `--victory` for the optional test map
(Node.js 18+). Copy the whole `pi/` folder with its new `ramraid-data/`
directory to the Pi. Run `sh setup.sh` for a new installation or
`sh upgrade-ramraid.sh` for an existing gateway. The private RAM RAID
ZIP above also installs the editor on existing gateways. Upgrades keep
existing Victory Lane files and published maps.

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
modem link. To pin it to one LAN, use `CDI_EDITOR_IP=10.0.9.126 sh upgrade-ramraid.sh`
during installation, substituting your Pi's address. This saves the choice
in `/etc/cdi-editor.env`. Reserve the address in your router. If it changes,
edit that file and run `sudo systemctl restart cdi-editor.service`. An empty
file restores automatic selection. To turn the editor off, run
`sudo systemctl disable --now cdi-editor.service`. Reinstalling RAM RAID
enables it again.

1. Choose a destination under **League**. Slots 0101–0106 are shared by all
   owners of each layout. Optional 0100 affects ranked Victory Lane only.
2. Edit the loaded map or replace it with **Disc maps**, **New maze** or
   **Open JSON / .map**. Native imports use the editor's supported geometry
   and objects. Rebuilding custom geometry may change AI and visibility data.
3. Include a start, a face token and enough accessible power to meet the
   target. Each smiley gave 10 power in hardware tests. The editor cannot
   guarantee that a maze is winnable. Use **Save JSON** for a local backup.
4. Choose **Publish to Pi** and confirm the destination. The next ranked
   redial logs `RAM RAID custom layout`. Games already downloading keep
   their current map. League titles, values, owners and AI stay unchanged.
5. **Restore original** discards the published override. The Pi keeps
   original files in `/opt/cdi/ramraid-data/` and overrides in
   `/var/lib/cdi/maps/`. Back up that folder along with the league database.

### RAM RAID league

The [Victory Lane build](#victory-lane-test-for-maze-0100) adds an optional stationary target. The installer creates a private directory for
`/var/lib/cdi/ramraid.db`. The RAM RAID upgrade script backs up this directory alongside the old software. The league is independent of the map files and TOML.
The database stays on the Pi across calls, reboots and upgrades.

1. Dial in with your usual CD-i subscriber ID and open RAM RAID on the
   disc or enter `http://10.77.0.1/ram.htm` in Goto.
2. Select **Register now**, enter 1–12 ASCII letters or digits and choose
   Chris or Paul. The six regular league layouts use the selected player and owner faces. Victory Lane has fixed test faces.
   Names must be unique regardless of case. The first player receives
   ID ra001 and owns Silicon Valley worth 100 power.
3. Return to **RAM RAID home**. Select **My mazes** or **League table**.
   Select any raider to see their holdings. Five computer players start
   with 450, 330, 220, 120 and 110 power. Equal totals share a rank.
4. Redial with the same subscriber ID to recover the same profile.
   Different subscribers can register independently. Anyone using the
   same dial-in name shares the profile, regardless of password.
5. **Victory Lane Test** works before and after registration. Its fixed
   test IDs and power reports have no effect on the league.

Power is the sum of all owned maze values, including zero for players
without mazes. Practice games and the standalone Victory Lane Test remain
unranked. To check the installed database between calls, run
`sudo -u cdi python3 /opt/cdi/league.py`. This prints the raider count,
including computer players.

### Challenge an opponent

With the game assets installed, look for
`RAM RAID league layouts ready 6`. Log in with your registered subscriber
ID. Go to **League table**, select **MAINFRAME**, then **Digital Fortress**.
The confirmation page shows the current owner, maze power and your
league power. Select **Start Raid** within 180 seconds or choose **Cancel**
to clear the redial. If a link expires, reopen the opponent profile.

For the original layout, the journal should show `RAM RAID challenge armed 0102 Digital Fortress`
and, on the second call, `RAM RAID challenge map 0102 ready 32 fragments`.
Ignore the earlier startup message for slot 0100. Expect two fragments
per face and 40 SBL fragments. The face moves in regular league mazes. Custom layouts can change the fragment count.

After winning, choose upload and follow the report link with the same
subscriber ID before selecting another challenge. Reach at least the
maze value (minimum 100) to take ownership. Digital Fortress requires
110. Even a run worth 160 transfers exactly 110 league power from its
owner to you. A lower score leaves ownership unchanged. Refreshing a
reported result cannot award it again. Attempts from before scoring was introduced remain unranked.

Ranked reports log `RAM RAID league maze transferred` or
`RAM RAID league below target`.

**Temporary ranked Victory Lane**

With the Victory Lane package installed, run the following between calls.

```sh
sudo -u cdi python3 /opt/cdi/league.py --ranked-victory on
```

This adds one 110-power holding to MAINFRAME. Go to **League table**,
**MAINFRAME**, **Victory Lane**, **Start Raid**. Upload the result and
open the report link. A rating of 110 or more transfers the holding.
With starting totals, MAINFRAME goes from 560 to 450 and you go from
100 to 210. Redial and check **My mazes**. The homepage test remains unranked.

To retire just this holding and subtract its 110 power from its current
owner, run the following between calls.

```sh
sudo -u cdi python3 /opt/cdi/league.py --ranked-victory off
```

The change persists across restarts. Repeating `on` while active preserves
ownership. Turning it off then on starts a fresh test with MAINFRAME.

| Maze | Disc layout | Network ID | Fragments |
| --- | --- | --- | --- |
| Silicon Valley | 000 | 0101 | 49 |
| Digital Fortress | 001 | 0102 | 32 |
| Memory Bank | 002 | 0103 | 37 |
| Data Prison | 003 | 0104 | 35 |
| Circuit Breaker | 004 | 0105 | 40 |
| System Failure | 005 | 0106 | 43 |

Only registered raiders can challenge other owners. You cannot challenge
your own holdings. A missing optional layout appears offline. The same
layout can belong to several players as separate holdings. The **Victory
Lane Test** entry still uses slot 0100 with stationary AI.

### Test on the CD-i

Connect normally, then follow the disc's online RAM RAID link. The original
`http://www.cd-online.co.uk/maze/homepage.html` and the short Goto address
`http://10.77.0.1/ram.htm` both open the local launch page. FrogFind remains
the default login page. No TOML changes are needed.

Look for `RAM RAID homepage /maze/homepage.html` or `RAM RAID homepage /ram.htm`
in the service journal. Select **Practice Arena** first. Allow about 15 seconds
for the screen to go black and the game to start. Try **More Practice** on
another visit. Both links invoke the disc's local handler, so no HTTP request
is expected for the click itself.

Both practice links have launched on hardware. **Victory Lane Test** (or **Network Game Test** without the override) opens
a local confirmation page. Check for `RAM RAID next call armed for 180 seconds`
before selecting **Start Network Game** immediately. Use **Cancel test** if
you change your mind. The hint applies to the next answer attempt, even if it fails. If you see
the old page, reopen `http://10.77.0.1/ram.htm` in Goto.

The browser hangs up and the game calls back. The normal service restart
between the calls is expected. In tone mode, look for `RAM RAID answer delay
4 seconds` before the answer. Only armed calls cap the configured delay at
four seconds. Install `dial.py` and `tone.py` together because the delay moved
from the tone listener into the call handler. Look for `RAM RAID redial login`, then
`RAM RAID address sent`, the first SLIP packet and `RAM RAID UDP request header`.
For Practice Arena, look for `RAM RAID sent map 0100 fragment 1/49` through `49/49`. Victory Lane uses `1/7` through `7/7`. Expect two
fragments per face and 40 SBL fragments. The counts in the journal start
at one. A repeat means the player requested that fragment again. If the
first UDP header appears without a sent fragment, check the installed
assets and nftables rules. The player normally hangs up before gameplay.
Reports from the standalone test leave league standings unchanged.
The CD-i 450 downloaded all 93 fragments of the Practice Arena transfer and launched maze 0100.
The Practice Arena layout matched the editor and enemies moved normally.
On that call, `corrected Issue 02 UDP checksum` appeared for both player
face requests and all 40 SBL requests. A hangup shortly after
`RAM RAID sent SBL 001 fragment 40/40` is expected.

If it stalls, save the journal from the last map fragments
through carrier loss. `RAM RAID skipped queued retry` marks a duplicate
with a newer request waiting. For faces and SBL, `RAM RAID SLIP in` shows
the request before Linux handles it and `RAM RAID SLIP out` shows a reply
written to the modem. Neither confirms receipt on the player.

### Victory Lane test for maze 0100

Build with `python3 -m research.package_ramraid --victory` on the Mac
with Node.js 18+ and the Issue 02 ISO. Copy `dist/cdi-ramraid-victory.zip` to the Pi
and use its filename in the upgrade steps. The archive includes an editable
`victory.ramraid.json` and a verified `ramraid-data/victory.map`.
Look for **Victory Lane** on the launch page and seven map fragments
in the journal. The startup line should include `stationary face`.
For Victory Lane only, the Pi sets the face's forward speed to zero
in the downloaded SBL 001. Both faces and all 40 SBL fragments still
download. Collect the smileys, stop short of the face and fire the gun.
Allow the animation to finish. Choose upload to return to the browser, then follow the report link. Choosing Quit may skip score submission.

The original Practice Arena stays in place. The online slot selects
Victory Lane when the override is present. To restore the original
online maze between calls, retire any ranked Victory Lane holding and restart both services on the Pi.

```sh
sudo -u cdi python3 /opt/cdi/league.py --ranked-victory off &&
sudo mv /opt/cdi/ramraid-data/victory.map /opt/cdi/ramraid-data/victory.map.off &&
sudo systemctl restart cdi.service cdi-editor.service
```

### RAM RAID Report

After a network game, select **here** on the report screen while the Pi
is ready to answer another call. A zero result can return directly to
the homepage. For a recognised `/cgi-bin/gamend.pl` query the Pi displays
the power rating locally. The journal records the route, query length
and whether a rating was recognised. Standalone tests leave standings unchanged. A valid ranked report can transfer the challenged maze and update standings.
On the CD-i 450, a Victory Lane win produced a 36-character report and the browser displayed power rating 160.

## FrogFind search and reader

### Open a URL from Goto

Enter `http://example.org/` directly in **Goto** and select **Continue** if FrogFind asks. Leave `[sites]` empty to use the reader for ordinary public hostnames. No configuration change or restart is needed for each new site. Use `http://` on the player, or paste a full HTTPS URL into the FrogFind homepage form. The player cannot make a modern TLS connection itself.

The Pi sends the hostname, path and query to FrogFind over HTTPS, including for links to unlisted sites from direct pages. Use only public URLs. Keep private links, passwords and tokens out of Goto. IP addresses, single names and common local suffixes such as `.local` are outside this automatic route. Built-in CD-Online addresses still work locally. Entries in `[sites]` bypass the reader.

The Goto editor accepts up to 100 single-byte characters, including the scheme. Use the homepage form for longer public URLs. The Pi accepts form input up to 800 characters, but the player may impose its own limit.

### Search and navigation

The login homepage contains the FrogFind logo, a search field, **Go** and the original credits. Enable Images to see the logo. To reopen the form, enter `http://10.77.0.1/frog.htm` in Goto. Type search terms or a complete public HTTP or HTTPS address. Choose **Continue** if FrogFind asks.

The Pi sends queries to FrogFind over HTTPS. It strips scripts, styles, images and forms from the returned article or search results. **Next** within an article opens another page of text already on the Pi. A search result labeled **Next Page** can fetch more results. Use **Back** to return to the previous page.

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
| `DNS 198.19.` followed by an address suffix | The Pi supplied a temporary address for the reader. A cached hostname may skip DNS. |
| `Goto via FrogFind` | The Pi matched a reader hostname. Both typed addresses and ordinary article links can take this route. |
| `FrogFind search` or `FrogFind reader` | The Pi started a request to FrogFind. A local confirmation or shortened link can reach this step without a Goto event. |
| `FrogFind response 114 links 1 shortened 5 pages` | The response yielded 114 distinct link targets, one shortened target and five text pages. These are counts for the response, not the link you just clicked. |
| `GET example.org` | Direct fetch. Remove the entry from `[sites]` and restart between calls if you intended to use FrogFind. |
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

### Deleting mail on the server

The CD-i Bin acts on the real POP3 mailbox. No separate storage or configuration is required. Refresh the inbox before selecting a message, especially after an upgrade or after changing mail in webmail. POP3 numbers can change across sessions. For the first test use a disposable message and check the result in webmail.

The Pi forwards each DELE to the provider and logs `POP3 provider marked for deletion`. A successful QUIT from the player commits pending deletions and the gateway logs `POP3 provider confirmed deletions`. RSET cancels the pending changes. If the player disconnects before QUIT, the Pi closes the provider connection without committing. If confirmation is lost after sending QUIT, check webmail before attempting another deletion. The gateway does not retry automatically. Do not rely on a recoverable Trash copy.

### Message display and replies

**Known limitation.** Issue 02 can still show “letter truncated” even when the visible message is short. Use webmail to check the full text. The journal records LIST, TOP, RETR and compact letter events without message content.

The gateway decodes quoted-printable and base64 plain text. It prefers the inline plain-text part of multipart mail and passes through HTML-only mail. Converted text uses Latin-1 with question marks for unsupported characters. Full-message retrieval is limited to 256 KiB. For TOP, the Pi caps the requested preview at 100 body lines.

On LIST, the Pi checks up to ten messages between 4,096 bytes and 256 KiB for a shorter plain-text version. It keeps compact copies in memory for that POP3 session only. Longer or incomplete messages retain their original listing size. STAT reports the provider total.

The CD-i stores only 60 characters of the sender and alters angle brackets. The gateway simplifies single From and Reply-To fields to bare mailboxes. Check the recipient on the CD-i before sending. A cached letter may retain the original sender. SMTP response logs omit addresses and message content.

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

For a first test, compose a short plain-text message addressed to yourself. Look for `SMTP provider accepted message` and check webmail for delivery. If the journal reports an unknown outcome, check delivery before retrying. The Pi has no outbound queue and never retries automatically. Provider acceptance does not guarantee delivery.

### Web access

For direct access from Goto without FrogFind, add up to 254 trusted lowercase hostnames to `[sites]` using the example format. Use `"http"` or `"https"` and restart the service between calls. Always type http:// on the CD-i. The Pi uses the configured upstream scheme per host, validates HTTPS certificates, and serves the result to the player over the private cleartext link. The local DNS server gives each configured origin a distinct 198.18.1.x address. Linux SO_ORIGINAL_DST recovers this address after translation, even for HTTP/1.0 requests without Host. Other eligible hostnames use the [automatic reader](#open-a-url-from-goto). Only GET is supported.

The Pi accepts HTML, plain text, JPEG and GIF responses up to 256 KiB before and after gzip decoding. The Pi accepts same-host redirects on standard ports, including HTTP to HTTPS upgrades. It rejects HTTPS downgrades and stops after five fetch attempts. Cross-host redirects, JS rendering, HTTPS links on the player, forms, cookies, headers for authentication and modern page conversion are outside this prototype. Avoid entering sensitive information or visiting untrusted sites on this legacy browser.

## 5. Automatic answering

Use `answer = "tone"` for the DreamPi wiring or `"ring"` for a PBX. The `"manual"` setting needs an interactive terminal and cannot answer under this service. Set `carrier = true` after verifying that the modem drops DCD on disconnect. The service recreates the interface and starts a fresh process five seconds after each call. Check logs for configuration errors before leaving it running.

```sh
sudo systemctl daemon-reload
sudo systemctl enable --now cdi.service
sudo journalctl -fu cdi.service
```

Restart with `sudo systemctl restart cdi` after edits. Stop automatic answering with `sudo systemctl disable --now cdi`. The service removes its own interface and nft table. Do not run manual mode and the service together. If a separate firewall manager reloads its rules, check `sudo nft list table ip cdi_gateway` before using the gateway.

## Hardware result for Issue 02

The Raspberry Pi 3 B+ and RD02-D400 on `/dev/ttyACM0` established SLIP using the Aberdeen profile. The first logged IPv4 packet went to the original mail server at `194.130.212.34:110`. The player displayed the FrogFind homepage and logo. Usenet reading worked and Mixmin accepted a post to `misc.test` with status 240.

The gateway was tested on the same hardware after upgrading and again after removing the obsolete credentials and sample site entries. The working configuration retained `[modem]`, `[mail]`, `[sites]` and `[news]`.

A later hardware check reported normal browsing with automatic Goto routing and hybrid links. The separate boundary test confirmed 158 characters passed and 159 were truncated. The diagnostic pages have since been removed.

With eclipso, the player reported new mail, displayed sender and subject, opened messages and stopped showing literal quoted-printable line markers after decoding. Composing, replying and deleting a message on the server worked on hardware. The “letter truncated” warning persists.

The CD-i 450 launched both practice games and downloaded Practice Arena as maze 0100. Registration, a Digital Fortress challenge and a ranked Victory Lane transfer worked. The editor was reachable from a computer on the LAN. Custom layout publishing and restoration were tested locally. A complete published-layout playthrough on hardware remains unverified.

Run `python3 -m unittest -v` from the `pi` directory for offline tests. These use simulated mailboxes and do not send or delete real mail.
