# Antigravity for HA

English | [한국어 문서 (GitHub)](https://github.com/mokiengineer/home-assistant-antigravity/blob/main/antigravity_worker/DOCS.ko.md)

Use Google Antigravity CLI as a web chat directly inside Home Assistant. It has direct access to `/config` to help analyze and edit your configuration, and automatically creates pre-turn backups and runs YAML configuration checks. The web UI supports both English and Korean.

## Getting Started

1. Start the app, then open **⚙ Settings → Google account** and click **Sign in with Google**.
2. Sign in on the Google authentication page and paste the returned authorization code or callback URL.
3. Open a **New chat** and send a request to view live progress and responses in one screen.

Conversation history is stored in `/data/app`, the CLI environment is stored in `/data/agent`, and tasks run sequentially one at a time. On mobile, tap the **☰** button in the top-left corner to open the drawer with your chat list, model usage limits, and settings. You can switch between `Auto (browser language)`, `한국어`, and `English` under **⚙ Settings → Language**.

## Chats & Approval Modes

- **Chat settings**: Configure the model, reasoning effort, and approval mode per chat from the bottom of the composer; changes apply starting with the next message.
  - **Full access**: Handles `/config` file edits and terminal commands without extra prompts, including all HA state reads.
  - **Semi-auto**: Automatically approves file edits in the current chat folder; terminal commands and HA MCP calls still require confirmation.
  - **Manual**: Prompts for approval before every tool call.
  - **Auto**: Shown only when supported by the CLI; actions flagged by the CLI still require your confirmation.
- **Model usage limits**: The sidebar displays remaining quota percentages and reset times per model group. If you inspect **Chat settings**, **Google account**, or **Model usage limits** while a task is running, cached values are shown first and refreshed automatically when the task finishes.

## Home Assistant Integration & Safeguards

- **Official HA MCP (`ha-native`)**: Uses only Home Assistant's built-in MCP server (`/api/mcp`) and follows the tool exposure and read-only policies configured in **Settings → System → AI**. In **Full access** mode, exposed management tools and device controls are auto-approved; in other modes, each call requires confirmation.
- **Backups & Config Check**: Any task that may modify `/config` automatically creates a snapshot backup before running, and runs `check_config` after completion whenever YAML files change.
- **Notifications & Titles**: Task completion, failure, and interruption are reported via Home Assistant persistent notifications (`Antigravity task completed` / `failed` / `interrupted`, summary, and `Task:` ID). New chats are automatically renamed with a concise summary title on the first reply, while manually renamed titles are preserved. Persistent notifications are visible to all HA users, so do not include sensitive information in prompts. There are no execution or approval timeouts, and tasks interrupted by an app restart or disconnection are not retried automatically to prevent duplicate execution.

## File Attachments & Instructions

- **File attachments**: Attach up to 6 PNG, JPEG, GIF, or WebP images or UTF-8 text, config, or code files (up to 10 MiB each). Only filenames are retained in conversation history after the task completes.
- **Instructions**: Contents under **⚙ Settings → Instructions** are applied to `AGENTS.md` in each new chat's working folder.

## CLI Updates

The app periodically checks Google's official CLI releases in the background and notifies you via an HA notification and a badge on **⚙ Settings** when a new version is available. Selecting **Install update** under **⚙ Settings → CLI updates** applies the update once any active task finishes, and you can revert using **Roll back** if needed.

## App Configuration Options

Configure the following options in Home Assistant under the app's **Configuration** tab:

- **SSH host / SSH port / SSH user / SSH host key (Ed25519)** (`ssh_host`, `ssh_port`, `ssh_user`, `ssh_host_key`): Optional settings for remote SSH access. When the app starts, its dedicated **HA SSH public key** is printed in the app logs. Register that public key on the target SSH server and connect using `ssh -F /data/agent/.ssh/ha_config ha-terminal`. To revoke access, remove the public key from the SSH server.
