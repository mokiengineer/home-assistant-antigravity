"""Keep the Supervisor credential in the app server and relay ha-native MCP."""

import asyncio
from datetime import datetime, timezone
import json
import logging
import os
from pathlib import Path
import re
import subprocess
import sys
from urllib.parse import urljoin, urlsplit

from aiohttp import ClientError, ClientSession, ClientTimeout, web


SOCKET = "/run/antigravity-ha/native.sock"
WORKER_GID = 10001
LOGGER = logging.getLogger(__name__)
MCP_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")
RESERVED_MCP_NAMES = {"ha-native"}
BLOCKED_MCP_HOSTS = {"supervisor", "172.30.32.2"}
MAX_EXTERNAL_MCP_SERVERS = 10
MAX_MCP_RESPONSE_BYTES = 8 * 1024 * 1024
ALLOWED_MCP_METHODS = (
    "initialize", "ping", "notifications/initialized", "notifications/cancelled",
    "tools/list", "tools/call", "resources/list", "resources/read",
    "resources/templates/list", "prompts/list", "prompts/get",
)


def app_options():
    path = Path("/data/options.json")
    return json.loads(path.read_text()) if path.exists() else {}


def load_external_mcp_servers(options=None):
    """Validate optional external Streamable HTTP MCP server options without logging secrets."""
    raw_options = app_options() if options is None else options
    if not isinstance(raw_options, dict):
        return []
    mcp_section = raw_options.get("mcp")
    if isinstance(mcp_section, dict):
        entries = mcp_section.get("servers")
    else:
        entries = raw_options.get("mcp_servers")
    if not entries:
        return []
    if not isinstance(entries, list):
        LOGGER.warning("External MCP config ignored: mcp_servers must be a list")
        return []
    if len(entries) > MAX_EXTERNAL_MCP_SERVERS:
        LOGGER.warning("External MCP config truncated to %d servers", MAX_EXTERNAL_MCP_SERVERS)
        entries = entries[:MAX_EXTERNAL_MCP_SERVERS]
    servers = []
    seen_names = set()
    for idx, entry in enumerate(entries, start=1):
        if not isinstance(entry, dict):
            LOGGER.warning("External MCP entry #%d skipped: expected object", idx)
            continue
        raw_name = entry.get("name")
        name = raw_name.strip() if isinstance(raw_name, str) else ""
        if not MCP_NAME_RE.fullmatch(name):
            LOGGER.warning("External MCP entry #%d skipped: invalid server name", idx)
            continue
        lower_name = name.lower()
        if lower_name in RESERVED_MCP_NAMES:
            LOGGER.warning("External MCP entry #%d (%s) skipped: reserved name", idx, name)
            continue
        if lower_name in seen_names:
            LOGGER.warning("External MCP entry #%d (%s) skipped: duplicate name", idx, name)
            continue
        raw_url = entry.get("url")
        url = raw_url.strip() if isinstance(raw_url, str) else ""
        if not url or len(url) > 2048 or any(ord(ch) < 32 or ord(ch) == 127 or ch.isspace() for ch in url):
            LOGGER.warning("External MCP (%s) skipped: invalid URL", name)
            continue
        parsed = urlsplit(url)
        try:
            _ = parsed.port
        except ValueError:
            LOGGER.warning("External MCP (%s) skipped: invalid URL port", name)
            continue
        hostname = parsed.hostname or ""
        if (
            parsed.scheme not in ("http", "https")
            or not hostname
            or hostname.lower() in BLOCKED_MCP_HOSTS
            or parsed.username is not None
            or parsed.password is not None
        ):
            LOGGER.warning("External MCP (%s) skipped: unsupported or disallowed URL", name)
            continue
        raw_token = entry.get("bearer_token")
        if raw_token is None:
            token = ""
        elif isinstance(raw_token, str):
            token = raw_token.strip()
        else:
            LOGGER.warning("External MCP (%s) skipped: invalid bearer_token type", name)
            continue
        if token and (len(token) > 4096 or any(ord(ch) < 32 or ord(ch) == 127 for ch in token)):
            LOGGER.warning("External MCP (%s) skipped: invalid bearer_token value", name)
            continue
        seen_names.add(lower_name)
        servers.append({"name": name, "url": url, "bearer_token": token})
    return servers


