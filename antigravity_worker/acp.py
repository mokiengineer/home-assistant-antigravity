"""ACP v1 stdio transport for Antigravity."""

import asyncio
import json
import os
import re
import signal
from urllib.parse import urlsplit


ANSI_ESCAPE_RE = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]")
URL_CANDIDATE_RE = re.compile(r"https://[A-Za-z0-9._~:/?#\[\]@!$&'()*+,;=%-]+")
VERIFICATION_HOSTS = frozenset({"accounts.google.com", "myaccount.google.com", "g.co"})
_VERIFICATION_HOST_PRIORITY = {
    "accounts.google.com": 0,
    "myaccount.google.com": 1,
    "g.co": 2,
}
VERIFICATION_SIGNAL_RE = re.compile(
    r"verification\s+required|validation_required|"
    r"verify\s+your\s+account(?:\s+to\s+continue)?|"
    r"account\s+verification\s+(?:is\s+)?required|"
    r"additional\s+verification\s+required",
    re.IGNORECASE,
)
VERIFICATION_HEADING_RE = re.compile(
    r"^(?:verification\s+required|validation_required|"
    r"verify\s+your\s+account(?:\s+to\s+continue)?|"
    r"account\s+verification(?:\s+is)?\s+required)[:.!]*$",
    re.IGNORECASE,
)
VERIFICATION_PREFIX_RE = re.compile(
    r"^(?:error\s*:\s*)?(?:verification\s+required|validation_required|"
    r"account\s+verification(?:\s+is)?\s+required|"
    r"additional\s+verification\s+required)(?:\s*$|\s*[:.\-–—!])",
    re.IGNORECASE,
)
VERIFICATION_STRICT_RE = re.compile(
    r"validation_required|"
    r"verify\s+your\s+account\s+(?:to\s+(?:continue|use|proceed)|before\s+continuing)|"
    r"account\s+verification\s+is\s+required",
    re.IGNORECASE,
)
_HANGUL_RE = re.compile(r"[\uac00-\ud7a3]")
_STDERR_TAIL_LIMIT = 32_768


def safe_verification_url(raw, *, exclude_oauth=False):
    if not isinstance(raw, str):
        return None
    cleaned = raw.strip()
    if not (1 <= len(cleaned) <= 2048):
        return None
    if any(not (33 <= ord(ch) <= 126) for ch in cleaned):
        return None
    try:
        parsed = urlsplit(cleaned)
        port = parsed.port
    except ValueError:
        return None
    host = (parsed.hostname or "").lower()
    if (
        parsed.scheme != "https"
        or parsed.username is not None
        or parsed.password is not None
        or port is not None
        or host not in VERIFICATION_HOSTS
    ):
        return None
    if exclude_oauth and host == "accounts.google.com" and parsed.path == "/o/oauth2/auth":
        return None
    return cleaned


def _iter_strings(obj, limit=64):
    if limit <= 0 or obj is None:
        return
    stack = [obj]
    seen = 0
    while stack and seen < limit:
        current = stack.pop()
        if isinstance(current, str):
            seen += 1
            yield current
        elif isinstance(current, (bytes, bytearray)):
            seen += 1
            yield current.decode("utf-8", errors="replace")
        elif isinstance(current, dict):
            values = list(current.values())
            stack.extend(reversed(values))
        elif isinstance(current, (list, tuple)):
            stack.extend(reversed(current))


def has_verification_signal(obj):
    for text in _iter_strings(obj):
        cleaned = ANSI_ESCAPE_RE.sub("", text)
        if VERIFICATION_SIGNAL_RE.search(cleaned):
            return True
    return False


