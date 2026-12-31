# CD-i Online

Use a Raspberry Pi to answer your Philips CD-i modem and bring **CD-Online Issue 02** back online. The Pi provides web browsing through FrogFind, Usenet, optional email and a local RAM RAID league. The CD-i runs the original **CD-Online Issue 02** disc unchanged. You can also [edit and playtest RAM RAID mazes](#edit-league-maps-on-your-computer) in a modern browser on your home network.

**First installation** · [Hardware](#1-connect-the-hardware) → [Pi setup](#2-prepare-the-raspberry-pi) → [Files](#3-prepare-the-files-on-your-computer) → [Install](#4-copy-and-install) → [First call](#5-make-your-first-call)

**Already running a gateway?** Go to [upgrades](#updating-an-existing-pi). For an installed system, see [everyday use](#everyday-use) or [troubleshooting](#troubleshooting).

## 1. Connect the hardware

**Tested hardware** — The working setup used a Raspberry Pi 3 B+, a Dell/Lenovo RD02-D400 USB voice modem, an original Philips CD-i modem and two players for RAM RAID, the Philips CD-i 450 and CD-i 220/40. These are examples. Other Pi models, modems and CD-i players can work if they meet the requirements below. Individual combinations may need different drivers or modem settings.

| Component | What to check |
|---|---|
| CD-i player | Runs **CD-Online Issue 02 – The Internet Game Issue** and can dial through a compatible modem. Use the right modem cable for the player. Check that the Timekeeper retains Internet settings after a restart. |
| Raspberry Pi | Runs Raspberry Pi OS with Python 3.11+, has a free USB port and connects to your network. Use storage and a power supply suitable for your model. |
| Pi-side modem | Linux exposes a serial port and the modem can answer data calls. The default direct connection also needs voice transmission and DTMF digit detection. [Check modem compatibility](pi/README.md#1-check-the-physical-link-first) before buying. |
| Telephone link | For the direct connection shown here, use RJ11 cables and a line voltage inducer. |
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

The [DreamPi hardware guide](https://dreamcastlive.net/dreampi-tutorial/) illustrates the modem arrangement. (This project runs its own gateway on Raspberry Pi OS. Only one program can control the USB modem at a time.)

## 2. Prepare the Raspberry Pi

**On your computer**

1. Use [Raspberry Pi Imager](https://www.raspberrypi.com/software/) to write **Raspberry Pi OS Lite (64-bit)** to a spare microSD card if your model supports that image. Otherwise choose a compatible Raspberry Pi OS Lite image. Use an OS with Python 3.11 or newer. Writing the image erases the selected card.
2. Choose a hostname such as `cdi-pi`, create a login, enable SSH and configure Wi-Fi if needed. Leave the username `cdi` available for the installer.
3. Insert the card, connect Ethernet if using it and power on the Pi. Find its IPv4 address in your router's device list.

The examples use **`piuser@10.0.9.126`**. Replace `piuser` and `10.0.9.126` with your own login and Pi address throughout. Reserving the address in your router keeps the editor URL stable.

## 3. Prepare the files on your computer

For a published version, open [Releases](https://github.com/Kingaday/CDI-Online/releases) and download **Source code (zip)**. For the latest development version, choose **Code → Download ZIP** on the [project page](https://github.com/Kingaday/CDI-Online).

Unpack the ZIP or use your existing checkout. Open a terminal in the folder containing this README, `pi/` and `research/`. Follow the instructions included with that version.

**For web, news and email only**, skip to [step 4](#4-copy-and-install). You can add RAM RAID later.

**For RAM RAID and the maze editor**, put one raw **CD-Online Issue 02** disc image beside this README. Its filename must start with `CD-Online - Issue 02` and end in `.iso`. Install Python 3.9+ and Node.js 18+ on the computer doing the extraction. For browser music, also install FFmpeg with libmp3lame on that computer (on macOS, `brew install ffmpeg`). Effects work without FFmpeg. Run this from the project root.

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

**Wait for `Sending dial tone, waiting for first DTMF digit`.** Start Issue 02 on the CD-i. Open **Internet Settings** and compare the fields with the example below. Select any screenshot in the guide to view it at a larger size on GitHub.

| 1. Start at the main menu | 2. Check the dialup number and subscriber ID |
|---|---|
| ![Issue 02 main menu with Setup and Prefs along the bottom](screenshots/guide/menu.webp) | ![Internet Settings with subscriber ID 12345, a masked password and dialup number 01224418025](screenshots/guide/settings.webp) |

Use dummy values on the player. The email name shown here belongs to the disc profile. Your provider login stays on the Pi.

| CD-i setting | Value |
|---|---|
| Dial-in number | Select **Aberdeen 01224418025** from the list |
| Subscriber ID | `12345` or another dummy ID. Keep using the same ID for your league profile. |
| Password | `12345` or another dummy password |
| Email name | A dummy name such as `player` |

Return to the main menu and choose **World Wide Web**. Confirm the logon if prompted. Wait for **Connecting…** to change to **Logging on…**.

| 3. The modems connect | 4. The player logs on to the Pi |
|---|---|
| ![Connecting screen with Stop and Retry controls](screenshots/guide/connecting.webp) | ![Logging on screen after the modems connect](screenshots/guide/logging-on.webp) |

Watch for these milestones in the Pi log.

```text
Dialing detected, returning to data mode
Answering, awaiting CONNECT
Carrier connected
Dial-in prompts complete, switching to SLIP
First inbound SLIP IPv4 packet
```

**Check the screen.** The FrogFind homepage should appear. If needed, use **Goto** to open `http://10.77.0.1/`. Search for a public topic and open a result to test Internet access. The homepage itself is served locally.

| 5. The search form works without images | 6. Choose Images to load the logo |
|---|---|
| ![FrogFind search form with an image placeholder and the Images control](screenshots/guide/web-no-images.webp) | ![FrogFind logo above the search field with the browser toolbar visible](screenshots/guide/web-images.webp) |

Before sharing logs, [check them for private details](pi/README.md#sharing-logs-safely), especially the editor’s LAN address and output from older versions.

**Back on the Pi**, press **Ctrl+C** to exit the log viewer. The gateway keeps running. After your first successful call, enable answering after reboot.

```sh
sudo systemctl enable --now cdi.service
```

You can now close SSH and turn off your computer. Five seconds after hang-up, the Pi normally restarts the gateway to wait for another call.

## Everyday use

[Web](#browse-the-web) · [Newsgroups](#read-newsgroups) · [Email](#read-and-reply-to-email) · [RAM RAID](#play-ram-raid) · [Maze editor](#edit-league-maps-on-your-computer)

### Browse the web

Select **World Wide Web**. Type a search or public URL in FrogFind and choose **Go**. You can also enter `http://example.org/` in **Goto**. Choose **Continue** if prompted. FrogFind receives the search or address, so keep private links out of both fields.

| Open the browser | FrogFind in full screen |
|---|---|
| ![World Wide Web highlighted on the disc menu](screenshots/guide/menu-web.webp) | ![Full-screen FrogFind form and credits without the browser toolbar](screenshots/guide/web-fullscreen.webp) |

<details>
<summary>Follow a search result on the CD-i</summary>

Select an underlined title to open a result. **Next** beside the page number continues the current text. Use **Back** to return to the list.

| Results for “cdi” | A CD-i article in the reader |
|---|---|
| ![FrogFind results for cdi with page 1 of 2 and a Next link](screenshots/guide/web-results.webp) | ![CD-i article in the reader with links to Philips and related topics](screenshots/guide/web-article.webp) |

[More about Goto and navigation](pi/README.md#frogfind-search-and-reader)

</details>

### Read newsgroups

Select **Newsgroups**. Each link opens a group category. For the example below, choose `misc.*` and find **misc.test**. If the player asks to log on, choose **OK**.

| Open Newsgroups | Choose a category |
|---|---|
| ![Newsgroups highlighted on the disc menu](screenshots/guide/menu-news.webp) | ![Newsgroups list with misc.* among the available categories](screenshots/guide/news-groups.webp) |

<details>
<summary>Log on, open an article and move between messages</summary>

| Confirm the logon if offline | Choose an underlined subject |
|---|---|
| ![Prompt asking to log on before reading News, with OK selected](screenshots/guide/news-logon.webp) | ![Article list in misc.test with Greetings from a Philips CD-I in 2026 selected](screenshots/guide/news-articles.webp) |

Scroll to the end of the article to find **Prev Message**, **Next Message** and **Reply**. Reading works with the default settings. [Enable public posting](pi/README.md#optional-public-posting) only with an address you are willing to publish.

| Read the post sent from the CD-i | Find the navigation links |
|---|---|
| ![Usenet article describing a post sent through the Raspberry Pi from an original CD-i](screenshots/guide/news-message.webp) | ![Prev Message, Next Message and Reply links at the end of the article](screenshots/guide/news-navigation.webp) |

</details>

### Read and reply to email

First configure [incoming mail](pi/README.md#receiving-email) on the Pi. To send or reply, also configure [outgoing mail](pi/README.md#sending-email). Select **E-mail** on the CD-i and choose **Update mail**.

| Open E-mail | Select Update mail at the bottom |
|---|---|
| ![E-mail highlighted on the disc menu](screenshots/guide/menu-email.webp) | ![Electronic Mail with Update mail selected and no incoming count yet](screenshots/guide/mail-overview.webp) |

**Bin followed by a sync can permanently delete a message from the provider.** Use a test message for your first run.

<details>
<summary>Open the In Box, read a message and reply</summary>

Wait for the message count, then select **In Box**. Highlight a message and choose **Read**.

| Check the new message count | Open the In Box |
|---|---|
| ![Updated In Box showing two messages](screenshots/guide/mail-updated.webp) | ![In Box listing two messages and their sizes](screenshots/guide/mail-inbox.webp) |

| Select a message and choose Read | Choose Reply on the message screen |
|---|---|
| ![First message highlighted with the pointer on Read](screenshots/guide/mail-selected.webp) | ![Read Message with the test message and Reply button](screenshots/guide/mail-read.webp) |

Check the recipient and type your reply above the quoted text. Choose **OK**, then **Update mail** to send the queued message. [Check delivery on the Pi](pi/README.md#sending-email).

![Compose Message with the recipient, reply subject and quoted text](screenshots/guide/mail-reply.webp)

</details>

### Play RAM RAID

Select **The Game** and scroll down the **Game Options** page. Choose **RAM RAID** for the Pi league. **Practice Arena** and **More Practice** run directly from the disc.

| Open The Game | Choose RAM RAID for league play |
|---|---|
| ![The Game highlighted at the top of the disc menu](screenshots/guide/menu-game.webp) | ![Game menu with RAM RAID, Practice Arena and More Practice](screenshots/guide/game-links.webp) |

**First raid.** Choose **Register now**, enter a name, choose a face and select **Create raider**. New players start with **0 power and no mazes**. In the **League table**, open **MAINFRAME** and select **Victory Lane**. If the maze has changed hands, open the current owner’s profile instead.

| Select Victory Lane on the owner’s page | Choose Start Raid within 180 seconds |
|---|---|
| ![MAINFRAME profile listing Data Prison, Digital Fortress and Victory Lane](screenshots/guide/raid-opponent.webp) | ![Victory Lane confirmation showing Need 110, League 0 and Start Raid](screenshots/guide/raid-confirm.webp) |

The browser hangs up and the game redials. After the download, the modem disconnects again and play begins. Collect the 16 smileys, then shoot the stationary face. [Follow the illustrated raid from registration to scoring](pi/README.md#ram-raid-league).

**Save the win.** Choose **Register Victory**. On the RAM RAID Report page, scroll down and select **here** before starting another raid. The Pi confirms the transfer with **Maze conquered!**

| Register the win instead of replaying | A rating of 160 wins a 110-power maze |
|---|---|
| ![Positive User Access Acquired with Register Victory and Replay Level buttons](screenshots/guide/raid-register.webp) | ![Maze conquered result showing a rating of 160, target of 110 and league gain of 110](screenshots/guide/raid-result.webp) |

Each maze has one owner. Your [league power](pi/README.md#challenge-an-opponent) increases by the maze value. Upgrading keeps the current owner.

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

Choose a league maze at the top left. The map occupies the centre, with patrol controls and the placement palette on the right. **▶ Playtest** is at the top right.

![Silicon Valley open in the LAN editor with map tools, patrols and Playtest](screenshots/guide/editor-overview.webp)

**Playtest before publishing**

1. Open a maze or draft and click **▶ Playtest**. The browser uses your unsaved edits. You can leave the CD-i switched off.
2. Walk with **W/S**, turn with **←/→** and fire with **Space**. Tap an arrow for a small correction. Set **Turn speed** to 25% for half-degree taps. Press **E** near a switch and **M** to check passages and enemy positions.
3. Press **G** to switch between the original graphics and the schematic view. Adjust effects and music below the preview when available.
4. For a first run, try **Victory Lane**. Collect all 16 smileys, stop near X = 40 and shoot the face ten times. Stand clear during the portrait change. The replay shows the result without transferring ownership or saving scores.
5. Press **R** to restart or **Esc** to return to your edits. See [all controls and simulation limits](pi/README.md#browser-playtest).

<details>
<summary>See the browser playtest and overhead map</summary>

![Silicon Valley playtest window over the maze editor with keyboard and sound controls](screenshots/guide/playtest-window.webp)

| G switches to schematic graphics | M opens the overhead map |
|---|---|
| ![Schematic graphics view with a crosshair and numeric health and power](screenshots/guide/playtest-schematic.webp) | ![Overhead playtest map with the player, face, enemy, item and door legend](screenshots/guide/playtest-map.webp) |

</details>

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

## Community

Tried a different player or USB modem? [Share a hardware report](CONTRIBUTING.md#example-hardware-report). You can also [run the offline tests or propose a change](CONTRIBUTING.md) without a CD-i.

Please follow the [code of conduct](CODE_OF_CONDUCT.md). For security concerns, [report privately](SECURITY.md).

[Roadmap](ROADMAP.md) · [Changelog](CHANGELOG.md) · [Automated checks](CONTRIBUTING.md#run-the-tests) · [Issues](https://github.com/Kingaday/CDI-Online/issues) · [Choose an issue form](https://github.com/Kingaday/CDI-Online/issues/new/choose)

## Licence and credits

Copyright © 2026 Maarten Borms. You may use, modify and share the project's original software and documentation under the [GNU General Public License, version 3 only](LICENSE). The software comes without warranty.

CD-i Online is an independent project. The licence does not cover third-party disc content, artwork, logos or other material shown in screenshots. See the [copyright and third-party notices](NOTICE.md) before sharing captures, maze exports or extracted files.

## Reference

[Pi configuration and operations](pi/README.md) · [Hardware results](pi/README.md#hardware-result-for-issue-02) · [Architecture](pi/ARCHITECTURE.md) · [Disc research](RESEARCH.md)

[FrogFind](https://frogfind.com/about) was built by [Action Retro](https://youtube.com/ActionRetro), with the logo by [Mac84](https://www.youtube.com/mac84). The modem setup was inspired by [DreamPi](https://github.com/Kazade/dreampi).

<!--
SPDX-FileCopyrightText: 2026 Maarten Borms
SPDX-License-Identifier: GPL-3.0-only
-->