# HA notifications are shared. Only send short plain text, never raw tool output.
SENSITIVE = re.compile(
    r"(?i)password|passwd|secret|token|bearer|authorization|api[ _-]?key|private[ _-]?key|"
    r"비밀|비번|암호|토큰|인증\s*(?:코드|키|정보)|개인키|접속키|api\s*키|https?://|"
    r"[\w.+-]+@[\w.-]+\.\w+|"
    r"(?-i:(?=[A-Za-z0-9_+/=-]*[A-Z])(?=[A-Za-z0-9_+/=-]*[0-9])[A-Za-z0-9_+/=-]{28,})|"
    r"(?-i:[A-Fa-f0-9]{32,})|"
    r"(?-i:(?:eyJ|sk-|gh[pousr]_)[A-Za-z0-9_.-]{16,})|"
    r"\b(?:\d{1,3}\.){3}\d{1,3}\b|"
    r"\d{2,3}-\d{3,4}-\d{4}|\{\{|<[^>]+>|-----BEGIN"
)
TITLE_TAG = re.compile(r"^<!--\s*agy-title\s*:\s*(.+?)\s*-->$")
SUMMARY_TAG = re.compile(r"^<!--\s*agy-summary\s*:\s*(.+?)\s*-->$")
FENCE_RE = re.compile(r"^(`{3,}|~{3,})")
FILE_LINK_RE = re.compile(r"\[([^\]]+)\]\(file://[^)]+\)")


def _is_partial_meta_line(stripped):
    if not stripped or not stripped.startswith("<") or len(stripped) >= 500 or "-->" in stripped:
        return False
    compact = re.sub(r"\s+", "", stripped)
    return (
        "<!--agy-title:".startswith(compact)
        or "<!--agy-summary:".startswith(compact)
        or bool(re.match(r"^<!--\s*agy-(?:title|summary)\b", stripped))
    )


def parse_reply_metadata(raw_reply, *, streaming=False):
    if not raw_reply:
        return "", "", ""
    lines = raw_reply.splitlines(keepends=True)
    visible_lines = []
    title = ""
    summary = ""
    fence_char = None
    fence_len = 0
    saw_visible = False
    removed_before_body = False
    removed_after_body = False
    skip_one_blank = False
    last_visible_idx = -1
    for idx, line in enumerate(lines):
        stripped = line.strip()
        if fence_char is not None:
            if stripped.startswith(fence_char * fence_len) and not stripped[fence_len:].strip(fence_char):
                fence_char = None
                fence_len = 0
            visible_lines.append(line)
            if stripped:
                saw_visible = True
                last_visible_idx = len(visible_lines) - 1
            continue
        fence_match = FENCE_RE.match(stripped)
        if fence_match:
            marker = fence_match.group(1)
            fence_char = marker[0]
            fence_len = len(marker)
            visible_lines.append(line)
            saw_visible = True
            last_visible_idx = len(visible_lines) - 1
            skip_one_blank = False
            continue
        title_match = TITLE_TAG.match(stripped)
        if title_match:
            if not title:
                title = title_match.group(1).strip()
            if saw_visible:
                removed_after_body = True
            else:
                removed_before_body = True
                skip_one_blank = True
            continue
        summary_match = SUMMARY_TAG.match(stripped)
        if summary_match:
            candidate = summary_match.group(1).strip()
            if candidate:
                summary = candidate
            if saw_visible:
                removed_after_body = True
            else:
                removed_before_body = True
                skip_one_blank = True
            continue
        if (
            streaming
            and idx == len(lines) - 1
            and not line.endswith(("\n", "\r"))
            and _is_partial_meta_line(stripped)
        ):
            if saw_visible:
                removed_after_body = True
            else:
                removed_before_body = True
            continue
        if skip_one_blank and not stripped:
            skip_one_blank = False
            continue
        skip_one_blank = False
        visible_lines.append(line)
        if stripped:
            saw_visible = True
            last_visible_idx = len(visible_lines) - 1
            removed_after_body = False
    visible = "".join(visible_lines)
    if removed_before_body:
        visible = re.sub(r"^(?:[ \t]*\r?\n)+", "", visible)
    if removed_after_body:
        if last_visible_idx >= 0:
            visible = visible.rstrip("\r\n")
        else:
            visible = ""
    return visible, title, summary


