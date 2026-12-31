"""Ingress UI and a serial queue for isolated Antigravity conversations."""

import asyncio
import ha_worker
import base64
import binascii
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import sqlite3
import stat
import tempfile
from urllib.parse import quote, unquote, urlsplit
import uuid
import zipfile

from aiohttp import web

from acp import (
    ACP,
    ACPConnectionError,
    ACPError,
    AuthenticationRequired,
    VerificationRequired,
    detect_verification_reply,
    safe_verification_url,
    stop_process,
)
from connections import (
    FENCE_RE,
    chat_title,
    clean_agent_summary,
    clean_agent_title,
    deliver_notices,
    load_external_mcp_servers,
    native_broker,
    parse_reply_metadata,
    probe_external,
    probe_native,
)
from cli_update import CLIUpdater
from login import Login


ROOT = Path(__file__).parent
VERSION = "0.2.27"
DEFAULT_CHAT_TITLES = ("새 대화", "New chat")
NOTIFICATION_MODES = ("all", "errors", "off")
DEFAULT_NOTIFICATION_MODE = "errors"
HA_FILE_GUARD_HOOK = {
    "enabled": True,
    "PreToolUse": [
        {
            "matcher": "run_command|write_file|edit_file",
            "hooks": [
                {
                    "type": "command",
                    "command": "/usr/local/bin/python /opt/antigravity/ha_file_guard.py",
                    "timeout": 10,
                }
            ],
        }
    ],
}


class APIError(Exception):
    def __init__(self, status, message, code=""):
        super().__init__(message)
        self.status = status
        self.message = message
        self.code = code
CONFIG_IDS = ("model", "thought_level", "mode")
ORCHESTRATOR_CONFIG_IDS = (
    "orchestrator_planner_model",
    "orchestrator_planner_effort",
    "orchestrator_executor_model",
    "orchestrator_executor_effort",
)
ORCHESTRATOR_SETTING_KEYS = (*ORCHESTRATOR_CONFIG_IDS, "orchestrator_planner", "orchestrator_executor")
EFFORT_LABELS = {
    "low": "Low",
    "medium": "Medium",
    "high": "High",
    "xhigh": "XHigh",
    "max": "Max",
}
ORCHESTRATOR_PLANNER_FAMILIES = (
    ("gemini neon", ("low", "medium", "high", "xhigh")),
    ("gemini carbon", ("low", "medium", "high")),
    ("gemini argon", ("low", "medium", "high")),
    ("claude opus", ("low", "medium", "high", "max")),
)
ORCHESTRATOR_EXECUTOR_FAMILIES = (
    ("gemini helium", ("low", "medium", "high", "xhigh")),
    ("gemini hydrogen", ("low", "medium", "high", "xhigh")),
    ("gemini neon", ("low", "medium", "high", "xhigh")),
    ("claude sonnet", ("low", "medium", "high", "max")),
)
ORCHESTRATOR_FAMILY_EFFORTS = {
    **{prefix: efforts for prefix, efforts in ORCHESTRATOR_PLANNER_FAMILIES},
    **{prefix: efforts for prefix, efforts in ORCHESTRATOR_EXECUTOR_FAMILIES},
}
MODEL_EFFORT_SUFFIX_RE = re.compile(r"\s*\((?:low|medium|high|xhigh|extra|max)\)$", re.IGNORECASE)
MODEL_THINKING_SUFFIX_RE = re.compile(r"\s*\(thinking\)$", re.IGNORECASE)
APPROVAL_MODES = {"default", "accept-edits", "auto"}


def is_orchestrator_model(model_value, model_name):
    return (
        (isinstance(model_value, str) and "orchestrator" in model_value.lower())
        or (isinstance(model_name, str) and "orchestrator" in model_name.lower())
    )


def clean_model_family(name):
    if not isinstance(name, str):
        return ""
    cleaned = MODEL_EFFORT_SUFFIX_RE.sub("", name.strip())
    cleaned = MODEL_THINKING_SUFFIX_RE.sub("", cleaned)
    return " ".join(cleaned.split())


def efforts_for_model(family_name):
    lower = (family_name or "").strip().lower()
    for prefix, efforts in ORCHESTRATOR_FAMILY_EFFORTS.items():
        if lower.startswith(prefix):
            return efforts
    return ("low", "medium", "high")


def default_effort_for_model(family_name):
    efforts = efforts_for_model(family_name)
    return "high" if "high" in efforts else efforts[-1]


def _pick_role_models(families, role_specs):
    matched = []
    seen = set()
    for prefix, _ in role_specs:
        for family in families:
            lower = family.lower()
            if lower.startswith(prefix) and lower not in seen:
                matched.append(family)
                seen.add(lower)
    return matched if matched else list(families)


def build_orchestrator_options(model_option, saved_settings=None):
    if not isinstance(model_option, dict):
        return None
    choices = model_option.get("choices") or []
    current_value = model_option.get("current")
    current_name = ""
    for item in choices:
        if item.get("value") == current_value and isinstance(item.get("name"), str):
            current_name = item["name"]
            break
    if not is_orchestrator_model(current_value, current_name):
        return None
    families = []
    seen_families = set()
    for item in choices:
        raw_value = item.get("value")
        raw_name = item.get("name")
        if is_orchestrator_model(raw_value, raw_name):
            continue
        family = clean_model_family(raw_name)
        if not family:
            continue
        lower = family.lower()
        if lower not in seen_families:
            seen_families.add(lower)
            families.append(family)
    if not families:
        return None
    planner_models = _pick_role_models(families, ORCHESTRATOR_PLANNER_FAMILIES)
    executor_models = _pick_role_models(families, ORCHESTRATOR_EXECUTOR_FAMILIES)
    default_planner = planner_models[0]
    hint_match = re.search(r"\(([^)]+)\)", current_name)
    if hint_match:
        hint = hint_match.group(1).strip().lower()
        if hint:
            for candidate in planner_models:
                if hint in candidate.lower():
                    default_planner = candidate
                    break
    default_executor = executor_models[0]
    saved = saved_settings if isinstance(saved_settings, dict) else {}

    def resolve_role(model_key, effort_key, allowed_models, default_model):
        saved_model = saved.get(model_key) if isinstance(saved.get(model_key), str) else ""
        model_val = saved_model if saved_model in allowed_models else ""
        effective_model = model_val or default_model
        allowed_efforts = efforts_for_model(effective_model)
        default_effort = default_effort_for_model(effective_model)
        saved_effort = saved.get(effort_key) if isinstance(saved.get(effort_key), str) else ""
        effort_val = saved_effort if saved_effort in allowed_efforts else ""
        effective_effort = effort_val or default_effort
        resolved_label = ""
        if model_val or effort_val:
            resolved_label = f"{effective_model} ({EFFORT_LABELS[effective_effort]})"
        return {
            "model": {
                "current": model_val,
                "default": default_model,
                "choices": [{"value": "", "name": ""}] + [{"value": m, "name": m} for m in allowed_models],
            },
            "effort": {
                "current": effort_val,
                "default": default_effort,
                "choices": [{"value": "", "name": ""}] + [{"value": e, "name": EFFORT_LABELS[e]} for e in allowed_efforts],
            },
            "resolved": resolved_label,
        }

    planner = resolve_role("orchestrator_planner_model", "orchestrator_planner_effort", planner_models, default_planner)
    executor = resolve_role("orchestrator_executor_model", "orchestrator_executor_effort", executor_models, default_executor)
    return {
        "planner_model": planner["model"],
        "planner_effort": planner["effort"],
        "executor_model": executor["model"],
        "executor_effort": executor["effort"],
        "resolved": {
            "planner": planner["resolved"],
            "executor": executor["resolved"],
        },
    }
NATIVE_RULE = ("- HA 작업은 ha-native MCP(공식 Home Assistant MCP 서버)의 도구를 사용한다. "
               "작업 결과가 불명확하면 실행을 반복하지 말고 먼저 상태를 확인한다.")
OLD_NATIVE_RULES = (
    "- Home Assistant 상태 조회에는 home-assistant MCP의 get_entity_state를 사용한다.",
    ("- HA 작업은 ha-native MCP(공식 Home Assistant MCP 서버)의 도구를 우선 사용한다. "
     "기존 상태 조회 허용 범위에 해당하거나 공식 도구로 단일 상태를 읽을 수 없을 때만 "
     "home-assistant MCP의 get_entity_state를 사용한다. "
     "작업 결과가 불명확하면 실행을 반복하지 말고 먼저 상태를 확인한다."),
)
MAX_REPLY = 250_000
MAX_CHATS = 100
MAX_TURNS = 40
HA_USER = web.RequestKey("ha_user", str)
MAX_ATTACHMENTS = 6
MAX_ATTACHMENT_BYTES = 10 * 1024 * 1024
MAX_UPLOAD_BODY = MAX_ATTACHMENTS * 4 * ((MAX_ATTACHMENT_BYTES + 2) // 3) + 1024 * 1024
DEFAULT_INSTRUCTIONS = """# Home Assistant 작업 지침

- 운영 상태 확인은 읽기 전용 정보부터 시작한다.
- Home Assistant 구성 변경, 앱 설치 및 재시작, 실기기 조작은 사용자 승인 범위에서 수행한다.
- 인증정보와 개인키를 출력하거나 전송하지 않는다.
"""
TEXT_EXTENSIONS = {".txt", ".md", ".yaml", ".yml", ".json", ".csv", ".log", ".py", ".js", ".html", ".css", ".xml", ".toml", ".ini", ".sh"}
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".gif", ".webp"}
MAX_MEDIA_BYTES = 10 * 1024 * 1024
MAX_TURN_MEDIA = 12
MEDIA_URL_RE = re.compile(r"^api/chats/[0-9a-f]{32}/media/[0-9a-f]{32}\.(?:png|jpg|gif|webp)$")
MEDIA_NAME_RE = re.compile(r"^[0-9a-f]{32}\.(?:png|jpg|gif|webp)$")
MD_LINK_OR_IMAGE_RE = re.compile(
    r"(!?)\[([^\]]*)\]\((<[^>\r\n]+>|[^)\r\n]+?)(?:\s+(?:\"[^\"]*\"|'[^']*'))?\)"
)
BARE_IMAGE_PATH_RE = re.compile(
    r"(?:file://(?:/|localhost/)|/(?:data|config|tmp)/)[^\s`\"'<>()\[\]]+\.(?:png|jpe?g|gif|webp)\b",
    re.IGNORECASE,
)
DOWNLOAD_EXTENSIONS = {
    ".svg", ".html", ".htm", ".md", ".txt", ".yaml", ".yml", ".json", ".csv",
    ".xml", ".css", ".js", ".py", ".sh", ".toml", ".ini", ".log", ".pdf",
}
MAX_DOWNLOAD_BYTES = 10 * 1024 * 1024
MAX_TURN_FILES = 12
FILE_URL_RE = re.compile(r"^api/chats/[0-9a-f]{32}/files/[0-9a-f]{32}\.[a-z0-9]{1,8}$")
FILE_NAME_RE = re.compile(r"^[0-9a-f]{32}\.[a-z0-9]{1,8}$")
BARE_FILE_PATH_RE = re.compile(
    r"(?:file://(?:/|localhost/)|/(?:data|config|tmp)/)[^\s`\"'<>()\[\]]+\.(?:svg|html?|md|txt|ya?ml|json|csv|xml|css|js|py|sh|toml|ini|log|pdf)\b",
    re.IGNORECASE,
)


def validate_download_bytes(data, ext):
    if not data or len(data) > MAX_DOWNLOAD_BYTES or ext not in DOWNLOAD_EXTENSIONS:
        return False
    if ext == ".pdf":
        return data.startswith(b"%PDF-")
    if b"\x00" in data:
        return False
    try:
        data.decode("utf-8")
    except UnicodeDecodeError:
        return False
    return True


def _content_disposition_attachment(filename):
    cleaned = re.sub(r'[\x00-\x1f\x7f"\\/;]+', "_", str(filename or "download")).strip(" .")
    if not cleaned:
        cleaned = "download"
    cleaned = cleaned[:120]
    ascii_fallback = cleaned.encode("ascii", "ignore").decode("ascii").strip(" .")
    if not ascii_fallback:
        suffix = Path(cleaned).suffix.lower()
        ascii_fallback = f"download{suffix if suffix in DOWNLOAD_EXTENSIONS else ''}"
    encoded = quote(cleaned, safe="")
    return f"attachment; filename=\"{ascii_fallback}\"; filename*=UTF-8''{encoded}"


def detect_image_type(data):
    if not data:
        return None
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png", ".png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg", ".jpg"
    if data.startswith((b"GIF87a", b"GIF89a")):
        return "image/gif", ".gif"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp", ".webp"
    return None


