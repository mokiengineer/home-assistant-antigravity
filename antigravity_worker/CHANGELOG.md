# 0.2.27

### 한국어

- `homenet2mqtt/states_cache_kocom_main.json` 같은 런타임 캐시·상태 파일이 불필요하게 백업·Diff에 잡히지 않도록 내장 기본 제외 패턴(`**/states_cache*.json`, `**/*_cache.json`, `**/*_cache_*.json`, `zigbee2mqtt/state.json`, `zigbee2mqtt/coordinator_backup.json`)을 추가했습니다.
- **⚙ 설정 → 백업 제외 규칙**에서 사용자 지정 제외 패턴(`#` 주석, `*`, `**`, `폴더/`)을 편집·초기화할 수 있게 했으며, 저장 즉시 앱 재시작 없이 다음 백업과 Diff 표시에 반영됩니다.
- 변경 내역(Diff) 뷰어의 각 파일 옆에 **백업 제외** 버튼을 추가해 한 번의 클릭으로 해당 경로를 제외 규칙에 추가할 수 있습니다.
- 기존 백업 복원 시 보안 허용 검증과 제외 규칙 필터를 분리해, 제외 규칙 추가 전에 만들어진 오래된 백업도 오류 없이 제외된 파일을 건너뛰고(덮어쓰기·삭제 생략) 안전하게 복원하도록 개선했습니다.

### English

- Added built-in default backup exclusion patterns (`**/states_cache*.json`, `**/*_cache.json`, `**/*_cache_*.json`, `zigbee2mqtt/state.json`, `zigbee2mqtt/coordinator_backup.json`) so runtime cache and state files such as `homenet2mqtt/states_cache_kocom_main.json` do not create noisy diffs or consume snapshot slots.
- Added **⚙ Settings → Backup exclusions** to edit or reset user-defined exclusion patterns (supporting `#` comments, `*`, `**`, and `folder/`) with immediate effect and no app restart required.
- Added a one-click **Exclude** button next to each file inside the Changes (Diff) viewer to append that path to the exclusion rules.
- Separated the restore security allowlist from exclusion filtering so restoring older backups created before a rule was added skips excluded files cleanly without overwriting or deleting current runtime cache files.

# 0.2.26

### 한국어

- 새 채팅이 가장 최근에 실제 채팅하거나 모델 설정을 변경한 모델(추론 강도·Orchestrator 세부 설정 포함, 승인 방식은 기본값 `전체 접근` 유지)을 생성 시점에 이어받도록 개선하고, 최초 설치 및 로그아웃/재로그인 직후에는 Antigravity CLI 기본 모델을 사용하며 `account` 확인 시 기본 모델 캐시도 함께 확보하도록 수정했습니다.
- 다른 대화의 전역 캐시(`config_options_cache`, `last_model_name`)로 폴백해 표시와 실제 모델이 어긋나던 문제를 제거하고, 대화 전환 시 프론트엔드 모델 상태(`activeModelName`) 초기화 및 초기 스냅샷-사용 한도 동기화 순서를 정리했습니다.

### English

- Seeded new chats at creation time with the most recently chatted or explicitly updated model preference (including thought level and Orchestrator details, while resetting approval mode to `full`), falling back to the Antigravity CLI default model on fresh installs and after logout/login while capturing the default config cache during `account` checks.
- Removed cross-chat fallbacks to global `config_options_cache` / `last_model_name` that caused displayed and actual models to diverge, cleared `activeModelName` unconditionally on chat switches, and sequenced usage quota loading after the initial chat state sync.

# 0.2.25

### 한국어

- 생성된 비이미지 파일을 검증 후 `/data/app/files/<chat>/`에 수집하고, 인증된 `GET /api/chats/{chat}/files/{name}` 엔드포인트와 채팅 UI의 인라인/턴 하단 다운로드 칩으로 안전하게 다운로드할 수 있게 했으며, 대화 삭제 시 함께 정리합니다.
- 빈 대화 화면에 한국어/영어 온보딩 예시 프롬프트 카드 4개와 Google 로그인 설정 바로가기를 추가했습니다. 클릭 시 필요하면 새 대화를 자동으로 열고 자동 전송 없이 입력창에 채워 줍니다.
- 앱 `icon.png`와 `logo.png`를 상표권 이슈 없는 독자 엠블럼으로 교체했습니다.
- 내장 Google Antigravity CLI(`agy`)를 `amd64`, `aarch64` 모두 SHA-512 검증과 함께 `1.6.4`에서 `1.6.7`로 업데이트했습니다.

### English