def extract_verification_url(obj, *, exclude_oauth=False):
    best_url = None
    best_priority = 99
    for text in _iter_strings(obj):
        cleaned = ANSI_ESCAPE_RE.sub("", text)
        for match in URL_CANDIDATE_RE.finditer(cleaned):
            candidate = match.group(0).rstrip(".,;:!?)]}>'\"")
            validated = safe_verification_url(candidate, exclude_oauth=exclude_oauth)
            if not validated:
                continue
            host = (urlsplit(validated).hostname or "").lower()
            priority = _VERIFICATION_HOST_PRIORITY.get(host, 99)
            if priority < best_priority:
                best_priority = priority
                best_url = validated
                if best_priority == 0:
                    return best_url
    return best_url


def detect_verification_reply(reply_text, *, stderr_text="", has_summary=False):
    stderr_signal = has_verification_signal(stderr_text)
    stderr_url = extract_verification_url(stderr_text, exclude_oauth=True)
    raw = reply_text if isinstance(reply_text, str) else ""
    stripped = ANSI_ESCAPE_RE.sub("", raw).strip()
    if stderr_signal and (
        not stripped
        or (not has_summary and len(stripped) <= 1500 and has_verification_signal(stripped))
    ):
        return True, extract_verification_url(stripped, exclude_oauth=True) or stderr_url
    if not stripped or has_summary or len(stripped) > 1500:
        return False, None
    first_line = ""
    for line in stripped.splitlines():
        candidate = line.strip().strip("#*_`>-!⚠\ufe0f \t")
        if candidate:
            first_line = candidate
            break
    if first_line and VERIFICATION_HEADING_RE.fullmatch(first_line):
        return True, extract_verification_url(stripped, exclude_oauth=True) or stderr_url
    if first_line and not _HANGUL_RE.search(stripped) and VERIFICATION_PREFIX_RE.match(first_line):
        return True, extract_verification_url(stripped, exclude_oauth=True) or stderr_url
    if not _HANGUL_RE.search(stripped) and VERIFICATION_SIGNAL_RE.search(stripped):
        reply_url = extract_verification_url(stripped, exclude_oauth=True)
        if reply_url is not None or VERIFICATION_STRICT_RE.search(stripped):
            return True, reply_url or stderr_url
    return False, None


class ACPError(Exception):
    pass


class AuthenticationRequired(ACPError):
    pass


class VerificationRequired(ACPError):
    def __init__(self, message="Google 계정 2차 확인이 필요합니다.", url=None):
        super().__init__(message)
        self.url = safe_verification_url(url)


class ACPConnectionError(ACPError):
    pass


async def stop_process(process, *, process_group=False):
    def send_signal(sig):
        try:
            if process_group:
                os.killpg(process.pid, sig)
            elif sig == signal.SIGTERM:
                process.terminate()
            else:
                process.kill()
        except ProcessLookupError:
            pass

    if process_group or process.returncode is None:
        send_signal(signal.SIGTERM)
    try:
        await asyncio.wait_for(process.wait(), 3)
    except TimeoutError:
        if not process_group:
            try:
                process.kill()
            except ProcessLookupError:
                pass
    if process_group:
        # The group may outlive the ACP process after it exits.
        send_signal(signal.SIGKILL)
    await asyncio.wait_for(process.wait(), 3)


