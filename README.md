# Antigravity for Home Assistant

English / [한국어](README.ko.md) / [Web Guide](https://mokiengineer.github.io/home-assistant-antigravity/)

[![CI](https://github.com/mokiengineer/home-assistant-antigravity/actions/workflows/ci.yml/badge.svg)](https://github.com/mokiengineer/home-assistant-antigravity/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/mokiengineer/home-assistant-antigravity)](https://github.com/mokiengineer/home-assistant-antigravity/releases)
![Arch](https://img.shields.io/badge/arch-amd64%20%7C%20aarch64-blue)
[![License: MIT](https://img.shields.io/github/license/mokiengineer/home-assistant-antigravity)](LICENSE)

A **Home Assistant AI Agent App (Add-on)** repository that runs [Google Antigravity CLI](https://antigravity.google/) (`agy`) behind a dedicated, mobile-friendly **Ingress Web UI** in **English and Korean**. Sign in with your **personal Google account (no API key required)**, connect via **Model Context Protocol (MCP)**, and manage YAML automations safely with **automatic pre-turn `/config` backups**, a colorized **diff viewer with one-click restore**, YAML config checks, and a **fail-closed file guard**.

> **Note**: This is an independent community project and is **not** affiliated with, endorsed by, or sponsored by Google or Home Assistant (Nabu Casa). Use at your own risk and always maintain regular Home Assistant backups.

## Screenshots

![15-second demo of Antigravity for HA showing starter prompt click, YAML automation edit, colorized diff review, and one-click restore](docs/images/en-demo.gif)

| Mobile view | Settings dialog |
| --- | --- |
| <img src="docs/images/en-mobile.png" alt="Antigravity for HA mobile view showing hallway motion log troubleshooting and a one-line YAML diff" width="260"> | <img src="docs/images/en-settings.png" alt="Antigravity for HA settings dialog showing language, Enter key behavior, notifications, Google account, and CLI updates" width="500"> |

---

## Why Antigravity for HA?

Most AI coding agent add-ons wrap a raw CLI inside a browser terminal (`ttyd`, `tmux`). **Antigravity for HA** is a dedicated Ingress Web UI AI agent app with safety guardrails tailored for smart-home configuration:

| Feature | Antigravity for HA | Typical Web-Terminal Add-on (`ttyd`, `tmux`) |
| --- | --- | --- |
| **Interface** | Dedicated mobile-friendly Ingress Web UI | Raw browser terminal emulator |
| **`/config` Safety** | Automatic pre-turn snapshot, colorized diff viewer, one-click restore, and auto `check_config` | Manual git commits or manual backups |
| **Core File Protection** | Built-in fail-closed `ha-file-guard` (`PreToolUse` hook) + AppArmor | Relies on agent compliance or manual caution |
| **MCP & Secret Isolation** | Isolated Unix socket broker for `ha-native` & `mcp.servers`; tokens stay hidden from the agent | Env vars or plaintext `mcp_config.json` inside agent env |
| **Media & Attachments** | Image and file uploads, inline generated image gallery, and safe file downloads | Terminal text only |
| **Controls & Quotas** | Per-chat model and effort, Orchestrator Planner/Executor controls, approval modes, and live quota bars | CLI flags and manual commands |
| **CLI Maintenance** | In-app SHA-512 verified updates, rollback, and HA update notifications | Manual container rebuild |
| **Language Support** | Native English & Korean Web UI and docs (`Auto`, `한국어`, `English`) | English-only |

---

## Add Repository

[![Add repository to Home Assistant](https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg)](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2Fmokiengineer%2Fhome-assistant-antigravity)

Or add the exact repository URL manually:

- **Home Assistant 2026+**: **Settings → Apps → Install app → ⋮ → Repositories**
- **Legacy UI**: *Settings → Add-ons → Add-on Store → ⋮ → Repositories*

```text
https://github.com/mokiengineer/home-assistant-antigravity
```

*(Please add the URL without `.git` or a trailing slash so the AppArmor profile slug matches automatically.)*

---

## Quick Start

1. Add this repository URL to Home Assistant and install **Antigravity for HA**.
2. Start the app and open its **Web UI** from the sidebar (Ingress).
3. Open **⚙ Settings → Google account** and complete **Sign in with Google**.
4. Start a **New chat** and adjust the model, reasoning effort, or approval mode if desired.

See [`antigravity_worker/DOCS.md`](antigravity_worker/DOCS.md) for detailed setup instructions and [`antigravity_worker/CHANGELOG.md`](antigravity_worker/CHANGELOG.md) for release history.

---

## What You Can Ask (Example Prompts)

- **Write YAML automations safely**: *"Create a weekday 22:30 automation that turns off living room lights if no motion is detected for 15 minutes, then verify the YAML config."*
- **Debug failed automations & logs**: *"Check the latest Home Assistant logs for template or integration errors and tell me how to fix the top 3 issues."*
- **Improve Lovelace dashboards**: *"Here is a screenshot of my tablet dashboard (attach image). Suggest a cleaner Sections layout for lighting and climate."*
- **Inspect & control exposed entities via MCP**: *"List all exposed lights currently turned on and turn off everything outside the bedroom."*
- **Audit `configuration.yaml` & packages**: *"Review my `/config/packages` YAML files for deprecated syntax or duplicate triggers so I can check the diff before keeping changes."*
- **Generate visual diagrams & summaries**: *"Draw a diagram summarizing how my heating automation works and show the generated image here."*

---

## Features

- **Dedicated Ingress Web UI (EN, KO)**: Admin-only (`system-admin`) responsive Web UI with conversation history, slide-out mobile drawer, Enter key behavior toggle (`send` / `newline`), file and image attachments (up to 6 files, 10 MiB each), inline generated image gallery, safe download links for generated files, and model usage quota bars.
- **Model, Reasoning & Orchestrator Controls**: Configure model, reasoning effort, and approval mode per chat. When **Orchestrator** is selected, separate **Planner** and **Executor** model and effort controls are synced automatically.
- **Official Home Assistant MCP (`ha-native`) & Optional External MCP**: Connects automatically to Home Assistant's built-in `/api/mcp` endpoint and optionally relays external Streamable HTTP MCP servers (such as `ha-mcp`) through the same isolated Unix socket broker—keeping `SUPERVISOR_TOKEN`, secret URLs, and bearer tokens out of the agent process.
- **Pre-turn Backup, Diff Viewer, File Guard & Config Check**: Automatically snapshots `/config` before each turn (excluding `secrets.yaml` and runtime cache files, retaining the latest 20 turn backups), displays collapsible line-by-line diffs with one-click **Exclude** and **Restore before this task** (saving a `restore-*.zip` safety snapshot first), lets you manage exclusion patterns without restarting under **⚙ Settings → Backup exclusions**, enforces a built-in fail-closed `PreToolUse` hook (`ha-file-guard`) to protect critical HA and app files across all approval modes, and runs `check_config` whenever YAML files change.
- **Configurable Task Notifications**: Choose whether Home Assistant persistent notifications are sent for failures or interruptions only (default), all tasks, or turned off directly from **⚙ Settings → Notifications**.
- **Bundled Best-Practices Skill**: Automatically syncs `home-assistant-best-practices` into the agent skill directory on startup.
- **In-App CLI Updates**: Periodically checks Google's official Linux `amd64` / `arm64` release manifest and supports SHA-512 verified upgrades and rollback.
- **Optional SSH Profile**: Optional app configuration for verified Ed25519 SSH access when needed.

---

## Requirements

- **Architecture**: `amd64` (`x86_64`, officially supported) and `aarch64` (`arm64`, experimental — CI-verified on native GitHub Actions ARM64 runners; real HA OS device feedback is welcome).
- **Home Assistant**: Home Assistant OS or Supervised with Supervisor Ingress enabled (so Apps and Add-ons are supported).
- **Local Build**: No prebuilt Docker image containing proprietary binaries is distributed. Supervisor builds the image locally on your HA host using `Dockerfile` (typically 1–3 minutes on first install).
- **Account**: Your own **personal Google account** with Antigravity access. *(First-time Antigravity accounts may trigger Google secondary verification (`Verification Required`); if prompted, complete initial sign-in once in the official Antigravity app, IDE extension, or local CLI.)*

---

## FAQ

### Do I need a Gemini or Google API key?

No. Antigravity for HA uses Google OAuth sign-in with your own **personal Google account** that has Antigravity access—you do not need to configure a separate pay-per-token API key.

### Why does first-time installation take 1–3 minutes?

To respect Google's terms and avoid redistributing proprietary binaries, this repository does **not** publish prebuilt Docker images containing `agy`. Instead, Home Assistant Supervisor builds the container locally from [`antigravity_worker/Dockerfile`](antigravity_worker/Dockerfile), downloads the official Google Antigravity CLI, and verifies its SHA-512 checksum during build.

### Does it work on Raspberry Pi or Home Assistant Green and Yellow (`aarch64`, ARM64)?

Yes, `aarch64` (`arm64`) builds are included and automatically verified (container build, `agy acp --sandbox` handshake, `/health`, fonts, image tooling, and unit tests) on native GitHub Actions ARM64 runners. ARM64 is still marked *experimental* until more real-device reports are collected—if you test it on Raspberry Pi, HA Green, or HA Yellow, please share your result using the [ARM64 Device Report issue form](https://github.com/mokiengineer/home-assistant-antigravity/issues/new?template=arm64_report.yml).

### How are `secrets.yaml`, `.storage/`, and the HA database protected?

Protection is enforced at multiple layers:
1. **`ha-file-guard` (`PreToolUse` hook)**: Runs fail-closed across **all** approval modes (including Full access) to block writes, deletions, and destructive shell commands targeting `.storage/`, `.cloud/`, `home-assistant_v2.db*`, `secrets.yaml`, `secrets.yml`, `hooks.json`, `/data/app`, `/opt/antigravity`, and deletion or truncation of core YAML files such as `configuration.yaml`.
2. **Backup & Diff exclusions**: Pre-turn snapshots and the diff viewer exclude `secrets.yaml` and non-Lovelace `.storage/` files.
3. **Broker & AppArmor isolation**: `/data/options.json` is restricted to `0600`, `SUPERVISOR_TOKEN` and external MCP credentials stay in the isolated broker outside the agent process, and AppArmor restricts container privileges.

*(Normal edits to YAML configuration files are still allowed so the assistant can help you build automations.)*

### Can I connect external MCP servers like `ha-mcp`?

Yes. Home Assistant's built-in official MCP server (`ha-native` at `/api/mcp`) is connected automatically. To add Streamable HTTP MCP servers such as `ha-mcp`, add them under `mcp.servers` in the app's **Configuration** tab (leave `bearer_token` empty for servers that embed their secret in the URL path). See [`antigravity_worker/DOCS.md`](antigravity_worker/DOCS.md) for YAML examples.

### What if `Verification Required` appears after signing in?

Google's backend sometimes requires secondary verification (`VALIDATION_REQUIRED`) on first-time or security-flagged Antigravity accounts. The app detects this and shows a **Google account verification required** card (with an **Open Google verification** button if the CLI returns a validated link). Open it in an Incognito window, or run a quick test prompt once in the official Antigravity app, IDE extension, or local `agy` CLI, then sign out and back in. Full steps are in [`antigravity_worker/DOCS.md`](antigravity_worker/DOCS.md#troubleshooting).

---

## Security & Usage Notes

- **Personal Use Only**: Per Google Antigravity terms, do not share, pool, or resell a single account's entitlement across multiple users.
- **Approval Modes**: New conversations default to **Full access** (automatic `/config` edits and tool execution with pre-turn backup). Switch to **Semi-auto** or **Manual** in chat settings if you want explicit confirmation before commands or HA MCP calls.
- **Shared Notifications**: Home Assistant persistent notifications are visible to all HA users—do not put credentials or sensitive personal data in prompts.
- **Forking This Repository**: Home Assistant Supervisor derives the AppArmor profile name from `sha1(repo_url.lower())[:8]_antigravity_worker`. If you fork and install from a different repository URL, update `734581e5_antigravity_worker` in `antigravity_worker/apparmor.txt` to match your repository URL's 8-character SHA-1 hash.

---

## Contributing & Support

- Found a bug or have an idea? Open a [Bug report](https://github.com/mokiengineer/home-assistant-antigravity/issues/new?template=bug_report.yml) or [Feature request](https://github.com/mokiengineer/home-assistant-antigravity/issues/new?template=feature_request.yml).
- Running on Raspberry Pi, HA Green, or Yellow? Submit an [ARM64 Device Report](https://github.com/mokiengineer/home-assistant-antigravity/issues/new?template=arm64_report.yml).

---

## License & Third-Party Notices

- **App Code**: Licensed under the [MIT License](LICENSE).
- **`antigravity_worker/skills/home-assistant-best-practices`**: [MIT License](antigravity_worker/skills/LICENSE) (upstream: [`homeassistant-ai/skills`](antigravity_worker/skills/UPSTREAM.txt)).
- **`antigravity_worker/web/assets/vendor/marked.umd.js`**: [MIT License / Markdown BSD notice](antigravity_worker/web/assets/vendor/marked.LICENSE.md).
- **`antigravity_worker/apparmor.txt`**: Derived and modified from the Moby default container AppArmor profile ([Apache License 2.0](licenses/APACHE-2.0.txt), The Moby Authors).
- **Google Antigravity CLI (`agy`)**: Proprietary software by Google. It is **not** included or redistributed in this repository; it is downloaded directly from Google's official distribution during local container build and is governed by Google's Terms of Service.
