# CDI-Online-Pi

A Raspberry Pi dial-up gateway for the Philips CD-i and CD-Online Issue 02. The player runs its original software. The Pi generates the dial tone, answers the modem, authenticates the player and serves lightweight web pages over SLIP.

**Tested hardware** · Raspberry Pi 3 B+, Dell/Lenovo RD02-D400 USB voice modem, line voltage inducer and original Philips CD-i modem. Use an isolated modem pair. Keep it disconnected from public telephone lines.

## Run the gateway

On a fresh Raspberry Pi OS Lite installation with Python 3.11 or newer, run these commands from the repository root as the normal login user.

```sh
cd pi
sh setup.sh
sudo systemctl start cdi.service
sudo journalctl -fu cdi.service
```

Set a dedicated local password when the installer opens /etc/cdi.toml. Use the same ID and password on the player with the Aberdeen profile. Keep the remote mailbox empty for the first test.

- [Hardware, setup and troubleshooting](pi/README.md)
- [Architecture, network ports and file guide](pi/ARCHITECTURE.md)
- [Issue 02 reverse engineering and NNTP findings](RESEARCH.md)

## Current baseline

Hardware tests confirmed SLIP login, POP3 connection interception, DNS, HTTP, the simplified example page and the FrogFind homepage with its logo. The gateway supports FrogFind search and reading, plus direct access to selected sites. The CD-i retrieved real eclipso mail. The alternative PPP service still needs hardware verification. Mixmin reading works on CD-i hardware. [Optional public Usenet posting](pi/README.md#optional-public-posting) was verified on hardware with a post to misc.test. [SMTP submission](pi/README.md#sending-email) worked on the Pi and CD-i for a composed message. Replies and server-side POP3 deletion still need hardware verification.

[FrogFind](https://frogfind.com/about) was built by [Action Retro](https://youtube.com/ActionRetro), with the logo by [Mac84](https://www.youtube.com/mac84) and search powered by DuckDuckGo. Modem handling was informed by [DreamPi](https://github.com/Kazade/dreampi). The gateway fetches the logo at runtime.

## Development

Keep the working baseline on `main`. Start each change from an updated main branch. For example, to start work on newsgroups:

```sh
git switch main
git pull --ff-only
git switch -c feature/newsgroups
(cd pi && python3 -m unittest -v && sh -n network && sh -n setup.sh)
git push -u origin HEAD
```

Commit your changes before pushing, then open a pull request against main. Describe hardware results separately from simulated tests. To package a committed version of the Pi files, run `git archive --format=zip -o cdi-pi.zip HEAD:pi` from the repository root.

The tests run without a disc, modem or network connection. Bring your own Issue 02 image for the research tools. Keep disc images, extracted binaries, recordings, packet captures and live credentials out of commits.