def snippets(text, *, skip_headings=False):
    if "-----BEGIN" in text:
        return
    fence_char = None
    fence_len = 0
    for raw in text.splitlines():
        line = raw.strip()
        if fence_char is not None:
            if line.startswith(fence_char * fence_len) and not line[fence_len:].strip(fence_char):
                fence_char = None
                fence_len = 0
            continue
        fence_match = FENCE_RE.match(line)
        if fence_match:
            marker = fence_match.group(1)
            fence_char = marker[0]
            fence_len = len(marker)
            continue
        if not line or line.startswith(("|", "{", "$ ", "> ", "Traceback")):
            continue
        if re.fullmatch(r"(?:[-*_]\s*){3,}", line):
            continue
        if skip_headings and re.match(r"^#{1,6}\s+", line):
            continue
        if SENSITIVE.search(line):
            if line.endswith((":", "=")):
                break
            continue
        line = FILE_LINK_RE.sub(r"\1", line)
        line = re.sub(r"^(?:#{1,6}|[-*•]|\d+[.)])\s+", "", line)
        line = re.sub(r"\x60([^\x60]*)\x60", r"\1", line)
        line = re.sub(r"[*#\[\]<>~\x60]", "", line)
        line = " ".join(line.split()).strip(" -·:")
        if line and not SENSITIVE.search(line):
            yield line


def shorten(text, limit):
    if len(text) <= limit:
        return text
    cut = text.rfind(" ", limit * 2 // 3, limit)
    return text[:cut if cut > 0 else limit - 1].rstrip(" ,·") + "…"


def clean_agent_title(text):
    if not isinstance(text, str) or not text.strip() or "-----BEGIN" in text:
        return ""
    if SENSITIVE.search(text):
        return ""
    cleaned = FILE_LINK_RE.sub(r"\1", text)
    cleaned = re.sub(r"\x60([^\x60]*)\x60", r"\1", cleaned)
    cleaned = re.sub(r"[*#\[\]<>~\x60]", "", cleaned)
    cleaned = " ".join(cleaned.split()).strip(" \"'「」『』.!?·:-")
    if len(cleaned) < 2 or SENSITIVE.search(cleaned):
        return ""
    return shorten(cleaned, 42)


def clean_agent_summary(text):
    if not isinstance(text, str) or not text.strip() or "-----BEGIN" in text:
        return ""
    if SENSITIVE.search(text):
        return ""
    cleaned = FILE_LINK_RE.sub(r"\1", text)
    cleaned = re.sub(r"\x60([^\x60]*)\x60", r"\1", cleaned)
    cleaned = re.sub(r"[*#\[\]<>~\x60]", "", cleaned)
    cleaned = " ".join(cleaned.split()).strip(" -·:")
    if len(cleaned) < 4 or SENSITIVE.search(cleaned):
        return ""
    return shorten(cleaned, 240)


def extract_reply_summary(reply):
    filler = ("하겠습니다.", "살펴볼게요.", "확인할게요.", "진행하겠습니다.", "확인해 보겠습니다.")
    lines = [
        line for line in snippets(reply or "", skip_headings=True)
        if len(line) >= 8 and not line.endswith(filler)
    ]
    if not lines:
        return ""
    substantive = [line for line in lines if re.search(r"[.!?](?:\s|$)", line) or len(line) >= 16]
    chosen = substantive if substantive else lines
    combined = chosen[0]
    if len(combined) < 60 and len(chosen) > 1:
        combined = f"{combined} {chosen[1]}"
    sentences = re.split(r"(?<=[.!?])\s+", combined)
    return shorten(" ".join(sentences[:2]), 220)


def chat_title(prompt, files=()):
    if not prompt.strip() and files:
        name = next(snippets(files[0]["name"]), "첨부 파일")
        return shorten(name + (f" 외 {len(files)-1}개" if len(files) > 1 else "") + " 검토", 32)
    for line in snippets(prompt):
        line = re.sub(r"^(?:안녕하세요|안녕|혹시|부탁인데|저기|지금|현재)[.!?,\s]+", "", line)
        if not line:
            continue
        topic = re.split(r"(?<=[.!?])\s+", line, maxsplit=1)[0].rstrip(".!?")
        topic = re.sub(
            r"\s*(?:해\s*주(?:세요|시겠어요|면 좋겠어)|해\s*줘|해\s*줄래|부탁드립니다|"
            r"알려\s*주세요|알려\s*줘|확인해\s*주세요|확인해\s*줘|"
            r"할\s*수\s*있나요|할\s*수\s*있나|할\s*수\s*있을까)$",
            "",
            topic,
        ).strip()
        if topic:
            return shorten(topic, 32)
    return "첨부 파일 검토" if files else "HA 작업 요청"


def task_reference(data):
    chat = str(data.get("chat") or "")
    created_at = data.get("created_at")
    stamp = ""
    if isinstance(created_at, str) and created_at.strip():
        try:
            parsed = datetime.fromisoformat(created_at.strip().replace("Z", "+00:00"))
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=timezone.utc)
            else:
                parsed = parsed.astimezone(timezone.utc)
            stamp = parsed.strftime("%Y%m%dT%H%M%SZ")
        except ValueError:
            stamp = ""
    if stamp and chat:
        return f"{stamp}-{chat[:8]}"
    if stamp:
        return f"{stamp}-{data['turn']}"
    return f"{chat[:8]}-{data['turn']}" if chat else f"turn-{data['turn']}"


