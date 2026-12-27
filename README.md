# Antigravity for Home Assistant

English | [한국어](README.ko.md)

An **unofficial** Home Assistant App repository that runs the official [Google Antigravity CLI](https://antigravity.google/) (`agy`) behind a Home Assistant Ingress web UI (Korean / English).

> **Disclaimer**: This is an independent, unofficial community project. It is **not** affiliated with, endorsed by, or sponsored by Google or Home Assistant (Nabu Casa). Use at your own risk and always maintain regular Home Assistant backups.

---

## Add Repository

[![Add repository to Home Assistant](https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg)](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2Fmokiengineer%2Fhome-assistant-antigravity)

Or add the exact repository URL manually in **Settings → Apps → App Store → ⋮ → Repositories**:

```text
https://github.com/mokiengineer/home-assistant-antigravity
```

*(Please add the URL without `.git` or a trailing slash so the AppArmor profile slug matches automatically.)*

---

## Requirements

- **Architecture**: `amd64` (`x86_64`) and `aarch64` (`arm64`, experimental — CI-verified on native GitHub Actions ARM64 runners; real HA OS device feedback is welcome).
- **Home Assistant**: Home Assistant OS or Supervised with Supervisor Ingress enabled.
- **Local Build**: No prebuilt Docker image containing proprietary binaries is distributed. Supervisor builds the image locally on your HA host using `Dockerfile` (typically 1–3 minutes on first install).
- **Account**: Your own **personal Google account** with Antigravity access. *(First-time Antigravity accounts may trigger Google secondary verification (`Verification Required`); if prompted, complete initial sign-in once in the official Antigravity app, IDE extension, or local CLI.)*

---

## Features

- **Ingress Web UI (KO / EN)**: Admin-only (`system-admin`) web chat with conversation history, file/image attachments, model & reasoning effort selection, and quota bars.
- **Official Home Assistant MCP (`ha-native`) & Optional External MCP**: Connects automatically to Home Assistant's built-in `/api/mcp` endpoint and optionally relays external Streamable HTTP MCP servers (such as `ha-mcp`) through the same isolated Unix socket broker, keeping `SUPERVISOR_TOKEN`, secret URLs, and bearer tokens out of the agent process.
- **Configurable Task Notifications**: Choose whether Home Assistant persistent notifications are sent for failures/interruptions only (default), all tasks, or turned off directly from **⚙ Settings → Notifications**.
- **Pre-turn Backup, Diff Viewer, File Guard & Config Check**: Automatically snapshots `/config` before each turn (excluding `secrets.yaml`), displays collapsible per-turn diffs with one-click backup restore, enforces a built-in fail-closed `PreToolUse` hook (`ha-file-guard`) to protect critical HA/app files across all approval modes, and runs `check_config` when YAML files change.
- **Bundled Best-Practices Skill**: Syncs `home-assistant-best-practices` into the agent skill directory automatically.
- **In-App CLI Updates**: Periodically checks Google's official Linux `amd64` / `arm64` release manifest and supports verified SHA-512 upgrades and rollback.
- **Optional SSH Profile**: Optional app configuration for verified Ed25519 SSH access when needed.

---

## Quick Start

1. Add this repository URL to Home Assistant and install **Antigravity for HA**.
2. Start the app and open its **Web UI**.
3. Open **⚙ Settings → Google account** and complete **Sign in with Google**.
4. Start a **New chat** and adjust the per-chat approval mode if desired.

See [`antigravity_worker/DOCS.md`](antigravity_worker/DOCS.md) for detailed usage instructions.

---

## Security & Usage Notes

- **Personal Use Only**: Per Google Antigravity terms, do not share, pool, or resell a single account's entitlement across multiple users.
- **Approval Modes**: New conversations default to **Full access** (automatic `/config` edits and tool execution with pre-turn backup). Switch to **Semi-auto** or **Manual** in chat settings if you want explicit confirmation before commands or HA MCP calls.
- **Shared Notifications**: Home Assistant persistent notifications are visible to all HA users—do not put credentials or sensitive personal data in prompts.
- **Forking This Repository**: Home Assistant Supervisor derives the AppArmor profile name from `sha1(repo_url.lower())[:8]_antigravity_worker`. If you fork and install from a different repository URL, update `734581e5_antigravity_worker` in `antigravity_worker/apparmor.txt` to match your repository URL's 8-character SHA-1 hash.

---

## License & Third-Party Notices

- **App Code**: Licensed under the [MIT License](LICENSE).
- **`antigravity_worker/skills/home-assistant-best-practices`**: [MIT License](antigravity_worker/skills/LICENSE) (upstream: [`homeassistant-ai/skills`](antigravity_worker/skills/UPSTREAM.txt)).
- **`antigravity_worker/web/assets/vendor/marked.umd.js`**: [MIT License / Markdown BSD notice](antigravity_worker/web/assets/vendor/marked.LICENSE.md).
- **`antigravity_worker/apparmor.txt`**: Derived and modified from the Moby default container AppArmor profile ([Apache License 2.0](licenses/APACHE-2.0.txt), The Moby Authors).
- **Google Antigravity CLI (`agy`)**: Proprietary software by Google. It is **not** included or redistributed in this repository; it is downloaded directly from Google's official distribution during local container build and is governed by Google's Terms of Service.
