# CD-Online Issue 02 on a Raspberry Pi 3 B+

The Pi acts as the player's private dial-up provider. It answers the call, completes the login prompts, and provides local DNS, mail and web services. The CD-i still runs its own 1996 TCP/IP stack and browser. The Pi makes separate Internet requests when a service needs them. No disc patch or public telephone connection is required.

## End-to-end map

```text
Philips CD-i · Issue 02 · browser and mail client
10.77.0.2
    ↕ serial
Philips CD-i modem
    ↕ private RJ11 line with a line voltage inducer
Dell / Lenovo RD02-D400 USB voice modem
    ↕ /dev/ttyACM0
┌──────────────────── Raspberry Pi 3 B+ ─────────────────────┐
│ tone.py      Dial tone and keypad detection               │
│ dial.py      Answer → text login → SLIP packet exchange   │
│     ↕                                                     │
│ cdi0         Linux TUN interface · 10.77.0.1              │
│ network      nftables redirects and filtering             │
│     ├─ UDP 53  → 1053   DNS mapping                       │
│     ├─ TCP 25  → 8025   Optional SMTP submission over TLS │
│     ├─ TCP 110 → 8110   Mailbox → optional POP3 over TLS  │
│     ├─ TCP 119 → 8119   News → Mixmin over TLS            │
│     ├─ TCP 80  → 8080   Homepage, FrogFind, direct sites  │
│     └─ Echo to the old server → Linux ICMP reply          │
│ gateway.py   Runs the listeners and DNS                   │
│ web.py       HTTP, FrogFind and direct sites              │
└──────────────────────────┬─────────────────────────────────┘
                           ↕ Ethernet or Wi-Fi
         FrogFind · direct sites · Usenet · optional mailbox

Mac ── SSH / SCP over the home LAN ──→ Pi at its LAN IP
```

The Mac is the development and administration machine. It can be turned off while the CD-i is online. The LAN address can change with DHCP. On the player, use **10.77.0.1**, the Pi's address inside the private modem connection.

## Follow one call

1. **Start the service.** Linux's service manager, systemd, reads `cdi.service`. It runs `network up` with root privileges to create the virtual IP interface and install a dedicated nftables table. The `cdi` account owns the interface and has access to the serial port through the `dialout` group.
2. **Prepare the listeners.** The service runs `/usr/bin/python3 -u /opt/cdi/gateway.py /etc/cdi.toml` as `cdi`. The process starts DNS, POP3, NNTP and HTTP listeners in background threads. It then calls `dial.call()` on the main thread. A nonempty mail.smtp_host also enables SMTP. All services share one process and configuration.
3. **Present a telephone line.** The inducer supplies the private loop. The Pi initializes the modem using AT commands. In voice mode, `tone.listen()` sends a dial tone and waits for the modem to report the first keypad digit. The Pi returns to data mode, waits eight seconds by default to allow dialing to finish, then sends `ATA` to answer. The configured 115200 baud is the USB serial rate. It does not measure the analog connection speed.
4. **Complete the login prompts.** The Aberdeen entry `01224418025` selects the Pipex profile on the CD-i. The Pi never has to match all those digits. The player formats subscriber ID `12345` as `cdo12345`. After the modem reports `CONNECT`, the Pi prompts for login, password and protocol. It discards the login and password, expects SLIP when the protocol prompt is enabled and sends `10.77.0.2 MTU is 1006`. Use a separate test password because this part of the call is clear text.
5. **Exchange packets.** SLIP means Serial Line Internet Protocol. The modem carries a stream of bytes. `dial.packets()` separates the stream into IP packets and removes SLIP escapes. `bridge()` checks the IPv4 source and length, then writes packets to `/dev/net/tun` attached to `cdi0`. Linux handles TCP and UDP. In the reverse direction, `frame()` escapes the reply and adds SLIP boundaries for the CD-i.
6. **Answer legacy services.** Linux rewrites selected destination addresses and ports before passing requests to local listeners. It reverses the translation for replies. The first IP packet logged on the successful call went to the old mail server. The first web page can then come entirely from the Pi, apart from the logo.
7. **Hang up and reset.** With carrier monitoring enabled, the bridge exits when the modem drops carrier. The Pi lowers DTR, a modem control signal, and closes the port. Systemd runs `network cleanup` and normally restarts the service after five seconds. An explicit service stop keeps it stopped. The new process starts with empty caches.

## Why old server addresses still work

The `network` script applies destination NAT to packets arriving on `cdi0` from `10.77.0.2`. This covers hardcoded IPs even if the CD-i skips DNS.