class ACP:
    def __init__(self, process, on_update, on_permission, *, process_group=False):
        self.process = process
        self.process_group = process_group
        self.on_update = on_update
        self.on_permission = on_permission
        self.pending = {}
        self.callbacks = set()
        self.sequence = 0
        self.failure = None
        self.stderr_tail = bytearray()
        self.reader = asyncio.create_task(self.read())
        self.stderr_reader = (
            asyncio.create_task(self.read_stderr())
            if getattr(process, "stderr", None) is not None
            else None
        )

    async def read_stderr(self):
        stream = getattr(self.process, "stderr", None)
        if stream is None:
            return
        try:
            while chunk := await stream.read(4096):
                self.stderr_tail.extend(chunk)
                if len(self.stderr_tail) > _STDERR_TAIL_LIMIT:
                    del self.stderr_tail[:-_STDERR_TAIL_LIMIT]
        except OSError:
            return

    def stderr_text(self):
        return self.stderr_tail.decode("utf-8", errors="replace")

    async def send(self, **message):
        self.process.stdin.write(
            json.dumps({"jsonrpc": "2.0", **message}).encode() + b"\n"
        )
        await self.process.stdin.drain()

    async def request(self, method, params, timeout=30):
        if self.failure:
            raise ACPConnectionError(self.failure)
        self.sequence += 1
        request_id = self.sequence
        future = asyncio.get_running_loop().create_future()
        self.pending[request_id] = future
        try:
            await self.send(id=request_id, method=method, params=params)
            return await asyncio.wait_for(future, timeout)
        finally:
            self.pending.pop(request_id, None)

    async def read(self):
        try:
            while line := await self.process.stdout.readline():
                message = json.loads(line)
                if not isinstance(message, dict) or message.get("jsonrpc") != "2.0":
                    raise ACPError("CLI 응답 형식이 올바르지 않습니다.")
                method = message.get("method")
                request_id = message.get("id")
                params = message.get("params", {})
                if method is not None and (not isinstance(method, str) or not isinstance(params, dict)):
                    raise ACPError("CLI 요청 형식이 올바르지 않습니다.")
                if method and "id" in message:
                    if len(self.callbacks) >= 8:
                        raise ACPError("동시 CLI 요청 한도를 초과했습니다.")
                    task = asyncio.create_task(self.reply(request_id, method, params))
                    self.callbacks.add(task)
                    task.add_done_callback(self.callbacks.discard)
                elif method == "session/update":
                    self.on_update(params)
                elif type(request_id) is int and (future := self.pending.get(request_id)):
                    if future.done():
                        continue
                    if "error" in message:
                        error = message["error"]
                        code = error.get("code") if isinstance(error, dict) else None
                        if type(code) is not int:
                            code = None
                        if code == -32000 and error.get("message") == "Authentication required":
                            future.set_exception(AuthenticationRequired("Google 계정 로그인이 필요합니다."))
                        elif has_verification_signal(error) or has_verification_signal(self.stderr_text()):
                            url = (
                                extract_verification_url(error, exclude_oauth=True)
                                or extract_verification_url(self.stderr_text(), exclude_oauth=True)
                            )
                            future.set_exception(VerificationRequired("Google 계정 2차 확인이 필요합니다.", url=url))
                        else:
                            future.set_exception(ACPError(f"CLI 요청이 실패했습니다 (코드 {code})."))
                    elif isinstance(message.get("result"), dict):
                        future.set_result(message["result"])
                    else:
                        future.set_exception(ACPError("CLI 응답을 확인할 수 없습니다."))
        except (ValueError, ACPError, TypeError, AttributeError, OSError):
            reason = "CLI 통신을 처리할 수 없습니다."
        else:
            reason = "Antigravity 연결이 종료되었습니다."
        self.failure = reason
        stderr_data = self.stderr_text()
        stderr_verification = has_verification_signal(stderr_data)
        stderr_url = extract_verification_url(stderr_data, exclude_oauth=True) if stderr_verification else None
        for future in self.pending.values():
            if not future.done():
                if stderr_verification:
                    future.set_exception(VerificationRequired("Google 계정 2차 확인이 필요합니다.", url=stderr_url))
                else:
                    future.set_exception(ACPConnectionError(reason))

    async def reply(self, request_id, method, params):
        try:
            if method == "session/request_permission":
                result = await self.on_permission(params)
                await self.send(id=request_id, result=result)
            else:
                await self.send(id=request_id, error={"code": -32601, "message": "Unsupported client method"})
        except (ConnectionError, OSError):
            return

    async def close(self):
        callbacks = list(self.callbacks)
        for task in callbacks:
            task.cancel()
        try:
            await stop_process(self.process, process_group=self.process_group)
        finally:
            self.reader.cancel()
            tasks = [self.reader, *callbacks]
            if self.stderr_reader is not None:
                self.stderr_reader.cancel()
                tasks.append(self.stderr_reader)
            await asyncio.gather(*tasks, return_exceptions=True)
