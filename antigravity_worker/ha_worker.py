"""Local HA task bridge, pre-turn configuration snapshots and checks."""
import asyncio
from datetime import datetime, timezone
import difflib
import fnmatch
import hashlib
import json
import os
from pathlib import Path
import posixpath
import re
import secrets
import sys
import tempfile
import threading
import uuid
import zipfile

from connections import chat_title
from aiohttp import ClientSession, ClientTimeout, web

ROOT = Path("/config")
BACKUPS = Path("/data/app/ha-backups")
SKIP = {".git", "__pycache__", "deps", "node_modules", ".venv",
        "backups", "tts", "media", "www", "logs"}
TRACKED_SUFFIXES = {".yaml", ".yml", ".json", ".py"}
SECRET_NAMES = {"secrets.yaml", "secrets.yml"}
MAX_FILE_BYTES = 32 * 1024 * 1024
MAX_DIFF_FILES = 30
MAX_FILE_DIFF_CHARS = 16_000
MAX_TOTAL_DIFF_CHARS = 120_000
O_NOFOLLOW = getattr(os, "O_NOFOLLOW", 0)
MAX_EXCLUDE_TEXT_CHARS = 8000
MAX_EXCLUDE_PATTERNS = 200
MAX_EXCLUDE_PATTERN_LEN = 240
DEFAULT_BACKUP_EXCLUDES = (
    "# 백업·변경 내역에서 제외할 /config 상대 경로 패턴 (# 주석, *, **, 폴더/ 지원)\n"
    "**/states_cache*.json\n"
    "**/*_cache.json\n"
    "**/*_cache_*.json\n"
    "zigbee2mqtt/state.json\n"
    "zigbee2mqtt/coordinator_backup.json\n"
)


def escape_exclude_literal(relpath):
    return "".join(f"[{ch}]" if ch in "*?[]" else ch for ch in relpath)


def format_exact_exclude_pattern(relpath):
    escaped = escape_exclude_literal(relpath)
    return escaped if "/" in escaped else "/" + escaped


def _compile_exclude_pattern(raw_line):
    line = raw_line.strip()
    if len(line) > MAX_EXCLUDE_PATTERN_LEN:
        raise ValueError("Exclude pattern exceeds length limit")
    if "\\" in line or any(ord(ch) < 32 or ord(ch) == 127 for ch in line):
        raise ValueError("Exclude pattern contains disallowed characters")
    is_dir = line.endswith("/")
    anchored_leading = line.startswith("/")
    trimmed = line.strip("/")
    if not trimmed:
        raise ValueError("Empty exclude pattern")
    raw_parts = trimmed.split("/")
    if any(part in ("", ".", "..") for part in raw_parts):
        raise ValueError("Exclude pattern contains invalid path segment")
    parts = []
    for part in raw_parts:
        if part == "**" and parts and parts[-1] == "**":
            continue
        parts.append(part)
    if all(part in ("*", "**") for part in parts):
        raise ValueError("Wildcard-all exclude pattern is not allowed")
    has_internal_slash = len(raw_parts) > 1
    if is_dir:
        dir_parts = ("**", *parts) if (not anchored_leading and not has_internal_slash and parts[0] != "**") else tuple(parts)
        file_parts = (*dir_parts, "**", "*")
        return (line, file_parts, dir_parts)
    file_parts = ("**", *parts) if (not anchored_leading and not has_internal_slash) else tuple(parts)
    return (line, file_parts, None)


def parse_exclude_patterns(text):
    if not isinstance(text, str) or len(text) > MAX_EXCLUDE_TEXT_CHARS:
        raise ValueError("Exclude rules exceed length limit")
    compiled = []
    for raw_line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        stripped = raw_line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        compiled.append(_compile_exclude_pattern(stripped))
        if len(compiled) > MAX_EXCLUDE_PATTERNS:
            raise ValueError("Exclude rules exceed pattern limit")
    return tuple(compiled)


DEFAULT_EXCLUDE_PATTERNS = parse_exclude_patterns(DEFAULT_BACKUP_EXCLUDES)