- Added safe download links for generated non-image files by capturing verified files into `/data/app/files/<chat>/`, serving them through authenticated `GET /api/chats/{chat}/files/{name}` endpoints with inline/per-turn download chips in the chat UI, and cleaning them up on chat deletion.
- Added bilingual (Korean / English) onboarding starter prompt cards and a Google Sign-in settings shortcut to the empty chat screen, filling the composer without auto-sending and starting a new chat automatically on first run.
- Replaced the app `icon.png` and `logo.png` with an original, trademark-safe emblem.
- Updated the bundled Google Antigravity CLI (`agy`) from `1.6.4` to `1.6.7` for both `amd64` and `aarch64` with SHA-512 verification.

# 0.2.24

### 한국어

- 상위 이미지 생성이 HTTP 503을 반환하는 경우에도 에이전트가 한글 텍스트 패치, SVG 다이어그램의 PNG 렌더링, 로컬 이미지 변환과 편집을 수행할 수 있도록 컨테이너 이미지에 한글 TrueType 폰트(`fonts-nanum`, `fontconfig`), `rsvg-convert`(`librsvg2-bin`), `Pillow`(`13.0.0`)를 포함했습니다.
- `amd64`, `arm64` 모두에서 한글 폰트 탐색(`fc-list`), Pillow 한글 PNG 렌더링, `rsvg-convert` SVG-PNG 변환을 검증하는 컨테이너 내부 CI 검사를 추가했습니다.

### English

- Bundled Korean TrueType fonts (`fonts-nanum`, `fontconfig`), `rsvg-convert` (`librsvg2-bin`), and `Pillow` (`13.0.0`) in the container image so the agent can patch Korean text, render SVG diagrams to PNG, and convert/edit images locally even when upstream image generation returns HTTP 503.
- Added in-container CI verification for Korean font discovery (`fc-list`), Pillow Korean PNG rendering, and `rsvg-convert` SVG-to-PNG conversion on both `amd64` and `arm64`.

# 0.2.23

### 한국어

- `session/new`에서 수집한 CLI 기본 옵션(`default_config_options_cache`)을 사용해 새 대화의 **대화 설정**을 즉시 채우고, 추가 CLI 기동을 기다리지 않고 스냅샷과 설정 조회에서 캐시된 설정을 바로 반환하도록 개선했습니다.
- 마크다운 링크와 이미지, 단순 경로, ACP 콘텐츠, 새 작업 공간 이미지에서 검증된 이미지 파일(PNG/JPEG/GIF/WebP)을 `/data/app/media/<chat>/`에 안전하게 수집하고 인증된 `GET /api/chats/{chat}/media/{name}`으로 제공해(원격 `https://` 이미지 차단은 유지), Gemini가 생성한 이미지를 단순 `"생성된 파일"` 텍스트 대신 본문 인라인과 턴 하단 갤러리로 표시합니다.

### English

- Pre-populated **Chat settings** immediately for new chats using the CLI default options captured on `session/new` (`default_config_options_cache`), serving authoritative cached settings directly from snapshots and config reads without waiting for an extra CLI startup.
- Rendered Gemini-generated images inline and in a per-turn gallery instead of plain `"생성된 파일"` text by securely capturing verified image files (PNG/JPEG/GIF/WebP) from markdown links/images, bare paths, ACP content, and new workspace images into `/data/app/media/<chat>/` and serving them via authenticated `GET /api/chats/{chat}/media/{name}` (while keeping remote `https://` image blocking intact).

# 0.2.22

### 한국어

- **⚙ 설정**에 **입력 → Enter 키 동작** 설정(`localStorage` 키 `agy.enterMode`)을 추가해 Enter 키를 메시지 전송(기본값, `Shift+Enter`로 줄바꿈)과 줄바꿈(전송 버튼 또는 `Ctrl/⌘+Enter`로 전송) 사이에서 전환할 수 있게 했으며, 모바일 키보드 `enterKeyHint` 동기화 및 한국어/영어 UI와 문서를 함께 업데이트했습니다.

### English

- Added an **Input → Enter key behavior** setting under **⚙ Settings** (`localStorage` key `agy.enterMode`) to switch Enter between sending messages (`send`, default, `Shift+Enter` for newline) and inserting a newline (`newline`, send via the Send button or `Ctrl/⌘+Enter`), including mobile keyboard `enterKeyHint` synchronization and Korean/English UI & docs updates.

# 0.2.21

### 한국어

