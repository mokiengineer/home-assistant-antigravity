"""Run the fixed Google login command and expose only its OAuth link and status."""

import asyncio
import errno
import os
import re
import secrets
from urllib.parse import urlsplit
from acp import extract_verification_url, has_verification_signal, stop_process


class Login:
    def __init__(self, command, env, uid, cwd):
        self.command = command
        self.env = env
        self.uid = uid
        self.cwd = cwd
        self.task = None
        self.token = None
        self.user = None
        self.status = "idle"
        self.url = None
        self.verification_url = None
        self.needs_verification = False
        self.terminal = None

    @property
    def busy(self):
        return self.task is not None and not self.task.done()

    def start(self, user):
        self.user = user
        self.token = secrets.token_urlsafe(24)
        self.status = "starting"
        self.url = None
        self.verification_url = None
        self.needs_verification = False
        self.task = asyncio.create_task(self.run())
        return self.token

    def matches(self, user, token):
        return (user == self.user and self.token is not None
                and isinstance(token, str) and token.isascii() and len(token) == len(self.token)
                and secrets.compare_digest(token, self.token))

    def submit(self, code):
        if self.status != "waiting" or self.terminal is None:
            return False
        if not isinstance(code, str) or not re.fullmatch(r"[!-~]{1,2048}", code):
            return False
        try:
            if os.write(self.terminal, (code + "\n").encode("ascii")) != len(code) + 1:
                return False
        except OSError:
            return False
        self.status = "verifying"
        self.url = None
        return True

    async def close(self):
        self.token = None
        if self.busy:
            self.task.cancel()
            await asyncio.gather(self.task, return_exceptions=True)
        self.status = "idle"
        self.url = None
        self.verification_url = None
        self.needs_verification = False
        self.user = None

    async def run(self):
        import pty
        import termios

        process = None
        master, slave = None, None
        try:
            master, slave = pty.openpty()
            self.terminal = master
            os.set_blocking(master, False)
            attributes = termios.tcgetattr(slave)
            attributes[3] &= ~termios.ECHO
            termios.tcsetattr(slave, termios.TCSANOW, attributes)
            remote = {"TERM": "dumb", "SSH_CONNECTION": "127.0.0.1 50000 127.0.0.1 22"}
            process = await asyncio.create_subprocess_exec(
                *self.command, cwd=self.cwd, env={**self.env, **remote},
                user=self.uid, group=self.uid, extra_groups=(), umask=0o077,
                stdin=slave, stdout=slave, stderr=slave, start_new_session=True,
            )
            os.close(slave)
            slave = None
            async with asyncio.timeout(300):
                await self.read_output(process, master)
                await process.wait()
            if process.returncode == 0 and not self.needs_verification:
                self.status = "completed"
            elif self.needs_verification:
                self.status = "verification_required"
            else:
                self.status = "failed"
        except (TimeoutError, OSError, ValueError):
            self.status = "verification_required" if self.needs_verification else "failed"
        finally:
            self.terminal = None
            self.url = None
            for descriptor in (master, slave):
                if descriptor is not None:
                    os.close(descriptor)
            if process:
                await stop_process(process, process_group=True)

    async def read_output(self, process, master):
        buffer = b""
        while process.returncode is None:
            try:
                chunk = os.read(master, 4096)
            except BlockingIOError:
                await asyncio.sleep(0.1)
                continue
            except OSError as error:
                if error.errno == errno.EIO:
                    break
                raise
            if not chunk:
                break
            if self.status == "starting":
                buffer = (buffer + chunk)[-16384:]
                match = re.search(rb"https://accounts\.google\.com/o/oauth2/auth\?[^\s\x1b]+(?=\s)", buffer)
                if match:
                    url = match.group().decode("ascii")
                    parsed = urlsplit(url)
                    if parsed.netloc == "accounts.google.com" and parsed.path == "/o/oauth2/auth":
                        self.url = url
                        self.status = "waiting"
                        buffer = b""
            elif self.status in ("verifying", "verification_required"):
                buffer = (buffer + chunk)[-16384:]
                text = buffer.decode("utf-8", errors="replace")
                url = extract_verification_url(text, exclude_oauth=True)
                if url:
                    self.verification_url = url
                    self.needs_verification = True
                    self.status = "verification_required"
                elif has_verification_signal(text):
                    self.needs_verification = True
                    self.status = "verification_required"
