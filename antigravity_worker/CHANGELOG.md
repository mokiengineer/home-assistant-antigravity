# 0.2.25

- Added safe download links for generated non-image files by capturing verified files into `/data/app/files/<chat>/`, serving them through authenticated `GET /api/chats/{chat}/files/{name}` endpoints with inline/per-turn download chips in the chat UI, and cleaning them up on chat deletion.
- Added bilingual (Korean / English) onboarding starter prompt cards and a Google Sign-in settings shortcut to the empty chat screen, filling the composer without auto-sending and starting a new chat automatically on first run.
- Replaced the app `icon.png` and `logo.png` with an original, trademark-safe emblem.
- Updated the bundled Google Antigravity CLI (`agy`) from `1.6.4` to `1.6.7` for both `amd64` and `aarch64` with SHA-512 verification.

# 0.2.24

- Bundled Korean TrueType fonts (`fonts-nanum`, `fontconfig`), `rsvg-convert` (`librsvg2-bin`), and `Pillow` (`13.0.0`) in the container image so the agent can patch Korean text, render SVG diagrams to PNG, and convert/edit images locally even when upstream image generation returns HTTP 503.
- Added in-container CI verification for Korean font discovery (`fc-list`), Pillow Korean PNG rendering, and `rsvg-convert` SVG-to-PNG conversion on both `amd64` and `arm64`.

# 0.2.23

- Pre-populated **Chat settings** immediately for new chats using the CLI default options captured on `session/new` (`default_config_options_cache`), serving authoritative cached settings directly from snapshots and config reads without waiting for an extra CLI startup.
- Rendered Gemini-generated images inline and in a per-turn gallery instead of plain `"생성된 파일"` text by securely capturing verified image files (PNG/JPEG/GIF/WebP) from markdown links/images, bare paths, ACP content, and new workspace images into `/data/app/media/<chat>/` and serving them via authenticated `GET /api/chats/{chat}/media/{name}` (while keeping remote `https://` image blocking intact).

# 0.2.22

- Added an **Input → Enter key behavior** setting under **⚙ Settings** (`localStorage` key `agy.enterMode`) to switch Enter between sending messages (`send`, default, `Shift+Enter` for newline) and inserting a newline (`newline`, send via the Send button or `Ctrl/⌘+Enter`), including mobile keyboard `enterKeyHint` synchronization and Korean/English UI & docs updates.

# 0.2.21

- Added detection for Google secondary account verification (`Verification Required` / `VALIDATION_REQUIRED`) across CLI JSON-RPC errors, captured `stderr` (bounded ring buffer), login PTY output after code submission, and assistant reply text so affected turns are reported as failed instead of silently completed.
- Extracted and surfaced strictly allowlisted HTTPS Google verification URLs (`accounts.google.com`, `myaccount.google.com`, `g.co`, excluding initial `/o/oauth2/auth` links) in both chat turn guidance cards and **⚙ Settings → Google account** alongside age-check links and step-by-step recovery instructions (Korean / English).
- Added a dedicated persistent notification summary for secondary verification errors without exposing URLs.
- Documented `Verification Required` troubleshooting steps in `README.md`, `README.ko.md`, `DOCS.md`, and `DOCS.ko.md`.

# 0.2.20

- Added experimental `aarch64` (`arm64`) support in `config.yaml`, multi-arch SHA-512 verification in `Dockerfile`, and architecture-aware release manifest/URL checks in `cli_update.py`.
- Added native `amd64` + `arm64` GitHub Actions CI (`.github/workflows/ci.yml`) and test suite (`tests/ci_verify.py`) to build the container, probe `agy acp --sandbox`, check `/health`, and run unit/E2E verification on both architectures.

# 0.2.19

- Fixed **Restore before this task** button staying disabled immediately after a turn finished because `diffFor()` read stale `chatBusy`/`workerBusy` flags before `render()` updated them.
- Refined restore button and confirmation copy in Korean/English (`작업 이전 상태로 복구` / `Restore before this task`).

# 0.2.18

- Added a collapsible per-turn **Changes (Diff)** viewer showing added, modified, and deleted `/config` files with colorized unified diff output (excluding `secrets.yaml` and non-lovelace `.storage/` files).
- Added one-click **Restore pre-turn backup** (`POST /api/chats/{chat}/restore`) inside the diff viewer: validates every backup entry against tracked paths, saves a safety snapshot (`restore-*.zip`) before modifying `/config`, restores/removes changed tracked files atomically, and re-runs `check_config` when YAML files change.

# 0.2.17

