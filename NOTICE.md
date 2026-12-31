# CD-i Online · Copyright and third-party notices

Copyright © 2026 Maarten Borms

[CD-i Online](https://github.com/Kingaday/CDI-Online) is an independent preservation and interoperability project. It is not affiliated with or endorsed by Philips, the original developers or publishers of CD-Online or RAM RAID, or the services and projects credited below.

## Project licence

You may redistribute and modify the original CD-i Online software and documentation under the **GNU General Public License, version 3 only** ([GPL-3.0-only](https://spdx.org/licenses/GPL-3.0-only.html)). This covers the project's own gateway, league, editor, browser playtest, research tools, scripts, tests and original written guides.

The software comes without warranty, including any implied warranty of merchantability or fitness for a particular purpose, to the extent permitted by law. See the accompanying [LICENSE](LICENSE) for the full terms, including how to provide corresponding source when distributing compiled versions.

Earlier revisions carrying the MIT licence remain available under the terms that accompanied those revisions. This notice does not change the licences of third-party works or add restrictions to the GPL.

## CD-Online Issue 02 and RAM RAID

The project works with *CD-Online Issue 02 – The Internet Game Issue* (1996) for the Philips CD-i. The original software runs on the player. The gateway implements compatible services and the browser playtest simulates game behaviour.

- **Disc and game content.** The project licence grants no rights to the disc image, original executables, AI modules, maps, faces, artwork, fonts, sound effects or music. Supply your own lawfully obtained copy for local extraction. The source distribution excludes the disc image and extracted game files.
- **Research and exports.** The research notes and tests describe file formats, protocol exchanges and selected instruction sequences. A map exported from a disc template can retain original geometry and data even after editing. Check the rights to the underlying material before sharing exports, generated editor pages or playtest packages.
- **Screenshots.** The guides show the original player interface, game graphics, third-party websites and messages alongside project-created interfaces. Rights in the underlying material remain with their respective holders. The project licence does not grant permission to reuse third-party material visible in a capture.
- **Names and marks.** Philips, CD-i, CD-Online, RAM RAID and other names and logos identify compatible products and services. Their respective owners retain any trademark rights. The project grants no trademark licence.

## Credits and services

- [DreamPi](https://github.com/Kazade/dreampi) and the [Dreamcast Live setup guide](https://dreamcastlive.net/dreampi-tutorial/) inspired the modem arrangement and dial-tone approach. DreamPi is a separate project.
- [FrogFind](https://frogfind.com/about) was built by [Action Retro](https://youtube.com/ActionRetro). [Mac84](https://www.youtube.com/mac84) designed the logo. The gateway presents a local search form, fetches the logo from FrogFind and uses its search and reader services. Search results and linked pages retain their own rights.
- The example configuration uses Mixmin for Usenet. The gateway can also connect to the user's mail provider. Each service has its own terms. The project does not operate these services or license their content.

## Separately installed software

The following tools and libraries are installed separately. Their upstream licences apply to them. If you distribute a system image or bundle dependencies, review the exact versions and include their required notices and source materials.

| Component | Use | Upstream information |
|---|---|---|
| Python 3 | Gateway, editor server and research tools | [Python licence and notices](https://docs.python.org/3/license.html) |
| pySerial by Chris Liechti | USB serial modem access | [BSD licence](https://github.com/pyserial/pyserial/blob/master/LICENSE.txt) |
| Linux, systemd, nftables, iproute2 and usbutils | Pi services, networking and USB inspection | Installed system and distribution package notices, including files under `/usr/share/doc/` on Raspberry Pi OS |
| Node.js | Maze compilation and browser simulation tests | [Node.js licence and bundled components](https://github.com/nodejs/node/blob/main/LICENSE) |
| Capstone | Optional 68000 disassembly for research | [Capstone 5.0.7 licence](https://github.com/capstone-engine/capstone/blob/5.0.7/LICENSE.TXT) |
| FFmpeg with libmp3lame | Optional local audio conversion | [FFmpeg build-dependent licensing](https://ffmpeg.org/legal.html) and [LAME](https://lame.sourceforge.io/) |
