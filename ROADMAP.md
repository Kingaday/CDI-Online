# CD-i Online roadmap

The aim is to make it easier to get a CD-i online and to let players challenge each other across different systems. These four goals are proposals. Their order and timing are open.

## What works today

The [current setup](README.md) connects an original player to a Raspberry Pi through two modems and an isolated phone line. The Pi hosts a local RAM RAID league. Players download a maze, play offline and report the result. The browser playtest lets designers check their work without affecting league standings.

## Direct serial connection

Let the Pi emulate the modem through the CD-i serial port. This would remove the two modems and the phone line from the setup.

**First milestone** — Use the original disc to connect, load a page and return to the menu over a serial link. Then check the second call that RAM RAID makes when a player starts a challenge.

## ESP32 gateway

Explore whether an ESP32 can provide a lower-cost gateway. The intended scope includes modem emulation, web browsing, email, Usenet, the RAM RAID league and the maze editor.

**First milestone** — Establish a SLIP session and serve a local page. Measure available memory and storage during a secure upstream connection before deciding which board and software components can support the full gateway.

## Open CD-i modem support

Explore modem support with the [Open CD-i emulator](https://github.com/sigsantilio/opencdi) so someone without a physical player can try the original CD-Online software.

**First milestone** — Discuss the serial interface with the emulator maintainers and compare a virtual dial-in session with the [observed Issue 02 sequence](RESEARCH.md). Any upstream changes are subject to that project's review.

## Shared online RAM RAID league

Let players challenge each other for control of new mazes in one league. The goal is to support original players, a full CD-i emulator and the browser simulator.

**First milestone** — Run a private trial with two players and an original test maze. Verify that a completed challenge transfers ownership once and updates both scores. Define how to verify player identity and results, handle differences in simulator behaviour and share only content cleared for distribution.

The current LAN editor and dial-in services are designed for trusted local use. A hosted league needs a separate public service.

## How to help now

[Report your hardware results](CONTRIBUTING.md#example-hardware-report), compare browser behaviour with the disc or propose a small experiment in [Issues](https://github.com/Kingaday/CDI-Online/issues). Please include what you would measure and how someone else could repeat the test.

<!--
SPDX-FileCopyrightText: 2026 Maarten Borms
SPDX-License-Identifier: GPL-3.0-only
-->
