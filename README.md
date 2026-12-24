# Antigravity for Home Assistant

An **unofficial** Home Assistant App repository that runs the official [Google Antigravity CLI](https://antigravity.google/) (`agy`) behind a Home Assistant Ingress web UI (Korean / English).

> **Disclaimer**: This is an independent, unofficial community project. It is **not** affiliated with, endorsed by, or sponsored by Google or Home Assistant (Nabu Casa). Use at your own risk and always maintain regular Home Assistant backups.

Home Assistant 안에서 공식 Google Antigravity CLI(`agy`)를 Ingress 웹 채팅으로 사용할 수 있는 **비공식** 앱 저장소입니다. Google 및 Home Assistant(Nabu Casa)와 무관한 개인/커뮤니티 프로젝트입니다.

---

## Add Repository / 저장소 추가

[![Add repository to Home Assistant](https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg)](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2Fmokiengineer%2Fhome-assistant-antigravity)

Or add the exact repository URL manually in **Settings → Apps → App Store → ⋮ → Repositories**:

```text
https://github.com/mokiengineer/home-assistant-antigravity
```

*(Please add the URL without `.git` or a trailing slash so the AppArmor profile slug matches automatically.)*

---

## Requirements / 요구 사항

- **Architecture**: `amd64` (`x86_64`) only. (`aarch64` / Raspberry Pi / HA Green is not yet tested or enabled.)
- **Home Assistant**: Home Assistant OS or Supervised with Supervisor Ingress enabled.
- **Local Build**: No prebuilt Docker image containing proprietary binaries is distributed. Supervisor builds the image locally on your HA host using `Dockerfile` (typically 1–3 minutes on first install).
- **Account**: Your own **personal Google account** with Antigravity access.

---

## Features / 주요 기능

- **Ingress Web UI (KO / EN)**: Admin-only (`system-admin`) web chat with conversation history, file/image attachments, model & reasoning level selection, and quota bars.
- **Official Home Assistant MCP (`ha-native`)**: Connects exclusively to Home Assistant's built-in `/api/mcp` endpoint through an isolated Unix socket broker, keeping `SUPERVISOR_TOKEN` out of the agent process.
- **Pre-turn Backup & Config Check**: Automatically snapshots `/config` before each turn (excluding `secrets.yaml`) and runs `check_config` when YAML files change.
- **Bundled Best-Practices Skill**: Syncs `home-assistant-best-practices` into the agent skill directory automatically.
- **In-App CLI Updates**: Periodically checks Google's official Linux `amd64` release manifest and supports verified SHA-512 upgrades and rollback.
- **Optional SSH Profile**: Optional app configuration for verified Ed25519 SSH access when needed.

---

## Quick Start / 시작하기

1. Add this repository URL to Home Assistant and install **Antigravity for HA**.
2. Start the app and open its **Web UI**.
3. Open **⚙ Settings → Google Account** and complete **Google Sign-in**.
4. Start a **New chat** and adjust the per-chat approval mode if desired.

See [`antigravity_worker/DOCS.md`](antigravity_worker/DOCS.md) for detailed usage instructions.

---

## Security & Usage Notes / 보안 및 사용 주의

- **Personal Use Only**: Per Google Antigravity terms, do not share, pool, or resell a single account's entitlement across multiple users.
- **Approval Modes**: New conversations default to **Full access** (automatic `/config` edits and tool execution with pre-turn backup). Switch to **Partial auto** or **Manual** in chat settings if you want explicit confirmation before commands or HA MCP calls.
- **Shared Notifications**: Home Assistant persistent notifications are visible to all HA users—do not put credentials or sensitive personal data in prompts.
- **Forking This Repository**: Home Assistant Supervisor derives the AppArmor profile name from `sha1(repo_url.lower())[:8]_antigravity_worker`. If you fork and install from a different repository URL, update `734581e5_antigravity_worker` in `antigravity_worker/apparmor.txt` to match your repository URL's 8-character SHA-1 hash.

---

## License & Third-Party Notices / 라이선스

- **App Code**: Licensed under the [MIT License](LICENSE).
- **`antigravity_worker/skills/home-assistant-best-practices`**: [MIT License](antigravity_worker/skills/LICENSE) (upstream: [`homeassistant-ai/skills`](antigravity_worker/skills/UPSTREAM.txt)).
- **`antigravity_worker/web/assets/vendor/marked.umd.js`**: [MIT License / Markdown BSD notice](antigravity_worker/web/assets/vendor/marked.LICENSE.md).
- **`antigravity_worker/apparmor.txt`**: Derived and modified from the Moby default container AppArmor profile ([Apache License 2.0](licenses/APACHE-2.0.txt), The Moby Authors).
- **Google Antigravity CLI (`agy`)**: Proprietary software by Google. It is **not** included or redistributed in this repository; it is downloaded directly from Google's official distribution during local container build and is governed by Google's Terms of Service.