| What the player requests | What answers | Internet activity |
|---|---|---|
| DNS, UDP 53 | `10.77.0.1:1053` | Per-call lookup table for built-in names, direct sites and FrogFind reader destinations. |
| SMTP, TCP 25 | `10.77.0.1:8025` | CD-i HELO and DATA on the private link. Pi authenticates to the configured provider using verified TLS on TCP 465. |
| POP3, TCP 110, including `194.130.212.34` | `10.77.0.1:8110` | Empty mailbox by default. The Pi ignores the values in USER and PASS. If configured, it logs in to the provider on TCP 995 over TLS using only the credentials in `[mail]`. |
| NNTP, TCP 119 | `10.77.0.1:8119` | Mixmin over TLS on port 563. Optional POST uses a fresh connection after buffering the article. |
| HTTP, TCP 80 | `10.77.0.1:8080` | Local HTML, a FrogFind request, or a request to a configured origin. |
| ICMP echo to `194.130.212.34` | Linux at `10.77.0.1` | Local reply if permitted by the kernel and firewall. |
| Other traffic | Blocked by the gateway rules | No general forwarding to the LAN or Internet. |

A direct request to a configured site works even when HTTP/1.0 omits the Host header. DNS assigns addresses in configuration order, starting at `198.18.1.1`. Linux preserves the original destination through translation. The web handler looks up that address to select the configured origin. These addresses identify sites on the private link only.

For other eligible domain names, DNS assigns a temporary address in `198.19.x.x`. The DNS and HTTP listeners share one table. When a GET arrives, the Pi recovers the hostname from the original destination, combines it with the path and query and sends the URL to FrogFind. This also works when the player omits the Host header. The table holds up to 2,048 reader destinations per call. Existing entries remain usable when the table fills. The next call starts with an empty reader table.

## Ways to load a page

| CD-i action | Pi behavior |
|---|---|
| Request the CD-Online homepage or `http://10.77.0.1/` | Return the local `FROG_START` HTML. The separate `/frog.gif` request retrieves the original GIF from FrogFind once per call. |
| Use the FrogFind form | Send the query or public URL to FrogFind via HTTPS. FrogFind produces results or a reader page. The Pi turns the response into small pages with local links. |
| Use Goto for a new public hostname | Pass the HTTP URL to the FrogFind reader. Follow Continue if prompted. |
| Use Goto for a hostname in `[sites]` | Fetch the path directly using the configured upstream scheme. This route does not simplify modern HTML. |

**Example search.** The Philips CD-i shortcut requests `/philips.htm`. The Pi fetches `https://frogfind.com/?q=Philips+CD-i`. The Pi extracts a public destination from each FrogFind reader link and emits an HTTP address that the CD-i can follow. It remembers the original reader target, including HTTPS and confirmation parameters. For an address longer than 158 ASCII bytes it emits a short local address such as `/f1234abcd.htm`. Search paging and confirmation actions retain their query through local routes. The player never needs to negotiate TLS or process long reader URLs.

FrogFind provides the external search and reading service. The Pi supplies the local interface, additional filtering and pagination. The footer credits Action Retro, Mac84 and DuckDuckGo. Only submit public searches and URLs. The FrogFind service receives them.

**Navigation.** The Pi targets roughly 3,000 characters of content per page before navigation. Next within an article can serve a stored page without another Internet request. A results link to a new search page can trigger a new fetch. The process stores up to 2,048 reader mappings, short links and pages in memory. Links expire after eviction or a new call. The browser may retain an older page independently.

An HTTP 200 log records a successful write by the Pi. The television is the final check for browser compatibility.

## Source and installed files

The gateway source is under `pi/` in the repository. The ZIP contains the contents of that directory for transfer. On the Pi, `~/cdi-pi/` is the unpacked installer. The running service reads installed copies. Editing an unpacked copy alone will not affect the service.

| File in the package | Installed location | Role |
|---|---|---|
| `cdi.service` | `/etc/systemd/system/cdi.service` | Active SLIP service, privileges, startup, cleanup and retry. |
| `network` | `/opt/cdi/network` | Shell script for the virtual interface, addresses, NAT and firewall. Records successful setup in `/run/cdi-gateway.active`. |
| `mail.py` | `/opt/cdi/mail.py` | POP3 prompts, provider login over TLS, listing, previews, retrieval and MIME conversion. Forwards DELE to the provider, cancels with RSET and commits pending deletions on QUIT. Also handles outbound SMTP, sender replacement and TLS login. |
| `news.py` | `/opt/cdi/news.py` | Group picker, NNTP bridge and live reader check. |
| `gateway.py` | `/opt/cdi/gateway.py` | Configuration, DNS, listener startup and modem handoff. |
| `web.py` | `/opt/cdi/web.py` | HTTP, FrogFind, direct sites and upstream checks. |
| `dial.py` | `/opt/cdi/dial.py` | Serial modem control, login prompts, SLIP framing, TUN exchange and timestamped events. |
| `tone.py` | `/opt/cdi/tone.py` | Voice-mode dial tone and keypad digit detection. |
| `example.toml` | Copied to `/etc/cdi.toml` | Configuration template. The installed file holds actual settings. Protect any real mailbox credentials. |
| `preflight.py` | `/opt/cdi/preflight.py` | Checks local settings, TUN, routes and the serial port. Sends modem initialization commands. Run with the service stopped. |
| `setup.sh` | Installer folder only | Fresh installation, dependencies, tests, service account, file copies and preflight. |
| `tests/test_web.py` | Installer folder only | HTTP, FrogFind and upstream checks. |
| `tests/test_news.py` | Installer folder only | NNTP reader and posting tests. |
| `tests/test_mail.py` | Installer folder only | Simulated POP3, SMTP, MIME conversion and deletion tests. |
| `tests/test_gateway.py` | Installer folder only | Simulated protocol and routing tests. Run `python3 -m unittest -v` from the package directory. |
| `README.md` | Installer folder only | Setup, operating instructions and troubleshooting. |
| `ARCHITECTURE.md` | Installer folder only | This guide. |