def notice_payload(row):
    data = dict(row)
    status = data["status"]
    title = {
        "completed": "Antigravity task completed",
        "failed": "Antigravity task failed",
        "interrupted": "Antigravity task interrupted",
    }[status]
    detail = data.get("detail") or ""
    check = re.search(r"HA 설정 검사 (?:통과|실패|확인 불가)", detail)
    if status == "completed":
        summary = (
            clean_agent_summary(data.get("summary") or "")
            or extract_reply_summary(data.get("reply") or "")
            or "작업이 완료되었습니다. 자세한 내용은 대화에서 확인하세요."
        )
    elif status == "interrupted":
        summary = "작업이 중단되어 완료 여부를 확인할 수 없습니다. 재시도 전에 변경 사항을 확인하세요."
    elif check and check[0] != "HA 설정 검사 통과":
        summary = "변경 후 설정 검증을 마치지 못했습니다. 재시작 전에 설정을 확인하세요."
    elif "백업 실패" in detail:
        summary = "설정 백업에 실패해 작업을 시작하지 않았습니다."
    elif "2차 확인" in detail:
        summary = "Google 계정 2차 확인이 필요합니다. 웹 UI에서 인증 안내를 확인하세요."
    elif "로그인" in detail:
        summary = "로그인 상태를 확인한 뒤 다시 시도하세요."
    else:
        summary = (
            clean_agent_summary(data.get("summary") or "")
            or "작업을 완료하지 못했습니다. 대화에서 오류 내용을 확인하세요."
        )
    if not summary.endswith((".", "!", "?", "…")):
        summary += "."
    facts = [match[0] for match in re.finditer(r"변경 \d+개|HA 설정 검사 (?:통과|실패|확인 불가)", detail)]
    task_ref = task_reference(data)
    message = f"{summary} ({' · '.join(facts)}) Task: {task_ref}" if facts else f"{summary} Task: {task_ref}"
    return {
        "notification_id": f"antigravity_turn_{data['turn']}",
        "title": title,
        "message": message,
    }


