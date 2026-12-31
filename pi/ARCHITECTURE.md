# CD-Online Issue 02 on a Raspberry Pi

The Pi acts as the player's private dial-up provider. It answers the call, completes the login prompts, and provides local DNS, web, mail and Usenet services. The CD-i still runs its own 1996 TCP/IP stack and browser. The Pi makes separate Internet requests when a service needs them. Use a private, isolated modem pair because the gateway accepts any modem and local POP3 credentials. No disc patch or public telephone connection is required.

## End-to-end map

The diagram shows the default direct connection. Tests used a Raspberry Pi 3 B+, a Dell/Lenovo RD02-D400 USB voice modem on `/dev/ttyACM0`, an original Philips modem and a CD-i 450 for RAM RAID. Hardware selection depends on the serial interface, answer mode and disc support. See [compatibility checks](README.md#1-check-the-physical-link-first) for other models.

```text
CD-i player · Issue 02 · browser, mail, news and RAM RAID
10.77.0.2
    ↕ serial
Compatible CD-i modem
    ↕ private RJ11 line with a line voltage inducer
Linux-supported USB voice modem
    ↕ serial port configured in [modem]
┌──────────────────── Raspberry Pi ──────────────────────────┐
│ tone.py      Dial tone and keypad detection               │
│ dial.py      Answer → text login → SLIP packet exchange   │
│     ↕                                                     │
│ cdi0         Linux TUN interface · 10.77.0.1              │
│ network      nftables redirects and filtering             │
│     ├─ UDP 6666 → 6666  Optional RAM RAID downloads       │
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

Computer ── SSH / SCP ──→ Pi LAN address for installation
Browser  ── HTTP 8765 ──→ cdi-editor.service ──→ /var/lib/cdi/
```

The computer is used for installation, administration and map editing. It can be turned off while the CD-i is online. The LAN address can change with DHCP. On the player, use **10.77.0.1**, the Pi's address inside the private modem connection.

## Follow one call

1. **Start the service.** Linux's service manager, systemd, reads `cdi.service`. It runs `network up` with root privileges to create the virtual IP interface and install a dedicated nftables table. The `cdi` account owns the interface and has access to the serial port through the `dialout` group.
2. **Prepare the listeners.** The service runs `/usr/bin/python3 -u /opt/cdi/gateway.py /etc/cdi.toml` as `cdi`. The process starts DNS, POP3, NNTP and HTTP listeners in background threads. It then calls `dial.call()` on the main thread. Setting `mail.smtp_host` enables SMTP when the sender address and provider password pass configuration checks. Invalid SMTP settings stop startup. With verified game assets, it also starts the RAM RAID UDP listener. The map editor runs in a separate process and can stay online between calls.
3. **Present a telephone line.** The inducer supplies the private loop. The Pi initializes the modem using AT commands. In voice mode, `tone.listen()` sends a dial tone and waits for the modem to report the first keypad digit. The Pi returns to data mode, waits eight seconds by default to allow dialing to finish, then sends `ATA` to answer. The configured 115200 baud is the USB serial rate. It does not measure the analog connection speed.
4. **Complete the login prompts.** The Aberdeen entry `01224418025` selects the Pipex profile on the CD-i. The Pi never has to match all those digits. The player formats subscriber ID `12345` as `cdo12345`. After the modem reports `CONNECT`, the Pi prompts for login, password and, by default, protocol. It discards the password and hashes the browser login for league profile selection, expects SLIP when the protocol prompt is enabled and sends `10.77.0.2 MTU is 1006`. Use a separate test password because this part of the call is clear text.
5. **Exchange packets.** SLIP means Serial Line Internet Protocol. The modem carries a stream of bytes. `dial.packets()` separates the stream into IP packets and removes SLIP escapes. `bridge()` checks the IPv4 source and length, then writes packets to `/dev/net/tun` attached to `cdi0`. Linux handles TCP and UDP. In the reverse direction, `frame()` escapes the reply and adds SLIP boundaries for the CD-i.
6. **Answer legacy services.** Linux rewrites selected destination addresses and ports before passing requests to local listeners. It reverses the translation for replies. The first IP packet logged on the successful call went to the old mail server. The first web page can then come entirely from the Pi, apart from the logo.
7. **Hang up and reset.** With carrier monitoring enabled, the bridge exits when the modem drops carrier. The Pi lowers DTR, a modem control signal, and closes the port. Systemd runs `network cleanup` and normally restarts the service after five seconds. An explicit service stop keeps it stopped. The new process starts with empty caches.

### Match the display to the journal

| Connecting… · modem negotiation | Logging on… · dial-in prompts |
|---|---|
| ![Connecting screen with Stop and Retry controls](../screenshots/guide/connecting.webp) | ![Logging on screen after the modems connect](../screenshots/guide/logging-on.webp) |

If the player stays on **Connecting…**, check for `Carrier connected`. If it reaches **Logging on…**, look for the last prompt that received a response. The first inbound IPv4 packet confirms that the player has started sending data over SLIP.

The gateway and editor replace the default Python server traceback for unhandled requests with the handler name and exception type. This keeps client addresses and raw error text out of those events. The editor also suppresses the default HTTP access log because maze creation URLs carry the title and owner. See [sharing logs safely](README.md#sharing-logs-safely).

## Why old server addresses still work

The `network` script applies destination NAT to packets arriving on `cdi0` from `10.77.0.2`. This covers hardcoded IPs even if the CD-i skips DNS.

| What the player requests | What answers | Internet activity |
|---|---|---|
| RAM RAID, UDP 6666 to `194.130.212.35` | `10.77.0.1:6666` | Serve the selected map, two faces and SBL over the CD-i interface. |
| DNS, UDP 53 | `10.77.0.1:1053` | Per-call lookup table for built-in names, direct sites and FrogFind reader destinations. |
| SMTP, TCP 25 | `10.77.0.1:8025` | CD-i HELO and DATA on the private link. Pi authenticates to the configured provider using verified TLS on TCP 465. |
| POP3, TCP 110, including `194.130.212.34` | `10.77.0.1:8110` | Empty mailbox by default. The Pi ignores the values in USER and PASS. If configured, it logs in to the provider on TCP 995 over TLS using only the credentials in `[mail]`. |
| NNTP, TCP 119 | `10.77.0.1:8119` | Mixmin over TLS on port 563. Optional POST uses a fresh connection after buffering the article. |
| HTTP, TCP 80 | `10.77.0.1:8080` | Local HTML, a FrogFind request, or a request to a configured origin. |
| ICMP echo to `194.130.212.34` or `194.130.212.35` | Linux at `10.77.0.1` | Local reply if permitted by the kernel and firewall. |
| Other traffic | Blocked by the gateway rules | No general forwarding to the LAN or Internet. |

## How Goto finds the right site

The Issue 02 HTTP request builder omits the Host header. See the browser disassembly in the repository’s `RESEARCH.md`. A request such as `GET /wiki/CD-i HTTP/1.0` contains the path but no website name. The DNS listener and web handler share a single `Addresses` instance for the call. Linux preserves the original destination through translation. `Web.do_GET` reads it with `SO_ORIGINAL_DST`.

| Original destination | How the Pi handles the request |
|---|---|
| `10.77.0.1` or `194.130.212.34` | Handle local routes. Unrecognized paths return the FrogFind homepage. |
| `198.18.1.1` through `198.18.1.254` | Look up a direct site by its position in `[sites]`. Fetch over the configured HTTP or HTTPS scheme and serve the original content. |
| Assigned `198.19.x.x` | Recover the hostname, append the path and query, and look up the FrogFind reader target. |
| Other unmapped destinations | Return HTTP 403. If the socket lookup itself raises an OS error, the handler falls back to the local address. |

Built-in names such as `www.cd-online.co.uk` resolve to the Pi. Other eligible hostnames receive temporary addresses without a public DNS lookup by the CD-i. `reader_hostname` checks name syntax and excludes common local suffixes. A DNS reply does not establish that the site exists. The Pi assigns up to 2,048 reader addresses per call, varies the starting address between calls and never recycles an address within a call. At capacity, existing lookups still work and new names receive a negative response.

## RAM RAID sessions and downloads

Each browser call has one league session. The serial login supplies the
subscriber name. The league retains a SHA-256 digest and never receives
the password. A game redial skips profile selection. A registration
form is valid for one browser call. A SQLite transaction creates the
player with no mazes and zero power. The standings view sums maze values
and ranks equal totals together. Players and maze ownership live in
`/var/lib/cdi/ramraid.db`, outside the installed software directory.
Profiles are for a trusted modem cable. The dial-in name is not verified.
Practice games on the disc and legacy unranked reports leave the league unchanged.

`web.py` delegates local game requests to `ramraid_web.py`. Each gateway process loads a verified `ramraid.Library` once. Ranked downloads reuse encoded originals, faces and AI. Edited maps are read at ranked redial.

RAM RAID uses `/maze/homepage.html` or `/ram.htm`. The league challenge page at `/maze/raid.htm` arms the next answer attempt for a space-delimited login and explicit address prompt. A timestamp under `/run/cdi-ramraid` survives the call restart and expires after 180 seconds. After keypad detection, `dial.py` consumes the hint before answering and caps the tone-mode delay at four seconds for that attempt. The UDP handler responds locally to the game's legacy destination. The transit chain still blocks forwarding. Linux handles the IP and UDP checksums and reverse address translation. Missing core assets disable this optional listener. Invalid extra maps are unavailable individually. The serial bridge logs the first request header and traces six-byte face and SBL headers in both directions. It reports incoming UDP checksum status for these transfers. After a valid owner face request, it translates checksums matching the Issue 02 leftover owner bytes to standard UDP before TUN delivery. Linux still validates the packet. The server briefly checks for a queued request from the same peer before resending a repeated fragment. The server logs each fragment sent without logging the subscriber name.

Schema version 3 retains challenge history and archives version 2 attempts as unranked. The profile link
identifies the holding, owner and current browser session. The Pi checks
the selection, builds the 48-character launch argument and records a
one-time ticket alongside the selected maze, owner and power values.
The redial marker carries that ticket across the service restart.
After carrier and before game login, the Pi verifies the holding again.
Slot 0100 uses fixed Chris and Paul faces. Other slots use the two profile faces.
A stationary face uses a private copy of SBL 001 with the forward step set
to zero. Moving faces use the verified original AI.
The UDP handler and serial checksum correction both use the single owner verified at redial. IDs 0101–0106
select layouts 000–005. Starting a challenge records the connection only.

The report omits the maze ID. The Pi assigns a distinct DD/MM/HH label
per player, owner and initial power combination, reserving 030205 for
legacy links. After the web handler checks report format and check digits,
the league matches the subscriber and echoed fields against a started
challenge. Only the latest selection is eligible. A SQLite write transaction
checks ownership, layout, value and intervening transfers, then records
the score and moves the holding if the rating reaches max(100, maze value).
Standings sum current holdings. Repeat reports return the recorded result.
Earlier rehearsal records remain in the database but are ineligible
for redial or scoring. The Pi trusts the local game client.

Schema version 4 adds an active flag to holdings. Installation and league pages ensure a verified Victory Lane has one active holding unless explicitly deleted. Layout -1 uses slot 0100, fixed faces and stationary movement by default. The first owner is MAINFRAME. The `--reset-victory` command retires the current holding and creates another for MAINFRAME worth 110 in one transaction. Historical reports retain their original holding IDs and attempt codes, so old redials and pending reports cannot win the new holding.

Schema 5 enforces a unique active owner with a partial unique index on `mazes(layout)`. Duplicate holdings are retired using [the migration rules](README.md#ram-raid-league). Inactive rows preserve challenge history. A case-insensitive unique index protects titles. New slots use layout + 101, starting at 0107 and bounded by the four-digit launch field. Slots created in the editor use the standard faces and default to moving targets. The server reads their original bytes from `custom_maps` at redial, so no service restart is needed.

Schema 6 introduced `custom_maps.stationary` for custom slots. At redial a stationary maze gets the same per-download AI change as Victory Lane, including after layout edits. Existing custom mazes keep normal movement. Deleting a maze retires its holding and records it in `deleted_mazes`. Recovery creates a new holding for the previous owner. The active holdings determine standings and eligibility for pending raids.

The current schema (7) stores movement settings in `maps.stationary` for all slots. Changing maze settings retires the holding and creates a fresh one for the same layout. The editor checks the submitted revision before saving. Player management uses a separate roster revision covering the players and their holdings. Retiring a player clears the login and reserves the internal ID for past reports. Active and recoverable holdings transfer to a chosen successor in one transaction. If the original owner of 0100 has been removed, an explicit reset prefers the first surviving computer by ID, then a human.

## Maze editor and published layouts

At ranked redial, `Session.start` reads a published override for that layout
if present. For moving faces on custom layouts or slot 0100, `ramraid.face_patrol` checks the route against the collision grid and adds turn markers to a download copy when needed. The game server keeps the compressed bytes for that call.

The editor uses the verified AI bytes from `ramraid.load()`. The gateway pads them to 40 blocks of 512 bytes only when preparing the CD-i download. The initial page includes each disc template once. A slot whose bytes exactly match a disc map refers to that template by index. The editor clones the design when opening it. Saved changes and other API responses carry the full design.

The editor previews routes via `POST /patrol`. The response maps `face` and enemy spawn coordinates to lists of grid points. The Pi reserves traced enemy paths when generating automatic face turns. The editor checks custom routes against shared turns, switches and unmodified disc patrols.
The browser validates each drawn segment against the compiled collision grid.
Manual turns live in the exported NavGrid. The editor retraces them when
opening a league design or importing a map. No extra database field is needed.

| Editor component | Responsibility |
|---|---|
| `editor_server.py` | Serves the LAN editor, validates requests and applies revisions, map overrides and league transactions. |
| `editor/maps.py` | Decodes map records and builds the editor page with disc templates and scripts. |
| `editor/mazes.html` and `editor/mazes.js` | Interface, canvas, editing tools, history and file actions. |
| `editor/model.js` | Validates projects and edits placements, edges and linked passages. |
| `editor/native.js` | Compiles native maps, including collision, visibility, switches and shared navigation directions. |
| `editor/patrol.js` | Selects sprites, requests previews and draws patrols. |
| `editor/play_ai.js` | Interprets enemy and face routines from the verified Issue 02 `level02.cai` included in the editor page. Each playtest has independent sprite state and shared counters. Browser callbacks handle navigation, sight, attacks, knockback and the change of portrait. The face uses the route returned by the Pi, including any automatic turns. |
| `editor/play.js` | Runs local combat, ammo counters, projectiles and blast checks using the league launch parameters, compiled collision samples and patrol traces. Each run keeps its own switch states and texture table. The navigation grid connects conditional cells to switch numbers. |
| `editor/play_audio.js` | Loads the effects bank and selected music from the authenticated editor audio routes. Web Audio handles mixing, pausing and playback in the browser. |
| `editor/play_view.js` | Fetches optional private artwork from `GET /graphics` on first playtest, caches decoded tiles and draws both views on Canvas. Replays the recorded face cycles on completion, handles keyboard controls and discards the simulation on exit. |
| `editor/league.js` | Manages drafts, published designs, maze settings and player accounts. |

The packaged map digests still apply to the unmodified originals. The editor runs separately
as the cdi user under `cdi-editor.service` on a private IPv4 address.
The installer generates a separate password and systemd loads it from
`/etc/cdi-editor.password`. The server enforces the local subnet and
HTTP Basic authentication. It checks Host, Origin and the
revision of the design and holding before replacing or deleting a maze. The editor service has write access to `/var/lib/cdi/` for SQLite transactions and overrides. Systemd blocks `/etc/cdi.toml`. The browser receives player IDs and names, excluding subscriber hashes. An authenticated `POST /slots` validates the native map, title, owner, power and face option and creates the design and holding in one transaction. File names are derived from database layout IDs. The CD-i interface has no editor route.

### Browser playtest

The [playtest](README.md#browser-playtest) runs on the computer that opens the editor. It works while the gateway waits for a call. It does not dial, start a ranked challenge, publish a design or submit a score.

1. The authenticated editor page includes the verified AI module and the disc templates. **Playtest** compiles a copy of the current draft. For a moving face it posts the 51,200 bytes to `/patrol/face` and receives only the face route. Automatic turns still avoid enemy paths. The browser simulates enemies from the compiled map. Stationary faces and drafts without a face skip the request.
2. On first use, the browser requests `/graphics`. A missing graphics bank selects schematic mode. The optional `/audio/effects.json` and `/audio/track0.mp3` through `/audio/track6.mp3` routes serve extracted files. All media stays on the private network.
3. The browser simulates combat and draws the scene. The challenger portrait appears during capture and replay in this local session. The turn speed preference uses browser storage under `ramraid.turnSpeed`. Closing the playtest discards the run and stops audio.

### Where the game runs

| CD-i · the game downloads files from the Pi | Computer · the browser runs Playtest |
|---|---|
| ![RAM-RAID Initiated download with progress bars for the map, enemy movement, other users and user data](../screenshots/guide/raid-download.webp) | ![Silicon Valley playtest window over the maze editor with keyboard and sound controls](../screenshots/guide/playtest-window.webp) |

The progress bars on the left belong to the CD-i network game. Check the UDP fragment counts in the gateway journal for that download. The window on the right belongs to the LAN editor. A browser playtest can run while the modem is idle.

## How the Pi handles links

The homepage at `/` or `/frog.htm` contains the FrogFind logo, search form and credits. The Pi fetches and caches a valid `/frog.gif` for the call. The Usenet picker has a separate address, `http://10.77.0.1/news.htm`.

1. **Request a page.** The form accepts a search or public URL. Goto supplies an HTTP address. The Pi sends searches and reader requests to FrogFind over verified HTTPS. FrogFind receives the query or full URL.
2. **Filter the response.** `FrogPage` keeps text and supported FrogFind search and reader links, with up to 512 distinct links per response. It removes scripts, styles and forms. It targets roughly 3,000 characters of generated content per page before navigation.
3. **Choose a clickable address.** `reader_url` extracts an ordinary public destination. `FrogStore.href` presents it as HTTP and remembers the exact upstream target, including HTTPS and extra parameters. For example, the player can see `http://example.org/article` while FrogFind reads the HTTPS version.
4. **Avoid ambiguous destinations.** Search paging, same-address **Continue** actions and links that would collide with local names, direct sites or another stored target can use local `/search?` or `/read?` URLs. This keeps the original query intact.
5. **Apply the hardware limit.** The complete encoded player address can occupy 158 ASCII bytes. Longer links use a local key such as `/f1234abcd.htm`. **Next** within a split article uses a local key for a stored page, even if the article URL itself is short. Direct-site HTML bypasses this processing.

The per-call `FrogStore` holds up to 2,048 entries shared by ordinary reader mappings, shortened links and generated pages. This cache is separate from the DNS table. Eviction or a new call invalidates stored keys. An ordinary address can still be requested through Goto, but a missing mapping loses its original HTTPS scheme or reader parameters. A cached page on the CD-i may outlive either table.

The [journal guide](README.md#reading-the-web-journal) explains what the gateway logs. `HTTP 200 written` confirms that the Pi wrote a response. Check the TV to confirm that the player rendered it.

## Provider connections

- **Mail.** The Pi consumes the local POP3 USER and PASS exchange, then supplies only the provider credentials to POP3 over TLS. LIST can advertise compact versions of messages that fit below 4,096 bytes. A successful provider QUIT commits deletions. The SMTP listener accepts one recipient and sends as the configured account. There is no outbound queue.
- **Usenet.** The Pi greets the player locally and opens the upstream reader connection on demand. A lost connection before a status reply can trigger one reconnect and group reselection. For posting, the Pi buffers the article, checks its group and sender settings and opens a separate TLS connection. It never automatically retries submission.
- **Web.** Direct sites and FrogFind use the same HTTP client. It selects a public, non-multicast IPv4 address, checks TLS certificates for HTTPS and limits the response to 256 KiB both before and after gzip decoding.

## Source and installed files

`setup.sh` and `upgrade.sh` share the file lists in `install.sh`. When adding a gateway module or editor resource, include it in `gateway_files` or `editor_files` so both the source check and installation pick it up. When `ramraid-data/` is present, the installer also checks the required `game_files` and copies any available Victory Lane, artwork and audio files.

Both installers use the complete `pi/` folder. Private assets live in the optional `ramraid-data/` directory. Both services run installed copies. Editing the transfer folder has no effect until the files are installed.

| Source file | Installed location | Role |
|---|---|---|
| `cdi.service` | `/etc/systemd/system/cdi.service` | Active SLIP service, privileges, startup, cleanup and retry. |
| `network` | `/opt/cdi/network` | Shell script for the virtual interface, addresses, NAT and firewall. Records successful setup in `/run/cdi-gateway.active`. |
| `mail.py` | `/opt/cdi/mail.py` | POP3 prompts, provider login over TLS, listing, previews, retrieval and MIME conversion. Forwards DELE to the provider, cancels with RSET and commits pending deletions on QUIT. Also handles outbound SMTP, sender replacement and TLS login. |
| `news.py` | `/opt/cdi/news.py` | Group picker, NNTP reader, optional public posting and read-only upstream check. |
| `gateway.py` | `/opt/cdi/gateway.py` | Configuration, DNS, listener startup and modem handoff. |
| `league.py` | `/opt/cdi/league.py` | SQLite registration, computer players, holdings, ranking and local league pages. |
| `ramraid.py` | `/opt/cdi/ramraid.py` | Verify private files under `ramraid-data/`, encode the map and answer fragment requests. |
| `ramraid_web.py` | `/opt/cdi/ramraid_web.py` | Local game routes, launch pages, redial controls and score report validation. |
| `web.py` | `/opt/cdi/web.py` | HTTP, FrogFind, direct sites and upstream checks. |
| `dial.py` | `/opt/cdi/dial.py` | Serial modem control, login prompts, SLIP framing, TUN exchange and timestamped events. |
| `tone.py` | `/opt/cdi/tone.py` | Voice-mode dial tone and keypad digit detection. |
| [LICENSE](LICENSE) and [NOTICE.md](NOTICE.md) | `/opt/cdi/` | Copies of the project licence and third-party notices for standalone Pi installations. The LAN editor serves both as plain text after authentication. |
| `example.toml` | Copied to `/etc/cdi.toml` | Configuration template. The installed file holds actual settings. Protect any real mailbox credentials. |
| `preflight.py` | `/opt/cdi/preflight.py` | Checks local settings, TUN, routes and the serial port. Sends modem initialization commands. Run with the service stopped. |
| `cdi-editor.service` | `/etc/systemd/system/cdi-editor.service` | Independent LAN editor service. Loads the generated password from `/etc/cdi-editor.password` and optional address from `/etc/cdi-editor.env`. |
| `ramraid-data/` | `/opt/cdi/ramraid-data/` | Ten original maps, two faces, AI, optional browser artwork, effects, MP3 tracks and generated Victory Lane. Regular league slots use the first six maps. |
| `upgrade.sh` | Installer folder only | Backs up software, settings and league data and updates the entire installation. |
| `editor_server.py` and `editor/` | `/opt/cdi/` | LAN editor on TCP 8765, started at boot by `cdi-editor.service`. The browser compiles maps. The Pi validates them and atomically replaces files in `/var/lib/cdi/maps/`. |
| `install.sh` | Installer folder only | Shared source checks and installation functions for the gateway, game and editor. |
| `setup.sh` | Installer folder only | Fresh installation, dependencies, tests, service account, file copies and preflight. |
| `tests/test_ramraid.py`, `test_league.py`, `test_challenge.py`, `test_scoring.py` | Installer folder only | Downloads, redial, profiles, scores, transfers and migration tests. |
| `tests/test_editor.py` | Installer folder only | LAN access checks, template reuse, patrol previews, layout publishing, restoration and redial tests. |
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
| `Web.do_GET` | Maps an incoming destination and path to the homepage, logo, Usenet picker, reader or a configured site. |
| `FROG_START`, `frog_logo` | Homepage layout, links, credits and GIF caching. |
| `frog_query`, `frog_link`, `frog_request`, `frog_page` | Search terms, URLs, accepted result destinations and FrogFind requests. |
| `reader_url`, `HREF_LIMIT`, `FrogStore` | HTTP address selection, the 158-byte boundary and per-call mappings. |
| `FrogPage` | HTML filtering, link rendering and article pagination. |
| `fetch`, `web_reason`, `check_web` | Public IPv4 lookup, HTTP or verified HTTPS requests, response limits, redirects and error reporting. |

### Files on the development computer

| File | Purpose |
|---|---|
| Issue 02 ISO | Original raw CD-i image used for analysis. The Pi does not mount it. |
| `research/disc.py` | Reads the Issue 02 root directory and optionally extracts `cdi_app.bin`. |
| `research/trace.py` | Checks the executable's hash, finds byte patterns and disassembles 68000 code using Capstone. |
| `research/ramraid.py` | Inspects the game programs and launch links on the original disc. |
| `research/audio.py` | Decodes mono ADPCM effects and separates interleaved MPEG streams for optional FFmpeg conversion on the extraction computer. |
| `research/graphics.py` | Reads wall and sprite banks from the local disc and prepares indexed graphics for the LAN editor. |
| `research/extract_ramraid.py` | Extracts game assets into `pi/ramraid-data/` and compiles Victory Lane. |
| `research/test_offline.py` | Check the assembled editor script and compile Victory Lane with an empty template list. Requires Node.js and no disc image. |
| `research/test_webplay.py` | Checks the browser simulation with compiled editor maps and Node.js. |
| `research/victory.js`, `research/test_native.py` | Generate Victory Lane and check the map compiler using shared `pi/editor/` resources. |
| Top-level `README.md` | Wiring, installation, first call and everyday use. |
| `RESEARCH.md` | Reverse-engineering notes, offsets and protocol evidence. |
| `IMG_0467.MOV`, `IMG_6556.MOV` | Version 1 dialing footage and the later Version 2 browser test. Both recordings stay outside Git. |

### Build and test

Run from the repository root. The base suite runs without hardware or network access. Tests requiring extracted files skip when the files are absent.

```sh
(cd pi && python3 -m unittest -v)
for file in pi/network pi/setup.sh pi/install.sh pi/upgrade.sh; do
    sh -n "$file" || exit 1
done
```

The [automated checks](../CONTRIBUTING.md#run-the-tests) also run `python3 -m unittest -v research.test_offline` with Node.js. The editor compiler runs without a disc because the extraction module loads the disc reader only when needed.

For the additional compiler and playtest suites, follow the [extraction prerequisites](../README.md#3-prepare-the-files-on-your-computer) on your computer. The tests read the raw Issue 02 ISO and use Node.js 18+. FFmpeg is optional for generating music files.

```sh
python3 -m research.extract_ramraid
python3 -m unittest -v research.test_native research.test_webplay
```

Keep the ISO and the generated `pi/ramraid-data/` directory out of commits. Use a clean checkout without assets to verify that the gateway can still run independently of RAM RAID.

## Operating notes

| Change | Edit on the Pi |
|---|---|
| Modem path, tone, timing or serial speed | `[modem]` in `/etc/cdi.toml` |
| Dial-in ID and dummy password | CD-i settings only |
| POP3 and optional SMTP provider settings | `[mail]` |
| Direct hostnames and HTTP or HTTPS choice | `[sites]` |
| Usenet server, favorites, limits and public sender | `[news]` |
| Homepage, logo or search web layout | `/opt/cdi/web.py` |
| Editor address | `CDI_EDITOR_IP` in `/etc/cdi-editor.env`, then restart `cdi-editor.service` |
| Published layouts | Use the [LAN editor](README.md#league-maze-editor) between games. The next ranked download uses the new layout. |

For persistent source changes, edit your local checkout and install the matching copy on the Pi. Restarting ends any active call. Reload systemd with `sudo systemctl daemon-reload` when changing a unit file.

```sh
# Inspect the running SLIP service on the Pi
systemctl status cdi.service --no-pager
sudo journalctl -u cdi.service -n 30 --no-pager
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

The [Issue 02 hardware results](README.md#hardware-result-for-issue-02) cover the Aberdeen SLIP connection, FrogFind homepage, Goto and hybrid link handling, Mixmin reading and posting, eclipso mail, RAM RAID downloads, a ranked transfer, LAN editor access, custom face patrols and an initial Bug and Drone patrol check. Other enemy types and recovery after combat still need hardware testing. The gateway also worked after the [configuration cleanup](README.md#configuration). The original server addresses still route to the Pi without changing the disc.

Offline tests cover the prompt sequence, POP3 credential handling, web routing, mail, news, league scoring, game downloads and editor operations. They use simulated upstream services. Issue 02 can still display “letter truncated”. The Version 1 footage does not establish a successful IP session.

The gateway does not implement unrestricted Internet routing. The isolated cable controls access. Anyone who can dial in can read, permanently delete or send mail and post news when those features are enabled. Keep provider passwords on the Pi.

<!--
SPDX-FileCopyrightText: 2026 Maarten Borms
SPDX-License-Identifier: GPL-3.0-only
-->
