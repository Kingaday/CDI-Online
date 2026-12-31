# Contributing to CD-i Online

A useful contribution can be as small as confirming that a different USB modem answers a call. You can also improve the instructions, document a disc behaviour or run the offline tests without owning a CD-i.

[Kingaday](https://github.com/Kingaday) maintains the official repository and makes the final decisions on scope, merges and releases. Please follow the [code of conduct](CODE_OF_CONDUCT.md).

## Where to start

[Choose an issue form](https://github.com/Kingaday/CDI-Online/issues/new/choose) for a bug report, hardware compatibility report, feature request or research finding. For sensitive issues, use the [security policy](SECURITY.md).

- **Found a bug?** Search [existing issues](https://github.com/Kingaday/CDI-Online/issues) first. Include the steps, expected result, actual result and the last step that worked. For a suspected security issue, [report it privately](SECURITY.md).
- **Testing hardware?** Report working combinations and failures. Both help other owners decide what to try. Use the example below.
- **Planning a feature?** Check the [roadmap](ROADMAP.md). Discuss major changes, new dependencies or database migrations in an issue before investing time. Small fixes and documentation corrections can go straight to a pull request.
- **Studying the disc?** Compare your findings with the [research notes](RESEARCH.md). Distinguish what you observed on hardware, what you reproduced in the browser and what you inferred.

## Example hardware report

Use these example values as a guide when filling in the hardware compatibility form. Mark anything you did not try as untested.

| Field | Example |
|---|---|
| Project revision | Output of `git rev-parse --short HEAD`, or the release tag |
| Player and disc | Philips CD-i 450, CD-Online Issue 02 |
| Gateway | Raspberry Pi 3 B+, Raspberry Pi OS Lite, OS version |
| Modems and link | Philips CD-i modem, RD02-D400 USB modem, isolated line with voltage inducer |
| Last successful step | Connected via SLIP and loaded the FrogFind homepage |
| What I tried next | Entered example.org in Goto |
| Result | The page opened. Mail, Usenet and RAM RAID untested. |

For a maze problem, include the maze name or slot, face movement, patrol settings and whether you saw it on the player or in Playtest. For browser issues, include the browser and operating system.

[Check logs before sharing](pi/README.md#sharing-logs-safely). Remove addresses, names and identifiers from examples and screenshots. Leave out passwords, live configuration, raw captures, databases and backups.

## Make a change

1. Fork the repository, clone your fork and create a branch from the latest `main`. GitHub Desktop works too.
2. Keep the change focused. Use the [architecture guide](pi/ARCHITECTURE.md) to find the relevant component.
3. Add a regression test for a bug when practical. Update the setup or upgrade instructions if a user needs to do something differently.
4. Review the files you are about to commit. Check that the [licence](LICENSE) and [notices](NOTICE.md) match their copies in `pi/` if you edit them.
5. Push your branch to your fork and open a pull request against `Kingaday/CDI-Online` on `main`.

Use the [pull request template](.github/pull_request_template.md) to describe the problem, how you fixed it, what you tested and what remains untested. Link any related issue. Mention changes to existing settings, stored mazes or league data. For user-visible changes, add a short entry under [Unreleased](CHANGELOG.md#unreleased).

## Run the tests

[GitHub Actions](https://github.com/Kingaday/CDI-Online/actions/workflows/tests.yml) runs [the test workflow](.github/workflows/tests.yml) on pushes and pull requests. Check the **Checks** tab on your pull request for the results.

| Check | What it covers |
|---|---|
| Gateway (Python 3.11) and Gateway (Python 3.13) | Python syntax and the offline Pi suite, including simulated connections, browsing, mail, Usenet, league and editor requests |
| Editor and installation | Shell and JavaScript syntax, matching licence and notice files, the assembled editor script and Victory Lane compilation using Node.js 24 |

The runners use a clean checkout. They never need a modem, a disc image or credentials for external services. Keep private assets out of pull requests even if you see skipped tests.

From the repository root on Linux or macOS with Python 3.11 or newer, run the offline Pi suite. It uses simulated services. Tests that need extracted game files skip when those files are absent.

```sh
(cd pi && python3 -m unittest -v)
```

For installation or networking script changes, check the shell syntax without running the installer.

```sh
for file in pi/network pi/setup.sh pi/install.sh pi/upgrade.sh; do
    sh -n "$file" || exit 1
done
```

With Node.js 18 or newer, you can also check the editor without a disc. This checks the assembled script and compiles Victory Lane without any disc templates.

```sh
python3 -m unittest -v research.test_offline
```

For the additional tests against the original disc, follow the [Issue 02 preparation steps](README.md#3-prepare-the-files-on-your-computer) with your own disc image and Node.js 18 or newer. Rerun the Pi suite with the generated files, then run these additional tests from the repository root.

```sh
python3 -m unittest -v research.test_native research.test_webplay
```

A browser test cannot confirm how the original player behaves. If you have hardware, describe the result separately. Use a test mailbox and leave public Usenet posting disabled unless you intend to publish a message.

## What you can submit

Submit work you have the right to contribute under [GPL-3.0-only](LICENSE). Keep existing attribution, identify any external sources and use the project's SPDX header format for new source files with the appropriate copyright holder.

Keep disc images, extracted files, generated editor pages and game media out of Git. A map exported from a disc template can still contain original data. For a reproducible test case, describe the edits or provide a small original test fixture. See the [third-party notices](NOTICE.md).

<!--
SPDX-FileCopyrightText: 2026 Maarten Borms
SPDX-License-Identifier: GPL-3.0-only
-->