async def deliver_notices(worker, token):
    """Retry each notification under the same ID, independently of agent work."""
    async with ClientSession(timeout=ClientTimeout(total=10), trust_env=False) as client:
        while True:
            for notice in worker.read("""
                SELECT n.turn,n.service,n.status,c.id AS chat,c.title,t.reply,t.detail,t.summary,t.created_at
                FROM notices n JOIN turns t ON t.id=n.turn JOIN chats c ON c.id=t.chat
                WHERE n.delivered=0 ORDER BY n.turn LIMIT 20
            """):
                if hasattr(worker, "should_notify_turn") and not worker.should_notify_turn(notice["status"]):
                    worker.write("UPDATE notices SET delivered=1 WHERE turn=? AND service=?",
                                 notice["turn"], notice["service"])
                    continue
                payload = notice_payload(notice)
                try:
                    async with client.post(
                        "http://supervisor/core/api/services/persistent_notification/create",
                        headers={"Authorization": f"Bearer {token}"},
                        json=payload, allow_redirects=False,
                    ) as response:
                        await response.read()
                        if response.status != 200:
                            LOGGER.warning("HA UI notification: upstream HTTP %d", response.status)
                            continue
                    worker.write("UPDATE notices SET delivered=1 WHERE turn=? AND service=?",
                                 notice["turn"], notice["service"])
                except (ClientError, asyncio.TimeoutError):
                    LOGGER.warning("HA UI notification: delivery pending")
            for notice in worker.read("SELECT id,message FROM app_notices WHERE delivered=0"):
                try:
                    async with client.post(
                        "http://supervisor/core/api/services/persistent_notification/create",
                        headers={"Authorization": f"Bearer {token}"},
                        json={"notification_id": "antigravity_" + notice["id"],
                              "title": "Antigravity for HA", "message": notice["message"]},
                        allow_redirects=False,
                    ) as response:
                        await response.read()
                        if response.status != 200:
                            LOGGER.warning("HA UI update notification: upstream HTTP %d", response.status)
                            continue
                    worker.write("UPDATE app_notices SET delivered=1 WHERE id=? AND message=?",
                                 notice["id"], notice["message"])
                except (ClientError, asyncio.TimeoutError):
                    LOGGER.warning("HA UI update notification: delivery pending")
            await asyncio.sleep(15)


def _valid_session_id(value):
    if isinstance(value, str) and 1 <= len(value) <= 256 and all(33 <= ord(ch) <= 126 for ch in value):
        return value
    return ""


def _same_origin_redirect(base_url, location):
    if not isinstance(location, str) or not location:
        return ""
    if any(ord(ch) < 32 or ord(ch) == 127 or ch.isspace() for ch in location):
        return ""
    base = urlsplit(base_url)
    target_url = urljoin(base_url, location)
    target = urlsplit(target_url)
    if target.scheme == base.scheme and target.netloc == base.netloc:
        return target_url
    return ""


def parse_sse_jsonrpc(text, request_id):
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    for block in normalized.split("\n\n"):
        data_lines = []
        for line in block.split("\n"):
            if line.startswith("data:"):
                value = line[5:]
                if value.startswith(" "):
                    value = value[1:]
                data_lines.append(value)
        if not data_lines:
            continue
        payload = "\n".join(data_lines).strip()
        if not payload:
            continue
        try:
            obj = json.loads(payload)
        except ValueError:
            continue
        if isinstance(obj, dict) and obj.get("jsonrpc") == "2.0" and "id" in obj and obj.get("id") == request_id:
            return obj
    return None


async def _read_limited(response, limit=MAX_MCP_RESPONSE_BYTES):
    chunks = bytearray()
    async for chunk in response.content.iter_chunked(65536):
        chunks.extend(chunk)
        if len(chunks) > limit:
            raise web.HTTPBadGateway()
    return bytes(chunks)


async def _parse_mcp_http_response(response, request_id):
    raw = await _read_limited(response)
    content_type = response.headers.get("Content-Type", "").split(";", 1)[0].strip().lower()
    if content_type == "text/event-stream":
        result = parse_sse_jsonrpc(raw.decode("utf-8"), request_id)
        if result is None:
            raise web.HTTPBadGateway()
        return result
    result = json.loads(raw)
    if not isinstance(result, dict) or result.get("jsonrpc") != "2.0" or "id" not in result or result.get("id") != request_id:
        raise web.HTTPBadGateway()
    return result