def attachments_from(payload):
    files = payload.get("attachments", [])
    if not isinstance(files, list) or len(files) > MAX_ATTACHMENTS:
        raise APIError(400, "첨부 파일은 최대 6개까지 보낼 수 있습니다.", "attachment_count")
    result = []
    for file in files:
        if not isinstance(file, dict):
            raise web.HTTPBadRequest()
        name, encoded = file.get("name"), file.get("data")
        if not isinstance(name, str) or not re.fullmatch(r"[^/\\\x00-\x1f\x7f]{1,120}", name):
            raise APIError(400, "첨부 파일 이름이 올바르지 않습니다.", "attachment_name")
        if not isinstance(encoded, str) or len(encoded) > 4 * ((MAX_ATTACHMENT_BYTES + 2) // 3):
            raise web.HTTPRequestEntityTooLarge(max_size=MAX_ATTACHMENT_BYTES, actual_size=MAX_ATTACHMENT_BYTES + 1)
        try:
            name.encode("utf-8")
            data = base64.b64decode(encoded, validate=True)
        except (ValueError, UnicodeError, binascii.Error):
            raise APIError(400, "첨부 파일 데이터를 읽을 수 없습니다.", "attachment_content") from None
        if len(data) > MAX_ATTACHMENT_BYTES:
            raise web.HTTPRequestEntityTooLarge(max_size=MAX_ATTACHMENT_BYTES, actual_size=len(data))
        if data.startswith(b"\x89PNG\r\n\x1a\n"):
            result.append({"name": name, "mime": "image/png", "data": encoded})
        elif data.startswith(b"\xff\xd8\xff"):
            result.append({"name": name, "mime": "image/jpeg", "data": encoded})
        elif data.startswith((b"GIF87a", b"GIF89a")):
            result.append({"name": name, "mime": "image/gif", "data": encoded})
        elif data[:4] == b"RIFF" and data[8:12] == b"WEBP":
            result.append({"name": name, "mime": "image/webp", "data": encoded})
        elif Path(name).suffix.lower() in TEXT_EXTENSIONS and data and b"\x00" not in data:
            try:
                result.append({"name": name, "mime": "text/plain", "text": data.decode("utf-8-sig")})
            except UnicodeError:
                raise APIError(400, "텍스트 첨부 파일은 UTF-8 인코딩이어야 합니다.", "attachment_utf8") from None
        else:
            raise APIError(400, "지원하지 않는 첨부 파일 형식입니다.", "attachment_type")
    return result


def quota_groups(result):
    command = result.get("command", {})
    if result.get("status") != "SUCCESS" or command.get("name") != "usage":
        raise ACPError("CLI에서 사용 한도를 확인하지 못했습니다. Google 로그인 상태를 확인하세요.")
    groups = []
    for group in command.get("data", {}).get("groups", [])[:30]:
        buckets = []
        for bucket in group.get("buckets", [])[:15]:
            remaining = bucket.get("remaining_fraction")
            reset = bucket.get("reset_time")
            if type(remaining) not in (int, float) or not 0 <= remaining <= 1:
                continue
            try:
                reset_at = datetime.fromisoformat(reset)
                reset = reset_at.isoformat() if reset_at.tzinfo else None
            except (TypeError, ValueError):
                reset = None
            buckets.append({"id": str(bucket.get("id", ""))[:120],
                            "window": str(bucket.get("window", ""))[:40],
                            "name": str(bucket.get("name", ""))[:120],
                            "remaining": remaining, "reset": reset})
        if buckets:
            groups.append({"name": str(group.get("name", ""))[:120],
                           "description": str(group.get("description", ""))[:360],
                           "buckets": buckets})
    return groups


class Worker:
    def __init__(self, data, command, agent_env, agent_uid):
        self.data = data
        self.command = command
        self.agent_env = agent_env
        self.agent_uid = agent_uid
        self.db = sqlite3.connect(data / "app" / "chat.sqlite")
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
            PRAGMA journal_mode = WAL;
            PRAGMA foreign_keys = ON;
            PRAGMA secure_delete = ON;
            CREATE TABLE IF NOT EXISTS chats (
                id TEXT PRIMARY KEY, title TEXT NOT NULL, session TEXT
            );
            CREATE TABLE IF NOT EXISTS turns (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                chat TEXT NOT NULL REFERENCES chats(id) ON DELETE CASCADE,
                prompt TEXT NOT NULL, reply TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL, detail TEXT NOT NULL DEFAULT ''
            );
            UPDATE turns SET status = 'interrupted' WHERE status IN ('running', 'cancelling');
            CREATE TABLE IF NOT EXISTS app_settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS notices (
                turn INTEGER NOT NULL REFERENCES turns(id) ON DELETE CASCADE,
                service TEXT NOT NULL, status TEXT NOT NULL,
                delivered INTEGER NOT NULL DEFAULT 0, PRIMARY KEY(turn, service)
            );
            CREATE TABLE IF NOT EXISTS app_notices (
                id TEXT PRIMARY KEY, message TEXT NOT NULL, delivered INTEGER NOT NULL DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS chat_files (
                id TEXT PRIMARY KEY,
                chat TEXT NOT NULL REFERENCES chats(id) ON DELETE CASCADE,
                original_name TEXT NOT NULL
            );
        """)
        chat_columns = {row["name"] for row in self.db.execute("PRAGMA table_info(chats)")}
        if "settings" not in chat_columns:
            self.db.execute("ALTER TABLE chats ADD COLUMN settings TEXT NOT NULL DEFAULT '{}'")
        if "title_auto" not in chat_columns:
            self.db.execute("ALTER TABLE chats ADD COLUMN title_auto INTEGER NOT NULL DEFAULT 0")
            self.db.execute("""UPDATE chats SET title_auto=1 WHERE title='새 대화'
                               AND NOT EXISTS (SELECT 1 FROM turns WHERE chat=chats.id)""")
        if "options_cache" not in chat_columns:
            self.db.execute("ALTER TABLE chats ADD COLUMN options_cache TEXT NOT NULL DEFAULT ''")
        columns = {row["name"] for row in self.db.execute("PRAGMA table_info(turns)")}
        for column, spec in (
            ("created_at", "TEXT"), ("files", "TEXT NOT NULL DEFAULT '[]'"),
            ("file_names", "TEXT NOT NULL DEFAULT '[]'"),
            ("activity", "TEXT NOT NULL DEFAULT '[]'"),
            ("summary", "TEXT NOT NULL DEFAULT ''"),
            ("diff", "TEXT NOT NULL DEFAULT ''"),
            ("verification", "TEXT NOT NULL DEFAULT ''"),
            ("media", "TEXT NOT NULL DEFAULT '[]'"),
            ("downloads", "TEXT NOT NULL DEFAULT '[]'"),
        ):
            if column not in columns:
                self.db.execute(f"ALTER TABLE turns ADD COLUMN {column} {spec}")
        with self.db:
            self.db.execute("UPDATE turns SET files='[]' WHERE status NOT IN ('queued','running','cancelling') AND files != '[]'")
        self.wake = asyncio.Event()
        self.permission = None
        self.running = None
        self.cancelled = False
        self.acp = None
        self.session = None
        self.activity = {}
        self.raw_reply = ""
        self.last_visible_reply = ""
        self.turn_media = []
        self.turn_media_by_digest = {}
        self.turn_media_by_path = {}
        self.turn_files = []
        self.turn_files_by_digest = {}
        self.turn_files_by_path = {}
        self.turn_needs_title = False
        self.title_applied = False
        self.native_active = False
        self.mcp_servers = []
        self.external_mcp_names = []
        self.full_turn = False
        self.ha_token = None
        self.notification_services = []
        self.permission_lock = asyncio.Lock()
        self.progress = ""
        self.revision = 0
        self.last_turn_finished_at = 0.0

    @property
    def identity(self):
        if self.agent_uid is None:
            return {}
        return {"user": self.agent_uid, "group": self.agent_uid, "extra_groups": (), "umask": 0o077}

    def orchestrator_overrides(self, chat, choices=None):
        data = self.settings(chat) if choices is None else choices
        planner = data.get("orchestrator_planner")
        executor = data.get("orchestrator_executor")
        return (
            planner.strip() if isinstance(planner, str) else "",
            executor.strip() if isinstance(executor, str) else "",
        )

    def sync_cli_orchestrator_settings(self, planner, executor):
        agent_dir = self.data / "agent"
        gemini_dir = agent_dir / ".gemini"
        settings_dir = gemini_dir / "antigravity-cli"
        settings_path = settings_dir / "settings.json"
        for target in (agent_dir, gemini_dir, settings_dir, settings_path):
            if target.is_symlink():
                raise ACPError("CLI 설정 파일을 읽을 수 없습니다.")
        planner = planner.strip() if isinstance(planner, str) else ""
        executor = executor.strip() if isinstance(executor, str) else ""
        desired = {}
        if planner:
            desired["planner"] = planner
        if executor:
            desired["executor"] = executor
        if not settings_path.exists():
            if not desired:
                return
            data = {}
        else:
            if not settings_path.is_file():
                raise ACPError("CLI 설정 파일을 읽을 수 없습니다.")
            try:
                data = json.loads(settings_path.read_text(encoding="utf-8"))
            except (OSError, ValueError, UnicodeError):
                raise ACPError("CLI 설정 파일을 읽을 수 없습니다.") from None
            if not isinstance(data, dict):
                raise ACPError("CLI 설정 파일을 읽을 수 없습니다.")
        has_existing = "orchestrator" in data
        if desired:
            if has_existing and data.get("orchestrator") == desired:
                return
            data["orchestrator"] = desired
        else:
            if not has_existing:
                return
            data.pop("orchestrator", None)
        for directory in (gemini_dir, settings_dir):
            directory.mkdir(mode=0o700, exist_ok=True)
            if self.agent_uid is not None:
                os.chown(directory, self.agent_uid, self.agent_uid, follow_symlinks=False)
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(dir=settings_dir, mode="w", encoding="utf-8", delete=False) as output:
                temporary = Path(output.name)
                os.chmod(temporary, 0o600)
                if self.agent_uid is not None:
                    os.fchown(output.fileno(), self.agent_uid, self.agent_uid)
                json.dump(data, output, ensure_ascii=False, indent=2)
                output.write("\n")
                output.flush()
                os.fsync(output.fileno())
            temporary.replace(settings_path)
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)

    def ensure_hooks_config(self):
        agent_dir = self.data / "agent"
        gemini_dir = agent_dir / ".gemini"
        config_dir = gemini_dir / "config"
        hooks_path = config_dir / "hooks.json"
        for target in (agent_dir, gemini_dir, config_dir, hooks_path):
            if target.is_symlink():
                raise ACPError("CLI 설정 파일을 읽을 수 없습니다.")
        data = {}
        if hooks_path.exists():
            if not hooks_path.is_file():
                raise ACPError("CLI 설정 파일을 읽을 수 없습니다.")
            try:
                loaded = json.loads(hooks_path.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    data = loaded
            except (OSError, ValueError, UnicodeError):
                data = {}
        if data.get("ha-file-guard") == HA_FILE_GUARD_HOOK:
            return
        data["ha-file-guard"] = HA_FILE_GUARD_HOOK
        for directory in (gemini_dir, config_dir):
            directory.mkdir(mode=0o700, exist_ok=True)
            if self.agent_uid is not None:
                os.chown(directory, self.agent_uid, self.agent_uid, follow_symlinks=False)
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(dir=config_dir, mode="w", encoding="utf-8", delete=False) as output:
                temporary = Path(output.name)
                os.chmod(temporary, 0o600)
                if self.agent_uid is not None:
                    os.fchown(output.fileno(), self.agent_uid, self.agent_uid)
                json.dump(data, output, ensure_ascii=False, indent=2)
                output.write("\n")
                output.flush()
                os.fsync(output.fileno())
            temporary.replace(hooks_path)
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)

    async def start_agent(self, chat, *, orchestrator=None):
        cwd = self.data / "workspaces" / chat
        cwd.mkdir(mode=0o700, exist_ok=True)
        if cwd.is_symlink():
            raise ACPError("대화 작업 경로가 심볼릭 링크입니다.")
        if self.agent_uid is not None:
            os.chown(cwd, self.agent_uid, self.agent_uid, follow_symlinks=False)
        if chat != "account-check":
            self.seed_workspace_instructions(cwd)
            self.ensure_hooks_config()
            overrides = self.orchestrator_overrides(chat) if orchestrator is None else orchestrator
            self.sync_cli_orchestrator_settings(*overrides)
        full = chat != "account-check" and self.settings(chat)["mode"] == "full"
        identity = self.identity
        args = self.command
        if full:
            # Keep the unprivileged CLI UID. The shared config tree uses group 0.
            identity = {**identity, "extra_groups": (0,), "umask": 0o007}
            args = tuple(arg for arg in args if arg != "--sandbox")
        process = await asyncio.create_subprocess_exec(
            *args, cwd=cwd, env=self.agent_env,
            stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE, limit=2**20,
            start_new_session=os.name == "posix", **identity,
        )
        agent = ACP(process, self.update, self.request_permission, process_group=os.name == "posix")
        return agent, cwd

    def seed_workspace_instructions(self, cwd):
        path = cwd / "AGENTS.md"
        try:
            current = path.lstat()
        except FileNotFoundError:
            current = None
        if current is not None:
            if path.is_symlink() or not path.is_file():
                raise ACPError("AGENTS.md는 일반 파일이어야 합니다.")
            contents = path.read_text(encoding="utf-8")
            migrated = contents
            for prior in OLD_NATIVE_RULES:
                migrated = migrated.replace(prior, NATIVE_RULE)
            if migrated == contents and (self.agent_uid is None or current.st_uid == self.agent_uid):
                return
            contents = migrated.encode("utf-8")
        else:
            contents = self.workspace_instructions().encode("utf-8")
        # Old root-owned files were generated from app settings on every run.
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(dir=cwd, delete=False) as rules:
                temporary = Path(rules.name)
                rules.write(contents)
                if self.agent_uid is not None:
                    os.fchown(rules.fileno(), self.agent_uid, self.agent_uid)
            temporary.replace(path)
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)

    def instructions(self):
        rows = self.read("SELECT value FROM app_settings WHERE key='instructions'")
        return rows[0]["value"] if rows else DEFAULT_INSTRUCTIONS

    def notification_mode(self):
        rows = self.read("SELECT value FROM app_settings WHERE key='task_notifications'")
        mode = rows[0]["value"] if rows else DEFAULT_NOTIFICATION_MODE
        return mode if mode in NOTIFICATION_MODES else DEFAULT_NOTIFICATION_MODE

    def should_notify_turn(self, status):
        mode = self.notification_mode()
        if mode == "all":
            return status in ("completed", "failed", "interrupted")
        if mode == "errors":
            return status in ("failed", "interrupted")
        return False

    def backup_excludes(self):
        rows = self.read("SELECT value FROM app_settings WHERE key='backup_excludes'")
        return rows[0]["value"] if rows else ha_worker.DEFAULT_BACKUP_EXCLUDES

    def backup_exclude_patterns(self):
        try:
            return ha_worker.parse_exclude_patterns(self.backup_excludes())
        except ValueError:
            return ha_worker.DEFAULT_EXCLUDE_PATTERNS

    def set_backup_excludes(self, raw_text):
        if not isinstance(raw_text, str):
            raise APIError(400, "백업 제외 규칙 형식이 올바르지 않습니다.", "invalid_backup_exclude")
        try:
            raw_text.encode("utf-8")
        except UnicodeError:
            raise APIError(400, "백업 제외 규칙 형식이 올바르지 않습니다.", "invalid_backup_exclude") from None
        normalized = raw_text.replace("\r\n", "\n").replace("\r", "\n")
        if len(normalized) > ha_worker.MAX_EXCLUDE_TEXT_CHARS:
            raise APIError(400, "백업 제외 규칙이 최대 길이 또는 개수를 초과했습니다.", "backup_exclude_limit")
        try:
            patterns = ha_worker.parse_exclude_patterns(normalized)
        except ValueError as error:
            code = "backup_exclude_limit" if "limit" in str(error).lower() else "invalid_backup_exclude"
            msg = (
                "백업 제외 규칙이 최대 길이 또는 개수를 초과했습니다."
                if code == "backup_exclude_limit"
                else "백업 제외 규칙 형식이 올바르지 않습니다."
            )
            raise APIError(400, msg, code) from None
        saved_text = (normalized.rstrip("\n") + "\n") if normalized.strip() else ""
        self.write("INSERT OR REPLACE INTO app_settings(key,value) VALUES ('backup_excludes',?)", saved_text)
        return {"text": saved_text, "patterns": [raw for raw, _, _ in patterns]}

    def reset_backup_excludes(self):
        text = ha_worker.DEFAULT_BACKUP_EXCLUDES
        patterns = ha_worker.parse_exclude_patterns(text)
        self.write("INSERT OR REPLACE INTO app_settings(key,value) VALUES ('backup_excludes',?)", text)
        return {"text": text, "patterns": [raw for raw, _, _ in patterns]}

    def add_backup_exclude(self, relpath):
        if not isinstance(relpath, str) or not ha_worker.is_tracked_relpath(relpath):
            raise APIError(400, "백업 제외 경로가 올바르지 않습니다.", "invalid_backup_exclude")
        current_text = self.backup_excludes()
        patterns = self.backup_exclude_patterns()
        if ha_worker.is_excluded_relpath(relpath, patterns):
            return {
                "text": current_text,
                "patterns": [raw for raw, _, _ in patterns],
                "added": False,
                "already_excluded": True,
            }
        rule = ha_worker.format_exact_exclude_pattern(relpath)
        normalized = current_text.replace("\r\n", "\n").replace("\r", "\n")
        if normalized and not normalized.endswith("\n"):
            normalized += "\n"
        new_text = normalized + rule + "\n"
        try:
            new_patterns = ha_worker.parse_exclude_patterns(new_text)
        except ValueError as error:
            code = "backup_exclude_limit" if "limit" in str(error).lower() else "invalid_backup_exclude"
            msg = (
                "백업 제외 규칙이 최대 길이 또는 개수를 초과했습니다."
                if code == "backup_exclude_limit"
                else "백업 제외 규칙 형식이 올바르지 않습니다."
            )
            raise APIError(400, msg, code) from None
        self.write("INSERT OR REPLACE INTO app_settings(key,value) VALUES ('backup_excludes',?)", new_text)
        return {
            "text": new_text,
            "patterns": [raw for raw, _, _ in new_patterns],
            "added": True,
            "already_excluded": False,
        }

    def workspace_instructions(self):
        rules = self.instructions()
        if any(server.get("name") == "ha-native" for server in self.mcp_servers):
            rules += "\n" + NATIVE_RULE + "\n"
        if self.external_mcp_names:
            names = ", ".join(self.external_mcp_names)
            rules += f"\n- 추가로 구성된 외부 MCP 서버({names})의 도구도 필요 시 사용할 수 있다.\n"
        if (self.data / "agent/.ssh/ha_config").is_file():
            rules += "\n- 승인된 SSH 접속에는 ssh -F /data/agent/.ssh/ha_config ha-terminal을 사용한다.\n"
        return rules

    def write(self, statement, *values):
        with self.db:
            result = self.db.execute(statement, values)
        self.revision += 1
        return result

    def read(self, statement, *values):
        return self.db.execute(statement, values).fetchall()

    def _allowed_media_roots(self, chat):
        roots = []
        candidates = (
            self.data / "workspaces" / chat,
            self.data / "agent" / ".gemini",
            Path(tempfile.gettempdir()),
            ha_worker.ROOT,
        )
        for root in candidates:
            try:
                if root.exists():
                    roots.append(root.resolve())
            except OSError:
                continue
        return roots

    def _resolve_local_media_path(self, chat, raw_path, *, require_image_ext=True):
        if not isinstance(raw_path, str):
            return None
        cleaned = raw_path.strip()
        if cleaned.startswith("<") and cleaned.endswith(">"):
            cleaned = cleaned[1:-1].strip()
        if not cleaned or cleaned.startswith("#"):
            return None
        lower = cleaned.lower()
        if lower.startswith(("http://", "https://", "mailto:", "data:")):
            return None
        if MEDIA_URL_RE.fullmatch(cleaned):
            return None
        workspace = self.data / "workspaces" / chat
        candidate_strs = []
        if lower.startswith("file://"):
            try:
                parsed = urlsplit(cleaned)
            except ValueError:
                return None
            if parsed.netloc not in ("", "localhost"):
                return None
            path_part = unquote(parsed.path)
            if os.name == "nt" and re.match(r"^/[A-Za-z]:/", path_part):
                path_part = path_part[1:]
            if not path_part:
                return None
            candidate_strs.append(path_part)
        else:
            is_win_drive = os.name == "nt" and bool(re.match(r"^[A-Za-z]:[\\/]", cleaned))
            if not is_win_drive and re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", cleaned):
                return None
            candidate_strs.append(cleaned)
            decoded = unquote(cleaned)
            if decoded != cleaned:
                candidate_strs.append(decoded)
        roots = self._allowed_media_roots(chat)
        try:
            ha_root = ha_worker.ROOT.resolve() if ha_worker.ROOT.exists() else None
        except OSError:
            ha_root = None
        for path_str in candidate_strs:
            try:
                candidate = Path(path_str)
                if not candidate.is_absolute():
                    candidate = workspace / candidate
                if require_image_ext and candidate.suffix.lower() not in IMAGE_EXTENSIONS:
                    continue
                if candidate.is_symlink():
                    continue
                resolved = candidate.resolve()
                if require_image_ext and resolved.suffix.lower() not in IMAGE_EXTENSIONS:
                    continue
                if not any(resolved.is_relative_to(root) for root in roots):
                    continue
                if ha_root is not None and resolved.is_relative_to(ha_root):
                    rel = resolved.relative_to(ha_root)
                    if rel.parts and rel.parts[0] in (".storage", ".cloud"):
                        continue
                if resolved.is_file():
                    return resolved
            except (OSError, ValueError):
                continue
        return None

    def _read_verified_image_file(self, path):
        flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
        if os.name == "nt":
            flags |= getattr(os, "O_BINARY", 0)
        fd = None
        try:
            fd = os.open(str(path), flags)
            st = os.fstat(fd)
            if not stat.S_ISREG(st.st_mode) or st.st_size <= 0 or st.st_size > MAX_MEDIA_BYTES:
                return None
            chunks = []
            total = 0
            while total <= MAX_MEDIA_BYTES:
                chunk = os.read(fd, min(65536, MAX_MEDIA_BYTES + 1 - total))
                if not chunk:
                    break
                chunks.append(chunk)
                total += len(chunk)
            if total == 0 or total > MAX_MEDIA_BYTES:
                return None
            data = b"".join(chunks)
        except OSError:
            return None
        finally:
            if fd is not None:
                os.close(fd)
        detected = detect_image_type(data)
        if detected is None:
            return None
        mime, ext = detected
        return data, mime, ext

    def store_turn_media_bytes(self, chat, data, *, name="", alt="", source_key=None, inline=False):
        if not re.fullmatch(r"[0-9a-f]{32}", chat) or not isinstance(data, (bytes, bytearray)):
            return None
        raw = bytes(data)
        if not raw or len(raw) > MAX_MEDIA_BYTES:
            return None
        detected = detect_image_type(raw)
        if detected is None:
            return None
        _, ext = detected
        digest = hashlib.sha256(raw).hexdigest()
        existing = self.turn_media_by_digest.get(digest)
        if existing is not None:
            if inline:
                existing["inline"] = True
            if source_key:
                self.turn_media_by_path[source_key] = existing
            return existing
        if len(self.turn_media) >= MAX_TURN_MEDIA:
            return None
        media_dir = self.data / "app" / "media" / chat
        media_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
        filename = f"{uuid.uuid4().hex}{ext}"
        target = media_dir / filename
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(dir=media_dir, delete=False) as output:
                temporary = Path(output.name)
                os.chmod(temporary, 0o600)
                output.write(raw)
                output.flush()
                os.fsync(output.fileno())
            temporary.replace(target)
        except OSError:
            if temporary is not None:
                temporary.unlink(missing_ok=True)
            return None
        clean_name = " ".join(str(name or "").replace("\r", " ").replace("\n", " ").split())[:120]
        clean_alt = " ".join(str(alt or "").replace("\r", " ").replace("\n", " ").split())[:120]
        entry = {
            "url": f"api/chats/{chat}/media/{filename}",
            "name": clean_name or filename,
            "alt": clean_alt,
            "inline": bool(inline),
        }
        self.turn_media.append(entry)
        self.turn_media_by_digest[digest] = entry
        if source_key:
            self.turn_media_by_path[source_key] = entry
        return entry

    def store_turn_media_path(self, chat, raw_path, *, alt="", require_image_ext=True, inline=False):
        resolved = self._resolve_local_media_path(chat, raw_path, require_image_ext=require_image_ext)
        if resolved is None:
            return None
        key = str(resolved)
        existing = self.turn_media_by_path.get(key)
        if existing is not None:
            if inline:
                existing["inline"] = True
            return existing
        loaded = self._read_verified_image_file(resolved)
        if loaded is None:
            return None
        data, _, _ = loaded
        return self.store_turn_media_bytes(
            chat, data, name=resolved.name, alt=alt, source_key=key, inline=inline,
        )

    def rewrite_reply_media(self, chat, text):
        if not text or "](" not in text:
            return text
        lines = text.splitlines(keepends=True)
        output = []
        fence_char = None
        fence_len = 0

        def replace_match(match):
            bang, label, raw_target = match.group(1), match.group(2), match.group(3)
            entry = self.store_turn_media_path(
                chat, raw_target, alt=label, require_image_ext=not bool(bang), inline=True,
            )
            if entry is not None:
                return f"![{label}]({entry['url']})"
            file_entry = self.store_turn_file_path(chat, raw_target, inline=True)
            if file_entry is not None:
                return f"[{label or file_entry['name']}]({file_entry['url']})"
            return match.group(0)

        for line in lines:
            stripped = line.strip()
            if fence_char is not None:
                if stripped.startswith(fence_char * fence_len) and not stripped[fence_len:].strip(fence_char):
                    fence_char = None
                    fence_len = 0
                output.append(line)
                continue
            fence_match = FENCE_RE.match(stripped)
            if fence_match:
                marker = fence_match.group(1)
                fence_char = marker[0]
                fence_len = len(marker)
                output.append(line)
                continue
            if "](" not in line:
                output.append(line)
                continue
            parts = re.split(r"(`[^`\r\n]*`)", line)
            for idx in range(0, len(parts), 2):
                if "](" in parts[idx]:
                    parts[idx] = MD_LINK_OR_IMAGE_RE.sub(replace_match, parts[idx])
            output.append("".join(parts))
        return "".join(output)

    def collect_bare_reply_media(self, chat, text):
        if not text:
            return
        fence_char = None
        fence_len = 0
        for line in text.splitlines():
            stripped = line.strip()
            if fence_char is not None:
                if stripped.startswith(fence_char * fence_len) and not stripped[fence_len:].strip(fence_char):
                    fence_char = None
                    fence_len = 0
                continue
            fence_match = FENCE_RE.match(stripped)
            if fence_match:
                marker = fence_match.group(1)
                fence_char = marker[0]
                fence_len = len(marker)
                continue
            for match in BARE_IMAGE_PATH_RE.finditer(line):
                self.store_turn_media_path(chat, match.group(0), require_image_ext=True, inline=False)
            for match in BARE_FILE_PATH_RE.finditer(line):
                self.store_turn_file_path(chat, match.group(0), inline=False)

    def _capture_acp_content(self, chat, obj, _depth=0):
        if _depth > 4 or obj is None:
            return False
        captured = False
        if isinstance(obj, list):
            for item in obj[:24]:
                if self._capture_acp_content(chat, item, _depth + 1):
                    captured = True
            return captured
        if not isinstance(obj, dict):
            return False
        kind = obj.get("type")
        if kind == "image" and isinstance(obj.get("data"), str):
            encoded = obj["data"]
            if len(encoded) <= 4 * ((MAX_MEDIA_BYTES + 2) // 3):
                try:
                    raw = base64.b64decode(encoded, validate=True)
                except (ValueError, binascii.Error):
                    raw = b""
                if raw:
                    before = len(self.turn_media)
                    name = obj.get("name") if isinstance(obj.get("name"), str) else ""
                    self.store_turn_media_bytes(chat, raw, name=name, alt=name, inline=False)
                    captured = len(self.turn_media) > before
        elif kind == "resource" and isinstance(obj.get("resource"), dict):
            res = obj["resource"]
            before = len(self.turn_media)
            uri = res.get("uri") if isinstance(res.get("uri"), str) else ""
            blob = res.get("blob") if isinstance(res.get("blob"), str) else ""
            if blob and len(blob) <= 4 * ((MAX_MEDIA_BYTES + 2) // 3):
                try:
                    raw = base64.b64decode(blob, validate=True)
                except (ValueError, binascii.Error):
                    raw = b""
                if raw:
                    name = Path(unquote(urlsplit(uri).path)).name if uri else ""
                    self.store_turn_media_bytes(chat, raw, name=name, alt=name, inline=False)
            elif uri.lower().startswith("file://"):
                self.store_turn_media_path(chat, uri, require_image_ext=True, inline=False)
            captured = len(self.turn_media) > before
        elif kind == "resource_link" and isinstance(obj.get("uri"), str):
            uri = obj["uri"]
            if uri.lower().startswith("file://"):
                before = len(self.turn_media)
                alt = obj.get("name") if isinstance(obj.get("name"), str) else ""
                self.store_turn_media_path(chat, uri, alt=alt, require_image_ext=True, inline=False)
                captured = len(self.turn_media) > before
        elif kind == "content" and "content" in obj:
            captured = self._capture_acp_content(chat, obj.get("content"), _depth + 1)
        return captured

    @staticmethod
    def _scan_workspace_images(cwd):
        found = {}
        try:
            root = cwd.resolve()
        except OSError:
            return found
        stack = [(root, 0)]
        seen = 0
        while stack and seen < 200:
            directory, depth = stack.pop()
            try:
                entries = list(os.scandir(directory))
            except OSError:
                continue
            for entry in entries:
                seen += 1
                if seen > 200:
                    break
                try:
                    if entry.is_symlink():
                        continue
                    if entry.is_dir(follow_symlinks=False):
                        if depth < 2:
                            stack.append((Path(entry.path), depth + 1))
                    elif entry.is_file(follow_symlinks=False):
                        path = Path(entry.path)
                        if path.suffix.lower() not in IMAGE_EXTENSIONS:
                            continue
                        st = entry.stat(follow_symlinks=False)
                        resolved = path.resolve()
                        if resolved.is_relative_to(root):
                            found[str(resolved)] = (st.st_mtime_ns, st.st_size)
                except OSError:
                    continue
        return found

    def serialize_turn_media(self):
        items = [
            {"url": item["url"], "name": item["name"], "alt": item["alt"]}
            for item in self.turn_media
            if not item.get("inline")
        ]
        return json.dumps(items, ensure_ascii=False)

    def media_file(self, chat, name):
        if not re.fullmatch(r"[0-9a-f]{32}", chat) or not MEDIA_NAME_RE.fullmatch(name):
            return None
        media_dir = self.data / "app" / "media" / chat
        try:
            if not media_dir.exists() or media_dir.is_symlink():
                return None
            root = media_dir.resolve()
            target = media_dir / name
            if target.is_symlink():
                return None
            resolved = target.resolve()
            if not resolved.is_relative_to(root):
                return None
        except OSError:
            return None
        loaded = self._read_verified_image_file(resolved)
        if loaded is None:
            return None
        data, mime, _ = loaded
        return data, mime

    def _allowed_download_roots(self, chat):
        roots = []
        candidates = (
            self.data / "workspaces" / chat,
            self.data / "agent" / ".gemini" / "antigravity" / "brain",
            ha_worker.ROOT / "www",
            Path(tempfile.gettempdir()),
        )
        for root in candidates:
            try:
                if root.exists():
                    roots.append(root.resolve())
            except OSError:
                continue
        return roots

    def _resolve_local_download_path(self, chat, raw_path):
        if not isinstance(raw_path, str):
            return None
        cleaned = raw_path.strip()
        if cleaned.startswith("<") and cleaned.endswith(">"):
            cleaned = cleaned[1:-1].strip()
        if not cleaned or cleaned.startswith("#"):
            return None
        lower = cleaned.lower()
        if lower.startswith(("http://", "https://", "mailto:", "data:")):
            return None
        if MEDIA_URL_RE.fullmatch(cleaned) or FILE_URL_RE.fullmatch(cleaned):
            return None
        workspace = self.data / "workspaces" / chat
        candidate_strs = []
        if lower.startswith("file://"):
            try:
                parsed = urlsplit(cleaned)
            except ValueError:
                return None
            if parsed.netloc not in ("", "localhost"):
                return None
            path_part = unquote(parsed.path)
            if os.name == "nt" and re.match(r"^/[A-Za-z]:/", path_part):
                path_part = path_part[1:]
            if not path_part:
                return None
            candidate_strs.append(path_part)
        else:
            is_win_drive = os.name == "nt" and bool(re.match(r"^[A-Za-z]:[\\/]", cleaned))
            if not is_win_drive and re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", cleaned):
                return None
            candidate_strs.append(cleaned)
            decoded = unquote(cleaned)
            if decoded != cleaned:
                candidate_strs.append(decoded)
        roots = self._allowed_download_roots(chat)
        try:
            agents_md = (workspace / "AGENTS.md").resolve()
        except OSError:
            agents_md = None
        for path_str in candidate_strs:
            try:
                candidate = Path(path_str)
                if not candidate.is_absolute():
                    candidate = workspace / candidate
                if candidate.suffix.lower() not in DOWNLOAD_EXTENSIONS:
                    continue
                if candidate.is_symlink():
                    continue
                resolved = candidate.resolve()
                if resolved.suffix.lower() not in DOWNLOAD_EXTENSIONS:
                    continue
                if resolved.name.startswith("."):
                    continue
                if agents_md is not None and resolved == agents_md:
                    continue
                if not any(resolved.is_relative_to(root) for root in roots):
                    continue
                if resolved.is_file():
                    return resolved
            except (OSError, ValueError):
                continue
        return None

    def _read_verified_download_file(self, path):
        ext = path.suffix.lower()
        if ext not in DOWNLOAD_EXTENSIONS:
            return None
        flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
        if os.name == "nt":
            flags |= getattr(os, "O_BINARY", 0)
        fd = None
        try:
            fd = os.open(str(path), flags)
            st = os.fstat(fd)
            if not stat.S_ISREG(st.st_mode) or st.st_size <= 0 or st.st_size > MAX_DOWNLOAD_BYTES:
                return None
            chunks = []
            total = 0
            while total <= MAX_DOWNLOAD_BYTES:
                chunk = os.read(fd, min(65536, MAX_DOWNLOAD_BYTES + 1 - total))
                if not chunk:
                    break
                chunks.append(chunk)
                total += len(chunk)
            if total == 0 or total > MAX_DOWNLOAD_BYTES:
                return None
            data = b"".join(chunks)
        except OSError:
            return None
        finally:
            if fd is not None:
                os.close(fd)
        if not validate_download_bytes(data, ext):
            return None
        return data, ext

    def store_turn_file_bytes(self, chat, data, *, name="", ext="", source_key=None, inline=False):
        if not re.fullmatch(r"[0-9a-f]{32}", chat) or not isinstance(data, (bytes, bytearray)):
            return None
        norm_ext = str(ext or "").lower()
        raw = bytes(data)
        if norm_ext not in DOWNLOAD_EXTENSIONS or not validate_download_bytes(raw, norm_ext):
            return None
        digest = hashlib.sha256(raw).hexdigest()
        existing = self.turn_files_by_digest.get(digest)
        if existing is not None:
            if inline:
                existing["inline"] = True
            if source_key:
                self.turn_files_by_path[source_key] = existing
            return existing
        if len(self.turn_files) >= MAX_TURN_FILES:
            return None
        files_dir = self.data / "app" / "files" / chat
        files_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
        filename = f"{uuid.uuid4().hex}{norm_ext}"
        target = files_dir / filename
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(dir=files_dir, delete=False) as output:
                temporary = Path(output.name)
                os.chmod(temporary, 0o600)
                output.write(raw)
                output.flush()
                os.fsync(output.fileno())
            temporary.replace(target)
        except OSError:
            if temporary is not None:
                temporary.unlink(missing_ok=True)
            return None
        clean_name = " ".join(str(name or "").replace("\r", " ").replace("\n", " ").split())[:120]
        if not clean_name:
            clean_name = filename
        with self.db:
            self.db.execute(
                "INSERT OR REPLACE INTO chat_files(id, chat, original_name) VALUES (?, ?, ?)",
                (filename, chat, clean_name),
            )
        entry = {
            "url": f"api/chats/{chat}/files/{filename}",
            "name": clean_name,
            "size": len(raw),
            "inline": bool(inline),
        }
        self.turn_files.append(entry)
        self.turn_files_by_digest[digest] = entry
        if source_key:
            self.turn_files_by_path[source_key] = entry
        return entry

    def store_turn_file_path(self, chat, raw_path, *, inline=False):
        resolved = self._resolve_local_download_path(chat, raw_path)
        if resolved is None:
            return None
        key = str(resolved)
        existing = self.turn_files_by_path.get(key)
        if existing is not None:
            if inline:
                existing["inline"] = True
            return existing
        loaded = self._read_verified_download_file(resolved)
        if loaded is None:
            return None
        data, ext = loaded
        return self.store_turn_file_bytes(
            chat, data, name=resolved.name, ext=ext, source_key=key, inline=inline,
        )

    @staticmethod
    def _scan_workspace_downloads(cwd):
        found = {}
        try:
            root = cwd.resolve()
        except OSError:
            return found
        agents_md = root / "AGENTS.md"
        stack = [(root, 0)]
        seen = 0
        while stack and seen < 200:
            directory, depth = stack.pop()
            try:
                entries = list(os.scandir(directory))
            except OSError:
                continue
            for entry in entries:
                seen += 1
                if seen > 200:
                    break
                try:
                    if entry.is_symlink():
                        continue
                    if entry.is_dir(follow_symlinks=False):
                        if depth < 2 and not entry.name.startswith("."):
                            stack.append((Path(entry.path), depth + 1))
                    elif entry.is_file(follow_symlinks=False):
                        path = Path(entry.path)
                        if path.name.startswith(".") or path.suffix.lower() not in DOWNLOAD_EXTENSIONS:
                            continue
                        resolved = path.resolve()
                        if resolved == agents_md or not resolved.is_relative_to(root):
                            continue
                        st = entry.stat(follow_symlinks=False)
                        found[str(resolved)] = (st.st_mtime_ns, st.st_size)
                except OSError:
                    continue
        return found

    def serialize_turn_downloads(self):
        items = [
            {"url": item["url"], "name": item["name"], "size": item["size"]}
            for item in self.turn_files
            if not item.get("inline")
        ]
        return json.dumps(items, ensure_ascii=False)

    def download_file(self, chat, name):
        if not re.fullmatch(r"[0-9a-f]{32}", chat) or not FILE_NAME_RE.fullmatch(name):
            return None
        ext = Path(name).suffix.lower()
        if ext not in DOWNLOAD_EXTENSIONS:
            return None
        rows = self.read("SELECT original_name FROM chat_files WHERE id=? AND chat=?", name, chat)
        if not rows:
            return None
        files_dir = self.data / "app" / "files" / chat
        try:
            if not files_dir.exists() or files_dir.is_symlink():
                return None
            root = files_dir.resolve()
            target = files_dir / name
            if target.is_symlink():
                return None
            resolved = target.resolve()
            if not resolved.is_relative_to(root):
                return None
        except OSError:
            return None
        loaded = self._read_verified_download_file(resolved)
        if loaded is None:
            return None
        data, _ = loaded
        return data, rows[0]["original_name"]

    def delete_chat_media(self, chat):
        if not re.fullmatch(r"[0-9a-f]{32}", chat):
            return
        for bucket in ("media", "files"):
            target_dir = self.data / "app" / bucket / chat
            try:
                if target_dir.exists() and not target_dir.is_symlink() and target_dir.is_dir():
                    shutil.rmtree(target_dir, ignore_errors=True)
            except OSError:
                continue

    def snapshot(self, chat):
        turns = [dict(row) for row in self.read(
            "SELECT id, prompt, reply, status, detail, file_names, created_at, activity, diff, verification, media, downloads FROM turns WHERE chat=? ORDER BY id", chat
        )]
        exclude_patterns = None
        for turn in turns:
            turn["attachments"] = json.loads(turn.pop("file_names"))
            turn["activity"] = json.loads(turn["activity"])
            raw_diff = turn.pop("diff", "")
            if raw_diff:
                try:
                    parsed = json.loads(raw_diff)
                except (TypeError, ValueError):
                    parsed = None
                if isinstance(parsed, dict):
                    backup_name = parsed.get("backup", "")
                    if isinstance(backup_name, str) and re.fullmatch(r"turn-\d{12}\.zip", backup_name):
                        backup_path = ha_worker.BACKUPS / backup_name
                        parsed["backup_available"] = not backup_path.is_symlink() and backup_path.is_file()
                    else:
                        parsed["backup_available"] = False
                    diff_files = parsed.get("files")
                    if isinstance(diff_files, list) and diff_files:
                        if exclude_patterns is None:
                            exclude_patterns = self.backup_exclude_patterns()
                        for entry in diff_files:
                            if isinstance(entry, dict) and isinstance(entry.get("path"), str):
                                entry["excluded"] = ha_worker.is_excluded_relpath(entry["path"], exclude_patterns)
                    turn["changes"] = parsed
            raw_verification = turn.pop("verification", "")
            if raw_verification:
                try:
                    parsed_v = json.loads(raw_verification)
                except (TypeError, ValueError):
                    parsed_v = None
                if isinstance(parsed_v, dict):
                    turn["verification"] = {"url": safe_verification_url(parsed_v.get("url"))}
            raw_media = turn.pop("media", "[]")
            if raw_media:
                try:
                    parsed_m = json.loads(raw_media)
                except (TypeError, ValueError):
                    parsed_m = []
                if isinstance(parsed_m, list):
                    valid_media = [
                        {
                            "url": item["url"],
                            "name": str(item.get("name", ""))[:120],
                            "alt": str(item.get("alt", ""))[:120],
                        }
                        for item in parsed_m
                        if isinstance(item, dict)
                        and isinstance(item.get("url"), str)
                        and MEDIA_URL_RE.fullmatch(item["url"])
                    ]
                    if valid_media:
                        turn["media"] = valid_media
            raw_downloads = turn.pop("downloads", "[]")
            if raw_downloads:
                try:
                    parsed_d = json.loads(raw_downloads)
                except (TypeError, ValueError):
                    parsed_d = []
                if isinstance(parsed_d, list):
                    valid_downloads = [
                        {
                            "url": item["url"],
                            "name": str(item.get("name", ""))[:120],
                            "size": item["size"] if type(item.get("size")) is int and item["size"] >= 0 else 0,
                        }
                        for item in parsed_d
                        if isinstance(item, dict)
                        and isinstance(item.get("url"), str)
                        and FILE_URL_RE.fullmatch(item["url"])
                    ]
                    if valid_downloads:
                        turn["downloads"] = valid_downloads
        saved_settings = self.settings(chat)
        cached_options = self.cached_config_options(chat)
        config_cached = self.has_authoritative_config_cache(chat)
        raw_model_name = saved_settings.get("model_name")
        model_name = raw_model_name.strip() if isinstance(raw_model_name, str) and raw_model_name.strip() else ""
        if not model_name:
            model_name = self.model_name_from(cached_options)
        if not model_name and not saved_settings.get("model"):
            chat_row = self.read("SELECT session FROM chats WHERE id=?", chat)
            if chat_row and not chat_row[0]["session"]:
                model_name = self.default_model_name()
        worker_busy = bool(self.running) or bool(self.read(
            "SELECT 1 FROM turns WHERE status IN ('queued','running','cancelling') LIMIT 1"
        ))
        result = {"title": self.read("SELECT title FROM chats WHERE id=?", chat)[0]["title"],
                  "full_access": saved_settings["mode"] == "full",
                  "model_name": model_name,
                  "worker_busy": worker_busy,
                  "turns": turns}
        if cached_options:
            result["config_options"] = cached_options
            result["config_cached"] = config_cached
        if self.running and self.running["chat"] == chat:
            result["progress"] = self.progress
            if self.permission:
                token, options, _, title = self.permission
                result["permission"] = {"token": token, "options": options, "title": title}
        return result

    def record_activity(self, key, kind, *, title=None, status=None, approval=None):
        previous = self.activity.get(key)
        if previous is None and len(self.activity) >= 60:
            return
        entry = dict(previous or {"kind": kind})
        if isinstance(title, str) and title.strip():
            entry["title"] = " ".join(title.split())[:240].encode("utf-8", "replace").decode("utf-8")
        if status in ("pending", "in_progress", "completed", "failed", "cancelled", "interrupted"):
            entry["status"] = status
        if approval is not None:
            entry["approval"] = approval
        if entry != previous:
            self.activity[key] = entry
            self.write("UPDATE turns SET activity=? WHERE id=?",
                       json.dumps(list(self.activity.values())), self.running["id"])

    def announce(self, message):
        if self.progress != message:
            self.progress = message
            self.revision += 1

    def update(self, params):
        if self.cancelled or not self.running or not self.session or params.get("sessionId") != self.session:
            return
        message = params.get("update", {})
        if not isinstance(message, dict):
            return
        kind = message.get("sessionUpdate")
        if kind == "agent_message_chunk":
            self.announce("답변을 작성하고 있습니다.")
            content = message.get("content", {})
            if not isinstance(content, dict):
                return
            content_type = content.get("type")
            if content_type == "text":
                chunk = content.get("text")
                if isinstance(chunk, str):
                    remaining = (MAX_REPLY + 4096) - len(self.raw_reply)
                    if remaining > 0:
                        self.raw_reply += chunk[:remaining]
                    visible, parsed_title, _ = parse_reply_metadata(self.raw_reply, streaming=True)
                    if self.turn_needs_title and not self.title_applied and parsed_title:
                        title = clean_agent_title(parsed_title)
                        if title:
                            self.write(
                                "UPDATE chats SET title=?, title_auto=0 WHERE id=? AND title_auto=1",
                                title, self.running["chat"],
                            )
                            self.title_applied = True
                            self.turn_needs_title = False
                    if "](" in visible:
                        visible = self.rewrite_reply_media(self.running["chat"], visible)
                    clipped = visible[:MAX_REPLY]
                    if clipped != self.last_visible_reply:
                        self.last_visible_reply = clipped
                        self.write("UPDATE turns SET reply=? WHERE id=?", clipped, self.running["id"])
            elif content_type in ("image", "resource", "resource_link"):
                if self._capture_acp_content(self.running["chat"], content):
                    self.write("UPDATE turns SET media=? WHERE id=?", self.serialize_turn_media(), self.running["id"])
        elif kind in {"tool_call", "tool_call_update"}:
            state = message.get("status")
            if state in ("completed", "failed"):
                self.announce("작업 결과를 확인하고 있습니다." if state == "completed" else "작업 오류를 확인하고 있습니다.")
            elif state in ("pending", "in_progress") or kind == "tool_call":
                self.announce({"read": "파일을 읽고 있습니다.", "edit": "파일을 편집하고 있습니다.",
                               "search": "관련 자료를 찾고 있습니다.", "execute": "명령을 처리하고 있습니다.",
                               "fetch": "정보를 조회하고 있습니다."}.get(message.get("kind"), "도구를 사용하고 있습니다."))
            tool_id = message.get("toolCallId")
            if isinstance(tool_id, str) and 0 < len(tool_id) <= 256:
                self.record_activity(("tool", tool_id), "tool", title=message.get("title"),
                                     status=message.get("status"))
            if message.get("content") and self._capture_acp_content(self.running["chat"], message["content"]):
                self.write("UPDATE turns SET media=? WHERE id=?", self.serialize_turn_media(), self.running["id"])
        elif kind == "agent_thought_chunk":
            # Only the progress signal is kept. Plan entries provide user-facing summaries.
            self.announce("요청과 작업 결과를 검토하고 있습니다.")
            self.record_activity(("progress",), "progress", title="요청 및 작업 결과 검토")
        elif kind == "plan" and isinstance(message.get("entries"), list):
            for index, entry in enumerate(message["entries"][:20]):
                if isinstance(entry, dict):
                    if entry.get("status") == "in_progress" and isinstance(entry.get("content"), str):
                        self.announce("진행 중 / " + " ".join(entry["content"].split())[:180])
                    self.record_activity(("plan", index), "plan", title=entry.get("content"),
                                         status=entry.get("status"))

    async def request_permission(self, params):
        # Parallel CLI requests wait their turn instead of being silently denied.
        async with self.permission_lock:
            return await self.decide_permission(params)

    async def decide_permission(self, params):
        cancelled = {"outcome": {"outcome": "cancelled"}}
        if self.cancelled or not self.running or not self.session or params.get("sessionId") != self.session or self.permission:
            return cancelled
        # Return allow_once to the CLI. The app owns and can revoke chat-scoped grants.
        tool = params.get("toolCall")
        title = tool.get("title") if isinstance(tool, dict) else None
        if not isinstance(title, str) or not title.strip():
            return cancelled
        supplied = params.get("options")
        if not isinstance(supplied, list):
            return cancelled
        options = [
            {"id": option["optionId"], "kind": option["kind"]}
            for option in supplied[:16]
            if isinstance(option, dict)
            and isinstance(option.get("optionId"), str) and 0 < len(option["optionId"]) <= 128
            and option.get("kind") in ("allow_once", "reject_once")
        ]
        if not options:
            return cancelled
        tool_id = tool.get("toolCallId")
        key = ("tool", tool_id) if isinstance(tool_id, str) and 0 < len(tool_id) <= 256 else ("approval", uuid.uuid4().hex)
        if self.full_turn:
            option = next((item for item in options if item["kind"] == "allow_once"), None)
            if option:
                self.record_activity(key, "tool", title=title, approval="approved_full")
                return {"outcome": {"outcome": "selected", "optionId": option["id"]}}
        self.record_activity(key, "tool", title=title, approval="requested")
        future = asyncio.get_running_loop().create_future()
        self.permission = (secrets.token_urlsafe(24), options, future, title)
        self.revision += 1
        decision = "cancelled"
        try:
            selected = await future
            if selected:
                option = next(item for item in options if item["id"] == selected)
                decision = "approved" if option["kind"] == "allow_once" else "rejected"
                return {"outcome": {"outcome": "selected", "optionId": selected}}
            return cancelled
        finally:
            self.record_activity(key, "tool", approval=decision)
            self.permission = None
            self.revision += 1

    async def cancel(self):
        self.cancelled = True
        if self.permission:
            future = self.permission[2]
            if not future.done():
                future.set_result(None)
        if self.acp and self.session:
            try:
                await asyncio.wait_for(self.acp.send(method="session/cancel", params={
                    "sessionId": self.session
                }), 1)
            except (OSError, TimeoutError):
                pass

    async def run_turn(self, turn):
        self.running = turn
        self.progress = "작업 전 HA 설정을 백업하고 있습니다."
        self.cancelled = False
        self.activity = {}
        title_row = self.read("SELECT title_auto FROM chats WHERE id=?", turn["chat"])
        self.turn_needs_title = bool(title_row and title_row[0]["title_auto"])
        self.raw_reply = ""
        self.last_visible_reply = ""
        self.turn_media = []
        self.turn_media_by_digest = {}
        self.turn_media_by_path = {}
        self.turn_files = []
        self.turn_files_by_digest = {}
        self.turn_files_by_path = {}
        self.title_applied = False
        self.write("UPDATE turns SET status='running' WHERE id=?", turn["id"])
        status, detail = "failed", ""
        backup = None
        turn_excludes = self.backup_exclude_patterns()
        turn_diff = ""
        turn_verification = ""
        turn_cwd = None
        workspace_before = {}
        workspace_files_before = {}
        try:
            try:
                backup = await asyncio.to_thread(ha_worker.snapshot, turn["id"], excludes=turn_excludes)
            except Exception:
                raise ACPError("HA 설정 사전 백업 실패로 작업을 시작하지 않았습니다.") from None
            if self.cancelled:
                return
            self.announce("대화와 작업 환경을 준비하고 있습니다.")
            self.acp, cwd = await self.start_agent(turn["chat"])
            turn_cwd = cwd
            self.session, result = await self.open_session(self.acp, turn["chat"], cwd)
            settings = self.settings(turn["chat"])
            applied = await self.apply_settings(self.acp, self.session, result, settings)
            self.remember_model_name(turn["chat"], applied)
            self.save_config_cache(turn["chat"], applied)
            self.save_last_model_preference(applied, settings)
            self.full_turn = settings["mode"] == "full" and applied.get("mode", {}).get("current") == "full"
            workspace_before = self._scan_workspace_images(cwd)
            workspace_files_before = self._scan_workspace_downloads(cwd)
            self.announce("요청을 확인하고 있습니다.")
            self.native_active = True
            status, detail = await self.prompt(turn)
            if status != "cancelled" and not self.cancelled:
                visible_check, _, summary_check = parse_reply_metadata(self.raw_reply, streaming=False)
                stderr_text = self.acp.stderr_text() if self.acp else ""
                detected, v_url = detect_verification_reply(
                    visible_check, stderr_text=stderr_text, has_summary=bool(summary_check),
                )
                if detected:
                    status = "failed"
                    detail = "Google 계정 2차 확인이 필요합니다."
                    turn_verification = json.dumps({"url": safe_verification_url(v_url)}, ensure_ascii=False)
        except VerificationRequired as error:
            status = "failed"
            detail = str(error)
            turn_verification = json.dumps({"url": safe_verification_url(error.url)}, ensure_ascii=False)
        except (ACPError, OSError, TimeoutError, AttributeError, KeyError, TypeError, ValueError) as error:
            visible_check, _, summary_check = parse_reply_metadata(self.raw_reply, streaming=False)
            stderr_text = self.acp.stderr_text() if self.acp else ""
            detected, v_url = detect_verification_reply(
                visible_check, stderr_text=stderr_text, has_summary=bool(summary_check),
            )
            if detected:
                status = "failed"
                detail = "Google 계정 2차 확인이 필요합니다."
                turn_verification = json.dumps({"url": safe_verification_url(v_url)}, ensure_ascii=False)
            else:
                detail = str(error) if isinstance(error, ACPError) else "CLI 연결 또는 요청 처리에 실패했습니다."
                if isinstance(error, (ACPConnectionError, OSError, TimeoutError)):
                    status = "interrupted"
        except asyncio.CancelledError:
            status, detail = "interrupted", "앱 종료로 연결이 중단되었습니다. 적용 결과를 확인한 뒤 이어서 요청하세요."
            raise
        finally:
            self.native_active = self.full_turn = False
            try:
                if self.acp:
                    try:
                        await self.acp.close()
                    except (TimeoutError, OSError):
                        # Cleanup cannot change the outcome reported by the model.
                        detail = detail or "CLI 정리가 지연되었습니다."
            finally:
                self.acp = self.session = None
                if backup:
                    self.announce("설정 변경 여부와 검사 결과를 확인하고 있습니다.")
                    try:
                        note, failed, diff_data = await ha_worker.finish(backup, self.ha_token, excludes=turn_excludes)
                        if diff_data:
                            turn_diff = json.dumps(diff_data, ensure_ascii=False)
                    except Exception:
                        note, failed = "설정 변경 확인 실패 / 백업 보존", True
                    if failed and status == "completed":
                        status = "failed"
                    detail = " / ".join(filter(None, (detail, note)))
                if status != "completed" or self.cancelled:
                    for key, item in self.activity.items():
                        if item.get("status") in ("pending", "in_progress"):
                            self.record_activity(key, item["kind"],
                                                 status="cancelled" if self.cancelled else "interrupted")
                final_status = "cancelled" if self.cancelled else status
                if self.raw_reply:
                    visible, parsed_title, parsed_summary = parse_reply_metadata(self.raw_reply, streaming=False)
                    final_reply = self.rewrite_reply_media(turn["chat"], visible)[:MAX_REPLY]
                    self.collect_bare_reply_media(turn["chat"], final_reply)
                    final_summary = clean_agent_summary(parsed_summary)
                    final_title = (
                        clean_agent_title(parsed_title)
                        if (self.turn_needs_title and not self.title_applied and parsed_title)
                        else ""
                    )
                else:
                    final_reply = None
                    final_summary = ""
                    final_title = ""
                if turn_cwd is not None:
                    for path_str, sig in self._scan_workspace_images(turn_cwd).items():
                        if workspace_before.get(path_str) != sig:
                            self.store_turn_media_path(turn["chat"], path_str, inline=False)
                    for path_str, sig in self._scan_workspace_downloads(turn_cwd).items():
                        if workspace_files_before.get(path_str) != sig:
                            self.store_turn_file_path(turn["chat"], path_str, inline=False)
                final_media = self.serialize_turn_media()
                final_downloads = self.serialize_turn_downloads()
                with self.db:
                    if final_reply is not None:
                        self.db.execute(
                            "UPDATE turns SET reply=?, summary=?, status=?, detail=?, diff=?, verification=?, media=?, downloads=?, files='[]' WHERE id=?",
                            (final_reply, final_summary, final_status, detail, turn_diff, turn_verification, final_media, final_downloads, turn["id"]),
                        )
                    else:
                        self.db.execute(
                            "UPDATE turns SET summary=?, status=?, detail=?, diff=?, verification=?, media=?, downloads=?, files='[]' WHERE id=?",
                            (final_summary, final_status, detail, turn_diff, turn_verification, final_media, final_downloads, turn["id"]),
                        )
                    if final_title:
                        self.db.execute(
                            "UPDATE chats SET title=?, title_auto=0 WHERE id=? AND title_auto=1",
                            (final_title, turn["chat"]),
                        )
                    elif final_status == "completed" and self.turn_needs_title and not self.title_applied:
                        self.db.execute(
                            "UPDATE chats SET title_auto=0 WHERE id=? AND title_auto=1",
                            (turn["chat"],),
                        )
                    if self.should_notify_turn(final_status):
                        self.db.executemany("INSERT OR IGNORE INTO notices(turn,service,status) VALUES (?,?,?)",
                                            [(turn["id"], service, final_status)
                                             for service in self.notification_services])
                self.raw_reply = ""
                self.last_visible_reply = ""
                self.turn_media = []
                self.turn_media_by_digest = {}
                self.turn_media_by_path = {}
                self.turn_files = []
                self.turn_files_by_digest = {}
                self.turn_files_by_path = {}
                self.turn_needs_title = False
                self.title_applied = False
                self.revision += 1
                self.running = None
                self.last_turn_finished_at = asyncio.get_running_loop().time()

    async def initialize(self, agent):
        init = await agent.request("initialize", {
            "protocolVersion": 1, "clientCapabilities": {},
            "clientInfo": {"name": "home-assistant-antigravity", "version": VERSION},
        }, timeout=60)
        if type(init.get("protocolVersion")) is not int or init["protocolVersion"] != 1:
            raise ACPError("지원하지 않는 CLI 프로토콜 버전입니다.")
        agent.capabilities = init.get("agentCapabilities", {})
        return agent.capabilities

    async def account(self, logout=False):
        agent, cwd = await self.start_agent("account-check")
        try:
            caps = await self.initialize(agent)
            if logout:
                if "logout" not in caps.get("auth", {}):
                    raise ACPError("이 CLI에서는 로그아웃을 지원하지 않습니다.")
                await agent.request("logout", {})
                return {"signed_in": False}
            try:
                session = await agent.request("session/new", {"cwd": str(cwd), "mcpServers": []})
            except AuthenticationRequired:
                return {"signed_in": False, "verification_required": False}
            except VerificationRequired as error:
                return {
                    "signed_in": True,
                    "tier": "",
                    "verification_required": True,
                    "verification_url": error.url,
                }
            self.save_default_config_cache(self.default_options_from(session))
            tier = session.get("_meta", {}).get("antigravity", {}).get("tier", {})
            if "close" in caps.get("sessionCapabilities", {}) and session.get("sessionId"):
                try:
                    await agent.request("session/close", {"sessionId": session["sessionId"]}, timeout=5)
                except (ACPError, TimeoutError):
                    pass
            return {"signed_in": True, "tier": str(tier.get("name", ""))[:80], "verification_required": False}
        finally:
            await agent.close()

    @staticmethod
    def _tier_name(result):
        if not isinstance(result, dict):
            return ""
        meta = result.get("_meta")
        ag = meta.get("antigravity") if isinstance(meta, dict) else None
        tier = ag.get("tier") if isinstance(ag, dict) else None
        name = tier.get("name") if isinstance(tier, dict) else None
        return name.strip()[:80] if isinstance(name, str) else ""

    def remember_account(self, signed_in, tier=None):
        cached = load_account_cache(self)
        tier_text = tier.strip()[:80] if isinstance(tier, str) else ""
        if signed_in and not tier_text and cached and cached.get("signed_in"):
            tier_text = cached.get("tier", "")
        save_account_cache(self, {
            "signed_in": bool(signed_in),
            "tier": tier_text,
            "verification_required": False,
            "checked": datetime.now(timezone.utc).isoformat(),
        })

    async def open_session(self, agent, chat, cwd):
        caps = await self.initialize(agent)
        args = {"cwd": str(cwd), "mcpServers": self.mcp_servers}
        saved = self.read("SELECT session FROM chats WHERE id=?", chat)[0]["session"]
        if saved:
            if not caps.get("loadSession"):
                raise ACPError("이 CLI에서 저장된 세션을 다시 열 수 없습니다.")
            result = await agent.request("session/load", {**args, "sessionId": saved}, timeout=180)
            self.remember_account(True, self._tier_name(result))
            return saved, result
        result = await agent.request("session/new", args, timeout=180)
        session = result.get("sessionId")
        if not isinstance(session, str) or not session:
            raise ACPError("CLI가 유효한 세션을 반환하지 않았습니다.")
        self.write("UPDATE chats SET session=? WHERE id=?", session, chat)
        self.save_default_config_cache(self.default_options_from(result))
        self.remember_account(True, self._tier_name(result))
        return session, result

    @staticmethod
    def options(result):
        available = {}
        for option in result.get("configOptions", []):
            key = option.get("id")
            if key not in CONFIG_IDS or option.get("type") != "select":
                continue
            choices = [
                {"value": item["value"], "name": item["name"][:120]}
                for item in option.get("options", [])
                if isinstance(item.get("value"), str) and isinstance(item.get("name"), str)
                and (key != "mode" or item["value"] in APPROVAL_MODES)
            ]
            available[key] = {"current": option.get("currentValue"), "choices": choices}
        return available

    @classmethod
    def default_options_from(cls, result):
        options = cls.options(result)
        mode = options.get("mode")
        if mode and any(item["value"] == "default" for item in mode["choices"]):
            if not any(item["value"] == "full" for item in mode["choices"]):
                mode["choices"].insert(0, {"value": "full", "name": "전체 접근"})
            if mode["current"] == "default":
                mode["current"] = "full"
        return options

    async def apply_settings(self, agent, session, result, choices, *, required=None):
        options = self.options(result)
        for key in CONFIG_IDS:
            selected = choices.get(key)
            if key == "mode" and selected == "full":
                selected = "default"
            option = options.get(key, {})
            if not any(item["value"] == selected for item in option.get("choices", [])):
                if key == required:
                    raise APIError(400, "지원하지 않는 설정입니다.", "unsupported_setting")
                continue
            if option["current"] != selected:
                updated = await agent.request("session/set_config_option", {
                    "sessionId": session, "configId": key, "value": selected,
                })
                options = self.options(updated)
                if options.get(key, {}).get("current") != selected:
                    raise ACPError("CLI가 설정 변경을 확인하지 않았습니다.")
        mode = options.get("mode")
        if mode and any(item["value"] == "default" for item in mode["choices"]):
            mode["choices"].insert(0, {"value": "full", "name": "전체 접근"})
            if choices.get("mode") == "full" and mode["current"] == "default":
                mode["current"] = "full"
        return options

    @staticmethod
    def model_name_from(options):
        model = options.get("model") if isinstance(options, dict) else None
        if not isinstance(model, dict):
            return ""
        current = model.get("current")
        for item in model.get("choices", []):
            if item.get("value") == current and isinstance(item.get("name"), str):
                return item["name"].strip()[:120]
        return ""

    def _read_setting(self, key):
        rows = self.read("SELECT value FROM app_settings WHERE key=?", key)
        return rows[0]["value"] if rows else ""

    def _read_config_cache(self, key):
        raw = self._read_setting(key)
        if not raw:
            return {}
        try:
            return normalize_config_options(json.loads(raw))
        except (TypeError, ValueError):
            return {}

    @staticmethod
    def _options_with_default_mode(options):
        cleaned = normalize_config_options(options)
        if not cleaned:
            return {}
        result = dict(cleaned)
        mode = cleaned.get("mode")
        if mode:
            choices = list(mode["choices"])
            if any(item["value"] == "default" for item in choices) and not any(item["value"] == "full" for item in choices):
                choices.insert(0, {"value": "full", "name": "전체 접근"})
            current = "full" if any(item["value"] == "full" for item in choices) else mode["current"]
            result["mode"] = {"current": current, "choices": choices}
        return result

    def _read_last_model_settings(self):
        raw = self._read_setting("last_model_settings")
        if not raw:
            return {}
        try:
            data = json.loads(raw)
        except (TypeError, ValueError):
            return {}
        if not isinstance(data, dict):
            return {}
        model = data.get("model")
        if not isinstance(model, str) or not model.strip():
            return {}
        model = model[:120]
        saved = {"model": model}
        model_name = data.get("model_name")
        if isinstance(model_name, str) and model_name.strip():
            saved["model_name"] = model_name.strip()[:120]
        thought_level = data.get("thought_level")
        if isinstance(thought_level, str) and thought_level.strip():
            saved["thought_level"] = thought_level[:120]
        if is_orchestrator_model(model, saved.get("model_name", "")):
            for orch_key in ORCHESTRATOR_SETTING_KEYS:
                val = data.get(orch_key)
                if isinstance(val, str) and val.strip():
                    saved[orch_key] = val.strip()[:120]
        return saved

    def save_last_model_preference(self, options, choices=None):
        cleaned = normalize_config_options(options)
        model = cleaned.get("model")
        if not model:
            return
        model_val = model.get("current")
        if not isinstance(model_val, str) or not model_val.strip():
            return
        if not any(item["value"] == model_val for item in model["choices"]):
            return
        model_val = model_val[:120]
        model_name = self.model_name_from(cleaned)
        pref = {"model": model_val}
        if model_name:
            pref["model_name"] = model_name
        thought = cleaned.get("thought_level")
        if thought:
            thought_val = thought.get("current")
            if isinstance(thought_val, str) and thought_val.strip() and any(
                item["value"] == thought_val for item in thought["choices"]
            ):
                pref["thought_level"] = thought_val[:120]
        if is_orchestrator_model(model_val, model_name):
            orch = build_orchestrator_options(cleaned.get("model"), choices)
            if orch is not None:
                for subkey in ("planner_model", "planner_effort", "executor_model", "executor_effort"):
                    val = orch[subkey]["current"]
                    if isinstance(val, str) and val.strip():
                        pref[f"orchestrator_{subkey}"] = val.strip()[:120]
                for resolved_key in ("planner", "executor"):
                    val = orch["resolved"][resolved_key]
                    if isinstance(val, str) and val.strip():
                        pref[f"orchestrator_{resolved_key}"] = val.strip()[:120]
        opts_cache = self._options_with_default_mode(cleaned)
        encoded_pref = json.dumps(pref, ensure_ascii=False)
        encoded_cache = json.dumps(opts_cache, ensure_ascii=False) if opts_cache else ""
        pref_changed = self._read_setting("last_model_settings") != encoded_pref
        cache_changed = bool(encoded_cache) and self._read_setting("last_model_options_cache") != encoded_cache
        if not pref_changed and not cache_changed:
            return
        with self.db:
            if pref_changed:
                self.db.execute(
                    "INSERT OR REPLACE INTO app_settings(key,value) VALUES ('last_model_settings',?)",
                    (encoded_pref,),
                )
            if cache_changed:
                self.db.execute(
                    "INSERT OR REPLACE INTO app_settings(key,value) VALUES ('last_model_options_cache',?)",
                    (encoded_cache,),
                )

    def create_chat(self, title):
        chat = uuid.uuid4().hex
        title_auto = 1 if title in DEFAULT_CHAT_TITLES else 0
        pref = self._read_last_model_settings()
        settings_json = "{}"
        options_cache_json = ""
        if pref:
            seeded = {"mode": "full", "access_v2": True, **pref}
            settings_json = json.dumps(seeded, ensure_ascii=False)
            cached_opts = self._read_config_cache("last_model_options_cache")
            if cached_opts and cached_opts.get("model", {}).get("current") == pref["model"]:
                options_cache_json = json.dumps(self._options_with_default_mode(cached_opts), ensure_ascii=False)
        self.write(
            "INSERT INTO chats(id, title, title_auto, settings, options_cache) VALUES (?, ?, ?, ?, ?)",
            chat, title, title_auto, settings_json, options_cache_json,
        )
        return chat

    def default_model_name(self):
        return self._read_setting("default_model_name")

    def remember_model_name(self, chat, options):
        name = self.model_name_from(options)
        if not name:
            return
        rows = self.read("SELECT settings FROM chats WHERE id=?", chat)
        if not rows:
            return
        saved = json.loads(rows[0]["settings"])
        chat_changed = saved.get("model_name") != name
        last_changed = self._read_setting("last_model_name") != name
        if not chat_changed and not last_changed:
            return
        with self.db:
            if chat_changed:
                saved["model_name"] = name
                self.db.execute("UPDATE chats SET settings=? WHERE id=?", (json.dumps(saved), chat))
            if last_changed:
                self.db.execute(
                    "INSERT OR REPLACE INTO app_settings(key,value) VALUES ('last_model_name',?)",
                    (name,),
                )
        if chat_changed:
            self.revision += 1

    def save_default_config_cache(self, options):
        cleaned = normalize_config_options(options)
        if not cleaned:
            return
        encoded = json.dumps(cleaned, ensure_ascii=False)
        name = self.model_name_from(cleaned)
        cache_changed = self._read_setting("default_config_options_cache") != encoded
        name_changed = bool(name) and self._read_setting("default_model_name") != name
        if not cache_changed and not name_changed:
            return
        with self.db:
            if cache_changed:
                self.db.execute(
                    "INSERT OR REPLACE INTO app_settings(key,value) VALUES ('default_config_options_cache',?)",
                    (encoded,),
                )
            if name_changed:
                self.db.execute(
                    "INSERT OR REPLACE INTO app_settings(key,value) VALUES ('default_model_name',?)",
                    (name,),
                )
        self.revision += 1

    def save_config_cache(self, chat, options):
        cleaned = normalize_config_options(options)
        if not cleaned:
            return
        encoded = json.dumps(cleaned, ensure_ascii=False)
        with self.db:
            self.db.execute("UPDATE chats SET options_cache=? WHERE id=?", (encoded, chat))
            self.db.execute(
                "INSERT OR REPLACE INTO app_settings(key,value) VALUES ('config_options_cache',?)",
                (encoded,),
            )
        self.revision += 1

    def has_authoritative_config_cache(self, chat):
        rows = self.read("SELECT session, options_cache FROM chats WHERE id=?", chat)
        if not rows:
            return False
        raw = rows[0]["options_cache"]
        if raw:
            try:
                if normalize_config_options(json.loads(raw)):
                    return True
            except (TypeError, ValueError):
                pass
        if not rows[0]["session"]:
            saved = self.settings(chat)
            if not saved.get("model") and self._read_config_cache("default_config_options_cache"):
                return True
        return False

    def cached_config_options(self, chat):
        base = {}
        rows = self.read("SELECT session, options_cache FROM chats WHERE id=?", chat)
        saved = self.settings(chat)
        if rows and rows[0]["options_cache"]:
            try:
                base = normalize_config_options(json.loads(rows[0]["options_cache"]))
            except (TypeError, ValueError):
                base = {}
        if not base and rows and not rows[0]["session"] and not saved.get("model"):
            base = self._read_config_cache("default_config_options_cache")
        if not base:
            return {}
        merged = {}
        for key in CONFIG_IDS:
            option = base.get(key)
            if not option:
                continue
            current = option["current"]
            candidate = saved.get(key)
            if isinstance(candidate, str) and any(item["value"] == candidate for item in option["choices"]):
                current = candidate
            merged[key] = {"current": current, "choices": option["choices"]}
        orch = build_orchestrator_options(merged.get("model"), saved)
        if orch is not None:
            merged["orchestrator"] = {k: v for k, v in orch.items() if k != "resolved"}
        return merged

    def settings(self, chat):
        saved = json.loads(self.read("SELECT settings FROM chats WHERE id=?", chat)[0]["settings"])
        if saved.pop("access_v2", False) is not True:
            saved["mode"] = "full"
        return {"mode": "default", **saved}

    async def configure(self, chat, key, selected):
        initial_overrides = self.orchestrator_overrides(chat)
        agent, cwd = await self.start_agent(chat, orchestrator=initial_overrides)
        try:
            session, result = await self.open_session(agent, chat, cwd)
            choices = self.settings(chat)
            if key in CONFIG_IDS:
                choices[key] = selected
                if key == "model":
                    choices.pop("thought_level", None)
            elif key in ORCHESTRATOR_CONFIG_IDS:
                choices[key] = selected
            options = await self.apply_settings(
                agent, session, result, choices, required=key if key in CONFIG_IDS else None,
            )
            self.save_config_cache(chat, options)
            orch = build_orchestrator_options(options.get("model"), choices)
            if key in ORCHESTRATOR_CONFIG_IDS:
                if orch is None:
                    raise APIError(400, "지원하지 않는 설정입니다.", "unsupported_setting")
                field_key = key.removeprefix("orchestrator_")
                if not any(item["value"] == selected for item in orch[field_key]["choices"]):
                    raise APIError(400, "지원하지 않는 설정입니다.", "unsupported_setting")
            if orch is not None:
                choices["orchestrator_planner_model"] = orch["planner_model"]["current"]
                choices["orchestrator_planner_effort"] = orch["planner_effort"]["current"]
                choices["orchestrator_executor_model"] = orch["executor_model"]["current"]
                choices["orchestrator_executor_effort"] = orch["executor_effort"]["current"]
                choices["orchestrator_planner"] = orch["resolved"]["planner"]
                choices["orchestrator_executor"] = orch["resolved"]["executor"]
                options["orchestrator"] = {k: v for k, v in orch.items() if k != "resolved"}
                target_overrides = (orch["resolved"]["planner"], orch["resolved"]["executor"])
                if key and target_overrides != initial_overrides:
                    self.sync_cli_orchestrator_settings(*target_overrides)
            if key:
                confirmed = {
                    k: option["current"] for k, option in options.items()
                    if k in CONFIG_IDS and any(item["value"] == option["current"] for item in option["choices"])
                }
                if orch is not None:
                    for orch_key in ORCHESTRATOR_SETTING_KEYS:
                        val = choices.get(orch_key)
                        if isinstance(val, str) and val:
                            confirmed[orch_key] = val
                model_name = self.model_name_from(options)
                if model_name:
                    confirmed["model_name"] = model_name
                confirmed["access_v2"] = True
                self.write("UPDATE chats SET settings=? WHERE id=?", json.dumps(confirmed), chat)
                if model_name and self.default_model_name() != model_name:
                    with self.db:
                        self.db.execute(
                            "INSERT OR REPLACE INTO app_settings(key,value) VALUES ('last_model_name',?)",
                            (model_name,),
                        )
                if key in ("model", "thought_level") or key in ORCHESTRATOR_CONFIG_IDS:
                    self.save_last_model_preference(options, choices)
            else:
                self.remember_model_name(chat, options)
                if not self._read_config_cache("last_model_options_cache"):
                    pref = self._read_last_model_settings()
                    current_model = options.get("model", {}).get("current") if isinstance(options.get("model"), dict) else None
                    if pref and current_model == pref["model"]:
                        warmed = self._options_with_default_mode(options)
                        if warmed:
                            self.write(
                                "INSERT OR REPLACE INTO app_settings(key,value) VALUES ('last_model_options_cache',?)",
                                json.dumps(warmed, ensure_ascii=False),
                            )
            return options
        finally:
            await agent.close()

    async def command_result(self, command):
        process = await asyncio.create_subprocess_exec(
            *command, cwd=self.data / "agent", env=self.agent_env,
            stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL, start_new_session=os.name == "posix",
            **self.identity,
        )
        try:
            async with asyncio.timeout(20):
                try:
                    await process.stdout.readexactly(256_001)
                except asyncio.IncompleteReadError as output:
                    data = output.partial
                else:
                    raise ACPError("CLI 사용 한도 응답이 너무 큽니다.")
                result = json.loads(data)
                code = await process.wait()
                return code, result
        finally:
            await stop_process(process, process_group=os.name == "posix")

    async def prompt(self, turn):
        if self.cancelled:
            return "cancelled", ""
        content = [{"type": "text", "text": turn["prompt"] or "첨부 파일을 검토해 주세요."}]
        preamble = []
        if self.full_turn:
            preamble.append(
                "HA 작업 경로는 /config 이며 SSH 대신 직접 접근한다. /config/AGENTS.md가 있으면 준수한다. "
                "현재 대화 폴더는 임시 작업용이다. 원본에 쓰기 권한이 없으면 같은 폴더에서 안전하게 원자적 교체한다. "
                "주요 설정은 작업 전 백업되고 YAML 변경 시 종료 후 검사된다. 인증정보와 개인정보를 노출하지 않는다. "
                "사용자가 요청한 범위에서만 변경하고 재시작 및 기기 제어는 명시적으로 요청받은 경우만 수행한다."
            )
        if self.turn_needs_title:
            preamble.append(
                "최종 답변의 맨 첫 단독 줄(코드 블록 밖)에 `<!-- agy-title: 요약 제목 -->` 형식으로 "
                "대화 주제를 20자 내외로 간결하게 요약한 제목을 작성한다. 첫 요청 문장을 그대로 복사하지 말고, "
                "마크다운·따옴표·인증정보·개인정보를 포함하지 않는다."
            )
        preamble.append(
            "최종 답변의 맨 마지막 단독 줄(코드 블록 밖)에 `<!-- agy-summary: 결과 요약 -->` 형식으로 "
            "응답 또는 작업 결과를 평문 1~2문장(140자 이내, 줄바꿈·마크다운·인증정보·개인정보 제외)으로 요약해 작성한다."
        )
        content.insert(0, {"type": "text", "text": "\n".join(preamble) + "\n"})
        capabilities = self.acp.capabilities.get("promptCapabilities", {})
        for index, file in enumerate(json.loads(turn["files"])):
            if file["mime"].startswith("image/"):
                if not capabilities.get("image"):
                    raise ACPError("선택한 CLI에서 이미지 첨부를 지원하지 않습니다.")
                content.extend([{"type": "text", "text": "첨부 이미지: " + file["name"]},
                                {"type": "image", "data": file["data"], "mimeType": file["mime"]}])
            else:
                if not capabilities.get("embeddedContext"):
                    raise ACPError("선택한 CLI에서 텍스트 파일 첨부를 지원하지 않습니다.")
                content.append({"type": "resource", "resource": {
                    "uri": f"attachment:///{index}/{quote(file['name'])}",
                    "mimeType": "text/plain", "text": file["text"],
                }})
        request = asyncio.create_task(self.acp.request("session/prompt", {
            "sessionId": self.session, "prompt": content
        }, timeout=None))
        try:
            while not request.done():
                await asyncio.wait({request}, timeout=0.2)
                if self.cancelled and not request.done():
                    try:
                        await asyncio.wait_for(asyncio.shield(request), 3)
                    except (TimeoutError, ACPError, OSError):
                        pass
                    return "cancelled", ""
            reason = request.result().get("stopReason")
            if reason == "cancelled":
                return "cancelled", ""
            if reason == "end_turn":
                return "completed", ""
            return "failed", "CLI가 응답을 끝까지 생성하지 못했습니다."
        finally:
            request.cancel()
            await asyncio.gather(request, return_exceptions=True)

    async def queue(self, auxiliary):
        while True:
            # Wait for the current CLI operation before taking the next turn.
            async with auxiliary:
                pass
            turns = self.read("SELECT * FROM turns WHERE status='queued' ORDER BY id LIMIT 1")
            if turns:
                await self.run_turn(turns[0])
            else:
                self.wake.clear()
                await self.wake.wait()


def load_quota_cache(worker):
    rows = worker.read("SELECT value FROM app_settings WHERE key='quota_cache'")
    if not rows:
        return None
    try:
        data = json.loads(rows[0]["value"])
    except (TypeError, ValueError):
        return None
    if not isinstance(data, dict) or not isinstance(data.get("groups"), list):
        return None
    checked = data.get("checked")
    if checked is not None and not isinstance(checked, str):
        return None
    return {"groups": data["groups"], "checked": checked}


def save_quota_cache(worker, cache):
    with worker.db:
        if cache is None:
            worker.db.execute("DELETE FROM app_settings WHERE key='quota_cache'")
        else:
            worker.db.execute(
                "INSERT OR REPLACE INTO app_settings(key,value) VALUES ('quota_cache',?)",
                (json.dumps(cache, ensure_ascii=False),),
            )


def normalize_config_options(data):
    if not isinstance(data, dict):
        return {}
    cleaned = {}
    for key in CONFIG_IDS:
        entry = data.get(key)
        if not isinstance(entry, dict):
            continue
        raw_choices = entry.get("choices")
        if not isinstance(raw_choices, list):
            continue
        choices = [
            {"value": item["value"], "name": item["name"][:120]}
            for item in raw_choices
            if isinstance(item, dict)
            and isinstance(item.get("value"), str)
            and isinstance(item.get("name"), str)
        ]
        if not choices:
            continue
        current = entry.get("current")
        cleaned[key] = {
            "current": current if isinstance(current, str) else None,
            "choices": choices,
        }
    return cleaned


def load_account_cache(worker):
    rows = worker.read("SELECT value FROM app_settings WHERE key='account_cache'")
    if not rows:
        return None
    try:
        data = json.loads(rows[0]["value"])
    except (TypeError, ValueError):
        return None
    if not isinstance(data, dict) or not isinstance(data.get("signed_in"), bool):
        return None
    tier = data.get("tier", "")
    checked = data.get("checked")
    verification_required = data.get("verification_required", False)
    if (
        not isinstance(tier, str)
        or (checked is not None and not isinstance(checked, str))
        or not isinstance(verification_required, bool)
    ):
        return None
    return {
        "signed_in": data["signed_in"],
        "tier": tier[:80],
        "verification_required": verification_required,
        "checked": checked,
    }


def save_account_cache(worker, cache):
    with worker.db:
        if cache is None:
            worker.db.execute("DELETE FROM app_settings WHERE key='account_cache'")
        else:
            worker.db.execute(
                "INSERT OR REPLACE INTO app_settings(key,value) VALUES ('account_cache',?)",
                (json.dumps(cache, ensure_ascii=False),),
            )


def clear_config_caches(worker, *, clear_preferred_model=False):
    keys = (
        "config_options_cache",
        "default_config_options_cache",
        "last_model_options_cache",
        "default_model_name",
        "last_model_name",
    )
    if clear_preferred_model:
        keys = (*keys, "last_model_settings")
    placeholders = ",".join("?" for _ in keys)
    with worker.db:
        worker.db.execute(
            f"DELETE FROM app_settings WHERE key IN ({placeholders})",
            keys,
        )
        worker.db.execute("UPDATE chats SET options_cache='' WHERE options_cache != ''")
    worker.revision += 1


def create_app(data, command, *, ingress_ip="172.30.32.2", agent_env=None, agent_uid=None,
               login_command=None, quota_command=None, supervisor_token=None, enable_cli_updates=False,
               cli_check_interval=None, cli_initial_delay=None, external_mcp_servers=None):
    worker = Worker(data, command, agent_env, agent_uid)
    login = Login(login_command, agent_env, agent_uid, data / "agent") if login_command else None
    auxiliary = asyncio.Lock()
    quota_cache = load_quota_cache(worker)
    quota_cached_at = 0.0
    read_auxiliary = 0

    def cli_idle():
        return not (login and login.busy) and not worker.running and not worker.read(
            "SELECT 1 FROM turns WHERE status IN ('queued','running','cancelling') LIMIT 1"
        )

    def apply_cli(binary, _version):
        nonlocal quota_command, quota_cached_at
        def replace_binary(arguments):
            return tuple(str(binary) if value == "/usr/local/bin/agy" else value for value in arguments)
        worker.command = replace_binary(command)
        if login:
            login.command = replace_binary(login_command)
        if quota_command:
            quota_command = replace_binary(original_quota_command)
        quota_cached_at = 0.0
        prev_ver = worker._read_setting("config_cache_cli_version")
        if _version and prev_ver and prev_ver != _version:
            clear_config_caches(worker)
        if _version and prev_ver != _version:
            worker.write(
                "INSERT OR REPLACE INTO app_settings(key,value) VALUES ('config_cache_cli_version',?)",
                _version,
            )

    def cli_notice(message):
        worker.write("INSERT OR REPLACE INTO app_notices(id,message,delivered) VALUES ('cli-update',?,0)", message)

    original_quota_command = quota_command
    updater_kwargs = {}
    if cli_check_interval is not None:
        updater_kwargs["check_interval"] = cli_check_interval
    if cli_initial_delay is not None:
        updater_kwargs["initial_delay"] = cli_initial_delay
    updater = CLIUpdater(data, os.environ.get("AGY_VERSION", "0.0.0"), apply_cli,
                         cli_idle, auxiliary, cli_notice, **updater_kwargs) if enable_cli_updates else None

    worker.ha_token = supervisor_token
    bridge = ha_worker.Bridge(worker, lambda: cli_idle() and not auxiliary.locked())

    def ensure_idle():
        if auxiliary.locked() or (login and login.busy) or worker.read(
            "SELECT 1 FROM turns WHERE status IN ('queued','running','cancelling') LIMIT 1"
        ):
            raise APIError(409, "다른 작업이 진행 중입니다. 잠시 후 다시 시도하세요.", "busy")

    @web.middleware
    async def ingress(request, handler):
        # Only prompt uploads require the larger body allowance.
        if request.method == "POST" and not re.fullmatch(r"/api/chats/[0-9a-f]{32}/prompt", request.path):
            if request.content_length is not None and request.content_length > 1_048_576:
                raise web.HTTPRequestEntityTooLarge(max_size=1_048_576, actual_size=request.content_length)
        if request.path == "/worker/v1":
            return await bridge.handle(request)
        if request.path == "/health" and request.remote == "127.0.0.1":
            return web.Response(text="ok")
        groups = request.headers.get("X-Remote-User-Groups", "").split(",")
        user = request.headers.get("X-Remote-User-Id", "")
        if (request.remote != ingress_ip or "system-admin" not in groups
                or not re.fullmatch(r"[a-f0-9]{32}", user)):
            raise web.HTTPForbidden()
        request[HA_USER] = user
        if request.method == "POST" and (
            request.content_type != "application/json" or request.headers.get("X-Agy-UI") != "1"
            or request.headers.get("Sec-Fetch-Site") == "cross-site"
        ):
            raise web.HTTPForbidden()
        try:
            return await handler(request)
        except APIError as err:
            payload = {"error": err.message}
            if err.code:
                payload["code"] = err.code
            return web.json_response(payload, status=err.status)

    async def security_headers(request, response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        if not request.path.startswith("/assets/") and "Cache-Control" not in response.headers:
            response.headers["Cache-Control"] = "no-store"

    async def lifecycle(_app):
        if updater:
            await updater.restore()
            updater.start_monitor()
        print("HA worker", VERSION, "CLI", updater.current["version"] if updater else "bundled",
              "configuration", (ha_worker.ROOT / "configuration.yaml").is_file(), flush=True)
        if agent_uid is not None:
            probe = await asyncio.create_subprocess_exec(
                "/usr/local/bin/python", "-c",
                "import os;print('HA access probe',os.access('/config/configuration.yaml',os.R_OK),os.access('/config',os.W_OK),os.access('/config/packages',os.W_OK))",
                env=agent_env, **{**worker.identity, "extra_groups": (0,)})
            await probe.wait()
        probes = []
        if supervisor_token:
            probes.append(("HA native MCP", probe_native(worker, VERSION)))
        for name in worker.external_mcp_names:
            probes.append((f"External MCP ({name})", probe_external(worker, name, VERSION)))
        if probes:
            results = await asyncio.gather(*(coro for _, coro in probes), return_exceptions=True)
            for (label, _), result in zip(probes, results):
                if isinstance(result, Exception):
                    print(label, "probe failed", type(result).__name__, flush=True)
        queue = asyncio.create_task(worker.queue(auxiliary))
        notifications = asyncio.create_task(deliver_notices(worker, supervisor_token)) if supervisor_token else None
        yield
        if updater:
            await updater.close()
        queue.cancel()
        await asyncio.gather(queue, return_exceptions=True)
        if notifications:
            notifications.cancel()
            await asyncio.gather(notifications, return_exceptions=True)
        if login:
            await login.close()
        worker.db.close()

    async def index(_request):
        return web.FileResponse(ROOT / "web" / "index.html", headers={
            "Content-Security-Policy": (
                "default-src 'self'; object-src 'none'; base-uri 'none'; "
                "form-action 'none'; frame-ancestors 'self'"
            ),
        })

    async def cli_update(request):
        if not updater:
            raise web.HTTPNotFound()
        if request.method == "POST":
            payload = await body(request)
            if set(payload) != {"action"} or payload["action"] not in ("check", "install", "rollback"):
                raise web.HTTPBadRequest()
            if not updater.start(payload["action"]):
                raise APIError(409, "CLI 업데이트 작업이 이미 진행 중입니다.", "cli_update_busy")
            return web.json_response(updater.snapshot(), status=202)
        return web.json_response(updater.snapshot())

    async def cli_version(_request):
        snap = updater.snapshot() if updater else None
        return web.json_response({
            "app": VERSION,
            "cli": snap["current"] if snap else os.environ.get("AGY_VERSION", "unknown"),
            "cli_update_available": bool(snap and snap["available"]),
            "cli_latest": snap["latest"] if snap else None,
        })

    async def chats(_request):
        if _request.query.get("summary") == "1":
            rows = worker.read("""
                SELECT c.id, c.title,
                substr(CASE WHEN t.summary != '' THEN t.summary WHEN t.reply = '' THEN t.prompt ELSE t.reply END,1,160)
                AS preview, t.status, t.created_at
                FROM chats c LEFT JOIN turns t ON t.id = (
                    SELECT max(id) FROM turns WHERE chat=c.id
                )
                ORDER BY coalesce(t.id, 0) DESC, c.rowid DESC
            """)
            return web.json_response([dict(row) for row in rows])
        rows = worker.read("SELECT id, title FROM chats ORDER BY rowid DESC")
        return web.json_response([dict(row) for row in rows])

    async def body(request):
        try:
            payload = await request.json()
        except (ValueError, UnicodeError):
            raise web.HTTPBadRequest() from None
        if not isinstance(payload, dict):
            raise web.HTTPBadRequest()
        return payload

    def value(payload, key, limit):
        result = payload.get(key)
        if not isinstance(result, str) or not result.strip() or len(result) > limit:
            raise web.HTTPBadRequest()
        try:
            result.encode("utf-8")
        except UnicodeError:
            raise web.HTTPBadRequest() from None
        return result.strip()

    async def create(request):
        title = value(await body(request), "title", 120)
        if worker.read("SELECT COUNT(*) AS n FROM chats")[0]["n"] >= MAX_CHATS:
            raise APIError(429, f"대화는 최대 {MAX_CHATS}개까지 보관할 수 있습니다. 오래된 대화를 삭제한 뒤 다시 시도하세요.", "chat_limit")
        chat = worker.create_chat(title)
        return web.json_response({"id": chat}, status=201)

    async def chat_action(request):
        nonlocal read_auxiliary
        chat = request.match_info["chat"]
        if not worker.read("SELECT 1 FROM chats WHERE id=?", chat):
            raise web.HTTPNotFound()
        action = request.match_info["action"]
        payload = await body(request)
        if action == "rename":
            worker.write("UPDATE chats SET title=?, title_auto=0 WHERE id=?", value(payload, "title", 120), chat)
        elif action == "delete":
            if auxiliary.locked():
                raise web.HTTPConflict()
            if worker.read("SELECT 1 FROM turns WHERE chat=? AND status IN ('queued','running','cancelling')", chat):
                raise web.HTTPConflict()
            worker.write("DELETE FROM chats WHERE id=?", chat)
            worker.delete_chat_media(chat)
        elif action == "prompt":
            if (auxiliary.locked() and not read_auxiliary) or (login and login.busy):
                raise APIError(409, "다른 작업이 진행 중입니다. 잠시 후 다시 시도하세요.", "busy")
            if worker.read("SELECT 1 FROM turns WHERE chat=? AND status IN ('queued','running','cancelling')", chat):
                raise web.HTTPConflict()
            if worker.read("SELECT COUNT(*) AS n FROM turns WHERE status='queued'")[0]["n"] >= 10:
                raise APIError(429, "대기 중인 요청이 너무 많습니다. 잠시 후 다시 시도하세요.", "queue_limit")
            if worker.read("SELECT COUNT(*) AS n FROM turns WHERE chat=?", chat)[0]["n"] >= MAX_TURNS:
                raise APIError(429, "이 대화의 최대 메시지 수에 도달했습니다. 새 대화를 시작해 주세요.", "turn_limit")
            files = attachments_from(payload)
            prompt = "" if files and payload.get("prompt") == "" else value(payload, "prompt", 50_000)
            with worker.db:
                if prompt or files:
                    worker.db.execute("""UPDATE chats SET title=?, title_auto=1 WHERE id=? AND title_auto=1
                                         AND NOT EXISTS (SELECT 1 FROM turns WHERE chat=?)""",
                                      (chat_title(prompt, files), chat, chat))
                worker.db.execute("""INSERT INTO turns(chat, prompt, status, created_at, files, file_names)
                                     VALUES (?, ?, 'queued', ?, ?, ?)""",
                                  (chat, prompt, datetime.now(timezone.utc).isoformat(),
                                   json.dumps(files, ensure_ascii=False), json.dumps([file["name"] for file in files])))
            worker.revision += 1
            worker.wake.set()
        elif action == "config":
            key = payload.get("key")
            if key is not None and key not in CONFIG_IDS and key not in ORCHESTRATOR_CONFIG_IDS:
                raise web.HTTPBadRequest()
            if key in ORCHESTRATOR_CONFIG_IDS:
                raw_val = payload.get("value")
                if not isinstance(raw_val, str) or len(raw_val) > 120:
                    raise web.HTTPBadRequest()
                try:
                    raw_val.encode("utf-8")
                except UnicodeError:
                    raise web.HTTPBadRequest() from None
                selected = raw_val.strip()
            else:
                selected = value(payload, "value", 120) if key is not None else None
            if key is None:
                if not cli_idle() or auxiliary.locked():
                    return web.json_response({"options": worker.cached_config_options(chat), "deferred": True})
                if not payload.get("force") and worker.has_authoritative_config_cache(chat):
                    return web.json_response({"options": worker.cached_config_options(chat), "deferred": False})
                async with auxiliary:
                    if not cli_idle():
                        return web.json_response({"options": worker.cached_config_options(chat), "deferred": True})
                    read_auxiliary += 1
                    try:
                        options = await worker.configure(chat, None, None)
                        return web.json_response({"options": options, "deferred": False})
                    except (ACPError, OSError, TimeoutError, AttributeError, KeyError, TypeError, ValueError) as error:
                        detail = str(error) if isinstance(error, ACPError) else "CLI 설정을 불러오거나 변경하지 못했습니다."
                        cached = worker.cached_config_options(chat)
                        if cached:
                            return web.json_response({"options": cached, "deferred": False, "warning": detail})
                        return web.json_response({"error": detail}, status=502)
                    finally:
                        read_auxiliary -= 1
            ensure_idle()
            async with auxiliary:
                try:
                    options = await worker.configure(chat, key, selected)
                except (ACPError, OSError, TimeoutError, AttributeError, KeyError, TypeError, ValueError) as error:
                    detail = str(error) if isinstance(error, ACPError) else "CLI 설정을 불러오거나 변경하지 못했습니다."
                    return web.json_response({"error": detail}, status=502)
            return web.json_response({"options": options, "deferred": False})
        elif action == "cancel":
            worker.write("UPDATE turns SET status='cancelled', files='[]' WHERE chat=? AND status='queued'", chat)
            if worker.running and worker.running["chat"] == chat:
                worker.write("UPDATE turns SET status='cancelling' WHERE id=?", worker.running["id"])
                await worker.cancel()
        elif action == "restore":
            turn_id = payload.get("turn_id")
            if type(turn_id) is not int or turn_id <= 0:
                raise web.HTTPBadRequest()
            rows = worker.read("SELECT id, diff FROM turns WHERE id=? AND chat=?", turn_id, chat)
            if not rows:
                raise web.HTTPNotFound()
            raw_diff = rows[0]["diff"]
            try:
                diff_data = json.loads(raw_diff) if raw_diff else None
            except (TypeError, ValueError):
                diff_data = None
            expected_backup = f"turn-{turn_id:012d}.zip"
            if not isinstance(diff_data, dict) or diff_data.get("backup") != expected_backup:
                raise APIError(400, "복원할 변경 백업이 없습니다.", "restore_unavailable")
            ensure_idle()
            async with auxiliary:
                backup_path = ha_worker.BACKUPS / expected_backup
                if backup_path.is_symlink() or not backup_path.is_file():
                    raise APIError(404, "보관 기간이 지나 백업 파일을 찾을 수 없습니다.", "backup_missing")
                try:
                    result = await ha_worker.restore(
                        turn_id, worker.ha_token, excludes=worker.backup_exclude_patterns(),
                    )
                except FileNotFoundError:
                    raise APIError(404, "보관 기간이 지나 백업 파일을 찾을 수 없습니다.", "backup_missing") from None
                except (OSError, ValueError, zipfile.BadZipFile):
                    raise APIError(500, "백업 복원에 실패했습니다. 앱 로그를 확인하세요.", "restore_failed") from None
                diff_data["restored_at"] = result["restored_at"]
                diff_data["restore_check"] = result["check"]
                worker.write("UPDATE turns SET diff=? WHERE id=?", json.dumps(diff_data, ensure_ascii=False), turn_id)
            return web.json_response({"ok": True, **result})
        elif action == "permission":
            permission = worker.permission
            if not (permission and worker.running and worker.running["chat"] == chat):
                raise web.HTTPConflict()
            token, options, future, _ = permission
            option_id = payload.get("option")
            if future.done() or payload.get("token") != token or not any(
                option["id"] == option_id for option in options
            ):
                raise web.HTTPConflict()
            future.set_result(option_id)
        else:
            raise web.HTTPNotFound()
        return web.json_response({"ok": True})

    async def auth(request):
        nonlocal quota_cache, quota_cached_at, read_auxiliary
        if not login:
            raise web.HTTPNotFound()
        action = request.match_info["action"]
        payload = await body(request)
        if action == "start":
            ensure_idle()
            quota_cache = None
            quota_cached_at = 0.0
            save_quota_cache(worker, None)
            save_account_cache(worker, None)
            clear_config_caches(worker, clear_preferred_model=True)
            return web.json_response({"token": login.start(request[HA_USER])})
        if action == "account":
            if not cli_idle() or auxiliary.locked():
                cached = load_account_cache(worker)
                if cached is not None:
                    return web.json_response({**cached, "deferred": True})
                return web.json_response({"signed_in": None, "tier": "", "checked": None, "deferred": True})
            async with auxiliary:
                if not cli_idle():
                    cached = load_account_cache(worker)
                    if cached is not None:
                        return web.json_response({**cached, "deferred": True})
                    return web.json_response({"signed_in": None, "tier": "", "checked": None, "deferred": True})
                read_auxiliary += 1
                try:
                    account = await worker.account(logout=False)
                    verification_required = bool(account.get("verification_required"))
                    saved = {
                        "signed_in": bool(account.get("signed_in")),
                        "tier": str(account.get("tier", ""))[:80],
                        "verification_required": verification_required,
                        "checked": datetime.now(timezone.utc).isoformat(),
                    }
                    save_account_cache(worker, saved)
                    response_payload = {**saved, "deferred": False}
                    if verification_required:
                        response_payload["verification_url"] = safe_verification_url(account.get("verification_url"))
                    return web.json_response(response_payload)
                except (ACPError, OSError, TimeoutError, AttributeError, TypeError, ValueError) as error:
                    detail = str(error) if isinstance(error, ACPError) else "Google 계정 상태를 확인하지 못했습니다."
                    cached = load_account_cache(worker)
                    if cached is not None:
                        return web.json_response({**cached, "deferred": False, "warning": detail})
                    return web.json_response({"error": detail}, status=502)
                finally:
                    read_auxiliary -= 1
        if action == "logout":
            ensure_idle()
            async with auxiliary:
                try:
                    await worker.account(logout=True)
                except (ACPError, OSError, TimeoutError, AttributeError, TypeError, ValueError) as error:
                    detail = str(error) if isinstance(error, ACPError) else "Google 계정 상태를 확인하지 못했습니다."
                    return web.json_response({"error": detail}, status=502)
                quota_cache = None
                quota_cached_at = 0.0
                save_quota_cache(worker, None)
                clear_config_caches(worker, clear_preferred_model=True)
                saved = {
                    "signed_in": False,
                    "tier": "",
                    "verification_required": False,
                    "checked": datetime.now(timezone.utc).isoformat(),
                }
                save_account_cache(worker, saved)
            return web.json_response({**saved, "deferred": False})
        token = payload.get("token")
        if not login.matches(request[HA_USER], token):
            raise web.HTTPNotFound()
        if action == "code":
            if not login.submit(payload.get("code")):
                raise web.HTTPBadRequest()
        elif action == "cancel":
            await login.close()
        elif action != "status":
            raise web.HTTPNotFound()
        return web.json_response(
            {"status": login.status, "url": login.url, "verification_url": login.verification_url},
            headers={"Cache-Control": "no-store"},
        )

    async def usage(request):
        nonlocal quota_cache, quota_cached_at, read_auxiliary
        if not quota_command:
            raise web.HTTPNotFound()
        payload = await body(request)
        force = payload.get("force") is True
        clock = asyncio.get_running_loop().time
        now = clock()
        stale = (
            quota_cache is None
            or quota_cached_at <= 0
            or now - quota_cached_at >= 30
            or worker.last_turn_finished_at > quota_cached_at
            or (force and now - quota_cached_at >= 5)
        )
        if not stale:
            return web.json_response({**quota_cache, "deferred": False})
        if not cli_idle() or auxiliary.locked():
            if quota_cache is not None:
                return web.json_response({**quota_cache, "deferred": True})
            return web.json_response({"groups": [], "checked": None, "deferred": True})
        async with auxiliary:
            if not cli_idle():
                if quota_cache is not None:
                    return web.json_response({**quota_cache, "deferred": True})
                return web.json_response({"groups": [], "checked": None, "deferred": True})
            read_auxiliary += 1
            try:
                code, data = await worker.command_result(quota_command)
                groups = quota_groups(data)
                if code != 0:
                    raise ACPError("CLI에서 사용 한도를 확인하지 못했습니다.")
                quota_cache = {"groups": groups, "checked": datetime.now(timezone.utc).isoformat()}
                save_quota_cache(worker, quota_cache)
                quota_cached_at = clock()
                return web.json_response({**quota_cache, "deferred": False})
            except (ACPError, OSError, TimeoutError, AttributeError, TypeError, ValueError) as error:
                detail = str(error) if isinstance(error, ACPError) else "CLI 사용 한도를 새로고침하지 못했습니다."
                if quota_cache is not None:
                    return web.json_response({**quota_cache, "deferred": False, "warning": detail})
                return web.json_response({"error": detail}, status=502)
            finally:
                read_auxiliary -= 1

    async def instructions(request):
        if request.method == "POST":
            payload = await body(request)
            rules = DEFAULT_INSTRUCTIONS if payload.get("reset") is True else value(payload, "text", 8000)
            worker.write("INSERT OR REPLACE INTO app_settings(key,value) VALUES ('instructions',?)", rules + "\n")
        return web.json_response({"text": worker.instructions()})

    async def backup_excludes(request):
        if request.method == "POST":
            payload = await body(request)
            keys = set(payload)
            if keys == {"reset"} and payload["reset"] is True:
                return web.json_response(worker.reset_backup_excludes())
            if keys == {"add"} and isinstance(payload["add"], str):
                return web.json_response(worker.add_backup_exclude(payload["add"].strip()))
            if keys == {"text"} and isinstance(payload["text"], str):
                return web.json_response(worker.set_backup_excludes(payload["text"]))
            raise web.HTTPBadRequest()
        return web.json_response({
            "text": worker.backup_excludes(),
            "patterns": [raw for raw, _, _ in worker.backup_exclude_patterns()],
        })

    async def notifications(request):
        if request.method == "POST":
            payload = await body(request)
            mode = payload.get("mode")
            if set(payload) != {"mode"} or mode not in NOTIFICATION_MODES:
                raise web.HTTPBadRequest()
            worker.write("INSERT OR REPLACE INTO app_settings(key,value) VALUES ('task_notifications',?)", mode)
        return web.json_response({"mode": worker.notification_mode()})

    generation = secrets.token_hex(8)

    async def chat_state(request):
        chat = request.match_info["chat"]
        if not worker.read("SELECT 1 FROM chats WHERE id=?", chat):
            raise web.HTTPNotFound()
        cursor = f"{generation}-{worker.revision}"
        if request.query.get("cursor") == cursor:
            return web.Response(status=204)
        return web.json_response({"cursor": cursor, "state": worker.snapshot(chat)})

    async def chat_media(request):
        chat = request.match_info["chat"]
        name = request.match_info["name"]
        if not worker.read("SELECT 1 FROM chats WHERE id=?", chat):
            raise web.HTTPNotFound()
        loaded = worker.media_file(chat, name)
        if loaded is None:
            raise web.HTTPNotFound()
        data, mime = loaded
        return web.Response(
            body=data,
            content_type=mime,
            headers={
                "Cache-Control": "private, max-age=86400, immutable",
                "Content-Disposition": f'inline; filename="{name}"',
            },
        )

    async def chat_download(request):
        chat = request.match_info["chat"]
        name = request.match_info["name"]
        if not worker.read("SELECT 1 FROM chats WHERE id=?", chat):
            raise web.HTTPNotFound()
        loaded = worker.download_file(chat, name)
        if loaded is None:
            raise web.HTTPNotFound()
        data, original_name = loaded
        return web.Response(
            body=data,
            content_type="application/octet-stream",
            headers={
                "Cache-Control": "private, max-age=86400, immutable",
                "Content-Disposition": _content_disposition_attachment(original_name),
                "Content-Security-Policy": "sandbox",
            },
        )

    app = web.Application(middlewares=[ingress], client_max_size=MAX_UPLOAD_BODY)
    ext_servers = load_external_mcp_servers() if external_mcp_servers is None else list(external_mcp_servers)
    if supervisor_token:
        worker.notification_services = ["persistent_notification.create"]
        worker.mcp_servers.append({
            "name": "ha-native", "command": "/usr/local/bin/python",
            "args": ["/opt/antigravity/connections.py", "native-mcp"], "env": [],
        })
    for srv in ext_servers:
        worker.mcp_servers.append({
            "name": srv["name"], "command": "/usr/local/bin/python",
            "args": ["/opt/antigravity/connections.py", "external-mcp", srv["name"]], "env": [],
        })
        worker.external_mcp_names.append(srv["name"])
    if supervisor_token or ext_servers:
        app.cleanup_ctx.append(native_broker(supervisor_token, worker, ext_servers))
    app.cleanup_ctx.append(lifecycle)
    app.on_startup.append(bridge.start)
    app.on_response_prepare.append(security_headers)
    app.router.add_get("/", index)
    app.router.add_static("/assets", ROOT / "web" / "assets")
    app.router.add_get("/api/chats", chats)
    app.router.add_post("/api/chats", create)
    app.router.add_get("/api/chats/{chat}/state", chat_state)
    app.router.add_get("/api/chats/{chat}/media/{name}", chat_media)
    app.router.add_get("/api/chats/{chat}/files/{name}", chat_download)
    app.router.add_post("/api/chats/{chat}/{action}", chat_action)
    app.router.add_post("/api/auth/{action}", auth)
    app.router.add_post("/api/usage", usage)
    app.router.add_get("/api/instructions", instructions)
    app.router.add_post("/api/instructions", instructions)
    app.router.add_get("/api/backup-excludes", backup_excludes)
    app.router.add_post("/api/backup-excludes", backup_excludes)
    app.router.add_get("/api/notifications", notifications)
    app.router.add_post("/api/notifications", notifications)
    app.router.add_get("/api/version", cli_version)
    app.router.add_get("/api/cli-update", cli_update)
    app.router.add_post("/api/cli-update", cli_update)
    return app


if __name__ == "__main__":
    import logging

    logging.getLogger("connections").setLevel(logging.INFO)
    logging.getLogger("connections").addHandler(logging.StreamHandler())
    data = Path("/data")
    home = str(data / "agent")
    env = {"PATH": "/usr/local/bin:/usr/bin:/bin", "HOME": home, "LANG": "C.UTF-8"}
    launcher = ("/usr/bin/setpriv", "--no-new-privs", "/usr/local/bin/agy")
    command = (*launcher, "acp", "--disable-telemetry",
               "--gemini-dir", str(Path(home) / ".gemini"))
    web.run_app(create_app(data, (*command, "--sandbox"), agent_env=env, agent_uid=10001,
                           login_command=(*command, "--login"),
                           supervisor_token=os.environ.get("SUPERVISOR_TOKEN"),
                           enable_cli_updates=True,
                           quota_command=(*launcher, "--sandbox", "-p", "/usage", "--output-format",
                                          "json", "--print-timeout", "12s")),
                port=9124, access_log=None)