- CLI JSON-RPC 오류, 수집된 `stderr`(제한된 링 버퍼), 코드 제출 후 로그인 PTY 출력, 어시스턴트 응답 텍스트에서 Google 2차 계정 확인(`Verification Required` / `VALIDATION_REQUIRED`)을 감지해 해당 턴이 조용히 완료되지 않고 실패로 표시되도록 추가했습니다.
- 허용된 HTTPS Google 인증 URL(`accounts.google.com`, `myaccount.google.com`, `g.co`, 초기 `/o/oauth2/auth` 링크 제외)만 추출해 채팅 턴 안내 카드와 **⚙ 설정 → Google 계정**에 연령 확인 링크 및 단계별 복구 안내(한국어/영어)와 함께 표시합니다.
- URL을 노출하지 않는 2차 확인 오류 전용 지속 알림 요약을 추가했습니다.
- `README.md`, `README.ko.md`, `DOCS.md`, `DOCS.ko.md`에 `Verification Required` 문제 해결 절차를 문서화했습니다.

### English

- Added detection for Google secondary account verification (`Verification Required` / `VALIDATION_REQUIRED`) across CLI JSON-RPC errors, captured `stderr` (bounded ring buffer), login PTY output after code submission, and assistant reply text so affected turns are reported as failed instead of silently completed.
- Extracted and surfaced strictly allowlisted HTTPS Google verification URLs (`accounts.google.com`, `myaccount.google.com`, `g.co`, excluding initial `/o/oauth2/auth` links) in both chat turn guidance cards and **⚙ Settings → Google account** alongside age-check links and step-by-step recovery instructions (Korean / English).
- Added a dedicated persistent notification summary for secondary verification errors without exposing URLs.
- Documented `Verification Required` troubleshooting steps in `README.md`, `README.ko.md`, `DOCS.md`, and `DOCS.ko.md`.

# 0.2.20

### 한국어

- `config.yaml`의 실험적 `aarch64`(`arm64`) 지원, `Dockerfile` 멀티 아키텍처 SHA-512 검증, `cli_update.py`의 아키텍처별 릴리스 매니페스트와 URL 검증을 추가했습니다.
- 양 아키텍처에서 컨테이너 빌드, `agy acp --sandbox` 프로브, `/health` 확인, 단위/E2E 검증을 실행하는 네이티브 `amd64` + `arm64` GitHub Actions CI(`.github/workflows/ci.yml`)와 테스트 스위트(`tests/ci_verify.py`)를 추가했습니다.

### English

- Added experimental `aarch64` (`arm64`) support in `config.yaml`, multi-arch SHA-512 verification in `Dockerfile`, and architecture-aware release manifest/URL checks in `cli_update.py`.
- Added native `amd64` + `arm64` GitHub Actions CI (`.github/workflows/ci.yml`) and test suite (`tests/ci_verify.py`) to build the container, probe `agy acp --sandbox`, check `/health`, and run unit/E2E verification on both architectures.

# 0.2.19

### 한국어

- `diffFor()`가 `render()` 갱신 전의 오래된 `chatBusy`/`workerBusy` 플래그를 읽어 턴 종료 직후에도 **작업 이전 상태로 복구** 버튼이 비활성화 상태로 남던 문제를 수정했습니다.
- 복구 버튼과 확인 안내 문구를 한국어와 영어(`작업 이전 상태로 복구` / `Restore before this task`)로 다듬었습니다.

### English

- Fixed **Restore before this task** button staying disabled immediately after a turn finished because `diffFor()` read stale `chatBusy`/`workerBusy` flags before `render()` updated them.
- Refined restore button and confirmation copy in Korean/English (`작업 이전 상태로 복구` / `Restore before this task`).

# 0.2.18

### 한국어

- 추가, 수정, 삭제된 `/config` 파일을 컬러 통합 Diff로 보여 주는 접이식 턴별 **변경 내역(Diff)** 뷰어를 추가했습니다(`secrets.yaml` 및 비-lovelace `.storage/` 파일 제외).
- Diff 뷰어 안에 원클릭 **작업 이전 상태로 복구**(`POST /api/chats/{chat}/restore`)를 추가했습니다. 백업 항목을 추적 경로와 대조해 검증하고, `/config` 수정 전 안전 스냅샷(`restore-*.zip`)을 저장한 뒤 변경된 추적 파일을 원자적으로 복원/삭제하며 YAML 파일 변경 시 `check_config`를 다시 실행합니다.

### English

- Added a collapsible per-turn **Changes (Diff)** viewer showing added, modified, and deleted `/config` files with colorized unified diff output (excluding `secrets.yaml` and non-lovelace `.storage/` files).
- Added one-click **Restore pre-turn backup** (`POST /api/chats/{chat}/restore`) inside the diff viewer: validates every backup entry against tracked paths, saves a safety snapshot (`restore-*.zip`) before modifying `/config`, restores/removes changed tracked files atomically, and re-runs `check_config` when YAML files change.