def _resolve_excludes(excludes):
    if excludes is None:
        return DEFAULT_EXCLUDE_PATTERNS
    if isinstance(excludes, str):
        return parse_exclude_patterns(excludes)
    resolved = []
    for item in excludes:
        if isinstance(item, str):
            stripped = item.strip()
            if stripped and not stripped.startswith("#"):
                resolved.append(_compile_exclude_pattern(stripped))
        else:
            resolved.append(item)
    return tuple(resolved)


def _match_segments(path_parts, pat_parts):
    n = len(path_parts)
    m = len(pat_parts)
    dp = [False] * (n + 1)
    dp[0] = True
    for p in pat_parts:
        if p == "**":
            for j in range(1, n + 1):
                dp[j] = dp[j] or dp[j - 1]
        else:
            new_dp = [False] * (n + 1)
            for j in range(1, n + 1):
                if dp[j - 1] and fnmatch.fnmatchcase(path_parts[j - 1], p):
                    new_dp[j] = True
            dp = new_dp
    return dp[n]


def is_excluded_relpath(key, excludes=None):
    if not isinstance(key, str) or not key:
        return False
    patterns = _resolve_excludes(excludes)
    if not patterns:
        return False
    path_parts = tuple(key.split("/"))
    return any(_match_segments(path_parts, file_parts) for _, file_parts, _ in patterns)


def is_excluded_dir(rel_dir, excludes=None):
    if not isinstance(rel_dir, str) or not rel_dir:
        return False
    patterns = _resolve_excludes(excludes)
    if not patterns:
        return False
    dir_seg_parts = tuple(rel_dir.split("/"))
    return any(
        dir_parts is not None and _match_segments(dir_seg_parts, dir_parts)
        for _, _, dir_parts in patterns
    )


def is_tracked_relpath(key):
    if not isinstance(key, str) or not key or "\\" in key or key.startswith("/"):
        return False
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in key):
        return False
    if key != posixpath.normpath(key):
        return False
    parts = key.split("/")
    if any(not part or part in (".", "..") or part in SKIP for part in parts):
        return False
    if parts[0] == ".storage":
        return len(parts) == 2 and (parts[1] == "lovelace" or parts[1].startswith("lovelace."))
    if any(part.startswith(".") for part in parts):
        return False
    name = parts[-1]
    if name.lower() in SECRET_NAMES:
        return False
    return Path(name).suffix.lower() in TRACKED_SUFFIXES


def _check_no_symlinks(root, relpath):
    if root.is_symlink():
        raise OSError("Configuration root must not be a symlink")
    current = root
    for part in relpath.split("/"):
        current = current / part
        if current.is_symlink():
            raise OSError("Refusing to traverse symlink in configuration path")
    return current


def _safe_read_file(path):
    if path.is_symlink() or not path.is_file():
        raise OSError("Configuration path is not a regular file")
    if path.stat().st_size > MAX_FILE_BYTES:
        raise OSError("Configuration file too large for backup")
    with os.fdopen(os.open(path, os.O_RDONLY | O_NOFOLLOW), "rb") as file:
        return file.read()


def _atomic_write_file(target, data):
    parent = target.parent
    parent.mkdir(parents=True, exist_ok=True)
    mode = 0o644
    uid = gid = None
    if target.exists():
        if target.is_symlink() or not target.is_file():
            raise OSError("Restore target is not a regular file")
        stat = target.stat()
        mode = stat.st_mode & 0o777
        if os.name == "posix":
            uid, gid = stat.st_uid, stat.st_gid
    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(dir=parent, delete=False) as tmp:
            tmp_path = Path(tmp.name)
            tmp.write(data)
            tmp.flush()
            os.fsync(tmp.fileno())
        os.chmod(tmp_path, mode)
        if uid is not None and gid is not None and hasattr(os, "chown"):
            try:
                os.chown(tmp_path, uid, gid)
            except OSError:
                pass
        os.replace(tmp_path, target)
        tmp_path = None
    finally:
        if tmp_path is not None:
            tmp_path.unlink(missing_ok=True)


