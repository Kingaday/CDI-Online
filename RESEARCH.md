# CD-Online Issue 02 · Browser, network and RAM RAID research

For installation, use the [setup guide](README.md). These notes distinguish disc behaviour, observed hardware results and choices made for the local server. The [architecture guide](pi/ARCHITECTURE.md) describes the current implementation.

The [project licence](LICENSE) covers the original research tools and written analysis. Original disc content remains subject to its own rights. See the [third-party notices](NOTICE.md) before redistributing any extracts or game data.

The disc runs its own 68000 network stack in `cdi_app`. The [Pi gateway](pi/ARCHITECTURE.md) works with the original software using the Aberdeen SLIP profile. On the first logged successful call, the CD-i sent a TCP packet to `194.130.212.34:110`, the legacy POP3 server. The Pi answered locally and the player went on to request web pages.

The executable contains a conditional mail check, DNS setup, a timed ICMP echo request and several hang-up paths. The original disconnect remains unexplained. A missed ping alone has not been shown to trigger it. The Issue 01 footage and Issue 02 hardware tests are separate evidence.

## Test equipment and scope

The Aberdeen SLIP tests used a Raspberry Pi 3 B+ and a Dell/Lenovo RD02-D400 USB modem. RAM RAID was tested with an original Philips modem and a CD-i 450 with working saved memory. Model names in the logs identify the equipment used. Other models can work with the same interfaces. See the [hardware selection guide](README.md#1-connect-the-hardware) and [modem checks](pi/README.md#1-check-the-physical-link-first).

Hardware observations below refer to the original player unless a section identifies the browser preview. A successful browser playtest checks the local simulation. It cannot verify dialling, redial timing or how the CD-i renders a new maze.

## Observing a call on the Pi

Start with `sudo journalctl -fu cdi.service`. The service creates `cdi0` before dialing. For optional packet summaries, install tcpdump and run this in another Pi terminal while the service waits for a call.

```sh
sudo tcpdump -ni cdi0 -tttt -l 'ip'
```

Record the player message, time from CONNECT and which modem dropped carrier first. The interface is recreated for each call. The link carries cleartext data. Do not share raw captures, login values, messages or private URLs.

| Observation | How to interpret it |
|---|---|
| No IP traffic | Check for `Dial-in prompts complete, switching to SLIP`, the player address and carrier state. |
| Unexpected source IP | The bridge accepts IPv4 packets from `10.77.0.2` only. Check the banner and player settings. |
| UDP to port 53 | Match the DNS category (local, direct, reader or unknown) to the [local address tables](pi/ARCHITECTURE.md#why-old-server-addresses-still-work). |
| TCP to port 110 | Look for `POP3 connection`. With an empty mail host the Pi simulates an empty mailbox. |
| ICMP echo to `194.130.212.34` | The Pi redirects this echo request locally. Check the reply and compare its timing with any disconnect. |
| TCP to port 80 | Look for `HTTP GET received` and the subsequent route. A built-in address can bypass DNS. |
| UDP to `194.130.212.35:6666` | RAM RAID is requesting fragments. Compare the request header with the [download log](pi/README.md#test-on-the-cd-i). |
| Hang-up just after the first packet | Check for reflected traffic, serial echo or another process reading the line. |
| Around five minutes of inactivity | Check the player's inactivity setting and prompt. |

A packet capture can show the original public destination before address translation. The `network` script redirects selected traffic arriving on `cdi0` to local listeners and blocks general forwarding. Check `sudo nft list table ip cdi_gateway` while the service is running.

## Login and hang-up evidence

All offsets below are hexadecimal relative to the start of the extracted file.

* `0x9836` collects serial text. `0x98AE` and `0x98CC` call the dotted IPv4 parser at `0x13C5A` with the local IP variable A6+0x1DF6. Avoid printing multiple IP addresses in the banner.
* `0x128D6` handles modem input. `0x12ABC` searches a table at `0x5ADCC` with a four-byte string pointer and two-byte action per record. The strings include `OK`, `ogin:`, `sername:`, `assword:`, `otocol` and final markers including `dress:`, `slip login`, `MTU is` and the bytes C0 45. The protocol response can be lowercase `slip`. The match is state-dependent.
* The working Aberdeen sequence in `pi/dial.py` sends `login:`, `Password:` and, by default, `Protocol:`. It consumes each reply without checking the subscriber ID or password. When prompted, the protocol must be SLIP. The banner is `\r\n10.77.0.2 MTU is 1006\r\n`. The address precedes the final marker.
* `0x12B2E` accepts a final marker at state 5 or later and sets state 7. `0x129B0` sets the online flag A6+0x13C0. `0x9904` selects the receive routine, with SLIP unescaping at `0x9618`. The timeout switch at `0x12C44` reports errors in states 2–5 and returns directly for 6 and 7.
* `0x12CAA` clears the online flag and sends `+++` then `ath0\r`. Calls via A6+0x702C reach this routine. `0x97DE` follows a scan for `NO CARRIER`. `0xA7F2–0xA81C` compares incoming TCP packet offsets 24 and 28 with a saved packet before checking the destination IP. Equality of both words (32 bits each, normally sequence and acknowledgment) triggers hang-up and event 12. This is consistent with reflected traffic. It does not establish that echo occurred.
* A useful emulator breakpoint is module base + `0x12CAA` (raw disc offset `0x674532`). Inspect the return address at the top of the stack on entry. Module-relative `0xA820` points to the TCP comparison, `0x97E2` to the SLIP carrier string, and `0x36144` or `0x361E0` to UI paths.

## Network evidence

* `0x364BA` calls A6+0x75DE, resolving to `0x12CFC`. It fills missing server addresses via `0xC568`. That routine checks numeric addresses and built-in hosts before DNS on port 53. The Pipex profile at `0x5A756` has DNS 158.43.128.1 and 158.43.192.1, mail 194.130.212.34 and news 194.130.212.35. Saved settings can differ.
* `0x364E4–0x36512` tests a preference bit and callback, displays “Checking your mail.....” and calls `0xF04E`. At `0xF098` it selects TCP port 110 and callback `0x10766`. The client expects +OK, USER, +OK, PASS, +OK, STAT, +OK followed by a count, then QUIT. With an empty mail host the Pi returns `+OK 0 0` for STAT. The failure callback at `0xD5A2` and continuation at `0x36342` do not themselves prove automatic hang-up.
* `0x9B46` checks elapsed time since the timestamp updated by `0x9AA6`. At `0x9B92` it computes a remainder modulo 180 and calls `0xBE56` when the remainder is at least 170. That routine builds IPv4 protocol 1, ICMP type 8, code 0 to 194.130.212.34. A separate inactivity comparison at `0x9BAE` uses 300 × (setting + 1) and raises event 13. The strings include a five-minute inactivity prompt.
* The address for www.cd-online.co.uk at `0xCF8E` is paired with 194.130.212.34 at `0x5A0BE`. Port 445 at `0x45008` is associated with a PolyGram order request, with no established role in SLIP startup.

## Reproduce

The commands below use the tested Capstone 5.0.7 environment. Run from the repository root with exactly one raw image matching `CD-Online - Issue 02*.iso` in that directory. The trace tool checks the SHA-256 of `cdi_app` directly from the image. It uses 2352-byte sectors with 2048 data bytes at offset 24. The root is at LBA 2270 and cdi_app at LBA 2840. The optional extraction creates a new file without overwriting an existing copy. Capstone is only needed for disassembly.

```sh
python3 research/disc.py
# Optional, creates cdi_app.bin in the current directory
python3 research/disc.py --extract
python3 research/trace.py refs c282d422 4eae702c
python3 -m venv .venv
.venv/bin/python -m pip install capstone==5.0.7
.venv/bin/python research/trace.py 12caa 12cfc
.venv/bin/python research/trace.py 9b46 9c2a
.venv/bin/python research/trace.py 10766 10930
.venv/bin/python research/trace.py f33e f35e
.venv/bin/python research/trace.py 187e6 188de
```

Start disassembly on an instruction boundary. Embedded tables, data and unrelocated operands can look like instructions. Initialized data starts at file offset 0x59A0E mapped to A6+0x1116. For example, A6+0x702C maps to file 0x5F924, a JMP to 0x12CAA. The scripts read the ISO without modifying it. Disassembly explains the code paths. The hardware observations below come from separate tests with the player.

## Aberdeen in Issue 02

The Aberdeen record at 0x5A98E points to 01224418025 at 0x132B7 and selects provider 0 (Pipex). The branch at 0x124E2 applies cdo%s to the subscriber ID. It does not force the Dutch PPP flag. The Aberdeen profile completed SLIP login and exchanged IPv4 packets on the physical CD-i.

## PPP selection in Issue 02

The dial lookup at 0x12128 compares number suffixes using pointers five bytes before the end of each string. Avoid shorter test numbers. At 0x1222C–0x12260, provider 1 plus a subscriber ID starting with a decimal digit or the prefix uib selects provider 12. Its jump-table entry at 0x127BC goes to 0x12512. That branch sets A6+0x13C2 to 1 at 0x12524 and formats h%s@%s using cd-online.nl. This flag selects PPP handling at 0x9952. It can also be populated from saved settings. Interface language alone cannot identify the protocol.

At 0x94A2 and 0x94B6, the PPP receiver dispatches IPCP (0x8021) and LCP (0xC021). The IPCP handler at 0x929E checks both status words before calling 0x120DE through A6+0x7032. This is a useful progress breakpoint. The serial prompt parser includes “Start PPP” and a separate binary marker 7F FF 03. The precise preamble required on hardware is unverified. See the [Aberdeen call procedure](pi/README.md#3-first-aberdeen-call).

The retired Pi experiment answered the Dutch login with “PPP enabled” because the prompt parser accepts the “abled” suffix. “Start PPP” appeared to trigger another protocol-selection response. The prototype handed the connected serial descriptor to Linux pppd and used an MTU and MRU of 576. Only simulated tests covered this path. The historical implementation is available at commit `10c186c` in `pi/ppp_call.py` and `pi/cdi-ppp.service`. The maintained gateway uses SLIP exclusively.

## Issue 02 browser requests and URL lengths

These offsets are module offsets in the hash-checked `cdi_app`. The clickable link boundary was also tested on the physical player.

| Path | Finding | Evidence |
|---|---|---|
| HTTP headers | The ordinary HTTP/1.0 GET sends User-Agent and Accept headers and omits Host. | At `0xF33E–0xF35A`, the builder uses the template at `0x5A52D` with header strings at `0x5A4DC` and `0x5A4F8`. At `0xF592–0xF5AA` the send path takes the length of that same buffer and passes it to the network routine. None of the six GET and POST templates through `0x5A65B` include Host. |
| Goto text entry | 100 single-byte characters including the scheme, hostname, path and query as typed. | The pointer at `0x5E45A` references “Enter URL” at `0x32D8B`. Both dialogs (`0x3B9C0`, `0x3BB10`) pass 0x64. The editor sets its end limit to start + 100 at `0x33A32–0x33A3C`, skips insertion when the current end reaches that limit at `0x3350A–0x33512`, and writes the NUL after the last character at `0x335AC–0x335B8`. |
| HTTP request target | The initial target copy retains up to 511 bytes plus a NUL. | At `0xF104–0xF126` the target and hostname are copied separately with size 0x200. The helper at `0x13F86` copies at most size minus one and terminates the result. The callback at `0xF0CA` passes the target to the request builder. See also the separate path and host arguments at `0x43572–0x4357E`. |
| HTML hyperlink | A quoted `href` holds up to 158 bytes. | The attribute name table at `0x5B5EC` includes the `href` pointer at `0x5B5F4`. The parser clears its counter at `0x187E8`, copies bytes at `0x18868` and loops while the count is below `0x9E` at `0x188BA–0x188C2`. Storage uses 160-byte slots. |

On Issue 02 hardware the clickable URL test from commit [`d40381c`](https://github.com/Kingaday/CDI-Online/commit/d40381c1f68b320cbc9aeba8c7d7da725ba2775b) passed at 158 characters and truncated at 159. The Pi received 142 path bytes on truncated requests, matching the 158-byte limit after subtracting the 16-character `http://10.77.0.1` prefix. This test used ASCII. The 100-character Goto editor and 511-byte HTTP target copy are separate limits.

### How the gateway uses these findings

The missing Host header makes the original destination IP important. The Pi assigns temporary addresses per hostname and looks up the original destination after translation. The browser test pages were removed after the 158/159 result was confirmed. The offline tests in `pi/tests/test_web.py` still cover the boundary.

The [hybrid reader](pi/ARCHITECTURE.md#how-the-pi-handles-links) measures the encoded HTTP address sent to the player. A short link can retain its website hostname even when the upstream reader URL contains HTTPS or extra parameters. Hardware testing of this version reported normal browsing. The test did not establish a separate maximum for every possible query encoding or verify that browser bookmarks retain their original upstream parameters across calls.

## Newsgroups on Issue 02

The built-in menu starts at NEWS/NEWSLIST.HTM. Recursively scanning the HTML files under NEWS finds 4,970 distinct news: targets. The top-level categories are alt, cdo, eunet, misc, rec, sci and uk. NEWS/CDO.HTM lists cdo.cdi, cdo.games, cdo.general and cdo.help. A link on the disc does not establish current server availability.

The executable contains GROUP at 0x11B34, POST at 0x11B60, ARTICLE at 0x11C9D and XOVER at 0x11D26. It constructs news: links for article selection and paging. The Pi generates the same group link syntax on /news.htm. The gateway accepts a manually entered group that matches the configured pattern, even when it is absent from the disc index. The server still has to carry it.

Issue 02 requested `XOVER 5965-5964` after opening `rec.games.video.arcade`. When GROUP reports zero articles and the player repeats the empty bounds, `pi/news.py` replies with an empty 224 overview locally. Other reversed ranges are rejected.

Issue 02 builds links with `post:%s` for composition and a longer form for replies. The posting path includes GROUP, POST, From, X-Mailer, MIME-Version, Content-Type, Newsgroups, optional References, Subject, a dot terminator and a check for a 24x response. An anonymous TLS probe of Mixmin advertised POST and returned 340 in misc.test. The probe disconnected before sending an article. A later hardware session sent an article to `misc.test` from the CD-i. The Pi logged `NNTP POST result 240`, confirming acceptance by Mixmin. This does not establish propagation to other servers.

## Issue 02 mail previews

The 68000 comparisons at 0x10C84, 0x10D78 and 0x10E42 test the message size against 0x1000. The greater-than path selects TOP %d 60 and the other path selects RETR %d. The player contains the text “letter truncated” at 0x3329E. A long header block or an HTML alternative can put short letters over this threshold before the Pi converts them.

At 0xE906 the display path compares the stored size with 4096 and branches past the warning only when strictly smaller. The gateway compacts some messages, but the latest hardware test still showed “letter truncated”. This remains open.

## Issue 02 SMTP

The command templates between 0x11D58 and 0x11F3F include HELO, RSET, MAIL FROM, RCPT TO, DATA and QUIT. The player checks for 220, 250, 354 and 221 responses. It emits X-Sender, MIME-Version, Content-Type, To, From, Subject and X-Mailer headers. The gateway replaces the legacy identity, uses the single envelope recipient and sends plain text. Sending a new message through eclipso worked on hardware.

The From parsing paths near 0xD7EC and 0xDA0E copy 60 characters and replace the opening angle bracket with a parenthesis. The gateway reduces single display-name addresses to bare mailboxes. The player successfully sent a reply after this change.

## Issue 02 deletion

The disc contains DELE commands at 0x12097 and 0x120B3. A hardware test confirmed that using Bin and syncing deleted the message on eclipso. The offline tests also cover cancellation with RSET, disconnection before QUIT and missing provider confirmation.

## RAM RAID on Issue 02

Disc analysis and hardware tests confirmed both practice launches, a network redial and a complete download and launch of maze 0100 on the CD-i 450. The original league page remains unavailable.

### How a challenge works

1. `GAME.HTM` (LBA 6722) links to `http://www.cd-online.co.uk/maze/homepage.html` for registration and online play. The browser associates this host with `194.130.212.34`. The two practice links invoke a local handler, `file:/cgi-bin/script1?`, with 48 characters of launch data.
2. `cdi_app` contains both disk and network example links near offsets `0x402e9` and `0x40362`. The launcher `game/programs/cdi_maze` reads decimal digits at positions 2–5 (zero-based) and selects local play below 100 or network play from 100 upwards (`0xa3a`). The network argument includes separate player and owner fields. The engine checks five characters at positions 15, 23, 31, 39 and 47 starting around `0x5d86`. Changing just the map number may fail validation. The embedded example requested map 0100 on the CD-i 450.
3. `game/programs/cdi_game` has its own modem and SLIP routines. In the network path it connects (`0x8cc`), fetches a map (`0x902`), faces (`0x97a`) and optional SBL data (`0x9b6`). SBL routines include navigation and firing, suggesting computer-controlled behaviour. **It disconnects at `0xa26` before calling the main game loop at `0xbaa`.** The disconnect path includes a modem hang-up.
4. The launcher handles the return value around `0xeee–0x10de`. Practice returns to `file:///game.htm`. Network outcomes include `/maze/neterr.html` on error, `/maze/homepage.html` for zero and `/cgi-bin/gamend.pl?` plus encoded result data for a score. Browser text near `0x3a443` prompts the player to go online and report power. The separate `RESULT.HTM` links to `/cgi-bin/maze/endgame.pl`. The report screen alone does not establish which path was requested.

### Issue 02 launch argument and power

The network example in `cdi_app` and the retired standalone test used this
48-character argument to `file:/cgi-bin/script1?`. Spaces here separate
eight-character blocks. Offsets are zero-based and inclusive. League launches replace the maze number, date fields, player, owner and initial power, then recalculate the five check digits.

```text
01010003 03502050 aa029676 ab029224 00120300 12345670
```

| Offsets | Example | Observed use |
| --- | --- | --- |
| 0–1 | `01` | Version checked against the string at `0x44bc` |
| 2–5 | `0100` | Decimal maze number. Values from 100 select network play |
| 6–7 | `03` | DD copied to report |
| 8–10 | `035` | Last IPv4 octet, decimal 35 |
| 11–12, 13–14 | `02`, `05` | MM and HH copied to report |
| 15 | `0` | Check digit 1 |
| 16–20 | `aa029` | Player ID |
| 21–22 | `67` | Unknown, included in checks only in the paths inspected |
| 23 | `6` | Check digit 2 |
| 24–28 | `ab029` | Owner ID |
| 29–30 | `22` | Unknown, included in checks only in the paths inspected |
| 31 | `4` | Check digit 3 |
| 32–34 | `001` | SBL resource ID |
| 35–36 | `20` | PowerInc parsed into ParmPower |
| 37 | `3` | LOD mask, tested against object flags |
| 38 | `0` | Index into 32-byte parameter rows in miscdata.rtf |
| 39 | `0` | Check digit 4 |
| 40–46 | `1234567` | InitPower echoed in the report |
| 47 | `0` | Check digit 5 |

The engine parser at `0x5aba–0x5c78` and launcher at `0xa86–0xb80`
read different parts of the argument. For network play, `0x5d86–0x5f12`
checks five prefix digits using the ASCII XOR remainder modulo ten
(`0x168ea`). Each prefix ends just before its check digit and includes
earlier checks. Local play skips these comparisons. This explains why
the disc's More Practice link works with the Practice Arena check digits.

**In-game power starts at zero.** At `0x1db6` the engine clears Power
(A6 − 0x7eca) and at `0x1dba` sets PowerUp (A6 − 0x7ecc) to 10.
At `0x42210` each positive pickup adds PowerUp. At `0x42222` a negative
pickup subtracts it with a floor of zero. The 100 threshold at `0x2582`
is a door condition. A win returns the current power at `0x1054`.
Victory Lane's 16 positive pickups and no negatives predict 160,
matching the corrected hardware observation.

**Two similarly named launch fields have separate roles.** The game
parses PowerInc as decimal 20 at `0x5c06–0x5c28` and stores it at
A6 − 0x7e92. No direct read of this variable was found in the pickup
or win paths. InitPower is copied as seven characters by the launcher
and appended unchanged at `0x1098`. Neither is used to initialize the
in-maze counter in the inspected code. The original league's treatment
of these values remains unknown. The local league tracks the reported run power separately from the sum of owned maze values.

### Victory Lane power experiment

The retired experiment used `0101000303502050aa001670aa0022280010530300005007`.
The original maze 0100, difficulty, stationary face and pickup layout
stayed fixed. The test owner name `cdoaa002` leaves `a0` in the transmit
buffer after a four-byte player name. The experimental gateway recognised both owner
names for the checksum correction. For a score of 160 the inferred query
is `03020548aa001270aa002310916000005000`. The journal omits the raw query.

On December 28 the CD-i 450 started at 0, gained 10 per smiley and
finished at 160. Changing PowerInc from 20 to 05 and InitPower from
1234567 to 0000500 left all three observations unchanged. At 08:41:47
the Pi accepted a 36-character gamend.pl report, matched player aa001,
owner aa002 and InitPower 0000500, and returned HTTP 200. The player
confirmed those fields on screen. This verifies that the launch values
survive the redial. The IDs are supplied by the link and do not establish
the caller's identity. The original league scoring rules remain unknown.

### Local league experiment

Unique ownership, zero initial power and assignment of new mazes in the LAN editor are local design decisions. New mazes use the four-digit network ID field starting at 0107. Local tests covered launch, redial, map transfer and scoring for 0107. Later hardware checks used editor-created copies of Victory Lane. The numeric slot depends on the local league.

The CD-i 450 successfully selected MAINFRAME and launched Digital Fortress
after redial. That run ended without a win. The local rule awards the maze
when a submitted rating reaches its value (minimum 100). The maze keeps
its value on transfer. This is a reconstruction choice. The 450 completed the Victory Lane
rehearsal and then a real ranked transfer. The rehearsal was retired after
that test. The standalone launch was retired. Standard extraction now compiles Victory Lane as a 110-power league maze initially owned by MAINFRAME. See the [reset procedure](pi/README.md#victory-lane).

**Reading a ranked result.** The CD-i displays **Register Victory** after the capture. Following the report link sends the run to the Pi. The example below shows a rating of 160 against a target of 110. The Pi awards the maze’s value of 110. The rank change depends on the other players in this particular league.

| The disc offers to register or replay | The Pi confirms the transfer |
|---|---|
| ![Positive User Access Acquired with Register Victory and Replay Level buttons](screenshots/guide/raid-register.webp) | ![Maze conquered result showing a rating of 160, target of 110 and league gain of 110](screenshots/guide/raid-result.webp) |

See the [complete Victory Lane sequence](pi/README.md#victory-lane) for the report link and the new owner’s profile.

### What the 36-character result contains

The CD-i 450 submitted a 36-character query to `/cgi-bin/gamend.pl` and
the browser displayed 160. The journal omits the raw query. Reconstructing
it from the Issue 02 network example in `cdi_app` and the displayed power
gives `03020548aa029274ab029316916012345678`. The Pi parser accepts this
reconstruction. All positions below are zero-based and inclusive.

| Report | Example | Meaning | Source in 48-character launch argument |
| --- | --- | --- | --- |
| 0–1 | `03` | DD | 6–7 |
| 2–3 | `02` | MM | 11–12 |
| 4–5 | `05` | HH | 13–14 |
| 6 | `4` | Literal | Launcher |
| 7 | `8` | Check digit | First 7 characters |
| 8–12 | `aa029` | Player | 16–20 |
| 13–14 | `27` | Literal | Launcher |
| 15 | `4` | Check digit | First 15 characters |
| 16–20 | `ab029` | Owner | 24–28 |
| 21–22 | `31` | Literal | Launcher |
| 23 | `6` | Check digit | First 23 characters |
| 24 | `9` | Literal | Launcher |
| 25–27 | `160` | Game return value in decimal | Gameplay |
| 28–34 | `1234567` | InitPower | 40–46 |
| 35 | `8` | Check digit | First 31 characters |

In `cdi_maze`, see the copies at `0xa86–0xb80`, the diagnostic labels
at `0xb84–0xc32` and the builder at `0xf22–0x10da`. The literals are at
`0x454–0x45e`. The routine at `0x11c0` XORs the ASCII bytes of each prefix
and reduces the result modulo ten. The last check excludes offsets 31–34.

The launcher copies DD/MM/HH from the link. These fields cannot establish
the actual finish time. The seven InitPower characters are copied as a
string. The example alone does not establish how the league used them.
The Pi records the player, owner and specific holding at launch and
uses the six echoed DD/MM/HH digits to distinguish successive attempts. The report omits the map ID at launch offsets 2–5, and both
Practice Arena and Victory Lane have used the same online slot and link.

`HINTS.HTM` describes attacking higher-ranked subscribers' mazes, fighting RAM's troops, collecting power and finding the owner's token. Combined with the hang-up, this suggests a league where the owner can be offline. The original opponent selection screen and ranking rules remain unknown.

### Game server and packet format

The network example selects **194.130.212.35, UDP port 6666**. The first three octets come from initialized data at `cdi_game` offset `0x46c1b` (A6 + `0x68eb`). Code at `0x5b1c–0x5b48` parses the last octet from launch positions 8–10, here `035`. Other launch links could select other servers. The game attempts ICMP echo during connection. The UDP builder sets both ports to `0x1a0a` at `0x43ba8`.

| Request | Command | Builder offset in cdi_game |
| --- | --- | --- |
| Map | `0x81` | `0x43d6a` |
| SBL | `0x82` | `0x43dac` |
| Face | `0x83` | `0x43df8` |

The inferred six-byte request header contains a packet ID, command and two two-byte fields (`0x43be2`). Map requests carry a map ID and fragment index, followed by a name. The map receiver reads a count at UDP payload offset 2 and copies 512 bytes from offset 6 (`0x42856`). The map decoder at `0x42982` handles repeated bytes and runs of zeros. The CD-i 450 accepted the Phase 3 reply header, fragment counts and compression for maze 0100. The ten 51,200-byte maps under `game/rtfs` and face and AI samples under `game/assets` are useful for comparison. The gateway compresses maps, sends raw faces and pads the SBL to the fragment boundary.

### Pi launch and redial experiments

Both practice links worked on the early Pi homepage. The current setup leaves those links on the disc menu. In the December 27 log,
the browser hung up at 09:47:04. The game dialled at 09:47:38, connected
at 09:48:00 and the Pi received a line during login. No complete password
line arrived in the following 15 seconds. The line contents were not logged.

The game compares tokens only on LF or space (`0x435e0–0x43626`). It expects
`login:`, `Password:`, `Protocol:` and `address:` (`0x43760–0x438a6`).
The game profile terminates prompts with spaces and sends
`address: 10.77.0.2` followed by CRLF. The browser profile is unchanged.
The local confirmation page arms a one-use monotonic timestamp under
`/run/cdi-ramraid` for 180 seconds so the service restart can carry it over.
The Pi handles ICMP echo to the game address locally. The serial bridge logs
the first six UDP payload bytes for the game endpoint. During the initial
redial experiments, the forwarding firewall dropped those packets. With
assets installed, the current gateway answers via local UDP port 6666.

Two subsequent armed calls failed before login. The interval from the first
digit to ATA was 8.69 and 8.71 seconds. The answering modem then reported
`NO CARRIER` after 34.92 and 34.70 seconds respectively. The next experiment
capped the configured delay at four seconds for armed tone-mode calls.
The current gateway retains that cap. An earlier call did connect with the original delay.

### First map request on the CD-i 450

On December 27 the 450 with working memory dialled at 10:43:41. The Pi
applied the four-second game delay, answered at 10:43:46 and acquired carrier
13.45 seconds later. Login, password, SLIP selection and address assignment
completed at 10:44:00. Both the player and delay changed, so this test cannot
isolate the cause of the earlier failures.

The Pi saw ICMP to `194.130.212.35` at 10:44:01, then UDP to port 6666 at
10:44:04. The first six payload bytes were `00 81 00 64 00 00`. This matches
packet ID 0, map request 0x81, decimal map 100 and fragment 0. Only the first
header was logged. Carrier dropped 32.87 seconds later with no game server
running. The log does not establish a retry count or the reply format.

### Phase 3 download experiment

`pi/ramraid.py` maps request `00 81 00 64 00 00` to a reply beginning
`00 81 00 31 00 00`, followed by 512 bytes. The response echoes the packet
ID and command, replaces the resource with a big-endian fragment count
and echoes the zero-based fragment index. This follows the disc's map
reply builder at `0x43e0e` and receive loop at `0x42840`. The receiver copies
a fixed block after checking IP and UDP checksums. Every request stands
alone so resends do not advance server state.

The temporary buffer at `0x426f2` holds 32 KiB. The decoder at `0x42982`
consumes count × 512 input bytes. A zero followed by count and value
repeats the value. One followed by count emits zeros. Other bytes are literal.
Zero-length runs align the stream without expanding into the next buffer.
The disc's `level000.map` becomes 49 blocks and decodes to 51,200 bytes.

The two face loops at `0x42b06` and `0x42c06` copy raw fragments. Victory Lane
uses the local play files `chris.fce` and `paulc.fce` in the same buffer order
as `0x12a6` and `0x12c8`. The example's SBL ID is 001. Its download loop
at `0x429fa` writes directly into a 32 KiB allocation. Serve only the verified
`level02.cai` that the local branch loads at `0xa04`, padded to 40 blocks.
These are local substitutes for the missing server files.

A localhost test replayed all 93 requests over UDP and compared the
reassembled files with the ISO. This did not test Linux NAT, modem timing
or acceptance on the physical player. See [Pi test steps](pi/README.md#ram-raid-downloads).

On the CD-i 450 the Pi sent all 49 map fragments and both owner face
fragments. Carrier dropped about 34 seconds later. The server saw no
player face or SBL request. The screen showed “Scanning for enemy movement”.
This does not establish that the client accepted every reply.

The Pi sent fragment 20 three times. The final two sends and fragment 21
fell within 40 ms. The receive loops copy the next block without matching
its index, so a delayed reply could shift the download. To test that
hypothesis the server waits up to 150 ms on a repeat and skips it only
if another supported request from that peer is queued. A lone retry still
gets a reply. The next 450 run still stopped at half progress and returned
to the alert screen. The SLIP trace identified a separate failure.

At 11:07:09 through 11:07:33 the 450 sent six 10-byte UDP payloads starting
with packet IDs 0x35 through 0x3a, command 0x83, resource 0, index 0.
All failed standard UDP checksum validation before the player face handler.
Both preceding 14-byte owner face requests passed.

The sender at 0x43c40 computes the checksum over the UDP length plus 14,
starting at the 12-byte pseudo-header. The loop at 0x445bc counts whole
words. For a four-byte name after `cdoab029`, the two extra bytes would
be `b0` if the transmit buffer still holds the owner suffix. The journal
does not contain those bytes. The bridge tests this prediction for face
and SBL requests on the same call and translates only exact matches to
standard UDP checksums.

### Successful launch on the CD-i 450

On December 27 the Pi sent all 93 fragments exactly once. It skipped two
queued retries for map fragment 19. The checksum correction matched both
player face requests and all 40 SBL requests. The final SBL reply went to
the modem at 11:15:30. Carrier dropped 5.26 seconds later and the tester
confirmed the game launched. This verifies the correction for this name
length and the disc's Practice Arena served as online maze 0100. The tester
compared the arena on the 450 with the editor view of `level000.map` and
reported an exact visual match. Enemies moved normally in play. Other subscriber name lengths still need hardware tests.

### Victory Lane hardware test

`research/victory.js` uses the editor compiler to build a single enclosed
lane. The start is (24,32), facing code 1. This sets angle zero at
`0x77a2`. The movement routine at `0x2c30` uses the second and first
tables of `miscdata.rtf` for X and Y respectively, giving positive X
for forward movement at zero. Sixteen type 2013 pickups occupy X 25–40.
The type 8 face is at (42,32). There are no switches or other enemies.
The same network launch string selects maze 0100, with PowerInc digits
20 at positions 35–36 (`0x5c06`). Walking to the end of the lane did not trigger a win.

### Stationary face experiment

The 450 displayed the custom lane and smileys, but the face disappeared
before the player reached it. Type 8 becomes sprite class 1, subtype 11
in the game. In `level02.cai`, dispatch at `0x8c` selects `0x218a`.
The active state checks health at `0x1f52`. While alive, it calls the
forward routine with step 8 at `0x1fa6–0x1fac`. The game binds that
callback at `0x1cb4` to `0x414d2`, which adds or subtracts the step
from the sprite coordinates. Victory Lane changes the immediate byte
at `0x1fab` to zero in memory after verifying the original asset.

The zero-health path proceeds through states 2 and 3. The write at
`0x2140` uses callback table slot `0x84`, bound at `0x1d84` to EndGame.
The game checks this flag at `0x1f06` and enters VictoryCam at `0xbe2`.
On December 27 the 450 loaded all seven map fragments and the Pi sent
SBL fragment 40 at 12:11:15. The player confirmed the face stayed still
and shooting it ended the game. Selecting upload returned to the browser.
Following the report link at 12:14:23 produced `RAM RAID report /cgi-bin/gamend.pl query length 36 rating found` and HTTP 200.
The player saw 160 on the report page. The journal omits the rating
and raw query. This standalone test did not create a league entry.

**Capture on the player.** These two frames from a later Victory Lane run show the original face behind the last pickup and the changed portrait after capture. The power display rises from 150 to 160 as the player collects the last smiley. The frames show the visual change, while the timing below comes from the game code.

| Before the final pickup | After the face changes |
|---|---|
| ![Stationary face beyond the last smiley in Victory Lane with 150 power](screenshots/guide/raid-face.webp) | ![Changed portrait after capture with 160 power on the HUD](screenshots/guide/raid-capture.webp) |

### Face contact and capture in the browser

The preview runs the four states dispatched at `level02.cai 0x218a`.
The first tick initialises the sprite. Each active tick resets the cycle
counter, checks health, tests contact, compares current and previous health,
then advances and reads turns. A nonfatal change triggers effect 41. The
face continues its route. The stationary option sets the effective step
to zero and leaves the other checks active.

At `0x1f6c`, `0x1fe0` and `0x20b6`, slot 8 checks a range of 32 units
on both axes. Contact requests sound 9, a five-tick push and damage
index 24 (30 at league settings). These checks continue in both defeat
states. At zero health, effect 45 precedes cycles 1 through 8. The call
through slot `0x80` at `0x2066` uses the second face buffer
(`cdi_game 0x422de`, received at `0x42c06`). Cycles 8 through 1 follow,
then the module sets the end flag. Each animation step sets a delay of
two skipped ticks. In the preview the portrait switches on tick 26 and
the flag is set on tick 53, counting the first zero-health check as tick 1.
The league target is evaluated separately from this flag.

The face builder at `0x73a4` copies 32-byte columns into intermediate
64-row buffers at offsets 4, 8, 12, 16, 20 and 24. The browser approximates
their projection and the narrow eighth pose. VictoryCam at `0x41c6` sets
up a separate zero-health face, restores the first portrait at `0x4292`
and runs the AI again at `0x43ae`. The browser replays the recorded poses
in a local result view. Exact scale, timing and camera presentation still
need comparison on the CD-i. No challenger is authenticated in a playtest,
so the default challenger uses the other portrait.

### Moving face routes

The live face calls the step routine at `0x1fa6`, then calls the callback at
offset `0x20` with D0 zero at `0x1fae`. The binding at `cdi_game 0x1cbc`
points to `0x41564`. At multiples of 64 on both axes this callback checks
NavGrid. With this mask, bytes 1–8 set the heading and a zero keeps the
current heading. The forward routine changes position without consulting
MoveGrid. Simulating those two callbacks produces closed routes on disc
maps 000–005 and 008. Victory Lane starts at (42,32) facing +X with no
turns. Step 14 enters a blocked sample, and step 16 reaches the wall.

For a moving face without a safe cycle the Pi tries a short patrol on the
download copy. On Victory Lane this starts with heading 3 and uses heading
7 at (42,33) and 3 at (42,31). Offline replay covers 320 steps. The user confirmed the automatic patrol on hardware.
The user also confirmed a hand-drawn face route on the CD-i 450.

### Enemy patrols

The allocation branches at `cdi_game 0x7982–0x7bbe` associate map types with
class 1 subtypes. Following the dispatch table at `level02.cai 0x64` identifies
the following calls through slot `0x20` after forward movement.

| Enemy | Map ID | Subtype | Step | Example callback load |
|---|---:|---:|---:|---|
| Bug | 9 | 3 | 4 | `0x36d8` |
| Crash | 16 | 4 | 8 | `0x225a` |
| Boy | 58 | 7 | 4 | `0x4082` |
| Girl | 3002 | 6 | 4 | `0x2b5a` |
| Surfer | 3005 | 8 | 16 | `0x1448` |
| Drone | 3006 | 2 | 8 | `0x17d8` |

Bug, Boy and Girl check sprite byte `0x69` before advancing. The loader
copies bit 3 from the placement mask. An explicit patrol clears this bit
while retaining difficulty flags. No equivalent grid patrol was found for
Mine or Virus. The editor overlay traces unconditional turns. Other AI states can
interrupt movement or read flagged turns, including masks `0x10` for Surfer
and `0x40` or `0x50` for Drone. Offline tests covered the six supported patrol types. A Digital Fortress
test changed the Drone at (39,30) and kept the other traced routes unchanged.

The first [Patrol Lab test](pi/README.md#face-and-enemy-patrols) on the
CD-i 450 looked good to the tester. The plan used a Bug shuttle and a
Drone square in a copy of Victory Lane, with the face stationary. This
was a visual check. Repeat each enemy type separately, then observe
whether combat interrupts its route and whether it returns to patrol.
The first check did not establish those behaviours.

### Reproduce from the raw ISO

Run from the repository root with the image and [Capstone environment](#reproduce) prepared. Only the disassembly commands need Capstone. Addresses above are hexadecimal module offsets. The symbol tables in `game/debug` are useful for names, but some code addresses differ from the shipped executables.

```sh
python3 research/ramraid.py
.venv/bin/python research/ramraid.py cdi_maze a3a a86
.venv/bin/python research/ramraid.py cdi_game 898 bc0
.venv/bin/python research/ramraid.py cdi_game 43ba8 43c20
```

### Inspect and edit the ten disc mazes

The [Pi editor](pi/README.md#league-maze-editor) uses the decoder, interface and
compiler in `pi/editor/`. Run `python3 -m research.extract_ramraid` at the
repository root and [install the extracted files](pi/README.md#ram-raid-downloads).
Open the LAN editor on port 8765 and select **Use disc template…**. Compare 000 with Practice
Arena and 002 with More Practice, as selected by the links in `GAME.HTM`.

The parser at `cdi_game` offset `0x770a` reads a big-endian word count at
map offset `0xa100`, then five big-endian words per record. Type 1 sets
player X, Y and heading. Every map has one start. Maps 006, 007 and 009 have
no other records in this table. Hovering shows the raw fields.

The editor interprets nonzero bytes in the first two 64 × 64 blocks as vertical
and horizontal edges respectively. This gives continuous outlines in level 000.
All recorded coordinates are multiples of 64. Markers use X/64 and Y/64 directly.
All 481 object coordinates fall clear of wall edges without an extra half-cell
offset. Victory Lane confirmed the straight layout on hardware. The custom patrol tests also used this corridor. Complex rebuilt geometry still needs separate checks.

#### Object and switch overlays

The object branches at `0x7808–0x7c7a` identify sprites by their allocation
diagnostics. The game tests the final word against `ParmLod` for many objects.
The editor shows all placements, including ones filtered out during play.

| Group | Map IDs and sprite names |
| --- | --- |
| Enemies and hazards | 9 Bug, 16 Crash, 58 Boy, 3001 Mine, 3002 Girl, 3004 Virus, 3005 Surfer, 3006 Drone |
| Ammunition | 2007 gun, 2046 missiles, 2048 grenades |
| Keys | 5 blue, 6 yellow, 13 red |
| Other | 2012 medikit, 2013 power up, 2023 power down, 8 face sprite |

The next word after the objects counts switch records. Each has seven big-endian
words (`0x7c84–0x7cc0`). The first five give X, Y, type, number and wall texture
index. All 30 switch positions match the centres of their corresponding wall
segments, including multi-segment switches. The editor highlights those segments.

The loader prepends records to a linked list at `0x4134`. The use action at
`0x24a8` calls `0x2efc`, which scans in reverse file order. Both absolute
coordinate differences must be strictly below 64 native units (one tile).
Facing and sight are irrelevant. The first match ends the search even if
its state word at +14 is already set.

The checks at `0x2512–0x2598` read key flags or compare current power with
100. Failure plays effect 2. Success at `0x2f64` sets the state word to 1,
updates texture slots and leaves keys and power intact.

| Type | Requirement | Active control material | Passage side materials | Effect |
|---|---|---|---|---|
| 1 | None | 60 | 2 | 1 |
| 26, 27, 28 | Blue, yellow, red key respectively | 60 | 2 | 1 |
| 51 | None | 74 | No side slots | 54 |
| 52 | 100 or more power | 78 | 2 | 1 |

At `0x16bce–0x16c7c`, movement sample 2 uses the NavGrid byte as a
switch number. A missing or inactive record blocks movement. Closed linked
passages trigger effect 0 on collision. Type 51 skips that sound. On all
seven type 51 controls the conditional samples straddle the wall itself.
The other 23 controls release separate passage cells. Maps 000 and 005
have all three key colours. The browser tests exercise all 30 records.

The preview draws the actual wall edges and keeps the activated type 51
texture visible as you walk through it. Collision and sight rays use the
conditional cells. The precise rendering on hardware still needs checking.
Repeated collision sounds are limited to twice per second in the preview.

#### Create a maze

Choose **New blank maze** for a perimeter and a player start, or choose **Use disc template…**
to edit an independent copy. Drag with **Draw wall** to add straight runs.
Select a palette row to place items or doors. Its checkbox controls visibility.
**Move** drags an object. **Erase** removes the door first and leaves a wall
that can be removed separately. Use the zoom buttons for precise placement.
Undo and redo work with Cmd-Z and Shift-Cmd-Z on Mac or Ctrl-Z and Ctrl-Shift-Z.

**Download… → Save project (.json)** downloads a local `*.ramraid.json` project. **Open file**
reads that project or a compatible native map. Publishing replaces a league
layout on the Pi. The disc image stays unchanged.

The `ramraid-1` format stores a name, edge IDs, five-word object records and
a door list. Its optional `patrol` contains grid coordinates beginning at
the face and returning there for a completed loop. Optional `enemyPatrols`
uses the same arrays keyed by starting coordinates such as `39,30`.
The editor writes the initial heading into each sprite record and turn directions into NavGrid.
A straight crossing is possible when neither path needs a turn. A single
cell cannot turn sprites differently on successive visits. Each door contains a type, control edges and optionally the two
edges bounding its passage. Vertical IDs are `64*y+x`. Horizontal IDs add
4096. Object coordinates retain the game's units. New objects use mask 7
and the selected facing code. Original switches with multiple edges stay
grouped. Previous JSON projects still open. If their geometry matches a disc
level the editor restores its links. Otherwise link any missing passages.

#### Export an Issue 02 map

1. Place an ordinary, coloured or power control on a wall. Select **Link
   passage**, click that control and drag along one to three wall segments.
   The editor cuts a gap and creates two side edges. The shaded area extends
   right of a vertical drag or below a horizontal one. Leave the opposite side
   clear. **Links** shows which control affects each passage. Type 51 acts on
   its own wall segments.
2. Keep the outside frame intact and objects clear of walls. The engine
   allocates 40 switch nodes and 100 normal sprite nodes at `0x1661c` and
   `0x1666e`. Leave spare sprites for effects and projectiles.
3. Choose **Export .map** for a raw 51,200-byte file. Save JSON separately
   to keep the editable project.
4. To create a separate league maze, choose **Add to league…** and assign its owner and power. The optional **Stationary face** setting applies the Victory Lane movement change at download time. It lives in the league database, outside the map file. **Edit maze settings** can change it on any league maze. These settings and **Manage players** are local administration features.
5. To replace a design, select the league destination **before** editing.
   **Save league changes** writes the compiled replacement under `/var/lib/cdi/maps/`.
   The next ranked download uses it. **Reset design** removes that override.
   Exporting a file alone leaves the league unchanged.

The initialization code at `cdi_game` offsets `0x6f00–0x6f56` assigns the
following pointers. The format is fixed size with no extra file header.

| Offset | Bytes | Engine field and representation |
| --- | ---: | --- |
| `0000` | 4096 | xGrid, vertical edges indexed by 64*y+x |
| `1000` | 4096 | yGrid, horizontal edges in the same order |
| `2000` | 256 | Textures, indexed by nonzero edge bytes |
| `2100` | 4096 | SectorGrid, one sector ID per cell |
| `3100` | 8192 | RejectMap, 256 rows of 256 visibility bits, high bit first |
| `5100` | 16384 | MoveGrid, 256 × 256 two-bit collision samples, high pair first |
| `9100` | 4096 | NavGrid, switch numbers at conditional cells and optional AI hints |
| `a100` | variable | Object count, 10-byte objects, switch count, 14-byte switches |
| After switches | to `c800` | Common eight bytes `07 00 49 4e 47 53 00 00` and varying trailing data |

`CheckMove` at `0x16bce` uses 16-unit samples. Zero is free, 1 and 3
block, and 2 consults NavGrid and the switch state. The original upper and
lower nibbles of some NavGrid cells are also read by AI at `0x4158c`.
`CheckVisible` at `0x16c7e` and the AI at `0x412be` look up pairs of sectors.

The final two switch words reference **texture slots** for the two passage
sides. All 23 non-51 controls use this pattern. The control can be far from
its passage. Activation changes both side textures to 2. Type 51 uses zero
for both words and changes the control surface instead. The editor uses
texture values 58, 70, 72, 68 and 76 for controls 1, 26, 27, 28 and 52.

**Original geometry.** The compiler retains the source grids and texture
table when edges, controls and links match an original map. It writes the
object and switch tables and retains the original suffix as space allows.
A byte-identical round trip tests this preservation path.

**Rebuilt geometry.** The compiler uses a standard wall material (34), unique
switch slots, solid perimeter, computed collision and switch navigation.
It partitions the grid into open rectangles, falling back to coarse sectors
if the one-byte limit is exceeded. Visibility is estimated using rays between
perimeter cell centres. New layouts omit optional AI steering hints and use
zero padding after the common marker. These are engineering choices. Original
visibility generation, AI behaviour and padding semantics remain uncertain.
Victory Lane and patrol variants loaded on hardware. Other custom layouts need individual testing. The editor exports uncompressed files. The Pi compresses them
when preparing a game download.

**Browser audio.** In Issue 02, `level02.aud` contains 55 consecutive `SND` records at decimal offset 40358. The loader at `cdi_game 0x89ac` reads a big-endian count of 128-byte groups and the coding byte. The preview decodes mono 4-bit ADPCM at 18,900 Hz except effect 3 at 37,800 Hz. The gun uses effect 3 at `0x2264`. Switches use 1 or 54 at `0x2f86–0x2fc2`. The AI module calls through offset 0x0c with effects 35 and 36 for power pickups and 45 for the face. The browser simplifies other combat cues.

The raw sectors of `music.rtf` carry five MPEG streams on channels 0–4. `music2.rtf` has two more. Audio sectors contain 2,304-byte MPEG packs starting at sector offset 24. They carry stereo 44.1 kHz MPEG Layer II audio. The private extractor converts them to MP3 for browser playback. Game 1–4 correspond to channels 1–4 in the first file. Extra 1–3 cover its channel 0 and the second file. Track selection and looping are preview choices.

**Cockpit and weapons.** The 37 `PIC` records in `level02.tex` store width in four-byte words followed by height and row-major pixels. The playtest extracts records 0–20 and 36 using the sprite palette. The display writes at `cdi_game 0xb24–0xb86` position the borders at (0,1), (352,40), (0,214) and (0,40) on a 384-byte stride. Health, power, weapon icon and ammunition start at x = 44, 96, 248 and 278 on line 226 (`0x16912–0x16a8c`). The key writes at `0x421c8–0x4220c` use x = 316, 340 and 328 for red, blue and yellow. Gun fire alternates picture 36 between the two sides. Weapon modes 2 and 3 allocate class 4 subtypes 1 and 2, respectively, and print the grenade and missile launch messages (`0x22d6`, `0x234e`). Ammunition starts at 50/0/0 (`0x1dc6`), with pickup amounts from `0x42186`, `0x421b4` and `0x42248`. Empty weapons play effects 28, 26 or 30 and skip firing.

#### Combat in the Issue 02 league preview

The league keeps launch character 38 at 0. The game selects a 32-byte row at `miscdata.rtf + 0xd400` (base setup at `0x6ef2`). The object loader at `0x7982–0x7c72` takes starting health from that row. The gun selects class 1 sprites overlapping the centre strip at `0x3250` and subtracts 10 with saturation at `0x33a4`. Power tokens can absorb and be destroyed by shots. The counters at `0x2218–0x236e` and `0x290a` give two ticks between gunshots and eight for grenades and missiles.

| Target | Health offset in row | Health | Gun hits |
|---|---:|---:|---:|
| Smiley, skull, mine | 0, 1, 3 | 20 | 2 |
| Bug | 5 | 40 | 4 |
| Drone, Virus, Girl, Boy, Surfer | 7, 9, 11, 14, 17 | 80 | 8 |
| Face | 23 | 100 | 10 |
| Crash | 20 | 250 | 25 |

The AI callback table starts at `cdi_game 0x1c84`. Slot 0x14 applies player damage using the parameter index passed to `0x4147e`. Slot 0x38 applies area damage at `0x41974` using an axis-aligned range and sector visibility. One tile spans 64 units. The grenade states at `level02.cai 0xb7e–0xd9e` use a 25-tick fuse, damage index 27 (80), sprite range 512 and player range 256. Missile states at `0xda2–0xf2f` check for walls and nearby sprites, then switch to 0x404. The explosion at `0x20e` uses damage index 26 (40), sprite range 96 and player range 256. Mines use 0x405 with index 4 (20) and sprite range 96. Movement at `cdi_game 0x41604` tests successive substeps and reflects direction on blocked axes. The medikit routine at `0x42198` adds 30 and caps health at 100. A skull at insufficient power takes damage index 2 (10) at `0x42242`.

**Browser enemy decisions.** The editor verifies the SHA-256 digest of the local Issue 02 `level02.cai` before embedding it in the authenticated page. The preview interprets the 68000 subset used by the eight class 1 enemy types, their intermediate forms, class 3 death states and the face. Dispatch starts at `0x3a`. The browser handles the sprite list, delay byte at `0x0b` and previous health update at `0x0a` in the instruction stream. Each sprite gets 128 bytes and a budget of 512 instructions per tick. Player weapons, projectile flight and pickup collection still use the separate preview model.

| Sprite offset | Observed use |
|---|---|
| `0x00–07` | Class, subtype, position in 64ths of a tile and grid direction |
| `0x0c` | One-based animation cycle |
| `0x69–6d` | Placement flag, health, state, sequence step and previous health |
| `0x70`, `0x78` | Heading and bearing to player, 1920 units per turn |

The host table initialised at `cdi_game 0x1c84` links the module to the engine. Slot `0x04` checks the sector pair at `0x412be`. Slot `0x50` compares the target bearing with the facing direction at `0x41e1c` before a sight test. Slots `0x1c` and `0x20` move and read masked turns from the compiled NavGrid. Slot `0x40` creates four Virus children at `0x41b9c`. Slot `0x70` changes the sprite type at `0x4225c`. In isolated tests, Girl became a smiley and Boy dropped gun ammunition.

Girl and Crash launch types `0x403` and `0x407` via slot `0x60` at `level02.cai 0x3128` and `0x23c2`. At `0x2430` Crash also checks sight and can request knockback and damage index 21 (40 points). Slot `0x10` selects a push direction at `cdi_game 0x41416`. The movement loop at `0x275a` consumes the counter.

Browser assumptions include 12 ticks per second, clock parity for slot `0x18`, simplified rays, vector rounding, collisions, knockback and shared counters. Difficulty filtering and exact CD-i timing remain unverified. For comparison, use the same facing, route and distance on hardware and in the editor. Compare first contact, wind-up and recovery before testing multiple enemies.

**Sky and floor.** The loader at `cdi_game 0x6db8–0x6e00` finds the `SKY` and `PLF` records in `level02.tex`. The sky data at `0x188` contains 20 rows of 2,080 palette indices. Each row repeats its first 160 pixels after 1,920. At `0xb582` the renderer rounds the heading down to an even offset and reads 160 pixels per row, advancing by 2,080 and drawing upwards from buffer row 41. The rows above use index 1.

The line table at `0x9fdc–0xa16c` advances the source image every four lines from 72 to 251 and reverses direction at 252. The palette writer at `0xb27c` supplies 408 lines of five commands from `PLF` (data at `0xa40c`). Commands 0x81–0x85 update entries 1–5. No-ops retain the last colour. The visible sky base runs from #361050 to #481086. The floor sets all five entries alike, starting at #101010 and ending at #103610. The preview extends the last shade to a symmetric 90-row image. The canvas uses the recorded RGB values directly. Screen scaling and the colour response of a physical TV may differ.

**Browser graphics.** The Issue 02 files `game/rtfs/level02.tex` and `level02.spr` both contain `TEX` and `SPR` records. The leading `PLT` and `PLS` palettes each contain 128 RGB triples. The preview mirrors 32 bright wall columns, each with 64 samples between guard bytes. It looks up the material using the wall edge's slot at offset `0x2000`. The two banks yield 29 material IDs. The mixed `level02.aud` bank adds four more at decimal offsets 1028, 20082, 22208 and 24334. These are passage materials 0 and 2 and activated switch materials 60 and 74. The editor uses a schematic fallback for missing materials, including 66.

Four remaining pickup records are in `game/rtfs/level02.aud`. At decimal offsets 36366, 37364, 38362 and 39360, the class 2 subtypes 7, 3, 1 and 2 correspond to gun ammo (2007), missiles (2046), grenades (2048) and the medikit (2012). Each record contains one 16 × 32 frame. The extractor reads the graphics region before the first sound record.

Sprite class and subtype come from the allocation branches above. The decoder reads six-byte frame headers with height and width shift, followed by column-major indices. The preview uses up to sixteen cycles with five viewing angles, treating 0 and 255 as transparent. It draws the owner's 32 × 32 face with the sprite palette. Enemy cycles come from the AI state. Other cycle timing, mirroring and lighting are approximations. The extracted `graphics.json` stays in the ignored private asset directory.

### Browser controls and verification

The keyboard response is a browser design choice. A tap turns 1° at the default 50%. After 100 ms the player turns continuously at the selected fraction of 2.35 radians per second. The preview checks this behaviour at 30, 60 and 120 simulation updates per second. The schematic view draws one crosshair. The original view approximates the yellow pointer above the gun using sprite palette entry 77. The eight directional pictures at indices 21–28 accompany the overhead position and heading calculation at `cdi_game 0x17106–0x1719a`.

A Silicon Valley recording showed the viewport slipping down after a Drone died. A missing death-frame lookup interrupted the drawing pass before the 34-pixel cockpit translation was restored. The regression test shoots a distant Drone, checks the older graphics fallback and verifies that the drawing state is restored after an injected rendering error.

### Checking the editor and browser simulation

The editor reuses a disc template only when all 51,200 bytes match. Identical walls alone cannot establish that the object positions, headings or patrols match. With the default league and local assets, the initial page went from 957,549 to 888,836 bytes after referencing the six matching templates and compacting the JSON. The size depends on the league and published edits.

The editor needs enemy paths to draw its overlays. The browser simulation reads enemy movement from the compiled map and AI module. It requests only the moving face route at launch. When the Pi must generate turns for the face, it still traces enemy paths to avoid redirecting them.

Run the Pi tests from the repository root with the extracted maps available for the editor checks. The compiler and browser tests also require the Issue 02 ISO and Node.js 18+.

```sh
(cd pi && python3 -m unittest -v)
```

```sh
python3 -m unittest -v research.test_native research.test_webplay
```

The browser tests use the extracted data and a simulated Canvas. They cover Victory Lane, face capture, enemy states, all 30 disc switches, combat, keyboard precision, graphics and audio decoding. Rendering and timing still need side-by-side comparison with the CD-i.

The compiler tests compare all ten unedited
exports with their source bytes and independently force a rebuild, comparing
collision samples at x and y 5 through 250 inclusive. They also verify
conditional switch numbers, object edits, a custom passage, invalid input and
Python decoding of a generated binary. Route tests also cover shuttles, diagonals, multiple enemies, shared crossings, conflicting turns and blocked segments. The outer collision band varies on
the disc and is deliberately excluded from the interior comparison.

<!--
SPDX-FileCopyrightText: 2026 Maarten Borms
SPDX-License-Identifier: GPL-3.0-only
-->