# 0.2.17

### 한국어

- 중요한 HA 및 앱 경로(`.storage/`, `.cloud/`, `.HA_VERSION`, `.ha_run.lock`, `.uuid`, `home-assistant_v2.db*`, `secrets.yaml`/`.yml`, `hooks.json`, `/data/app`, `/opt/antigravity`)의 쓰기/삭제/변경을 차단하고 핵심 YAML 파일과 루트 설정 디렉터리의 삭제나 일괄 비우기를 막는 내장 fail-closed `PreToolUse` 파일 보호 훅(`ha_file_guard.py`, `/data/agent/.gemini/config/hooks.json`에 `ha-file-guard`로 자동 등록)을 추가했습니다.

### English

- Added a built-in fail-closed `PreToolUse` file protection hook (`ha_file_guard.py`, registered automatically as `ha-file-guard` in `/data/agent/.gemini/config/hooks.json`) to block writes/deletes/mutations on critical HA and app paths (`.storage/`, `.cloud/`, `.HA_VERSION`, `.ha_run.lock`, `.uuid`, `home-assistant_v2.db*`, `secrets.yaml`/`.yml`, `hooks.json`, `/data/app`, `/opt/antigravity`) and prevent deleting or wiping core YAML files or root config directories.

# 0.2.16

### 한국어

- Orchestrator 선택 시 `agy acp`가 `thought_level`을 생략하므로, **대화 설정**에 **Orchestrator** 계획(Planner) 및 실행(Executor) 모델과 추론 강도 선택기를 추가해 `/data/agent/.gemini/antigravity-cli/settings.json`(`orchestrator.planner` / `orchestrator.executor`)에 안전하게 동기화하도록 했습니다.

### English

- Added **Orchestrator** Planner and Executor model and reasoning effort selectors under **Chat settings**, synced safely to `/data/agent/.gemini/antigravity-cli/settings.json` (`orchestrator.planner` / `orchestrator.executor`) because `agy acp` omits `thought_level` when Orchestrator is selected.

# 0.2.15

### 한국어

- 앱 재시작 없이 채팅 작업용 Home Assistant 지속 알림을 제어하는 **⚙ 설정 → 알림** 옵션(`errors` [기본값], `all`, `off`)을 추가했습니다. CLI 업데이트 알림은 별도로 유지됩니다.
- 앱 **구성** 탭에 선택적 `mcp.servers` 설정(`name`, `url`, 선택적 `bearer_token`)을 추가해 `ha-mcp` 같은 외부 Streamable HTTP MCP 서버를 격리된 Unix 소켓 브로커로 중계하도록 했습니다. 비밀 URL과 토큰은 에이전트 프로세스 밖에 유지되며 대화별 승인 모드가 동일하게 적용됩니다.
- 앱 **구성** 탭을 통일된 접이식 섹션(`mcp`, `ssh`)으로 재구성해 각 섹션의 제목, 설명, 선택 필드 표시를 명확히 하고 기존 평면 옵션(`mcp_servers`, `ssh_*`) 호환도 유지했습니다.
- 권한 없는 에이전트 프로세스가 설정된 비밀 값을 읽지 못하도록 시작 시 `/data/options.json` 권한을 `0600`으로 제한했습니다.

### English

- Added a **Notifications** option in **⚙ Settings** (`errors` [default], `all`, `off`) to control Home Assistant persistent notifications for chat tasks without restarting the app. CLI update notifications remain separate.
- Added optional `mcp.servers` configuration (`name`, `url`, optional `bearer_token`) in the app **Configuration** tab to connect external Streamable HTTP MCP servers (such as `ha-mcp`) through the isolated Unix socket broker, keeping secret URLs/tokens out of the agent process and enforcing per-chat approval modes.
- Reorganized the app **Configuration** tab into uniform expandable sections (`mcp` and `ssh`) so every section displays a clear title, description, and optional field indicators while keeping fallback support for legacy flat options (`mcp_servers`, `ssh_*`).
- Restricted `/data/options.json` permissions to `0600` at startup so the unprivileged agent process cannot read configured secrets.

# 0.2.14

### 한국어

- MCP를 공식 `ha-native` 서버 전용으로 전환하고 기존 `home-assistant` MCP(`get_entity_state`) 서버와 브로커(`/state/{entity}`) 경로를 제거했습니다.
- 권한 정책을 Home Assistant **설정 → 시스템 → AI**로 일원화하기 위해 전용 상태 조회 허용 목록 UI/API(`grant-state-reads`, `revoke-mcp`)와 `mcp_auto_read_entities` 옵션을 제거했습니다.
- 기존 대화의 `AGENTS.md` 파일을 기존 이중 MCP 지침에서 `ha-native` 전용 지침으로 자동 마이그레이션하도록 업데이트했습니다.