def inventory(archive=None, *, excludes=None):
    result = {}
    if not (ROOT / "configuration.yaml").is_file():
        raise OSError("HA configuration mount missing")
    patterns = _resolve_excludes(excludes)
    def fail(error):
        raise error
    for folder, dirs, files in os.walk(ROOT, onerror=fail):
        base = Path(folder)
        rel_base = "" if base == ROOT else base.relative_to(ROOT).as_posix()
        dirs[:] = [
            d for d in dirs
            if d not in SKIP
            and (not d.startswith(".") or (base == ROOT and d == ".storage"))
            and not (base / d).is_symlink()
            and (
                (base == ROOT and d == ".storage")
                or not is_excluded_dir(f"{rel_base}/{d}" if rel_base else d, patterns)
            )
        ]
        if base == ROOT / ".storage":
            dirs.clear()
        for name in files:
            path = base / name
            if base == ROOT / ".storage":
                if name != "lovelace" and not name.startswith("lovelace."):
                    continue
            elif path.suffix.lower() not in TRACKED_SUFFIXES:
                continue
            if name.lower() in SECRET_NAMES or name.startswith(".") or path.is_symlink() or not path.is_file():
                continue
            key = path.relative_to(ROOT).as_posix()
            if is_excluded_relpath(key, patterns):
                continue
            data = _safe_read_file(path)
            result[key] = hashlib.sha256(data).digest()
            if archive is not None:
                archive.writestr(key, data)
    return result


def snapshot(turn, *, excludes=None):
    BACKUPS.mkdir(mode=0o700, exist_ok=True)
    target = BACKUPS / f"turn-{turn:012d}.zip"
    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(dir=BACKUPS, delete=False) as tmp:
            tmp_path = Path(tmp.name)
            with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, compresslevel=2) as archive:
                before = inventory(archive, excludes=excludes)
            tmp.flush()
            os.fsync(tmp.fileno())
        os.replace(tmp_path, target)
        tmp_path = None
    finally:
        if tmp_path is not None:
            tmp_path.unlink(missing_ok=True)
    return before, target


def build_diff(backup_path, before, after, changed):
    files = []
    total_chars = 0
    truncated_any = len(changed) > MAX_DIFF_FILES
    with zipfile.ZipFile(backup_path, "r") as archive:
        archive_names = set(archive.namelist())
        for key in sorted(changed)[:MAX_DIFF_FILES]:
            if not is_tracked_relpath(key):
                continue
            in_before = key in before
            in_after = key in after
            status = "added" if not in_before else ("deleted" if not in_after else "modified")
            old_bytes = b""
            new_bytes = b""
            try:
                if in_before and key in archive_names:
                    info = archive.getinfo(key)
                    if info.file_size <= MAX_FILE_BYTES:
                        old_bytes = archive.read(key)
                if in_after:
                    target = _check_no_symlinks(ROOT, key)
                    new_bytes = _safe_read_file(target)
            except (OSError, KeyError, zipfile.BadZipFile):
                files.append({
                    "path": key,
                    "status": status,
                    "added": 0,
                    "removed": 0,
                    "binary": False,
                    "truncated": True,
                    "diff": "",
                })
                truncated_any = True
                continue
            if b"\x00" in old_bytes or b"\x00" in new_bytes:
                files.append({
                    "path": key,
                    "status": status,
                    "added": 0,
                    "removed": 0,
                    "binary": True,
                    "truncated": False,
                    "diff": "",
                })
                continue
            old_lines = old_bytes.decode("utf-8", errors="replace").splitlines()
            new_lines = new_bytes.decode("utf-8", errors="replace").splitlines()
            raw_lines = list(difflib.unified_diff(
                old_lines, new_lines, fromfile=f"a/{key}", tofile=f"b/{key}", n=3, lineterm="",
            ))
            body_lines = raw_lines[2:] if len(raw_lines) >= 2 else raw_lines
            added = sum(1 for line in body_lines if line.startswith("+"))
            removed = sum(1 for line in body_lines if line.startswith("-"))
            remaining = MAX_TOTAL_DIFF_CHARS - total_chars
            file_truncated = False
            if remaining <= 0:
                diff_text = ""
                file_truncated = bool(body_lines)
            else:
                limit = min(MAX_FILE_DIFF_CHARS, remaining)
                out_lines = []
                used = 0
                for line in body_lines:
                    step = len(line) + (1 if out_lines else 0)
                    if used + step > limit:
                        file_truncated = True
                        break
                    out_lines.append(line)
                    used += step
                diff_text = "\n".join(out_lines)
                total_chars += len(diff_text)
            if file_truncated:
                truncated_any = True
            files.append({
                "path": key,
                "status": status,
                "added": added,
                "removed": removed,
                "binary": False,
                "truncated": file_truncated,
                "diff": diff_text,
            })
    return {
        "backup": backup_path.name,
        "total": len(changed),
        "truncated": truncated_any,
        "files": files,
    }


