# Changelog

This log summarises changes that affect users and contributors. See the [roadmap](ROADMAP.md) for proposed features.

## Unreleased

### Security

- Require TLS 1.2 or newer for upstream Usenet connections, with certificate and hostname verification.
- Serve the editor's licence and notices from fixed file paths so request text never becomes a document filename.

## 0.1.0 — First public release

### Gateway and online services

- Connect a Philips CD-i running CD-Online Issue 02 to a Raspberry Pi over an isolated modem link using SLIP.
- Browse through FrogFind from the homepage or Goto. The gateway shortens links longer than the 158-character limit observed on Issue 02.
- Read Usenet articles through Mixmin and optionally post or reply. Posting is disabled by default.
- Read, send, reply to and delete email through a configured provider. **Moving a message to the Bin and syncing can permanently delete it from the server.**

### RAM RAID

- Register players, challenge maze owners and report victories in a local league. Each maze has one owner. A player's power is the sum of the values of their mazes.
- Try a short ranked challenge on Victory Lane. The maintainer of a local league can reset it for another demonstration.
- Use the LAN editor to create mazes, manage players, assign ownership and define patrol routes for faces and enemies.
- Playtest in a browser using schematic graphics or locally extracted artwork. The preview supports optional audio and leaves the league unchanged.

### Installation and privacy

- Install or upgrade from the `pi/` folder. The [upgrade procedure](README.md#updating-an-existing-pi) backs up the installation and preserves existing settings. The first upgrade to unique maze ownership consolidates duplicate layouts.
- Keep the disc image and extracted game files local. The web, mail and news gateway can run without extracting RAM RAID assets.
- Reduce journal detail for editor requests, browsing, mail, Usenet and league challenges. Existing logs remain on the Pi.
- Distribute the project's original software and documentation under [GPL-3.0-only](LICENSE). Install the licence and [notices](NOTICE.md) with the gateway.

### Contributor tools

- Run offline gateway, editor and installation checks on pushes and pull requests via GitHub Actions. The editor checks can compile Victory Lane without the Issue 02 disc.

### Known limitations

- Issue 02 can still display “letter truncated” for a short email. Check webmail for the complete message.
- Modern sites that require JavaScript or sign-in may not work through the reader.
- Browser simulation differs from the original player in timing and combat. Confirm important gameplay changes on hardware when possible.

<!--
SPDX-FileCopyrightText: 2026 Maarten Borms
SPDX-License-Identifier: GPL-3.0-only
-->