### English

- Switched MCP to the official `ha-native` server exclusively and removed the legacy `home-assistant` MCP (`get_entity_state`) server and broker (`/state/{entity}`) route.
- Removed dedicated state-read allowlist UI/APIs (`grant-state-reads`, `revoke-mcp`) and the `mcp_auto_read_entities` option to unify permission policies under Home Assistant **Settings → System → AI**.
- Updated automatic migration for existing chat `AGENTS.md` files from legacy dual-MCP instructions to `ha-native`-only instructions.

# 0.2.13

### 한국어

- 설정 대화창과 `DOCS.md`의 CLI 업데이트 안내를 간결하게 정리했습니다.

### English

- Simplified CLI update guidance in the settings dialog and `DOCS.md`.

# 0.2.12

### 한국어

- 웹 UI와 작업 진행/결과 상세 문구의 중점(`·`) 구분자를 `/`로 통일했습니다.

### English

- Standardized middle-dot (`·`) separators to `/` across the web UI and task progress/result details.

# 0.2.11

### 한국어

- 웹 UI **⚙ 설정 → 언어**에 **한국어 / 영어(`자동`, `한국어`, `English`)** 다국어 지원을 추가하고 `New chat` 자동 제목 생성도 지원했습니다.
- Home Assistant 앱 구성 탭 번역(`translations/ko.yaml`, `translations/en.yaml`)을 추가하고 `DOCS.md`를 재구성해 구조, 깨진 문단, 구버전 UI 경로, 외부 앱 참조를 수정했습니다.
- 내부 `ACP` 용어를 노출하던 설정 창 문구, 활동/승인 기호, 오류 메시지를 다듬었습니다.
- HTTP 400/409/429 응답을 구조화된 JSON(`APIError`)으로 통일하고 `connections.py`의 미사용 정규식과 알림 분기를 제거했으며 `markdown.js`의 CRLF를 LF로 정규화하고 오래된 `__pycache__` 산출물을 정리했습니다.

### English

- Added **Korean / English (`Auto`, `한국어`, `English`)** multilingual support to the web UI under **⚙ Settings → Language**, including automatic title generation for `New chat`.
- Added Home Assistant app configuration tab translations (`translations/ko.yaml`, `translations/en.yaml`) and reorganized `DOCS.md` to fix structure, broken paragraphs, outdated UI paths, and external app references.
- Refined settings dialog copy, activity/approval symbols, and error messages that previously exposed internal `ACP` terminology.
- Standardized HTTP 400/409/429 responses to structured JSON (`APIError`), removed unused regex/notification branches in `connections.py`, normalized CRLF to LF in `markdown.js`, and cleaned up stale `__pycache__` artifacts.

# 0.2.10

### 한국어

- 최신 공식 CLI 릴리스를 주기적으로 확인하는 백그라운드 검사(시작 1분 후 및 12시간마다)를 추가했습니다.
- 알림 이력을 `cli-selection.json`에 저장해 새 CLI 버전당 HA 알림을 최대 1회만 보내고 재시작이나 롤백 후 중복 알림을 방지했습니다.
- 일시적인 네트워크 오류나 수동 확인 실패 시 불필요한 HA 오류 알림을 보내지 않고 기존 확인 상태를 유지하도록 했습니다.
- 사이드바 **설정** 버튼의 업데이트 배지, 모바일 헤더 **☰** 버튼의 업데이트 점, CLI 업데이트 섹션의 마지막 확인 시각을 추가했습니다.

### English

- Added periodic background checks for the latest official CLI release (1 minute after startup and every 12 hours).
- Persisted notification history in `cli-selection.json` so each new CLI version sends at most one HA notification and avoids duplicates across restarts or rollbacks.
- Preserved existing check state without sending unnecessary HA error notifications on transient network errors or manual check failures.
- Added an update badge to the sidebar **Settings** button, an update dot to the mobile header **☰** button, and the last-checked timestamp in the CLI updates section.

# 0.2.9

### 한국어

- 내장 `home-assistant-best-practices` 스킬을 상위 `v56`에서 **`v66`**(커밋 `e6c7ba3`)으로 업데이트해 HA `2026.12` 템플릿/그룹/기기/버튼 변경 사항, `references/matter.md`, `for:` 재시작 복구 패턴, 상태 비교 및 config entry 지침을 반영했습니다.
- 앱 업그레이드 시 기존 설치 환경도 업데이트된 내장 스킬을 자동으로 받도록 `run.sh`에 버전 비교 기반 원자적 동기화를 개선했습니다.