### Inside gateway.py

| Where to look | What to change or inspect |
|---|---|
| `main`, `Private`, `TCP`, `UDP` | Listener lifecycle, address binding and allowed player address. |
| `Addresses`, `reader_hostname`, `answer`, `DNS` | Local hostname table and DNS packet handling. |

### Inside web.py

| Where to look | What to change or inspect |
|---|---|
| `Web.do_GET` | Maps an incoming destination and path to the homepage, logo, reader or a configured site. |
| `FROG_START`, `frog_logo` | Homepage layout, links, credits and GIF caching. |
| `frog_query`, `frog_link`, `frog_request`, `frog_page` | Search terms, URLs, accepted result destinations and FrogFind requests. |
| `FrogPage`, `FrogStore` | HTML filtering, short links and pages kept in memory. |
| `fetch`, `web_reason`, `check_web` | Public IPv4 lookup, HTTP or verified HTTPS requests, response limits, redirects and error reporting. |

### Other files on the Mac

| File | Purpose |
|---|---|
| Issue 02 ISO | Original raw CD-i image used for analysis. The Pi does not mount it. |
| `research/disc.py` | Reads the Issue 02 root directory and optionally extracts `cdi_app.bin`. |
| `research/trace.py` | Checks the executable's hash, finds byte patterns and disassembles 68000 code using Capstone. |
| Top-level `README.md` | Reverse-engineering notes, offsets and protocol evidence. |
| `IMG_0467.MOV`, `IMG_6556.MOV` | Version 1 dialing footage and the later Version 2 browser test. Both recordings stay outside Git. |
| `cdi-pi.zip` | Transfer package. No ISO, recordings or live Pi configuration required. |

## Operating notes

| Change | Edit on the Pi |
|---|---|
| Modem path, tone, timing or serial speed | `[modem]` in `/etc/cdi.toml` |
| Dial-in ID and dummy password | CD-i settings only |
| POP3 and optional SMTP provider settings | `[mail]` |
| Direct hostnames and HTTP or HTTPS choice | `[sites]` |
| Usenet server, favorites, limits and public sender | `[news]` |
| Homepage, logo or search web layout | `/opt/cdi/web.py` |

For persistent source changes, edit the Mac source and install the matching copy on the Pi. Restarting ends any active call. Reload systemd with `sudo systemctl daemon-reload` when changing a unit file.

```sh
# Inspect the running SLIP service on the Pi
systemctl status cdi.service
sudo journalctl -fu cdi.service
ip -4 addr show cdi0
sudo nft list table ip cdi_gateway

# After adding "example.org" = "https" under [sites]
sudo -u cdi python3 /opt/cdi/gateway.py /etc/cdi.toml --check-web example.org
# Optional SMTP login test without sending a message
sudo -u cdi python3 /opt/cdi/gateway.py /etc/cdi.toml --check-smtp

# After a configuration or Python change
sudo systemctl restart cdi.service
```

## Evidence and limits

The [Issue 02 hardware results](README.md#hardware-result-for-issue-02) cover the Aberdeen SLIP connection, FrogFind homepage and logo, Mixmin reading and posting, and eclipso mail. The gateway also worked after the [configuration cleanup](README.md#configuration). The original server addresses still route to the Pi without changing the disc.

Offline tests cover the prompt sequence, POP3 credential handling, web routing, mail and news sessions. They use simulated upstream services. Issue 02 can still display “letter truncated”. The Version 1 footage does not establish a successful IP session.

The gateway does not implement unrestricted Internet routing. The isolated cable controls access. Anyone who can dial in can read, permanently delete or send mail and post news when those features are enabled. Keep provider passwords on the Pi.