- Added a built-in fail-closed `PreToolUse` file protection hook (`ha_file_guard.py`, registered automatically as `ha-file-guard` in `/data/agent/.gemini/config/hooks.json`) to block writes/deletes/mutations on critical HA and app paths (`.storage/`, `.cloud/`, `.HA_VERSION`, `.ha_run.lock`, `.uuid`, `home-assistant_v2.db*`, `secrets.yaml`/`.yml`, `hooks.json`, `/data/app`, `/opt/antigravity`) and prevent deleting or wiping core YAML files or root config directories.

# 0.2.16

- Added **Orchestrator** Planner and Executor model and reasoning effort selectors under **Chat settings**, synced safely to `/data/agent/.gemini/antigravity-cli/settings.json` (`orchestrator.planner` / `orchestrator.executor`) because `agy acp` omits `thought_level` when Orchestrator is selected.

# 0.2.15

- Added a **Notifications** option in **⚙ Settings** (`errors` [default], `all`, `off`) to control Home Assistant persistent notifications for chat tasks without restarting the app. CLI update notifications remain separate.
- Added optional `mcp.servers` configuration (`name`, `url`, optional `bearer_token`) in the app **Configuration** tab to connect external Streamable HTTP MCP servers (such as `ha-mcp`) through the isolated Unix socket broker, keeping secret URLs/tokens out of the agent process and enforcing per-chat approval modes.
- Reorganized the app **Configuration** tab into uniform expandable sections (`mcp` and `ssh`) so every section displays a clear title, description, and optional field indicators while keeping fallback support for legacy flat options (`mcp_servers`, `ssh_*`).
- Restricted `/data/options.json` permissions to `0600` at startup so the unprivileged agent process cannot read configured secrets.

# 0.2.14

- Switched MCP to the official `ha-native` server exclusively and removed the legacy `home-assistant` MCP (`get_entity_state`) server and broker (`/state/{entity}`) route.
- Removed dedicated state-read allowlist UI/APIs (`grant-state-reads`, `revoke-mcp`) and the `mcp_auto_read_entities` option to unify permission policies under Home Assistant **Settings → System → AI**.
- Updated automatic migration for existing chat `AGENTS.md` files from legacy dual-MCP instructions to `ha-native`-only instructions.

# 0.2.13

- Simplified CLI update guidance in the settings dialog and `DOCS.md`.

# 0.2.12

- Standardized middle-dot (`·`) separators to `/` across the web UI and task progress/result details.

# 0.2.11

- Added **Korean / English (`Auto`, `한국어`, `English`)** multilingual support to the web UI under **⚙ Settings → Language**, including automatic title generation for `New chat`.
- Added Home Assistant app configuration tab translations (`translations/ko.yaml`, `translations/en.yaml`) and reorganized `DOCS.md` to fix structure, broken paragraphs, outdated UI paths, and external app references.
- Refined settings dialog copy, activity/approval symbols, and error messages that previously exposed internal `ACP` terminology.
- Standardized HTTP 400/409/429 responses to structured JSON (`APIError`), removed unused regex/notification branches in `connections.py`, normalized CRLF to LF in `markdown.js`, and cleaned up stale `__pycache__` artifacts.

# 0.2.10

- Added periodic background checks for the latest official CLI release (1 minute after startup and every 12 hours).
- Persisted notification history in `cli-selection.json` so each new CLI version sends at most one HA notification and avoids duplicates across restarts or rollbacks.
- Preserved existing check state without sending unnecessary HA error notifications on transient network errors or manual check failures.
- Added an update badge to the sidebar **Settings** button, an update dot to the mobile header **☰** button, and the last-checked timestamp in the CLI updates section.

# 0.2.9

- Updated the bundled `home-assistant-best-practices` skill from upstream `v56` to **`v66`** (commit `e6c7ba3`), incorporating HA `2026.12` template/group/device/button changes, `references/matter.md`, `for:` restart recovery patterns, and state comparison/config entry guidance.
- Improved `run.sh` with version-compared atomic syncing so existing installations automatically receive updated bundled skills on app upgrades.

# 0.2.8

- Consolidated the static workspace label into a clickable **⚙ Settings** button and cleaned up decorative symbols, duplicate labels, deprecated approval copy, nested `<section>` tags, and unused markup.
- Replaced inline table-alignment styles in `markdown.js` (potential CSP issue) with CSS classes, added missing `.md-code`/`.md-lang`/`.md-table`/`.md-task` styles, and wired `markdownPlain()` into chat list previews.
- Removed the unused SSE endpoint (`/api/chats/{chat}/stream`), legacy `get_allowed_entity_state`/`mcp-policy` code, temporary `/local_apps` folders, and stale backups.

# 0.2.7

