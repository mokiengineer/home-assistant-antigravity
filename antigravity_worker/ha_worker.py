"""Local HA task bridge, pre-turn configuration snapshots and checks."""
import asyncio
import hashlib
import json
import os
from pathlib import Path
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


def inventory(archive=None):
    result = {}
    if not (ROOT / "configuration.yaml").is_file():
        raise OSError("HA configuration mount missing")
    def fail(error):
        raise error
    for folder, dirs, files in os.walk(ROOT, onerror=fail):
        base = Path(folder)
        dirs[:] = [d for d in dirs if d not in SKIP and (not d.startswith(".") or
                   (base == ROOT and d == ".storage")) and not (base / d).is_symlink()]
        if base == ROOT / ".storage":
            dirs.clear()
        for name in files:
            path = base / name
            if base == ROOT / ".storage":
                if name != "lovelace" and not name.startswith("lovelace."):
                    continue
            elif path.suffix.lower() not in {".yaml", ".yml", ".json", ".py"}:
                continue
            if name.lower() in {"secrets.yaml", "secrets.yml"} or name.startswith(".") or path.is_symlink() or not path.is_file():
                continue
            key = path.relative_to(ROOT).as_posix()
            if path.stat().st_size > 32 * 1024 * 1024:
                raise OSError("Configuration file too large for backup")
            with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW), "rb") as file:
                data = file.read()
            result[key] = hashlib.sha256(data).digest()
            if archive is not None:
                archive.writestr(key, data)
    return result


def snapshot(turn):
    BACKUPS.mkdir(mode=0o700, exist_ok=True)
    target = BACKUPS / f"turn-{turn:012d}.zip"
    with tempfile.NamedTemporaryFile(dir=BACKUPS, delete=False) as tmp:
        try:
            with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, compresslevel=2) as archive:
                before = inventory(archive)
            tmp.flush()
            os.fsync(tmp.fileno())
            os.replace(tmp.name, target)
        finally:
            Path(tmp.name).unlink(missing_ok=True)
    return before, target


async def finish(snapshot_data, token):
    before, path = snapshot_data
    after = await asyncio.to_thread(inventory)
    changed = [k for k in before.keys() | after.keys() if before.get(k) != after.get(k)]
    if not changed:
        path.unlink(missing_ok=True)
        return "", False
    for old in sorted(BACKUPS.glob("turn-*.zip"))[:-20]:
        old.unlink(missing_ok=True)
    note = f"변경 {len(changed)}개 / 백업 {path.name}"
    if not any(k.lower().endswith((".yaml", ".yml")) for k in changed):
        return note, False
    result = "unavailable"
    try:
        async with ClientSession(timeout=ClientTimeout(total=90), trust_env=False) as client:
            async with client.post("http://supervisor/core/api/config/core/check_config",
                                   headers={"Authorization": f"Bearer {token}"},
                                   json={}, allow_redirects=False) as reply:
                if reply.status == 200:
                    result = (await reply.json()).get("result")
    except Exception:
        pass
    verdict = {"valid": "통과", "invalid": "실패"}.get(result, "확인 불가")
    return note + " / HA 설정 검사 " + verdict, result != "valid"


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