# Streamable HTTP MCP endpoints stay isolated behind this broker so credentials and secret URLs
# never enter the agent process.
async def _relay_mcp_rpc(
    request,
    client,
    worker,
    *,
    url,
    label,
    permission_prefix,
    bearer_token="",
    allow_same_origin_redirect=False,
):
    data = await request.json()
    if not isinstance(data, dict) or data.get("jsonrpc") != "2.0":
        raise web.HTTPBadRequest()
    method = data.get("method")
    if method not in ALLOWED_MCP_METHODS:
        return web.json_response({"jsonrpc": "2.0", "id": data.get("id"),
                                  "error": {"code": -32601, "message": "Method not found"}})
    if method in ("tools/call", "resources/read", "prompts/get"):
        session = worker.session
        if not session or not worker.running or worker.cancelled or not worker.native_active:
            raise web.HTTPForbidden()
        if not worker.full_turn:
            params = data.get("params") or {}
            name = params.get("name") or method
            if not isinstance(name, str) or not re.fullmatch(r"[a-zA-Z0-9_.:/-]{1,180}", name):
                raise web.HTTPBadRequest()
            choice = await worker.request_permission({
                "sessionId": session, "toolCall": {"title": f"{permission_prefix} / {name}", "kind": "other"},
                "options": [{"kind": "allow_once", "optionId": "yes"},
                            {"kind": "reject_once", "optionId": "no"}]})
            if (choice["outcome"].get("optionId") != "yes" or worker.cancelled
                    or session != worker.session or not worker.native_active):
                raise web.HTTPForbidden()
    headers = {"Accept": "application/json, text/event-stream"}
    if bearer_token:
        headers["Authorization"] = f"Bearer {bearer_token}"
    version = request.headers.get("MCP-Protocol-Version", "")
    if re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", version):
        headers["MCP-Protocol-Version"] = version
    session_id = _valid_session_id(request.headers.get("Mcp-Session-Id", ""))
    if session_id:
        headers["Mcp-Session-Id"] = session_id
    target_url = url
    try:
        for attempt in range(2):
            async with client.post(target_url, headers=headers, json=data,
                                   timeout=ClientTimeout(total=120), allow_redirects=False) as response:
                if (
                    allow_same_origin_redirect
                    and attempt == 0
                    and response.status in (307, 308)
                ):
                    redirect_url = _same_origin_redirect(target_url, response.headers.get("Location", ""))
                    if redirect_url:
                        target_url = redirect_url
                        continue
                out_headers = {}
                resp_session = _valid_session_id(response.headers.get("Mcp-Session-Id", ""))
                if resp_session:
                    out_headers["Mcp-Session-Id"] = resp_session
                if response.status in (202, 204):
                    return web.Response(status=202, headers=out_headers)
                if response.status != 200:
                    LOGGER.warning("%s upstream HTTP %d", label, response.status)
                    raise web.HTTPBadGateway()
                if "id" not in data:
                    await _read_limited(response)
                    return web.Response(status=202, headers=out_headers)
                result = await _parse_mcp_http_response(response, data["id"])
                return web.json_response(result, headers=out_headers)
        raise web.HTTPBadGateway()
    except (ClientError, asyncio.TimeoutError, ValueError, UnicodeDecodeError):
        raise web.HTTPBadGateway() from None


async def native_rpc(request, client, token, worker):
    return await _relay_mcp_rpc(
        request,
        client,
        worker,
        url="http://supervisor/core/api/mcp",
        label="HA native MCP",
        permission_prefix="HA MCP",
        bearer_token=token,
        allow_same_origin_redirect=False,
    )


async def external_rpc(request, client, server_cfg, worker):
    name = server_cfg["name"]
    return await _relay_mcp_rpc(
        request,
        client,
        worker,
        url=server_cfg["url"],
        label=f"External MCP ({name})",
        permission_prefix=f"MCP ({name})",
        bearer_token=server_cfg.get("bearer_token", ""),
        allow_same_origin_redirect=True,
    )


async def native_stdio(route="/native", label="HA native MCP"):
    """Relay ACP's newline JSON-RPC messages, without retrying actions."""
    from aiohttp import UnixConnector
    async with ClientSession(connector=UnixConnector(path=SOCKET), trust_env=False,
                             timeout=ClientTimeout(total=None, sock_connect=5)) as client:
        headers = {}
        for line in sys.stdin:
            data = None
            try:
                data = json.loads(line)
                if not isinstance(data, dict):
                    continue
                async with client.post(f"http://localhost{route}", json=data, headers=headers,
                                       allow_redirects=False) as response:
                    resp_session = _valid_session_id(response.headers.get("Mcp-Session-Id", ""))
                    if resp_session:
                        headers["Mcp-Session-Id"] = resp_session
                    if "id" not in data:
                        await response.read()
                        continue
                    response.raise_for_status()
                    result = await response.json()
                    if data.get("method") == "initialize":
                        version = result.get("result", {}).get("protocolVersion", "")
                        if re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", version):
                            headers["MCP-Protocol-Version"] = version
            except (ClientError, OSError, ValueError, asyncio.TimeoutError):
                if not isinstance(data, dict) or "id" not in data:
                    continue
                result = {"jsonrpc": "2.0", "id": data["id"],
                          "error": {"code": -32000, "message": f"{label} request failed or denied"}}
            print(json.dumps(result, ensure_ascii=False), flush=True)