### English

- Updated the bundled `home-assistant-best-practices` skill from upstream `v56` to **`v66`** (commit `e6c7ba3`), incorporating HA `2026.12` template/group/device/button changes, `references/matter.md`, `for:` restart recovery patterns, and state comparison/config entry guidance.
- Improved `run.sh` with version-compared atomic syncing so existing installations automatically receive updated bundled skills on app upgrades.

# 0.2.8

### 한국어

- 정적 작업 공간 라벨을 클릭 가능한 **⚙ 설정** 버튼으로 통합하고 장식 기호, 중복 라벨, 구식 승인 문구, 중첩 `<section>` 태그, 미사용 마크업을 정리했습니다.
- `markdown.js`의 인라인 표 정렬 스타일(잠재적 CSP 이슈)을 CSS 클래스로 교체하고 누락된 `.md-code`/`.md-lang`/`.md-table`/`.md-task` 스타일을 추가했으며 대화 목록 미리보기에 `markdownPlain()`을 연결했습니다.
- 미사용 SSE 엔드포인트(`/api/chats/{chat}/stream`), 기존 `get_allowed_entity_state`/`mcp-policy` 코드, 임시 `/local_apps` 폴더, 오래된 백업을 제거했습니다.

### English

- Consolidated the static workspace label into a clickable **⚙ Settings** button and cleaned up decorative symbols, duplicate labels, deprecated approval copy, nested `<section>` tags, and unused markup.
- Replaced inline table-alignment styles in `markdown.js` (potential CSP issue) with CSS classes, added missing `.md-code`/`.md-lang`/`.md-table`/`.md-task` styles, and wired `markdownPlain()` into chat list previews.
- Removed the unused SSE endpoint (`/api/chats/{chat}/stream`), legacy `get_allowed_entity_state`/`mcp-policy` code, temporary `/local_apps` folders, and stale backups.

# 0.2.7

### 한국어

- 대화 읽기 영역을 넓히기 위해 모바일 세로 적층 사이드바(`<= 760px`)를 슬라이드 드로어(`☰`)로 교체했습니다.
- 오탭을 줄이기 위해 채팅 헤더를 한 줄로 압축하고 빠른 **새 대화(`＋`)** 버튼과 **더보기(`⋯`)** 메뉴(이름 변경, 권한 회수, 삭제)를 추가했습니다.
- 자동 높이 입력창(`field-sizing: content` 및 `rows` 폴백), `safe-area-inset-bottom`, 16px 입력 폰트, 전체 폭 설정 팝오버, 외부 클릭 닫기로 모바일 UX를 개선했습니다.
- 모바일 마크다운 목록 들여쓰기, 인라인 코드/코드 블록/표 스타일, 복사 완료 피드백(`Copied ✓`), 고정 설정 모달 헤더를 다듬었습니다.

### English

- Replaced the stacked mobile sidebar (`<= 760px`) with a slide-out drawer (`☰`) to maximize conversation reading area.
- Compacted the chat header to a single line with a quick **New chat (`＋`)** button and **More (`⋯`)** menu (rename, revoke, delete) to reduce accidental taps.
- Improved mobile UX with auto-sizing composer (`field-sizing: content` and `rows` fallback), `safe-area-inset-bottom`, 16px input font, full-width settings popover, and click-outside dismissal.
- Refined mobile markdown list indentation, inline code/code block/table styling, copy confirmation feedback (`Copied ✓`), and sticky settings modal header.

# 0.2.6

### 한국어

- 작업 실행 중 **대화 설정**이나 **Google 계정** 상태를 조회할 때 HTTP 409 대신 `deferred` 안내와 함께 캐시된 값을 반환하도록 했습니다.
- 세션 실행 중 계정 플랜과 설정 옵션을 자동으로 캐시하고, 작업 완료 후 열려 있는 설정/계정 화면을 자동 새로고침하도록 했습니다.
- 읽기 전용 메타데이터 조회(`usage`, `account`, `config`)가 진행 중일 때도 새 메시지를 대기열에 넣을 수 있도록 `read_auxiliary` 분류를 도입했습니다.

### English

- Returned cached values with a `deferred` notice instead of HTTP 409 when inspecting **Chat settings** or **Google account** status while a task is running.
- Cached account plan and configurable options automatically during session runs and refreshed open settings/account views upon task completion.
- Introduced `read_auxiliary` classification so new messages can be queued even while read-only metadata queries (`usage`, `account`, `config`) are in flight.

