# Antigravity for HA

English | [한국어 문서 (GitHub)](https://github.com/mokiengineer/home-assistant-antigravity/blob/main/antigravity_worker/DOCS.ko.md)

Use Google Antigravity CLI in a dedicated AI agent Web UI directly inside Home Assistant. It has direct access to `/config` to help analyze and edit your configuration, and automatically creates pre-turn backups and runs YAML configuration checks. The web UI supports both English and Korean.

## Getting Started

1. Start the app, then open **⚙ Settings → Google account** and click **Sign in with Google**.
2. Sign in on the Google authentication page and paste the returned authorization code or callback URL.
3. Open a **New chat** and send a request to view live progress and responses in one screen. Empty chats show 4 clickable starter prompt cards (along with a **Google Sign-in** settings shortcut when no chats exist yet or you are signed out) that automatically start a new chat if needed and pre-fill the composer without auto-sending so you can review or tailor the prompt first.

Conversation history is stored in `/data/app`, the CLI environment is stored in `/data/agent`, and tasks run sequentially one at a time. On mobile, tap the **☰** button in the top-left corner to open the drawer with your chat list, model usage limits, and settings. You can switch between `Auto (browser language)`, `한국어`, and `English` under **⚙ Settings → Language**. You can also switch the Enter key between sending messages (default) and inserting newlines (send via the button or `Ctrl/⌘+Enter`) under **⚙ Settings → Input**.

## Chats & Approval Modes

- **Chat settings**: Configure the model, reasoning effort, and approval mode per chat from the bottom of the composer; changes apply starting with the next message. When **Orchestrator** is selected, separate **Planner** and **Executor** model and reasoning effort controls appear because Orchestrator pairs two models rather than using a single `thought_level` slider.
  - **Full access**: Handles `/config` file edits and terminal commands without extra prompts, including all HA state reads.
  - **Semi-auto**: Automatically approves file edits in the current chat folder; terminal commands and HA MCP calls still require confirmation.
  - **Manual**: Prompts for approval before every tool call.
  - **Auto**: Shown only when supported by the CLI; actions flagged by the CLI still require your confirmation.
- **Model usage limits**: The sidebar displays remaining quota percentages and reset times per model group. If you inspect **Chat settings**, **Google account**, or **Model usage limits** while a task is running, cached values are shown first and refreshed automatically when the task finishes.

## Home Assistant Integration & Safeguards

- **Official HA MCP (`ha-native`)**: Uses only Home Assistant's built-in MCP server (`/api/mcp`) and follows the tool exposure and read-only policies configured in **Settings → System → AI**. In **Full access** mode, exposed management tools and device controls are auto-approved; in other modes, each call requires confirmation.
- **External MCP servers (`mcp.servers`)**: Optionally connect additional Streamable HTTP MCP servers (such as `ha-mcp`) through the app's isolated Unix socket broker instead of creating `mcp_config.json` manually. Secret URLs and optional bearer tokens remain outside the agent process, and tool calls follow the same per-chat approval mode as `ha-native`.
- **Backups, Diff Viewer & Config Check**: Any task that may modify `/config` automatically creates a snapshot backup before running (retaining the latest 20 turn backups and excluding runtime cache/state files such as `states_cache*.json` by default), shows a collapsible line-by-line **Changes** diff under the reply, and runs `check_config` after completion whenever YAML files change. Manage custom patterns (`#` comments, `*`, `**`, `folder/`) without restarting under **⚙ Settings → Backup exclusions**, or click **Exclude** beside any file in the diff viewer. Clicking **Restore before this task** saves a `restore-*.zip` safety snapshot first, skips excluded paths safely, restores config files, and re-runs `check_config` if YAML files change.
- **Core File Protection (`ha-file-guard`)**: A built-in fail-closed `PreToolUse` hook automatically guards critical Home Assistant and app files across all approval modes—blocking modifications/deletions of `.storage/`, `.cloud/`, `home-assistant_v2.db*`, `secrets.yaml`/`.yml`, `hooks.json`, `/data/app`, and `/opt/antigravity`, and blocking deletion/truncation/wiping of core YAML files (such as `configuration.yaml`) and root config directories while still allowing normal YAML edits.
- **Notifications & Titles**: Configure task persistent notifications under **⚙ Settings → Notifications** (`Failures & interruptions only` [default], `All tasks`, or `Off`). Changes take effect immediately without restarting the app, and CLI update notifications remain enabled separately. Persistent notifications show `Antigravity task completed` / `failed` / `interrupted`, a summary, and a `Task:` ID. New chats are automatically renamed with a concise summary title on the first reply, while manually renamed titles are preserved. Persistent notifications are visible to all HA users, so do not include sensitive information in prompts. There are no execution or approval timeouts, and tasks interrupted by an app restart or disconnection are not retried automatically to prevent duplicate execution.

## Attachments, Generated Media & Instructions

- **File attachments**: Attach up to 6 PNG, JPEG, GIF, or WebP images or UTF-8 text, config, or code files (up to 10 MiB each). Only filenames are retained in conversation history after the task completes.
- **Generated images & file downloads**: Generated images (PNG, JPEG, GIF, WebP) are securely captured into `/data/app/media/<chat>/` and rendered inline and in a per-turn gallery (remote `https://` image loading remains blocked). Generated non-image files are captured into `/data/app/files/<chat>/` and exposed as authenticated safe download links (`GET /api/chats/{chat}/files/{name}`) with per-turn download chips; captured media and files are cleaned up automatically when the chat is deleted.
- **Instructions**: Contents under **⚙ Settings → Instructions** are applied to `AGENTS.md` in each new chat's working folder.

## CLI Updates

The app periodically checks Google's official CLI releases in the background and notifies you via an HA notification and a badge on **⚙ Settings** when a new version is available. Selecting **Install update** under **⚙ Settings → CLI updates** applies the update once any active task finishes, and you can revert using **Roll back** if needed.

## App Configuration Options

Configure the following options in Home Assistant under the app's **Configuration** tab:

- **External MCP servers (optional)** (`mcp.servers`): Optional list of Streamable HTTP MCP servers relayed through the app broker (up to 10 entries; `ha-native` is reserved and already connected automatically). Each entry accepts `name`, `url` (HTTP/HTTPS, including internal Docker hostnames), and optional `bearer_token`. Secret URLs and tokens are never passed to the agent process or logged. Leave `bearer_token` empty for servers that embed their secret in the URL path (such as `ha-mcp`):

  ```yaml
  mcp:
    servers:
      - name: ha-mcp
        url: "http://<ha-mcp-host>:<port>/<secret-path>"
  ```

  Restart the app after changing `mcp.servers`.
- **SSH remote access (optional)** (`ssh.host`, `ssh.port`, `ssh.user`, `ssh.host_key`): Optional settings for remote SSH access. When the app starts, its dedicated **HA SSH public key** is printed in the app logs. Register that public key on the target SSH server and connect using `ssh -F /data/agent/.ssh/ha_config ha-terminal`. To revoke access, remove the public key from the SSH server.

## Troubleshooting

### `Verification Required` appears after initial login with no reply

Even after Google OAuth sign-in succeeds, first-time Antigravity accounts (or accounts flagged for security/eligibility checks) may require **secondary account verification (`VALIDATION_REQUIRED`)** from Google's backend. The app detects this state, marks the turn as failed instead of completed, and shows a **Google account verification required** card (including an **Open Google verification** button whenever the CLI returns a validated Google verification link).

1. **If a verification link is shown**: Open **Open Google verification** in an **Incognito/private browser window** signed in to only that Google account and complete the check.
2. **If no verification link is shown**: The CLI did not return a session-specific link. Sign in with the same Google account in the official **Google Antigravity app**, **IDE extension**, or **local `agy` CLI** on your PC, send a test prompt once, and complete the verification prompt (SMS, QR code, age check, or terms).
3. **Check account and network conditions**:
   - Temporarily disable any VPN or proxy.
   - Confirm you are using a personal Google account (`@gmail.com`); Workspace accounts require an administrator to enable Antigravity in the Gemini Admin Console.
   - Confirm age verification (`https://myaccount.google.com/age-verification`) and your supported region/payment profile country.
4. **Sign in again & update CLI**: Wait 1–2 minutes after completing verification, then open **⚙ Settings → Google account**, sign out, and sign back in. If needed, install the latest CLI under **⚙ Settings → CLI updates**.
