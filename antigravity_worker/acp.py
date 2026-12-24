"""ACP v1 stdio transport for Antigravity."""

import asyncio
import json
import os
import signal


class ACPError(Exception):
    pass


class AuthenticationRequired(ACPError):
    pass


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
        self.reader = asyncio.create_task(self.read())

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
        for future in self.pending.values():
            if not future.done():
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
            await asyncio.gather(self.reader, *callbacks, return_exceptions=True)