async def check_ha_config(token):
    if not token:
        return "unavailable"
    try:
        async with ClientSession(timeout=ClientTimeout(total=90), trust_env=False) as client:
            async with client.post("http://supervisor/core/api/config/core/check_config",
                                   headers={"Authorization": f"Bearer {token}"},
                                   json={}, allow_redirects=False) as reply:
                if reply.status == 200:
                    result = (await reply.json()).get("result")
                    if result in ("valid", "invalid"):
                        return result
    except Exception:
        pass
    return "unavailable"


def _write_safety_snapshot(*, excludes=None):
    BACKUPS.mkdir(mode=0o700, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    target = BACKUPS / f"restore-{stamp}.zip"
    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(dir=BACKUPS, delete=False) as tmp:
            tmp_path = Path(tmp.name)
            with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, compresslevel=2) as archive:
                current = inventory(archive, excludes=excludes)
            tmp.flush()
            os.fsync(tmp.fileno())
        os.replace(tmp_path, target)
        tmp_path = None
    finally:
        if tmp_path is not None:
            tmp_path.unlink(missing_ok=True)
    for old in sorted(BACKUPS.glob("restore-*.zip"))[:-10]:
        old.unlink(missing_ok=True)
    return current, target


def restore_backup(turn_id, *, excludes=None):
    if type(turn_id) is not int or turn_id <= 0:
        raise ValueError("Invalid turn id")
    backup_path = BACKUPS / f"turn-{turn_id:012d}.zip"
    if backup_path.is_symlink() or not backup_path.is_file():
        raise FileNotFoundError("Backup archive not found")
    patterns = _resolve_excludes(excludes)
    # Validate every archive entry before mutating /config.
    archive_files = {}
    with zipfile.ZipFile(backup_path, "r") as archive:
        for info in archive.infolist():
            if info.is_dir():
                continue
            key = info.filename
            if not is_tracked_relpath(key):
                raise ValueError("Backup contains disallowed path")
            if info.file_size > MAX_FILE_BYTES:
                raise ValueError("Backup entry exceeds size limit")
            if is_excluded_relpath(key, patterns):
                continue
            archive_files[key] = archive.read(key)
    current, safety_path = _write_safety_snapshot(excludes=patterns)
    restored = 0
    removed = 0
    yaml_touched = False
    for key, data in sorted(archive_files.items()):
        digest = hashlib.sha256(data).digest()
        if current.get(key) == digest:
            continue
        target = _check_no_symlinks(ROOT, key)
        _atomic_write_file(target, data)
        restored += 1
        if key.lower().endswith((".yaml", ".yml")):
            yaml_touched = True
    for key in sorted(current.keys() - archive_files.keys()):
        if not is_tracked_relpath(key) or is_excluded_relpath(key, patterns):
            continue
        target = _check_no_symlinks(ROOT, key)
        if target.is_file() and not target.is_symlink():
            target.unlink()
            removed += 1
            if key.lower().endswith((".yaml", ".yml")):
                yaml_touched = True
    return {
        "backup": backup_path.name,
        "safety_backup": safety_path.name,
        "restored": restored,
        "removed": removed,
        "yaml_touched": yaml_touched,
        "restored_at": datetime.now(timezone.utc).isoformat(),
    }