async def probe_native(worker, version="0.2.24"):
    """Check the same unprivileged transport as the CLI, without invoking a tool."""
    proc = await asyncio.create_subprocess_exec(
        "/usr/local/bin/python", "/opt/antigravity/connections.py", "native-mcp",
        env=worker.agent_env, cwd="/data/agent", **worker.identity,
        stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
    messages = [
        {"id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18", "capabilities": {},
         "clientInfo": {"name": "antigravity-ha", "version": version}}},
        {"method": "notifications/initialized"},
        {"id": 2, "method": "tools/list", "params": {}},
    ]
    try:
        payload = b"".join(json.dumps(dict(m, jsonrpc="2.0")).encode() + b"\n" for m in messages)
        output, _ = await asyncio.wait_for(proc.communicate(payload), 18)
        init, listing = [json.loads(line) for line in output.splitlines()]
        tools = listing.get("result", {}).get("tools", [])
        print("HA native MCP initialized", "serverInfo" in init.get("result", {}), "tool count", len(tools),
              "template", any(t.get("name") == "homeassistant__render_template" for t in tools), flush=True)
    finally:
        if proc.returncode is None:
            proc.kill()
            await proc.wait()


async def probe_external(worker, name, version="0.2.24"):
    """Check an external MCP broker relay without invoking any tool or logging secrets."""
    proc = await asyncio.create_subprocess_exec(
        "/usr/local/bin/python", "/opt/antigravity/connections.py", "external-mcp", name,
        env=worker.agent_env, cwd="/data/agent", **worker.identity,
        stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
    messages = [
        {"id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18", "capabilities": {},
         "clientInfo": {"name": "antigravity-ha", "version": version}}},
        {"method": "notifications/initialized"},
        {"id": 2, "method": "tools/list", "params": {}},
    ]
    try:
        payload = b"".join(json.dumps(dict(m, jsonrpc="2.0")).encode() + b"\n" for m in messages)
        output, _ = await asyncio.wait_for(proc.communicate(payload), 10)
        lines = output.splitlines()
        if len(lines) < 2:
            print(f"External MCP ({name}) unavailable", flush=True)
            return
        init, listing = json.loads(lines[0]), json.loads(lines[1])
        if "error" in init or "error" in listing:
            print(f"External MCP ({name}) unavailable", flush=True)
            return
        tools = listing.get("result", {}).get("tools", [])
        print(f"External MCP ({name}) initialized", "serverInfo" in init.get("result", {}),
              "tool count", len(tools), flush=True)
    finally:
        if proc.returncode is None:
            proc.kill()
            await proc.wait()


def native_broker(token, worker, external_servers=()):
    ext_map = {server["name"]: server for server in external_servers}

    async def lifecycle(_app):
        path = Path(SOCKET)
        path.parent.mkdir(mode=0o700, exist_ok=True)
        if path.parent.is_symlink():
            raise RuntimeError("HA MCP socket directory must not be a symlink")
        os.chown(path.parent, 0, WORKER_GID)
        # Apply traversal permissions explicitly because mkdir honors umask.
        path.parent.chmod(0o710)
        path.unlink(missing_ok=True)
        async with ClientSession(timeout=ClientTimeout(total=5), trust_env=False) as client:
            app = web.Application(client_max_size=8 * 1024 * 1024)
            if token:
                async def native(request):
                    return await native_rpc(request, client, token, worker)

                app.router.add_post("/native", native)
            if ext_map:
                async def external(request):
                    server_cfg = ext_map.get(request.match_info["name"])
                    if server_cfg is None:
                        raise web.HTTPNotFound()
                    return await external_rpc(request, client, server_cfg, worker)

                app.router.add_post("/mcp/{name}", external)
            runner = web.AppRunner(app, access_log=None)
            await runner.setup()
            try:
                await web.UnixSite(runner, SOCKET).start()
                os.chown(path, 0, WORKER_GID)
                path.chmod(0o660)
                LOGGER.info("MCP broker ready (native=%s, external=%s)", bool(token), list(ext_map))
                yield
            finally:
                await runner.cleanup()
                path.unlink(missing_ok=True)
    return lifecycle


