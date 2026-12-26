# CD-Online Issue 02 · Browser and network research

The disc runs its own 68000 network stack in `cdi_app`. The [Pi gateway](pi/ARCHITECTURE.md) works with the original software using the Aberdeen SLIP profile. On the first logged successful call, the CD-i sent a TCP packet to `194.130.212.34:110`, the legacy POP3 server. The Pi answered locally and the player went on to request web pages.

The executable contains a conditional mail check, DNS setup, a timed ICMP echo request and several hang-up paths. The original disconnect remains unexplained. A missed ping alone has not been shown to trigger it. The Issue 01 footage and Issue 02 hardware tests are separate evidence.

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
| UDP to port 53 | Compare the DNS journal entry with the [local address tables](pi/ARCHITECTURE.md#why-old-server-addresses-still-work). |
| TCP to port 110 | Look for `POP3 connection`. With an empty mail host the Pi simulates an empty mailbox. |
| ICMP echo to `194.130.212.34` | The Pi redirects this echo request locally. Check the reply and compare its timing with any disconnect. |
| TCP to port 80 | Look for `HTTP GET received` and the subsequent route. A built-in address can bypass DNS. |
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

Run from the repository root with exactly one raw image matching `CD-Online - Issue 02*.iso` in that directory. The trace tool checks the SHA-256 of `cdi_app` directly from the image. It uses 2352-byte sectors with 2048 data bytes at offset 24. The root is at LBA 2270 and cdi_app at LBA 2840. The optional extraction creates a new file without overwriting an existing copy. Capstone is only needed for disassembly.

```sh
python3 research/disc.py
# Optional, creates cdi_app.bin in the current directory
python3 research/disc.py --extract
python3 research/trace.py refs c282d422 4eae702c
python3 -m venv .venv
.venv/bin/python -m pip install capstone==5.0.9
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

On Issue 02 hardware the clickable URL test from commit `ff4c7e0` passed at 158 characters and truncated at 159. The Pi received 142 path bytes on truncated requests, matching the 158-byte limit after subtracting the 16-character `http://10.77.0.1` prefix. This test used ASCII. The 100-character Goto editor and 511-byte HTTP target copy are separate limits.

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