async def restore(turn_id, token, *, excludes=None):
    result = await asyncio.to_thread(restore_backup, turn_id, excludes=excludes)
    yaml_touched = result.pop("yaml_touched", False)
    result["check"] = await check_ha_config(token) if yaml_touched else "skipped"
    return result


async def finish(snapshot_data, token, *, excludes=None):
    before, path = snapshot_data
    after = await asyncio.to_thread(inventory, excludes=excludes)
    changed = sorted(k for k in before.keys() | after.keys() if before.get(k) != after.get(k))
    if not changed:
        path.unlink(missing_ok=True)
        return "", False, None
    diff_data = await asyncio.to_thread(build_diff, path, before, after, changed)
    for old in sorted(BACKUPS.glob("turn-*.zip"))[:-20]:
        old.unlink(missing_ok=True)
    note = f"변경 {len(changed)}개 / 백업 {path.name}"
    if not any(k.lower().endswith((".yaml", ".yml")) for k in changed):
        return note, False, diff_data
    result = await check_ha_config(token)
    verdict = {"valid": "통과", "invalid": "실패"}.get(result, "확인 불가")
    return note + " / HA 설정 검사 " + verdict, result != "valid", diff_data


class Bridge:
    def __init__(self, worker, idle):
        self.worker = worker
        self.idle = idle
        self.token = None

    def receive(self):
        for line in sys.stdin:
            try:
                data = json.loads(line)
                if (isinstance(data, dict) and data.get("command") == "set_api_token"
                        and isinstance(data.get("token"), str)
                        and re.fullmatch("[a-f0-9]{64}", data["token"])):
                    self.token = data["token"]
            except ValueError:
                continue

    async def start(self, app):
        threading.Thread(target=self.receive, daemon=True).start()

    async def handle(self, request):
        auth = request.headers.get("Authorization", "")
        if not self.token or not auth.isascii() or not secrets.compare_digest(auth, "Bearer " + self.token):
            raise web.HTTPUnauthorized()
        w = self.worker
        if request.method == "GET":
            rows = w.read("SELECT id,status FROM turns ORDER BY id DESC LIMIT 1")
            return web.json_response({"active": w.running["id"] if w.running else 0,
                "queued": w.read("SELECT count(*) AS n FROM turns WHERE status='queued'")[0]["n"],
                "last": dict(rows[0]) if rows else None, "waiting": bool(w.permission)})
        data = await request.json()
        if not isinstance(data, dict):
            raise web.HTTPBadRequest()
        if data.get("action") == "start":
            prompt = data.get("prompt")
            if not isinstance(prompt, str) or not 0 < len(prompt.strip()) <= 50000:
                raise web.HTTPBadRequest()
            if not self.idle() or w.read("SELECT count(*) AS n FROM chats")[0]["n"] >= 100:
                raise web.HTTPConflict()
            chat = uuid.uuid4().hex
            with w.db:
                w.db.execute("INSERT INTO chats(id,title,title_auto) VALUES (?,?,1)", (chat, chat_title(prompt)))
                cursor = w.db.execute("INSERT INTO turns(chat,prompt,status,files,file_names,created_at) VALUES (?,?,'queued','[]','[]',strftime('%Y-%m-%dT%H:%M:%SZ','now'))", (chat, prompt))
            w.revision += 1
            w.wake.set()
            return web.json_response({"task_id": cursor.lastrowid, "chat": chat})
        if data.get("action") == "cancel" and type(data.get("task_id")) is int:
            task = data["task_id"]
            if w.running and w.running["id"] == task:
                await w.cancel()
            elif not w.write("UPDATE turns SET status='cancelled',files='[]' WHERE id=? AND status='queued'", task).rowcount:
                raise web.HTTPConflict()
            return web.json_response({"task_id": task})
        raise web.HTTPBadRequest()