def resolve_ssh_options(options=None):
    raw = app_options() if options is None else options
    if not isinstance(raw, dict):
        return "", 22, "root", ""
    ssh_section = raw.get("ssh")
    if isinstance(ssh_section, dict):
        raw_host = ssh_section.get("host")
        raw_port = ssh_section.get("port")
        raw_user = ssh_section.get("user")
        raw_key = ssh_section.get("host_key")
    else:
        raw_host = raw.get("ssh_host")
        raw_port = raw.get("ssh_port")
        raw_user = raw.get("ssh_user")
        raw_key = raw.get("ssh_host_key")
    host = raw_host.strip() if isinstance(raw_host, str) else ""
    port = 22 if raw_port is None else raw_port
    if raw_user is None:
        user = "root"
    elif isinstance(raw_user, str):
        user = raw_user.strip() or "root"
    else:
        user = ""
    public_host_key = raw_key.strip() if isinstance(raw_key, str) else ""
    return host, port, user, public_host_key


def configure_ssh():
    host, port, user, public_host_key = resolve_ssh_options()
    if not host and not public_host_key:
        return
    if (not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.-]{0,252}", host)
            or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_-]{0,31}", user)
            or type(port) is not int or not 1 <= port <= 65535
            or not re.fullmatch(r"ssh-ed25519 [A-Za-z0-9+/]+={0,2}", public_host_key)):
        print("HA SSH 설정에는 호스트, 포트, 사용자, 검증된 Ed25519 호스트 키가 필요합니다.", file=sys.stderr)
        return
    directory = Path("/data/agent/.ssh")
    subprocess.run(["setpriv", "--reuid=10001", "--regid=10001", "--clear-groups",
                    sys.executable, __file__, "ssh-user", host, str(port), user, public_host_key], check=True)


def write_ssh_profile(host, port, user, public_host_key):
    directory = Path("/data/agent/.ssh")
    directory.mkdir(mode=0o700, exist_ok=True)
    identity = directory / "ha_antigravity"
    if not identity.exists():
        subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "ha-antigravity",
                        "-f", str(identity)], check=True, stdin=subprocess.DEVNULL)
    for filename, value in {
        "ha_known_hosts": f"ha-terminal {public_host_key}\n",
        "ha_config": f"""Host ha-terminal
    HostName {host}
    Port {port}
    User {user}
    HostKeyAlias ha-terminal
    UserKnownHostsFile {directory / 'ha_known_hosts'}
    GlobalKnownHostsFile /dev/null
    StrictHostKeyChecking yes
    IdentityFile {identity}
    IdentitiesOnly yes
    BatchMode yes
    ForwardAgent no
    ClearAllForwardings yes
    RequestTTY no
""",
    }.items():
        (directory / filename).write_text(value)
    print("HA SSH 앱 전용 공개키: " + identity.with_suffix(".pub").read_text().strip(), flush=True)


if __name__ == "__main__":
    if sys.argv[1:] == ["native-mcp"]:
        asyncio.run(native_stdio("/native", "HA native MCP"))
    elif len(sys.argv) == 3 and sys.argv[1] == "external-mcp":
        ext_name = sys.argv[2]
        if not MCP_NAME_RE.fullmatch(ext_name) or ext_name.lower() in RESERVED_MCP_NAMES:
            raise SystemExit("Invalid external MCP server name")
        asyncio.run(native_stdio(f"/mcp/{ext_name}", f"External MCP ({ext_name})"))
    elif sys.argv[1:] == ["ssh"]:
        configure_ssh()
    elif len(sys.argv) == 6 and sys.argv[1] == "ssh-user":
        write_ssh_profile(*sys.argv[2:])
