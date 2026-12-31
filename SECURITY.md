# Security policy

## Report a security issue privately

If a problem could expose mail, credentials, private league data or access to a device, keep the details out of public issues, comments and pull requests.

1. Open the repository’s [security page](https://github.com/Kingaday/CDI-Online/security). If **Report a vulnerability** is available, use it to contact the maintainer privately.
2. If the button is missing, open an [issue](https://github.com/Kingaday/CDI-Online/issues) asking only for a private reporting channel. A suitable title is “Private security contact requested”. Wait for a private channel before sharing details.
3. In the private report, include the affected revision, component, setup, expected behaviour, observed behaviour and potential impact. Include only the minimum steps needed to reproduce the issue on a system you control.

Use dummy accounts and sanitised examples. Never send live credentials, mail contents, raw packet captures, full configuration files, backups or disc images. See [GitHub’s private reporting instructions](https://docs.github.com/en/code-security/how-tos/report-and-fix-vulnerabilities/report-privately).

## Versions and fixes

During initial development, report issues against the current `main` branch where possible. If you use an older checkout, include the commit ID and say whether you have tested a newer revision. There are no separately maintained release branches yet. The maintainer coordinates fixes and disclosure with reporters. The project has no guaranteed response time.

## Protect your installation

| Component | What to keep private |
|---|---|
| Modem connection | Use an isolated line and dummy player credentials. The gateway accepts local dial-in credentials without checking them. Anyone who can connect can use the enabled services. |
| Email | Use a dedicated test mailbox where possible. The CD-i can send mail and permanently delete provider messages on sync. Leave mail disabled on a shared demonstration setup. |
| Usenet | Leave `post_as` empty for read-only access. Posting can publish the sender address and message. |
| Browsing | FrogFind receives search terms and destination URLs. Use public pages and keep passwords, private links and tokens out of Goto. |
| Maze editor | Keep port 8765 on a trusted LAN. Editor HTTP traffic, including sign-in credentials, is unencrypted. Never forward the port to the Internet. |
| League | Treat the subscriber ID as a local profile selector. Anyone using the same ID can act as that player. |
| Files and logs | Protect `/etc/cdi.toml`, the editor password, league database and upgrade backups. Review [journal excerpts](pi/README.md#sharing-logs-safely) before sharing them. |

If a secret has already been published, revoke or rotate it with the provider promptly. Removing a post or commit may leave other copies. Tell the maintainer privately where the exposure occurred without repeating the secret.

<!--
SPDX-FileCopyrightText: 2026 Maarten Borms
SPDX-License-Identifier: GPL-3.0-only
-->
