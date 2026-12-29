# CDI-Online-Pi

Connect a Philips CD-i running CD-Online Issue 02 to the web, email and Usenet through a Raspberry Pi. The Pi generates the dial tone, answers the modem and carries IP packets over SLIP. The original disc and player software stay unchanged.

**Tested hardware** · Raspberry Pi 3 B+, Dell/Lenovo RD02-D400 USB voice modem, line voltage inducer and original Philips CD-i modem.

**Keep the modems on a private, isolated line.** The Pi accepts any dial-in and local POP3 credentials. Anyone with access to that line can use the enabled services, including sending and permanently deleting mail or posting publicly to Usenet. Use dummy values on the player. Keep provider credentials on the Pi.

## Get started

- [Fresh installation and CD-i settings](pi/README.md#raspberry-pi-3-b-quick-start)
- [Upgrade an existing gateway and preserve its configuration](pi/README.md#updating-a-working-slip-installation-with-mail-and-news)
- [RAM RAID league registration, standings and maze ownership](pi/README.md#ram-raid-league)
- [Challenge an opponent in a league maze](pi/README.md#challenge-an-opponent)
- [RAM RAID private download server and CD-i test](pi/README.md#ram-raid-downloads)
- [Architecture, network ports and file guide](pi/ARCHITECTURE.md)
- [Issue 02 reverse engineering and hardware evidence](RESEARCH.md)

For a fresh Raspberry Pi OS Lite installation with Python 3.11 or newer, run the following from the repository root as the normal login user. When the installer opens `/etc/cdi.toml`, check the modem port, leave the mail hosts empty and clear the prefilled Usenet sender with `post_as = ""` under `[news]` for a read-only first call.

```sh
cd pi
sh setup.sh &&
sudo systemctl start cdi.service &&
sudo journalctl -fu cdi.service
```

Wait for `Sending dial tone`. On the CD-i choose **Aberdeen 01224418025** with tone dialing and SLIP. The [four configuration sections](pi/README.md#configuration) cover the modem, mail, optional direct sites and Usenet.

## Browse, read news and check mail

| On the CD-i | What happens |
|---|---|
| Open the homepage or `http://10.77.0.1/` | Search FrogFind or enter a public HTTP or HTTPS URL in the form. |
| Enter `http://example.org/` in [Goto](pi/README.md#open-a-url-from-goto) | The Pi uses FrogFind automatically. Select **Continue** if prompted. No site entry is needed. |
| Use Goto for a [direct site](pi/README.md#web-access) listed in `[sites]` | The Pi fetches the original page directly, without simplifying it. |
| Open `http://10.77.0.1/news.htm` or use the disc menu | [Read Usenet](pi/README.md#usenet-settings) or [post to a group](pi/README.md#optional-public-posting) when enabled. |
| Open the mailbox and sync | [Receive and send mail](pi/README.md#receiving-email) through a configured provider. **Bin and sync can permanently delete messages on the server.** |

FrogFind receives public searches and reader URLs, including query strings. Keep private links and tokens out of the browser. The Pi retains ordinary website addresses where possible and [shortens links longer than 158 bytes](pi/README.md#which-links-get-shortened). That limit applies to clickable links. The Goto editor accepts 100 single-byte characters.

[FrogFind](https://frogfind.com/about) was built by [Action Retro](https://youtube.com/ActionRetro), with the logo by [Mac84](https://www.youtube.com/mac84) and search powered by DuckDuckGo. Modem handling was informed by [DreamPi](https://github.com/Kazade/dreampi).

## Hardware results

Issue 02 hardware tests covered Aberdeen SLIP login, the FrogFind homepage and logo, automatic browsing from Goto, and the hybrid link handling. A 158-character link arrived intact and a 159-character link was truncated. The player also read Mixmin articles, posted to `misc.test`, and received, sent, replied to and deleted eclipso mail.

On a CD-i 450, RAM RAID downloaded maze 0100 (the disc’s Practice Arena), both faces and the AI file from the Pi and launched the network game. The arena layout matched the map editor and enemies moved normally. The 450 also completed the custom Victory Lane maze and displayed a power rating of 160 after submitting the result to the Pi. The standalone Victory Lane Test stays unranked. A separate ranked holding can be enabled for testing. Registration and standings worked on the 450. The 450 successfully challenged MAINFRAME and launched Digital Fortress. The Victory Lane rehearsal worked on the 450. Ranked transfers still need hardware verification. See [RAM RAID downloads](pi/README.md#ram-raid-downloads).

The [hardware notes](pi/README.md#hardware-result-for-issue-02) distinguish these checks from offline tests. Issue 02 can still display **letter truncated** on short messages. Check webmail for the complete text.

## Development

Start each change from an updated `main` branch. Run the offline suite from `pi/` before opening a pull request.

```sh
git switch main
git pull --ff-only
git switch -c feature/my-change
(cd pi && python3 -m unittest -v && sh -n network && sh -n setup.sh)
```

After committing changes, run `git push -u origin HEAD` and open a pull request against `main`. Describe hardware results separately from simulated tests. To package a committed version of the Pi files, run `git archive --format=zip -o cdi-pi.zip HEAD:pi` from the repository root.

The tests run without a disc, modem or network connection. Bring your own Issue 02 image for the [research tools](RESEARCH.md#reproduce). Keep disc images, extracted binaries, recordings, packet captures and live credentials out of commits.