# 0.2.5

### 한국어

- 재시작이나 새로고침 직후에도 마지막 한도 값을 즉시 보여 주도록 모델 사용 한도 결과를 `app_settings`에 저장했습니다.
- 작업 중 HTTP 409 대신 `deferred` 상태로 캐시된 한도 막대를 반환하고 작업 완료 시 자동 새로고침하도록 했습니다.
- 대화 전환과 새로고침 시 한도 막대를 유지하기 위해 상태 스냅샷에 대화별 및 최근 모델 표시 이름을 포함했습니다.

### English

- Persisted model usage limit results in `app_settings` so the last known values display immediately after restarts or reloads.
- Returned cached quota bars with a `deferred` state instead of HTTP 409 during active tasks and auto-refreshed upon completion.
- Included per-chat and recent model display names in status snapshots to preserve quota bars across chat switches and reloads.

# 0.2.4

### 한국어

- Home Assistant 지속 알림 형식(`Antigravity task completed` / `failed` / `interrupted`, 일반 텍스트 요약, `Task:` 식별자)을 통일했습니다.
- 새 대화의 첫 응답에서 에이전트가 간결한 요약 제목을 생성하도록 하고, 응답 요약을 알림과 대화 목록 미리보기에 사용하도록 했습니다.
- 코드 블록, 인라인 코드, 직접 변경한 제목을 보존하면서 스트리밍 제목/요약 메타데이터 주석을 숨겼습니다.
- 알림 민감 데이터 필터의 오탐을 줄이고 요약 태그가 생략된 경우 첫 문장을 대체 요약으로 추출하도록 추가했습니다.

### English

- Aligned Home Assistant persistent notification formatting (`Antigravity task completed` / `failed` / `interrupted`, plain-text summary, `Task:` ID).
- Enabled the agent to generate a concise summary title on the first reply of a new chat and used reply summaries for notifications and chat list previews.
- Hid streaming title/summary metadata comments while preserving code blocks, inline code, and manually renamed titles.
- Reduced false positives in the notification sensitive-data filter and added first-sentence fallback extraction when summary tags are omitted.

# 0.2.0 ~ 0.2.3

### 한국어

- `/config` 직접 마운트, 작업 전 백업, YAML 설정 검사를 추가했습니다.
- Home Assistant 공식 `ha-native` MCP 서버(`/api/mcp`) 연동을 우선 적용했습니다.

### English

- Added direct `/config` mount, pre-turn backups, and YAML configuration validation.
- Prioritized integration with Home Assistant's official `ha-native` MCP server (`/api/mcp`).

# 0.1.19

### 한국어

- 앱 내 공식 CLI 업데이트 확인 및 진행 중 작업 종료 후 지연 업데이트를 추가했습니다.
- SHA-512 해시 및 ACP 호환성 검증, 롤백, 영구 저장소, HA 알림을 추가했습니다.

### English

- Added in-app official CLI update checks and deferred updates after active tasks finish.
- Added SHA-512 hash and ACP compatibility validation, rollback, persistent storage, and HA notifications.

# 0.1.18

### 한국어

- 고정된 CLI를 공식 릴리스 1.5.24로 업데이트했습니다.

### English

- Updated pinned CLI to official release 1.5.24.

# 0.1.17

### 한국어

- 고정된 CLI를 공식 릴리스 1.5.20으로 업데이트했습니다.

### English

- Updated pinned CLI to official release 1.5.20.

# 0.1.16

### 한국어

- CLI를 공식 릴리스 1.5.14로 업데이트했습니다.
- 대화별 영구 상태 조회 승인 및 철회 기능을 추가했습니다.
- 제한된 조회 도구를 일반 상태 조회로 교체했습니다.
- 15분 작업 타임아웃과 90초 승인 타임아웃을 제거하고 완료 후 정리 지연으로 인한 오탐 실패 상태를 수정했습니다.
- 대화 내용을 노출하지 않고 완료, 실패, 중단 시 HA 지속 알림을 전송하도록 했습니다.

### English

- Updated CLI to official release 1.5.14.
- Added per-chat persistent state-read approval and revocation.
- Replaced restricted read tools with general state reads.
- Removed the 15-minute task timeout and 90-second approval timeout, and fixed false failure states caused by post-completion cleanup delays.
- Sent HA persistent notifications on completion, failure, or interruption without exposing conversation contents.

# 0.1.13

### 한국어

- MCP 워커 그룹이 상태 조회 소켓의 상위 디렉터리에 접근할 수 있도록 디렉터리 탐색 권한을 명시적으로 설정했습니다.

### English

