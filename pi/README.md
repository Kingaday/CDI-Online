# CD-i dial-in gateway for Raspberry Pi OS

This prototype handles one private modem call at a time. The Pi answers the Dell modem, completes the login prompts, exchanges SLIP packets over serial and uses nftables to bring the disc's old service addresses back to local listeners. The Pi opens separate Internet connections for mail and selected websites. No router port forwarding, general IP forwarding or ISO modification is needed.

## Raspberry Pi 3 B+ quick start

For a fresh, dedicated card, select Raspberry Pi 3 and Raspberry Pi OS Lite (64-bit) in [Raspberry Pi Imager](https://www.raspberrypi.com/software/). Set the hostname to cdi-pi, create a login and enable SSH. Start with Ethernet and the recommended [5 V, 2.5 A micro USB supply](https://www.raspberrypi.com/products/micro-usb-power-supply/). Connect the Dell RD02-D400 to a Pi USB port, with the line inducer between the modems on a private cable. Keep the loop isolated from public phone lines.

Copy the ZIP to the Pi home directory. From a normal login on the Pi run the following.

```sh
sudo apt update
sudo apt install unzip
unzip cdi-pi.zip -d cdi-pi
cd cdi-pi
sh setup.sh
```

The installer uses sudo for packages, the service account and system files. It prints serial ports before opening the editor. Set `device` to the Dell port and leave the remote mail host empty. The template includes a public Usenet sender. Clear it with `post_as = ""` for read-only access or use your own public address. Save and exit. The preflight sends ATZ and the initialization string to the specified device. It leaves the service stopped. If a check fails, correct the settings with `sudoedit /etc/cdi.toml`, then rerun `sudo -u cdi /usr/bin/python3 /opt/cdi/preflight.py`. A successful probe confirms AT command handling only. Skip the manual installation below and go to section 3 for the SLIP call. Use the Aberdeen number 01224418025 only on the isolated link.

## Updating a working SLIP installation with mail and news

Use this procedure between calls on an existing SLIP installation. Extract the new ZIP into a fresh directory, then run the commands below from that directory. Skip `setup.sh` on upgrades. The commands back up the installed software and configuration, install the matching Python modules including `web.py`, and verify that `/etc/cdi.toml` is unchanged.

**Check the modem connection first.** The Pi accepts any dial-in and POP3 credentials. Anyone with access to the line can use the configured services, including deleting real mail. Keep the modems directly connected on a private line.

```sh
python3 -m unittest -v &&
backup=$(sudo mktemp -d /var/backups/cdi-XXXXXXXX) &&
sudo cp -a /opt/cdi /etc/cdi.toml "$backup/" &&
echo "Backup saved in $backup" &&
sudo systemctl stop cdi.service &&
sudo install -m 755 network /opt/cdi/ &&
sudo install -m 644 web.py mail.py news.py dial.py tone.py preflight.py gateway.py /opt/cdi/ &&
sudo cmp /etc/cdi.toml "$backup/cdi.toml" &&
sudo -u cdi python3 /opt/cdi/preflight.py &&
sudo systemctl start cdi.service
```

Save the backup path. If a command fails, check its output before continuing. Follow [the first call procedure](#3-first-aberdeen-call) to check the updated gateway with your existing configuration.

### Configuration

Edit `/etc/cdi.toml` with `sudoedit /etc/cdi.toml`. Keep all four section headings, even when `[sites]` is empty.

| Section | What to keep |
|---|---|
| `[modem]` | Serial device, answer mode, timing, dial tone and SLIP settings. |
| `[mail]` | Provider `host`, `user`, `password` and optional `smtp_host`. Keep the provider password on the Pi. |
| `[sites]` | Any direct sites you use. FrogFind works with an empty table. |
| `[news]` | Server, group pattern, favorites, size limit and public sender. Keep `post_as = ""` for read-only access. |

After a successful call, remove the obsolete `[local]` section and its contents, plus `local_user` and `local_password` under `[mail]`. The gateway ignores those settings. Remove `example.org` and `neverssl.com` only if you no longer use them as direct sites. The CD-i can keep its existing dummy values.

Check the section names without displaying passwords, then restart between calls.

```sh
sudo -u cdi python3 -c "import tomllib; print(list(tomllib.load(open('/etc/cdi.toml', 'rb'))))" &&
sudo systemctl restart cdi.service
sudo journalctl -fu cdi.service
```

### Rollback

In the same shell, use the backup from the upgrade. In a new shell, first set `backup` to the saved directory path. This restores the previous software and replaces any configuration edits made since the backup.

```sh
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
lsusb
ls -l /dev/serial/by-id/ /dev/ttyACM* /dev/ttyUSB*
python3 --version
sudo apt update
sudo apt install python3-serial nftables iproute2 usbutils
python3 -m unittest -v
```

The Dell needs a Linux driver exposing a usable serial modem with AT commands and data answer mode. A USB listing alone is insufficient. Prefer the stable /dev/serial/by-id path. A software modem that requires an unavailable driver needs a different modem. Check that no terminal, ModemManager session or getty is using the port.

### Version 2 profile

Select the first number **01224418025** (Aberdeen) on the CD-i, using tone dialing on the isolated line. The Pi answers on detection of dialing and does not check the number. The disc maps this entry to Pipex, provider 0. Enter any subscriber ID and password the player accepts, for example **12345** and **DDDDD**. The Pi prompts for both and discards the replies. Use dummy values because the modem link carries them in plain text. If protocol selection is available choose SLIP. This profile was verified on Issue 02 hardware. Saved settings could change the protocol.

**Access control.** Anyone who can call the modem can read and permanently delete mail, send messages and post to Usenet when those services are configured. Keep the line private, including on a PBX.

## 2. Install and configure

Use a dedicated Pi with no conflicting 10.77.0.1 or 10.77.0.2 address, cdi0 interface or cdi_gateway nft table. Commands assume a fresh installation. Network setup runs as root. The gateway runs as the cdi user. Keep /opt/cdi and the config writable only by root.

```sh
sudo adduser --system --group --no-create-home cdi
sudo adduser cdi dialout
sudo install -d -m 755 /opt/cdi
sudo install -m 644 gateway.py web.py mail.py news.py dial.py tone.py preflight.py /opt/cdi/
sudo install -m 755 network /opt/cdi/
sudo install -m 644 cdi.service /etc/systemd/system/
sudo test -e /etc/cdi.toml || sudo install -o root -g cdi -m 640 example.toml /etc/cdi.toml
sudo systemctl daemon-reload
sudoedit /etc/cdi.toml
sudo -u cdi python3 /opt/cdi/gateway.py /etc/cdi.toml --probe
```

Probe sends ATZ and the configured initialization string. It resets the active modem settings. Expect “Modem ready”. If the combined command returns ERROR check the modem manual for supported DTR and carrier settings. Port speed is the USB serial rate, independent of the negotiated telephone speed.

Leave the mail host empty on the first test. Keep answer = "tone" and select the correct Dell serial device. The dummy dial-in password travels over the isolated line in clear text.

## 3. First Aberdeen call

```sh
sudo systemctl restart cdi.service
sudo journalctl -fu cdi.service
```

Wait for “Sending dial tone” before dialing. The gateway expects login, password and protocol responses. If “Expected SLIP” appears, check the player's saved protocol. If the player stalls at the protocol prompt, try protocol_prompt = false in /etc/cdi.toml and restart cdi.service. To check for traffic use `sudo tcpdump -ni cdi0 -tttt ip` while the service is running.

Read the journal from the top. Timestamps are seconds from process startup. CONNECT confirms carrier only. An unanswered prompt points to the login exchange. “Dial-in prompts complete, switching to SLIP” means the Pi sent the SLIP banner. “First inbound SLIP IPv4 packet” confirms the player sent IP data, and a DNS, HTTP or POP3 event confirms the request reached a local handler. DCD low means the modem reported loss of carrier. “Pi dropping DTR” is local cleanup, including after a timeout. The gateway omits login values and packet contents. Share just the timestamped events if troubleshooting.

Use 10.77.0.2 for the player, 10.77.0.1 for DNS and mail where editable. The Pi intercepts the link's UDP 53 and TCP ports 25 and 110 even with fixed provider addresses. It locally answers the old ping to 194.130.212.34 through Linux ICMP. Check that your firewall permits this traffic. The news name resolves locally and the Pi intercepts TCP 119.

Open http://10.77.0.1/ or http://www.cd-online.co.uk/ on the player. Both open the FrogFind homepage. Try the Philips CD-i search link. On failure compare packet summaries to logs. No packets after login suggests a serial prompt, address, carrier or framing issue. Do not share raw captures or mail contents.

## Usenet settings

If an older configuration lacks `[news]`, copy that section from [example.toml](example.toml) and clear the prefilled `post_as` value before starting the gateway. Preserve your existing favorites and sender if you already have this section.

The standalone check uses the first favorite (normally rec.games.video.classic) and never posts. Pass the TOML file explicitly, for example `python3 news.py example.toml` from the package directory. To test the installed configuration, run `sudo -u cdi python3 /opt/cdi/news.py /etc/cdi.toml`.

Use the [news section in example.toml](example.toml) to configure the service. All five settings are required. The gateway reports missing keys before opening the modem. Restart the service between calls after editing `/etc/cdi.toml`.

| Setting | Meaning |
| --- | --- |
| `host` | Hostname for anonymous reading and posting with verified TLS on port 563. |
| `group` | Python regular expression matched against the entire group name. Names are limited to 100 ASCII letters, digits, dots, underscores, plus signs and hyphens. |
| `favorites` | Ordered group names for the picker. Each must match the pattern. An empty array allows manual entry only, apart from the optional test group. |
| `limit` | Maximum incoming post or reader response size in bytes. Use `131072` for 128 KiB. |
| `post_as` | Public sender address. Empty keeps reading only. The picker lists only the configured favorites, including misc.test in the example. |

By default, the Pi connects anonymously to news.mixmin.net over verified TLS on port 563. Leave the Aberdeen news settings unchanged. The local reader allows GROUP, XOVER (up to 200 numbers) and ARTICLE. It defaults to a response limit of 128 KiB and status lines to 8192 bytes. It blocks credentials. A nonempty `post_as` enables posting. The example file has a sender filled in. Mixmin sees group and article requests. Articles retain their original encoding.

Choose **Usenet newsgroups** on the homepage or open http://10.77.0.1/news.htm. Select a favorite or enter a group name, press Go and follow the generated link. The original disc menu also works as a source of links. Try rec.games.video.classic first. Look for NNTP GROUP 211, XOVER 224 and ARTICLE 220 in the journal. A 411 means the server lacks that group. If web links do nothing, try the same group from the disc's rec menu.

### Optional public posting

Keep `gateway.py`, `web.py`, `mail.py` and `news.py` together in the installed directory. In `sudoedit /etc/cdi.toml`, edit only the post_as line in the existing [news] section. Use an address you are willing to publish. Set `post_as = ""` for read-only access.

```toml
post_as = "reader@example.invalid"
```

Restart `cdi.service` between calls. Open **Usenet newsgroups** and choose **Post** beside **misc.test** for a public test. The disc also has its own post and reply controls. The local form links use the disc's `post:` scheme. The player must select the group via NNTP GROUP before POST. Mixmin accepted a post from the physical CD-i in `misc.test`. Usenet replies have not been verified separately.

Sending makes the subject, message and configured address public. Mixmin may add identifying headers. The gateway replaces the CD-i From field, preserves reply References and accepts one selected group per message. Use plain ASCII text. The default maximum incoming article size is 128 KiB with lines up to 998 characters before dot stuffing. Omit lines containing only a period if the player does not escape them.

The Pi collects the message locally, then opens a new verified TLS connection. `NNTP POST 340 awaiting article` means the gateway is ready for the CD-i. `NNTP POST result 240` means Mixmin accepted the article. Propagation and moderation can delay visibility. If the journal reports an unknown outcome, check the group before sending again. The gateway never automatically resubmits an article. The standalone `python3 news.py example.toml` check remains read-only.

## FrogFind search and reader

### Open a URL from Goto

Enter `http://example.org/` directly in **Goto** and select **Continue** if FrogFind asks. Leave `[sites]` empty to use the reader for ordinary public hostnames. No configuration change or restart is needed for each new site. Use `http://` on the player, or paste a full HTTPS URL into the FrogFind homepage form. The player cannot make a modern TLS connection itself.

The Pi sends the hostname, path and query to FrogFind over HTTPS, including for links to unlisted sites from direct pages. Use only public URLs. Keep private links, passwords and tokens out of Goto. IP addresses, single names and common local suffixes such as `.local` are outside this automatic route. Built-in CD-Online addresses still work locally. Entries in `[sites]` bypass the reader.

Look for `DNS 198.19.` followed by `Goto via FrogFind` and `FrogFind reader` in the journal. If you see `GET example.org`, check whether that site is still listed in `[sites]`. If a cached destination fails after reconnecting, retry after the DNS entry expires.

### Search and navigation

The gateway serves FrogFind by default for the CD-Online login homepage and the Pi root. The CD-i requests the original 174 by 80 GIF from the Pi, which retrieves it from FrogFind once per call. Enable Images on the player to see it. If needed, use Goto and enter `http://10.77.0.1/frog.htm`. Try **Philips CD-i search** or type a search in the form. To read a public page, enter its complete http:// or https:// address in that form. Follow **Continue** when FrogFind asks. Directly visiting `http://10.77.0.1/philips.htm` starts the sample search without a form. For ordinary public links the CD-i sees the website hostname and path. The Pi presents HTTPS destinations as HTTP to the player and remembers the exact FrogFind request during the call. Next advances through the local text, while Next Page in the search results queries FrogFind for more matches. Use Back for the previous page. If a link expires after reconnecting, search again.

The gateway sends submitted searches and reader URLs to [FrogFind](https://frogfind.com/) over HTTPS. Use only public URLs and ordinary searches. Keep passwords, private links and sensitive queries out of this form. FrogFind handles external pages. The Pi removes styles, images, scripts and forms from the returned results and keeps up to 2048 link mappings and page entries in memory per call. Some articles may exceed the size limit or be unavailable. Other configured website links still use the original direct routing.

### Which links get shortened?

Issue 02 accepts a clickable address of **158 characters**. The Pi measures the complete ASCII address after encoding the path and query. At 158 or below it keeps the address. At 159 or above it substitutes a short local link. The journal reports how many links the Pi shortened. This applies to pages the Pi renders through FrogFind. Direct sites in `[sites]` still serve their original HTML.

Search navigation, Continue, and links that would conflict with an existing destination can use a local action URL. The same length rule applies to these actions. **Next** within a split article always opens a page stored on the Pi. After a new call or cache eviction, a website address can be requested again through Goto, but its original HTTPS scheme or FrogFind parameters may need to be restored by repeating the search.

## Testing clickable URL length

With the player connected, enter `http://10.77.0.1/url.htm` in Goto. Choose **50**, click **Test 50** and use **Next** to try longer links. Each screen contains only one long test link. These requests stay on the Pi and require no configuration changes.

The result page and `sudo journalctl -fu cdi.service` report **PASS** for an exact match, **TRUNCATED** for a shorter prefix or **CHANGED** for any other difference. The link size includes the 16 characters in `http://10.77.0.1`. The logged path size excludes them. For example, 527 and 528 characters produce 511 and 512 path bytes.

If the screen fails or the log stops at `URL test ready`, record the length and what happened. A missing request cannot establish where the player cut off the URL. Return to the menu or use a short address such as `http://10.77.0.1/url254.htm` to try any length from 50 through 528. Narrow the gap between the last pass and first failure using intermediate lengths and the neighboring links. Record these results separately from the [Goto editor limit](../RESEARCH.md#issue-02-browser-requests-and-url-lengths).

## Testing the Pi web connection without dialing

For an optional direct test, add `"example.org" = "https"` under `[sites]` in `/etc/cdi.toml`. Existing site entries still work. For packet troubleshooting only, install tcpdump with `sudo apt install tcpdump`.

From the installed folder run `sudo -u cdi python3 /opt/cdi/gateway.py /etc/cdi.toml --check-web example.org`. The process checks a configured origin with the same fetch function as the live gateway. It leaves the serial device and service alone. For DNS errors check the Pi's resolver and Internet connection. For certificate errors compare the printed UTC time to the correct time and check the Pi's CA certificates. Keep TLS verification enabled. A successful result verifies the Pi can fetch the page. The journal separately reports successful writes to the player and failures.

## 4. Enable real mail and web access

**Upgrading from the earlier read-only mailbox?** The CD-i Bin now deletes messages from the provider on sync. Use a dedicated test mailbox and check the provider’s retention settings first.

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

The gateway decodes quoted-printable and base64 plain text. It prefers the inline plain-text part of multipart mail and passes through HTML-only mail. Converted text uses Latin-1 with question marks for unsupported characters. Full-message retrieval is limited to 256 KiB and previews to 100 lines.

On LIST, the Pi checks up to ten messages between 4,096 bytes and 256 KiB for a shorter plain-text version. It keeps compact copies in memory for that POP3 session only. Longer or incomplete messages retain their original listing size. STAT reports the provider total.

The CD-i stores only 60 characters of the sender and alters angle brackets. The gateway simplifies single From and Reply-To fields to bare mailboxes. Check the recipient on the CD-i before sending. A cached letter may retain the original sender. SMTP response logs omit addresses and message content.

### Sending email

Run `sudoedit /etc/cdi.toml`. Add the following line inside the existing `[mail]` section for [eclipso](https://www.eclipso.eu/pop3-imap-smtp-settings/). Keep the existing POP3 settings. Other providers need authenticated implicit TLS on port 465 with the same login for both services. The username must be the full sender address. Leave smtp_host empty or omit it to disable sending.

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

For direct access without FrogFind, add trusted hostnames to `[sites]` using the example format. Always type http:// on the CD-i. The Pi uses the configured upstream scheme per host, validates HTTPS certificates, and serves the result to the player over the private cleartext link. The local DNS server gives each configured origin a distinct 198.18.1.x address. Linux SO_ORIGINAL_DST recovers this address after translation, even for HTTP/1.0 requests without Host. Other eligible hostnames use the [automatic reader](#open-a-url-from-goto). Only GET is supported. Small direct HTML, plain text, JPEG and GIF responses up to 256 KiB work best. Same-host redirects and gzip responses are supported. Cross-host redirects, JS rendering, HTTPS links on the player, forms, cookies, headers for authentication and modern page conversion are outside this prototype. Avoid entering sensitive information or visiting untrusted sites on this legacy browser.

## 5. Automatic answering

Use answer = "tone" for the DreamPi wiring or "ring" for a PBX. Set carrier = true after verifying that the modem drops DCD on disconnect. The service recreates the interface and starts a fresh process five seconds after each call. Check logs for configuration errors before leaving it running.

```sh
sudo systemctl daemon-reload
sudo systemctl enable --now cdi.service
sudo journalctl -fu cdi.service
```

Restart with `sudo systemctl restart cdi` after edits. Stop automatic answering with `sudo systemctl disable --now cdi`. The service removes its own interface and nft table. Do not run manual mode and the service together. If a separate firewall manager reloads its rules, check `sudo nft list table ip cdi_gateway` before using the gateway.

## Hardware result for Issue 02

The Raspberry Pi 3 B+ and RD02-D400 on `/dev/ttyACM0` established SLIP using the Aberdeen profile. The first logged IPv4 packet went to the original mail server at `194.130.212.34:110`. The player displayed the FrogFind homepage and logo. Usenet reading worked and Mixmin accepted a post to `misc.test` with status 240.

The gateway was tested on the same hardware after upgrading and again after removing the obsolete credentials and sample site entries. The working configuration retained `[modem]`, `[mail]`, `[sites]` and `[news]`.

With eclipso, the player reported new mail, displayed sender and subject, opened messages and stopped showing literal quoted-printable line markers after decoding. Composing, replying and deleting a message on the server worked on hardware. The “letter truncated” warning persists.

Run `python3 -m unittest -v` from the `pi` directory for offline tests. These use simulated mailboxes and do not send or delete real mail.