- Replaced the stacked mobile sidebar (`<= 760px`) with a slide-out drawer (`☰`) to maximize conversation reading area.
- Compacted the chat header to a single line with a quick **New chat (`＋`)** button and **More (`⋯`)** menu (rename, revoke, delete) to reduce accidental taps.
- Improved mobile UX with auto-sizing composer (`field-sizing: content` and `rows` fallback), `safe-area-inset-bottom`, 16px input font, full-width settings popover, and click-outside dismissal.
- Refined mobile markdown list indentation, inline code/code block/table styling, copy confirmation feedback (`Copied ✓`), and sticky settings modal header.

# 0.2.6

- Returned cached values with a `deferred` notice instead of HTTP 409 when inspecting **Chat settings** or **Google account** status while a task is running.
- Cached account plan and configurable options automatically during session runs and refreshed open settings/account views upon task completion.
- Introduced `read_auxiliary` classification so new messages can be queued even while read-only metadata queries (`usage`, `account`, `config`) are in flight.

# 0.2.5

- Persisted model usage limit results in `app_settings` so the last known values display immediately after restarts or reloads.
- Returned cached quota bars with a `deferred` state instead of HTTP 409 during active tasks and auto-refreshed upon completion.
- Included per-chat and recent model display names in status snapshots to preserve quota bars across chat switches and reloads.

# 0.2.4

- Aligned Home Assistant persistent notification formatting (`Antigravity task completed` / `failed` / `interrupted`, plain-text summary, `Task:` ID).
- Enabled the agent to generate a concise summary title on the first reply of a new chat and used reply summaries for notifications and chat list previews.
- Hid streaming title/summary metadata comments while preserving code blocks, inline code, and manually renamed titles.
- Reduced false positives in the notification sensitive-data filter and added first-sentence fallback extraction when summary tags are omitted.

# 0.2.0 ~ 0.2.3

- Added direct `/config` mount, pre-turn backups, and YAML configuration validation.
- Prioritized integration with Home Assistant's official `ha-native` MCP server (`/api/mcp`).

# 0.1.19

- Added in-app official CLI update checks and deferred updates after active tasks finish.
- Added SHA-512 hash and ACP compatibility validation, rollback, persistent storage, and HA notifications.

# 0.1.18

- Updated pinned CLI to official release 1.5.24.

# 0.1.17

- Updated pinned CLI to official release 1.5.20.

# 0.1.16

- Updated CLI to official release 1.5.14.
- Added per-chat persistent state-read approval and revocation.
- Replaced restricted read tools with general state reads.
- Removed the 15-minute task timeout and 90-second approval timeout, and fixed false failure states caused by post-completion cleanup delays.
- Sent HA persistent notifications on completion, failure, or interruption without exposing conversation contents.

# 0.1.13

- Explicitly configured directory traversal permissions so the MCP worker group can access the state-read socket's parent directory.

# 0.1.12

- Included socket failure stage and error numbers in MCP state-read errors.

# 0.1.11

- Logged HA state-read failure stages and HTTP status codes to app logs without recording tokens, entity IDs, or state values.

# 0.1.10

- Installed the bundled Home Assistant best-practices skill in a shared path accessible to all chats.

# 0.1.7

- Added OpenSSH client to the app image.
- Connected a read-only MCP tool for querying Home Assistant entity states.
- Added optional SSH alias configuration using verified host keys and a dedicated app key.

# 0.1.6

- Updated light and dark themes to a blue palette and persisted per-reply plans, tool states, and approval outcomes.

# 0.1.5

- Added a horizontal remaining-quota bar for the active model in the sidebar.

# 0.1.4

- Versioned static asset URLs to prevent stale browser assets from mixing with updated HTML behind Ingress.

# 0.1.3

- Added conversation summary sidebar, bottom composer, and account/instructions settings modal.
- Connected Google sign-in status, plan display, and ACP sign-out.
- Applied shared `AGENTS.md` automatically to chat workspaces and added image and UTF-8 text attachments.

# 0.1.2

- Added per-chat model, reasoning effort, and manual/auto approval mode settings.
- Added per-model-group usage limits and reset times reported by the CLI.

# 0.1.1

- Verified Ingress admin privileges server-side and bound Google sign-in sessions to the initiating user.
- Hardened CLI privilege boundaries, process-group cleanup, and workspace isolation.
- Enforced concurrent stream/history limits, security headers, and safe deletion handling.

# 0.1.0

- Added standalone Ingress app configuration pinned to Antigravity CLI 1.5.9.
- Added ACP text chat, conversation history, sequential queueing, SSE streaming, cancellation, and one-time approvals.
- Connected official Google CLI sign-in flow behind Ingress.
