# CD-i Online Pi

Use a Raspberry Pi to answer your Philips CD-i modem and bring **CD-Online Issue 02** back online. The Pi provides web browsing through FrogFind, Usenet, optional email and a local RAM RAID league. The CD-i runs the original disc unchanged.

**First installation** · [Hardware](#1-connect-the-hardware) → [Pi setup](#2-prepare-the-raspberry-pi) → [Files](#3-prepare-the-files-on-your-computer) → [Install](#4-copy-and-install) → [First call](#5-make-your-first-call)

**Already running a gateway?** Go to [upgrades](#updating-an-existing-pi). For an installed system, see [everyday use](#everyday-use) or [troubleshooting](#troubleshooting).

## 1. Connect the hardware

| What you need | Tested setup |
|---|---|
| Player | Philips CD-i, display, controller and **CD-Online Issue 02 – The Internet Game Issue** (DVC edition). Check that the player runs the disc and saves settings. |
| CD-i side | Original Philips CD-i modem and its connection cable |
| Telephone link | RJ11 phone cables and a line voltage inducer for a private two-modem connection |
| Pi side | Raspberry Pi 3 B+, 5 V / 2.5 A micro-USB supply, microSD card and USB voice modem (tested wit Dell/Lenovo **RD02-D400**) |
| Home network | Ethernet or Wi-Fi with Internet access, plus a computer with a card reader, terminal, SSH and SCP |

With the equipment powered off, connect the two modems as shown.

```text
CD-i player ── Philips CD-i modem
                      │ phone cable
               Line voltage inducer
                      │ phone cable
              RD02-D400 USB modem ── Raspberry Pi ── Home router
```

**Keep this phone line isolated.** Never connect the powered loop to a wall phone socket or another powered port. The Pi generates the dial tone. Anyone who can dial in can use enabled services, including sending mail, deleting messages and posting publicly.

The [DreamPi hardware guide](https://dreamcastlive.net/dreampi-tutorial/) illustrates the modem arrangement. This project runs its own gateway on Raspberry Pi OS. Only one program can control the USB modem at a time.

## 2. Prepare the Raspberry Pi

**On your computer**

1. Use [Raspberry Pi Imager](https://www.raspberrypi.com/software/) to write **Raspberry Pi OS Lite (64-bit)** to a spare microSD card. Use an OS with Python 3.11 or newer. Writing the image erases the selected card.
2. Choose a hostname such as `cdi-pi`, create a login, enable SSH and configure Wi-Fi if needed. Leave the username `cdi` available for the installer.
3. Insert the card, connect Ethernet if using it and power on the Pi. Find its IPv4 address in your router's device list.

The examples use **`piuser@10.0.9.126`**. Replace `piuser` and `10.0.9.126` with your own login and Pi address throughout. Reserving the address in your router keeps the editor URL stable.

## 3. Prepare the files on your computer

On the [project page](https://github.com/Kingaday/CDI-Online-Pi), choose **Code → Download ZIP** and unpack it, or use your existing checkout. Open a terminal in the folder containing this README, `pi/` and `research/`.

**For web, news and email only**, skip to [step 4](#4-copy-and-install). You can add RAM RAID later.

**For RAM RAID and the maze editor**, check that your copy includes `pi/editor_server.py`. Put one raw Issue 02 image beside this README. Its filename must start with `CD-Online - Issue 02` and end in `.iso`. Use Python 3 on your computer to run **one** of these commands.

| Choose a setup | Command |
|---|---|
| Standard league and editor | `python3 -m research.package_ramraid --extract` |
| Same features plus the easy Victory Lane test maze | `python3 -m research.package_ramraid --extract --victory` |

Victory Lane also needs Node.js 18+ on the computer doing the extraction. Windows users with the Python launcher can substitute `py -3` for `python3` here.

The script puts ten maps, two faces and the AI file in **`pi/ramraid-data/`**. Check that `level000.map` through `level009.map` are there. The optional build adds `victory.map`. Keep these files private. Only the `pi/` folder goes to the Pi.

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
| `[news]` | **Replace the prefilled sender with `post_as = ""`** to keep Usenet read-only. Keep the remaining settings. |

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
sudo systemctl enable cdi.service
```

You can now close SSH and turn off your computer. Five seconds after hang-up, the Pi normally restarts the gateway to wait for another call.

## Everyday use

Use **`10.77.0.1` on the CD-i** and **your Pi's LAN address on your computer**.

| On the CD-i | What to do |
|---|---|
| Browse | Enter `http://example.org/` in **Goto** or use the FrogFind search box. Choose **Continue** if prompted. Use public URLs only. FrogFind receives the search or address. |
| Read news | Open `http://10.77.0.1/news.htm` and choose a group. [Enable public posting](pi/README.md#optional-public-posting) only with your own sender address. |
| Use email | After the first call, configure [receiving](pi/README.md#receiving-email) and optionally [sending](pi/README.md#sending-email) on the Pi. Keep real passwords off the player. **Bin and sync can permanently delete provider mail.** |
| Play RAM RAID | Open `http://10.77.0.1/ram.htm` and try **Practice Arena**. With the assets installed, choose **Register now** → **League table** → **MAINFRAME** → **Digital Fortress** → **Start Raid**. Start promptly. The game hangs up, redials to download the maze and disconnects again before play. |

**After a ranked win**, choose upload and follow the report link before starting another challenge. [League scoring and ownership](pi/README.md#challenge-an-opponent) are local to your Pi. The optional [Victory Lane test](pi/README.md#victory-lane-test-for-maze-0100) has a stationary target.

### Edit league maps on your computer

Installing the maps starts `cdi-editor.service` immediately and enables it at boot. In an SSH session on the Pi, retrieve the editor password.

```sh
sudo cat /etc/cdi-editor.password
```

From a browser on the same trusted network, open `http://10.0.9.126:8765/` using your Pi's address. Sign in as **`editor`**. HTTP is unencrypted. Keep this port off the Internet.

Select the **League** destination first. Edit the map or open a project, then choose **Publish to Pi**. The change applies to **every owner** of that layout on the next ranked download. **Restore original** removes the replacement. [Editor guide and backups](pi/README.md#league-maze-editor)

## Updating an existing Pi

Disconnect the CD-i first. Keep your installed `/etc/cdi.toml`. Skip `setup.sh` on an existing gateway.

- **Adding or updating RAM RAID and the editor** — Follow [step 3](#3-prepare-the-files-on-your-computer), copy the prepared `pi/` folder into a fresh location on the Pi and run `sh upgrade-ramraid.sh` from that folder. This backs up the software and league and restarts the gateway. [ZIP alternative](pi/README.md#ram-raid-downloads)
- **Updating the base gateway, mail or news** — Follow the [gateway update and rollback instructions](pi/README.md#updating-a-working-slip-installation-with-mail-and-news). The RAM RAID upgrade alone leaves the installed mail and news modules in place.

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

## Reference

[Pi configuration and operations](pi/README.md) · [Hardware results](pi/README.md#hardware-result-for-issue-02) · [Architecture](pi/ARCHITECTURE.md) · [Disc research](RESEARCH.md)

[FrogFind](https://frogfind.com/about) was built by [Action Retro](https://youtube.com/ActionRetro), with the logo by [Mac84](https://www.youtube.com/mac84). The modem setup was inspired by [DreamPi](https://github.com/Kazade/dreampi).
