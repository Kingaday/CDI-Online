# CDI-Online-Pi

A Raspberry Pi dial-up gateway for the Philips CD-i and CD-Online Issue 02. The player runs its original software. The Pi generates the dial tone, answers the modem, completes the player’s login prompts and serves lightweight web pages over SLIP.

**Tested hardware** · Raspberry Pi 3 B+, Dell/Lenovo RD02-D400 USB voice modem, line voltage inducer and original Philips CD-i modem. Use an isolated modem pair. Keep it disconnected from public telephone lines.

**Already running the gateway?** Follow the [upgrade and configuration cleanup guide](pi/README.md#updating-a-working-slip-installation-with-mail-and-news) to preserve your modem, mail and news settings.

## Run the gateway

On a fresh Raspberry Pi OS Lite installation with Python 3.11 or newer, run these commands from the repository root as the normal login user.

```sh
cd pi
sh setup.sh
sudo systemctl start cdi.service
sudo journalctl -fu cdi.service
```

Use dummy values on the player with the Aberdeen profile. The Pi accepts any dial-in and POP3 credentials. Anyone who can reach the modem can read, delete or send mail and post to Usenet when those services are configured. For the first test, leave the mailbox empty and clear the prefilled Usenet sender with `post_as = ""` under `[news]`.

- [Hardware, setup and troubleshooting](pi/README.md)
- [Architecture, network ports and file guide](pi/ARCHITECTURE.md)
- [Issue 02 reverse engineering and NNTP findings](RESEARCH.md)

## Browsing from Goto

Enter `http://example.org/` in [Goto](pi/README.md#open-a-url-from-goto) to use FrogFind without adding the site to the configuration. Select **Continue** if prompted. FrogFind receives the full public URL, including its query. Use `[sites]` only for direct access.

## Hardware results

The Issue 02 setup was tested again after the software upgrade and after removing the old local credentials and sample websites. The [four configuration sections](pi/README.md#configuration) are enough for a working installation.

| Feature | Confirmed on Issue 02 hardware |
| --- | --- |
| Dial-up and web | Aberdeen dial-in over SLIP, DNS, HTTP and the FrogFind homepage with its logo |
| Usenet | Reading from Mixmin and [posting](pi/README.md#optional-public-posting) to `misc.test` |
| [Email](pi/README.md#4-enable-real-mail-and-web-access) | New mail notification, reading, composing, replying and server-side deletion with eclipso |

**Bin and sync can permanently delete messages from the POP3 server.** [SMTP sending](pi/README.md#sending-email) is enabled by setting `smtp_host` in the existing `[mail]` section.

Issue 02 can still display **letter truncated**, even on short messages. Check webmail for the complete text.

[FrogFind](https://frogfind.com/about) was built by [Action Retro](https://youtube.com/ActionRetro), with the logo by [Mac84](https://www.youtube.com/mac84) and search powered by DuckDuckGo. Modem handling was informed by [DreamPi](https://github.com/Kazade/dreampi). The gateway fetches the logo at runtime.

## Development

Keep the working baseline on `main`. Start each change from an updated main branch. For example, to start a new feature, run the following.

```sh
git switch main
git pull --ff-only
git switch -c feature/my-change
(cd pi && python3 -m unittest -v && sh -n network && sh -n setup.sh)
```

After committing your changes, run `git push -u origin HEAD` and open a pull request against `main`. Describe hardware results separately from simulated tests. To package a committed version of the Pi files, run `git archive --format=zip -o cdi-pi.zip HEAD:pi` from the repository root.

The tests run without a disc, modem or network connection. Bring your own Issue 02 image in the repository root for the [research tools](RESEARCH.md#reproduce) in `research/`. Keep disc images, extracted binaries, recordings, packet captures and live credentials out of commits.