- Explicitly configured directory traversal permissions so the MCP worker group can access the state-read socket's parent directory.

# 0.1.12

### 한국어

- MCP 상태 조회 오류에 소켓 실패 단계와 오류 번호를 포함했습니다.

### English

- Included socket failure stage and error numbers in MCP state-read errors.

# 0.1.11

### 한국어

- 토큰, 엔터티 ID, 상태 값을 기록하지 않고 HA 상태 조회 실패 단계와 HTTP 상태 코드를 앱 로그에 기록하도록 했습니다.

### English

- Logged HA state-read failure stages and HTTP status codes to app logs without recording tokens, entity IDs, or state values.

# 0.1.10

### 한국어

- 내장 Home Assistant 모범 사례 스킬을 모든 대화에서 접근 가능한 공용 경로에 설치하도록 했습니다.

### English

- Installed the bundled Home Assistant best-practices skill in a shared path accessible to all chats.

# 0.1.7

### 한국어

- 앱 이미지에 OpenSSH 클라이언트를 추가했습니다.
- Home Assistant 엔터티 상태를 조회하는 읽기 전용 MCP 도구를 연결했습니다.
- 검증된 호스트 키와 앱 전용 키를 사용하는 선택적 SSH 별칭 설정을 추가했습니다.

### English

- Added OpenSSH client to the app image.
- Connected a read-only MCP tool for querying Home Assistant entity states.
- Added optional SSH alias configuration using verified host keys and a dedicated app key.

# 0.1.6

### 한국어

- 라이트/다크 테마를 블루 팔레트로 변경하고 응답별 계획, 도구 상태, 승인 결과를 저장하도록 했습니다.

### English

- Updated light and dark themes to a blue palette and persisted per-reply plans, tool states, and approval outcomes.

# 0.1.5

### 한국어

- 사이드바에 활성 모델의 가로 잔여 한도 막대를 추가했습니다.

### English

- Added a horizontal remaining-quota bar for the active model in the sidebar.

# 0.1.4

### 한국어

- Ingress 뒤에서 오래된 브라우저 정적 자산이 새 HTML과 섞이지 않도록 정적 자산 URL에 버전을 부여했습니다.

### English

- Versioned static asset URLs to prevent stale browser assets from mixing with updated HTML behind Ingress.

# 0.1.3

### 한국어

- 대화 요약 사이드바, 하단 입력창, 계정/지침 설정 모달을 추가했습니다.
- Google 로그인 상태, 플랜 표시, ACP 로그아웃을 연결했습니다.
- 공용 `AGENTS.md`를 대화 작업 공간에 자동 적용하고 이미지 및 UTF-8 텍스트 첨부를 추가했습니다.

### English

- Added conversation summary sidebar, bottom composer, and account/instructions settings modal.
- Connected Google sign-in status, plan display, and ACP sign-out.
- Applied shared `AGENTS.md` automatically to chat workspaces and added image and UTF-8 text attachments.

# 0.1.2

### 한국어

- 대화별 모델, 추론 강도, 수동/자동 승인 모드 설정을 추가했습니다.
- CLI가 보고하는 모델 그룹별 사용 한도와 갱신 시각을 추가했습니다.

### English

- Added per-chat model, reasoning effort, and manual/auto approval mode settings.
- Added per-model-group usage limits and reset times reported by the CLI.

# 0.1.1

### 한국어

- 서버 측에서 Ingress 관리자 권한을 검증하고 Google 로그인 세션을 요청한 사용자에 귀속했습니다.
- CLI 권한 경계, 프로세스 그룹 정리, 작업 공간 격리를 강화했습니다.
- 동시 스트림/기록 한도, 보안 헤더, 안전한 삭제 처리를 적용했습니다.

### English

- Verified Ingress admin privileges server-side and bound Google sign-in sessions to the initiating user.
- Hardened CLI privilege boundaries, process-group cleanup, and workspace isolation.
- Enforced concurrent stream/history limits, security headers, and safe deletion handling.

# 0.1.0

### 한국어

- Antigravity CLI 1.5.9에 고정된 독립 Ingress 앱 구성을 추가했습니다.
- ACP 텍스트 채팅, 대화 기록, 순차 대기열, SSE 스트리밍, 취소, 1회 승인 기능을 추가했습니다.
- Ingress 뒤에서 공식 Google CLI 로그인 흐름을 연결했습니다.

### English

- Added standalone Ingress app configuration pinned to Antigravity CLI 1.5.9.
- Added ACP text chat, conversation history, sequential queueing, SSE streaming, cancellation, and one-time approvals.
- Connected official Google CLI sign-in flow behind Ingress.
