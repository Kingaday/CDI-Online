# CD-i Online Pi

Use a Raspberry Pi to answer your Philips CD-i modem and bring **CD-Online Issue 02** back online. The Pi provides web browsing through FrogFind, Usenet, optional email and a local RAM RAID league. The CD-i runs the original disc unchanged. You can also [edit and playtest RAM RAID mazes](#edit-league-maps-on-your-computer) in a modern browser on your home network.

**First installation** · [Hardware](#1-connect-the-hardware) → [Pi setup](#2-prepare-the-raspberry-pi) → [Files](#3-prepare-the-files-on-your-computer) → [Install](#4-copy-and-install) → [First call](#5-make-your-first-call)

**Already running a gateway?** Go to [upgrades](#updating-an-existing-pi). For an installed system, see [everyday use](#everyday-use) or [troubleshooting](#troubleshooting).

## 1. Connect the hardware

**Tested hardware** — The working setup used a Raspberry Pi 3 B+, a Dell/Lenovo RD02-D400 USB voice modem, an original Philips CD-i modem and a Philips CD-i 450 for RAM RAID. These are examples. Other Pi models, modems and CD-i players can work if they meet the requirements below. Individual combinations may need different drivers or modem settings.

| Component | What to check |
|---|---|
| CD-i player | Runs **CD-Online Issue 02 – The Internet Game Issue** (DVC edition) and can dial through a compatible modem. Use the right modem cable for the player, a display and a controller. Check that Internet settings survive a restart. |
| Raspberry Pi | Runs Raspberry Pi OS with Python 3.11+, has a free USB port and connects to your network. Use storage and a power supply suitable for your model. |
| Pi-side modem | Linux exposes a serial port and the modem can answer data calls. The default direct connection also needs voice transmission and DTMF digit detection. [Check modem compatibility](pi/README.md#1-check-the-physical-link-first) before buying. |
| Telephone link | For the direct connection shown here, use RJ11 cables and a line voltage inducer. An isolated analog PBX with ringing uses a different answer mode. |
| Setup computer | Card reader, terminal, SSH and SCP. Use a modern browser for the editor. Internet access on the Pi is needed for installation and external services. |

With the equipment powered off, connect the two modems as shown.

```text
CD-i player ── Compatible CD-i modem
                      │ phone cable
               Line voltage inducer
                      │ phone cable
              USB voice modem ── Raspberry Pi ── Home router
```

**Keep this phone line isolated.** Never connect the powered loop to a wall phone socket or another powered port. The Pi generates the dial tone. Anyone who can dial in can use enabled services, including sending mail, deleting messages and posting publicly.

The [DreamPi hardware guide](https://dreamcastlive.net/dreampi-tutorial/) illustrates the modem arrangement. This project runs its own gateway on Raspberry Pi OS. Only one program can control the USB modem at a time.

## 2. Prepare the Raspberry Pi

**On your computer**

1. Use [Raspberry Pi Imager](https://www.raspberrypi.com/software/) to write **Raspberry Pi OS Lite (64-bit)** to a spare microSD card if your model supports that image. Otherwise choose a compatible Raspberry Pi OS Lite image. Use an OS with Python 3.11 or newer. Writing the image erases the selected card.
2. Choose a hostname such as `cdi-pi`, create a login, enable SSH and configure Wi-Fi if needed. Leave the username `cdi` available for the installer.
3. Insert the card, connect Ethernet if using it and power on the Pi. Find its IPv4 address in your router's device list.

The examples use **`piuser@10.0.9.126`**. Replace `piuser` and `10.0.9.126` with your own login and Pi address throughout. Reserving the address in your router keeps the editor URL stable.

## 3. Prepare the files on your computer

On the [project page](https://github.com/Kingaday/CDI-Online-Pi), choose **Code → Download ZIP** and unpack it, or use your existing checkout. Open a terminal in the folder containing this README, `pi/` and `research/`.

**For web, news and email only**, skip to [step 4](#4-copy-and-install). You can add RAM RAID later.

**For RAM RAID and the maze editor**, put one raw Issue 02 image beside this README. Its filename must start with `CD-Online - Issue 02` and end in `.iso`. Install Python 3.9+ and Node.js 18+ on the computer doing the extraction. For browser music, also install FFmpeg with libmp3lame on that computer (on macOS, `brew install ffmpeg`). Effects work without FFmpeg. Run this from the project root.

```sh
python3 -m research.extract_ramraid
```

Windows users can substitute `py -3` for `python3`. The script puts ten disc maps, two faces, the AI file and browser artwork (`graphics.json`) in **`pi/ramraid-data/`**. It also creates `effects.json`, optional `track0.mp3` through `track6.mp3` and **`victory.map`**, an easy league maze with a stationary target. Check for `level000.map` through `level009.map` and `victory.map`. Keep the files private. Only the `pi/` folder goes to the Pi. The Pi itself needs no Node.js installation.

## 4. Copy and install

**On your computer**, from the same project folder, copy the files and log in. The space after `pi` in the first command separates the source from the destination.

```sh
scp -r pi piuser@10.0.9.126:~/
ssh piuser@10.0.9.126
```

**On the Pi**, check that Python is at least 3.11, then run the fresh installer as your normal login user.

```sh
cd ~/pi
python3 --version
sh setup.sh
```

The installer asks for sudo access, installs dependencies, runs tests and lists the USB serial ports. It creates a separate `cdi` service account. Keep using your own Pi login. When it opens **`/etc/cdi.toml`**, edit the existing settings. Keep all four section headings.

| Section | First-call settings |
|---|---|
| `[modem]` | Match `device` to the listed port, usually `"/dev/ttyACM0"`. Keep `answer = "tone"` and `baud = 115200`. |
| `[mail]` | Leave `host`, `user`, `password` and `smtp_host` empty. The CD-i gets an empty mailbox. |
| `[sites]` | Leave the example commented out. FrogFind handles public websites automatically. |
| `[news]` | Leave `post_as = ""` for read-only access. Set your own public sender only to enable posting. |

In nano, press **Ctrl+O**, **Enter**, then **Ctrl+X**. Wait for `Modem ready` and `Ready for the first isolated call`. If the check fails, use [troubleshooting](#troubleshooting) before dialing.

## 5. Make your first call

**On the Pi**, start the modem gateway and watch the log.

```sh
sudo systemctl start cdi.service
sudo journalctl -fu cdi.service
```

**Wait for `Sending dial tone, waiting for first DTMF digit`.** Then start Issue 02 on the CD-i and open its Internet settings.

| CD-i setting | Value |
|---|---|
| Dial-in number | Select **Aberdeen 01224418025** from the list |
| Dialing | Tone |
| Subscriber ID | `12345` or another dummy ID. Keep using the same ID for your league profile. |
| Password | `DDDDD` or another dummy password |
| Email name | A dummy name such as `player` if prompted |
| Protocol | SLIP if the choice is shown |
| Mail, news and DNS servers | Leave the Aberdeen defaults in place |

Choose the online connection on the CD-i. The Pi should log these milestones in order.

```text
Dialing detected, returning to data mode
Answering, awaiting CONNECT
Carrier connected
Dial-in prompts complete, switching to SLIP
First inbound SLIP IPv4 packet
```

**Check the screen.** The FrogFind homepage should appear. If needed, use **Goto** to open `http://10.77.0.1/`. Search for a public topic and open a result to test Internet access. The homepage itself is served locally.

**Back on the Pi**, press **Ctrl+C** to exit the log viewer. The gateway keeps running. After your first successful call, enable answering after reboot.

```sh
sudo systemctl enable --now cdi.service
```

You can now close SSH and turn off your computer. Five seconds after hang-up, the Pi normally restarts the gateway to wait for another call.

## Everyday use

Use **`10.77.0.1` on the CD-i** and **your Pi's LAN address on your computer**.

| On the CD-i | What to do |
|---|---|
| Browse | Enter `http://example.org/` in **Goto** or use the FrogFind search box. Choose **Continue** if prompted. Use public URLs only. FrogFind receives the search or address. |
| Read news | Open `http://10.77.0.1/news.htm` and choose a group. [Enable public posting](pi/README.md#optional-public-posting) only with your own sender address. |
| Use email | After the first call, configure [receiving](pi/README.md#receiving-email) and optionally [sending](pi/README.md#sending-email) on the Pi. Keep real passwords off the player. **Bin and sync can permanently delete provider mail.** |
| Play RAM RAID | Use the disc menu for **Practice Arena** and **More Practice**. For league play, open `http://10.77.0.1/ram.htm` and choose **Register now** → **League table** → **MAINFRAME** → **Victory Lane** → **Start Raid**. Start promptly. The game hangs up, redials to download the maze and disconnects again before play. |

New players start with **0 power and no mazes**. Each maze has one owner.

**After a ranked win**, choose upload and follow the report link before starting another challenge. [League scoring and ownership](pi/README.md#challenge-an-opponent) are local to your Pi. [Victory Lane](pi/README.md#victory-lane) transfers 110 league power when you score at least 110. Upgrading keeps its current owner.

**To repeat the demo**, run this on the Pi between calls. With the original roster, it returns Victory Lane and its 110 power to MAINFRAME, expires pending challenges for that maze and keeps other holdings and editor changes intact.

```sh
sudo -u cdi python3 /opt/cdi/league.py --reset-victory
```

### Edit league maps on your computer

Installing the maps starts `cdi-editor.service` immediately and enables it at boot. In an SSH session on the Pi, retrieve the editor password.

```sh
sudo cat /etc/cdi-editor.password
```

From a browser on the same trusted network, open `http://10.0.9.126:8765/` using your Pi's address. Sign in as **`editor`**. HTTP is unencrypted. Keep this port off the Internet.

**Playtest before publishing**

1. Open a maze or draft and click **▶ Playtest**. The browser uses your unsaved edits. You can leave the CD-i switched off.
2. Walk with **W/S**, turn with **←/→** and fire with **Space**. Tap an arrow for a small correction. Set **Turn speed** to 25% for half-degree taps. Press **E** near a switch and **M** to check passages and enemy positions.
3. Press **G** to switch between the original graphics and the schematic view. Adjust effects and music below the preview when available.
4. For a first run, try **Victory Lane**. Collect all 16 smileys, stop near X = 40 and shoot the face ten times. Stand clear during the portrait change. The replay shows the result without transferring ownership or saving scores.
5. Press **R** to restart or **Esc** to return to your edits. See [all controls and simulation limits](pi/README.md#browser-playtest).

**Try the patrol editor** — Open **Digital Fortress** and select **Drone · 39, 30** under **Patrols**. Choose **Find selected** to zoom to the Drone. The gold arrows show its route. Turn off **Show all** to hide the other paths. [Draw and test a custom route](pi/README.md#face-and-enemy-patrols)

**Add a new maze**

1. Choose **New blank maze**, **Use disc template…** or **Open file** to start a draft. Place a player start, a face token and enough reachable power to win.
2. Select **Add to league…**. Give the maze a unique title, select a computer or registered player and set its power (100–999). Tick **Stationary face** for an easier target.
3. Select **Add maze**. The owner gains that power immediately. On the CD-i, open the owner's profile under **League table** to challenge it from another account.

For a quick demo, open **Victory Lane** in the league list. Choose **Add as new maze…**, name it **Demo Lane**, choose **MAINFRAME**, enter **100** and tick **Stationary face**. This creates a separate maze with the same design.

| Editor task | What to do |
|---|---|
| Draw a patrol | Click a face or supported enemy with **Inspect**. Choose **Draw patrol**, click each turn and finish with **Close loop**. **Save league changes** publishes the layout. |
| Change a maze | **Edit maze settings** changes the title, owner, power or face movement. Changes update standings and expire pending raids on that maze. Save layout edits separately. |
| Manage players | Choose **Manage players → + Add player** for a computer opponent or CD-i player. Select a name to edit or delete it. Assign a recipient for any mazes before deletion. |
| Undo a published layout edit | **Reset design** restores the original design while retaining the current settings and owner. |
| Remove a maze | **Delete maze…** deducts its power and expires pending raids. **Restore deleted maze…** brings it back. |
| Keep a local copy | Under **Download…**, save an editable JSON project or export a compiled `.map`. Both contain the design only. [Back up the full league](pi/README.md#back-up-the-league) |

## Updating an existing Pi

**First upgrade to unique ownership** — If several players have the same maze, the latest winner keeps it. Without a winner, an existing human owner takes priority over a computer. The Pi retires extra copies and recalculates power. Keep the automatic backup for [rollback](pi/README.md#rollback).

Finish the CD-i call and save any editor changes. Use `upgrade.sh` for the gateway, mail, news, RAM RAID and the LAN editor. The script keeps your settings, league, published maps and editor password. If you already have the assets you want, you can skip extraction.

**Upgrading from the editor without Playtest?** Repeat [step 3](#3-prepare-the-files-on-your-computer) with your Issue 02 image before copying `pi/` to get the cockpit, skyline, animations, effects and optional music. An existing editor with maps and AI can run in schematic mode without the extra artwork.

**On your computer**, run these commands from the project root. Replace the login and IP address with yours. Each transfer uses a new directory so old source files cannot get mixed in.

```sh
remote=piuser@10.0.9.126
work=$(ssh "$remote" 'mktemp -d') &&
scp -r pi "$remote:$work/" &&
ssh -t "$remote" "cd '$work/pi' && sh upgrade.sh"
```

Keep the printed backup path private. It includes your configuration and the pre-upgrade league. This version uses **league schema 7**. Older software needs its matching [database backup for rollback](pi/README.md#rollback).

**Back on the Pi**, check that the gateway is running and will start after reboot. If you use the editor, check its service too.

```sh
systemctl is-active cdi.service
systemctl is-enabled cdi.service
# Only if you installed the editor
systemctl is-active cdi-editor.service
systemctl is-enabled cdi-editor.service
sudo journalctl -fu cdi.service
```

Look for `active` and `enabled` for each service. In tone mode, wait for the dial tone message. Press **Ctrl+C** to leave the log. If a service is disabled, follow [automatic startup](pi/README.md#5-automatic-answering).

Reload the editor tab so the browser uses the updated map and patrol code. Open a saved maze and check **Playtest** before publishing changes. [Upgrade details](pi/README.md#upgrading-an-existing-gateway) · [Hardware results and remaining checks](pi/README.md#hardware-result-for-issue-02)

## Troubleshooting

| Where it stops | What to check |
|---|---|
| Installer cannot find the modem | Run `/usr/bin/python3 -m serial.tools.list_ports -v`. Correct `device` with `sudoedit /etc/cdi.toml`. With the gateway stopped, rerun `sudo -u cdi python3 /opt/cdi/preflight.py`. |
| No dialing detected | Check the private line, inducer and tone dialing. The modem must support voice mode and keypad detection. [Modem checks](pi/README.md#1-check-the-physical-link-first) |
| Carrier connects, then drops | Check Aberdeen, SLIP and the [login sequence](pi/README.md#3-first-aberdeen-call). An intentional RAM RAID redial is normal. |
| Homepage opens but links fail | Check the Pi's Internet connection and clock, then [read the web log](pi/README.md#reading-the-web-journal). |
| Editor unavailable | On the Pi, run `sudo journalctl -u cdi-editor.service -n 20 --no-pager`. Check the logged address and [editor setup](pi/README.md#league-maze-editor). |

### Useful Pi commands

| Task | Command |
|---|---|
| See the last 50 gateway log entries | `sudo journalctl -u cdi.service -n 50 --no-pager` |
| Change settings | `sudoedit /etc/cdi.toml` |
| Apply settings between calls | `sudo systemctl restart cdi.service` |
| Stop answering calls and disable startup | `sudo systemctl disable --now cdi.service` |
| Resume answering now and at boot | `sudo systemctl enable --now cdi.service` |
| Start the installed LAN editor now and at boot | `sudo systemctl enable --now cdi-editor.service` |

## Reference

[Pi configuration and operations](pi/README.md) · [Hardware results](pi/README.md#hardware-result-for-issue-02) · [Architecture](pi/ARCHITECTURE.md) · [Disc research](RESEARCH.md)

[FrogFind](https://frogfind.com/about) was built by [Action Retro](https://youtube.com/ActionRetro), with the logo by [Mac84](https://www.youtube.com/mac84). The modem setup was inspired by [DreamPi](https://github.com/Kazade/dreampi).
