"""Administrator-controlled updates from the fixed official Linux release feed."""

import asyncio
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shutil
import tarfile
import tempfile

from aiohttp import ClientSession, ClientTimeout

from acp import ACP, ACPError, stop_process


ARCH_RELEASE_SPECS = {
    "amd64": {
        "manifest": "https://antigravity-cli-auto-updater-974169037036.us-central1.run.app/manifests/linux_amd64.json",
        "url_suffix": r"/linux-x64/cli_linux_x64\.tar\.gz",
    },
    "arm64": {
        "manifest": "https://antigravity-cli-auto-updater-974169037036.us-central1.run.app/manifests/linux_arm64.json",
        "url_suffix": r"/linux-arm/cli_linux_arm64\.tar\.gz",
    },
}
MANIFEST = ARCH_RELEASE_SPECS["amd64"]["manifest"]
MAX_ARCHIVE = 256 * 1024 * 1024
MAX_BINARY = 512 * 1024 * 1024
AUTO_CHECK_INITIAL_DELAY = 60
AUTO_CHECK_INTERVAL = 12 * 3600


def detect_arch(machine=None):
    raw = (platform.machine() if machine is None else str(machine)).strip().lower()
    if raw in ("x86_64", "amd64"):
        return "amd64"
    if raw in ("aarch64", "arm64"):
        return "arm64"
    raise ValueError(f"Unsupported architecture: {raw}")


def version_tuple(value):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{1,5}\.[0-9]{1,5}\.[0-9]{1,5}", value):
        raise ValueError("Invalid release version")
    return tuple(map(int, value.split(".")))


def release(value, *, arch=None):
    spec = ARCH_RELEASE_SPECS[detect_arch(arch)]
    version = value["version"]
    version_tuple(version)
    url = value["url"]
    pattern = (r"https://storage\.googleapis\.com/antigravity-public/antigravity-cli/"
               + re.escape(version) + r"-[0-9]+" + spec["url_suffix"])
    digest = value["sha512"]
    if not isinstance(url, str) or not re.fullmatch(pattern, url):
        raise ValueError("Invalid release location")
    if not isinstance(digest, str) or not re.fullmatch(r"[a-f0-9]{128}", digest):
        raise ValueError("Invalid release digest")
    return {"version": version, "url": url, "sha512": digest}


def extract_binary(archive, destination):
    # Extract exactly one regular executable, without following archive paths or links.
    with tarfile.open(archive, "r:gz") as package:
        members = package.getmembers()
        if len(members) != 1:
            raise ValueError("Unexpected archive contents")
        member = members[0]
        if member.name not in ("antigravity", "./antigravity") or not member.isfile() or not 0 < member.size <= MAX_BINARY:
            raise ValueError("Invalid executable archive")
        with package.extractfile(member) as source, destination.open("xb") as output:
            shutil.copyfileobj(source, output, length=1024 * 1024)
    destination.chmod(0o555)


class CLIUpdater:
    def __init__(self, data, bundled_version, apply, idle, lock, notify, *, uid=10001,
                 check_interval=AUTO_CHECK_INTERVAL, initial_delay=AUTO_CHECK_INITIAL_DELAY,
                 arch=None):
        version_tuple(bundled_version)
        self.arch = detect_arch(arch)
        self.manifest = ARCH_RELEASE_SPECS[self.arch]["manifest"]
        self.data = data
        self.directory = data / "cli"
        self.metadata = data / "app/cli-selection.json"
        self.bundled = {"version": bundled_version, "sha512": None}
        self.current = dict(self.bundled)
        self.previous = None
        self.latest = None
        self.stage = "idle"
        self.message = ""
        self.task = None
        self.apply = apply
        self.idle = idle
        self.lock = lock
        self.notify = notify
        self.uid = uid
        self.check_interval = check_interval
        self.initial_delay = initial_delay
        self.last_checked_at = None
        self.notified_version = None
        self.monitor_task = None

    def path(self, selection):
        version_tuple(selection["version"])
        digest = selection["sha512"]
        if digest is None and selection == self.bundled:
            return Path("/usr/local/bin/agy")
        if not isinstance(digest, str) or not re.fullmatch(r"[a-f0-9]{128}", digest):
            raise ValueError("Invalid saved digest")
        return self.directory / digest

    def snapshot(self):
        return {"current": self.current["version"],
                "latest": self.latest["version"] if self.latest else None,
                "previous": self.previous["version"] if self.previous else None,
                "stage": self.stage, "message": self.message,
                "checked": self.last_checked_at,
                "busy": self.task is not None and not self.task.done(),
                "available": bool(self.latest and version_tuple(self.latest["version"]) > version_tuple(self.current["version"]))}

    def save(self):
        self.metadata.parent.mkdir(parents=True, exist_ok=True)
        payload = {"current": self.current, "previous": self.previous}
        if self.notified_version:
            payload["notified_version"] = self.notified_version
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(dir=self.metadata.parent, mode="w", delete=False) as output:
                temporary = Path(output.name)
                os.chmod(temporary, 0o600)
                json.dump(payload, output)
                output.flush()
                os.fsync(output.fileno())
            temporary.replace(self.metadata)
        finally:
            if temporary:
                temporary.unlink(missing_ok=True)

    async def probe(self, binary, version):
        with tempfile.TemporaryDirectory(dir=self.directory, prefix=".probe-") as root:
            root = Path(root)
            os.chown(root, self.uid, self.uid)
            env = {"HOME": str(root), "PATH": "/usr/local/bin:/usr/bin:/bin", "LANG": "C.UTF-8"}
            identity = {"user": self.uid, "group": self.uid, "extra_groups": (), "umask": 0o077}
            launcher = ("/usr/bin/setpriv", "--no-new-privs", str(binary))
            process = await asyncio.create_subprocess_exec(
                *launcher, "--version", env=env, cwd=root, **identity,
                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL,
                start_new_session=True,
            )
            try:
                output, _ = await asyncio.wait_for(process.communicate(), 15)
                if process.returncode != 0 or output.decode().strip() != version:
                    raise ValueError("Version check failed")
            finally:
                await stop_process(process, process_group=True)
            process = await asyncio.create_subprocess_exec(
                *launcher, "acp", "--sandbox", "--disable-telemetry", "--gemini-dir", str(root / ".gemini"),
                env=env, cwd=root, **identity, stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL,
                start_new_session=True,
            )
            client = ACP(process, lambda _: None, None, process_group=True)
            try:
                result = await client.request("initialize", {
                    "protocolVersion": 1, "clientCapabilities": {},
                }, timeout=30)
                if result.get("protocolVersion") != 1 or result.get("agentInfo", {}).get("version") != version:
                    raise ValueError("ACP compatibility check failed")
            finally:
                await client.close()

    async def validate_saved(self, selection):
        binary = self.path(selection)
        if binary.is_symlink() or not binary.is_file():
            raise ValueError("Missing executable")
        info = binary.stat()
        if info.st_uid != 0 or info.st_mode & 0o022:
            raise ValueError("Executable is not protected")
        if selection["sha512"] is not None:
            digest = await asyncio.to_thread(self.hash_file, binary)
            if digest != selection["sha512"]:
                raise ValueError("Saved executable digest mismatch")
        await self.probe(binary, selection["version"])

    @staticmethod
    def hash_file(path):
        with path.open("rb") as stream:
            return hashlib.file_digest(stream, "sha512").hexdigest()

    async def restore(self):
        if self.directory.is_symlink():
            raise ValueError("CLI directory must not be a symlink")
        self.directory.mkdir(mode=0o755, exist_ok=True)
        os.chown(self.directory, 0, 0)
        self.directory.chmod(0o755)
        if not self.metadata.exists():
            self.apply(self.path(self.current), self.current["version"])
            self.prune()
            return
        try:
            saved = json.loads(self.metadata.read_text())
            notified = saved.get("notified_version")
            if notified:
                try:
                    version_tuple(notified)
                    self.notified_version = notified
                except ValueError:
                    pass
            candidates = [saved.get("current"), saved.get("previous")]
            for selection in candidates:
                if not selection:
                    continue
                if version_tuple(selection["version"]) < version_tuple(self.bundled["version"]):
                    continue
                try:
                    await self.validate_saved(selection)
                except (ACPError, OSError, ValueError, TimeoutError, RuntimeError):
                    continue
                self.current = selection
                other = saved.get("previous")
                self.previous = dict(self.bundled) if selection != self.bundled else None
                if other and other != selection and version_tuple(other["version"]) >= version_tuple(self.bundled["version"]):
                    self.previous = other
                self.apply(self.path(self.current), self.current["version"])
                if selection != saved.get("current"):
                    self.save()
                    self.notify("CLI 시작 검사에 실패해 이전 버전으로 복구했습니다.")
                self.prune()
                return
        except (OSError, ValueError, KeyError, TypeError):
            pass
        self.current, self.previous = dict(self.bundled), None
        self.apply(self.path(self.current), self.current["version"])
        self.save()
        self.prune()
        self.notify("저장된 CLI를 사용할 수 없어 앱 기본 CLI로 복구했습니다.")

    def prune(self):
        keep = {item["sha512"] for item in (self.current, self.previous) if item}
        for binary in self.directory.iterdir():
            if re.fullmatch(r"[a-f0-9]{128}", binary.name) and binary.name not in keep and binary.is_file():
                try:
                    binary.unlink()
                except OSError:
                    pass

    def start(self, action):
        if self.task and not self.task.done():
            return False
        self.task = asyncio.create_task(self.run(action))
        return True

    async def check(self, client):
        async with client.get(self.manifest, allow_redirects=False, timeout=ClientTimeout(total=30)) as response:
            if response.status != 200:
                raise ValueError("Release feed unavailable")
            data = bytearray()
            async for chunk in response.content.iter_chunked(4096):
                data.extend(chunk)
                if len(data) > 16_384:
                    raise ValueError("Release feed too large")
            self.latest = release(json.loads(data), arch=self.arch)
            self.last_checked_at = datetime.now(timezone.utc).isoformat()

    def notify_available_once(self):
        if not self.latest or version_tuple(self.latest["version"]) <= version_tuple(self.current["version"]):
            return False
        latest_version = self.latest["version"]
        if self.notified_version == latest_version:
            return False
        self.notified_version = latest_version
        try:
            self.save()
        except OSError:
            pass
        self.notify(f"CLI {latest_version} 업데이트가 있습니다. 설정 → CLI 업데이트에서 적용하세요.")
        return True

    async def check_once_background(self):
        if self.task and not self.task.done():
            return
        try:
            async with ClientSession(trust_env=False, timeout=ClientTimeout(total=30)) as client:
                await self.check(client)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            print("CLI auto-check skipped:", type(exc).__name__, flush=True)
            return
        if self.task and not self.task.done():
            return
        if self.latest and version_tuple(self.latest["version"]) > version_tuple(self.current["version"]):
            self.notify_available_once()
            if self.stage == "idle" and (
                not self.message
                or self.message == "최신 버전을 사용 중입니다."
                or self.message.startswith("새 CLI 버전")
            ):
                self.message = f"새 CLI 버전({self.latest['version']})을 사용할 수 있습니다."
        elif self.stage == "idle" and self.message.startswith("새 CLI 버전"):
            self.message = ""

    def start_monitor(self):
        if self.check_interval is None or self.check_interval <= 0:
            return
        if self.monitor_task and not self.monitor_task.done():
            return
        self.monitor_task = asyncio.create_task(self.monitor_loop())

    async def monitor_loop(self):
        if self.initial_delay > 0:
            await asyncio.sleep(self.initial_delay)
        while True:
            await self.check_once_background()
            await asyncio.sleep(self.check_interval)

    async def download(self, client, candidate):
        self.stage = "downloading"
        with tempfile.TemporaryDirectory(dir=self.directory, prefix=".download-") as root:
            root = Path(root)
            archive = root / "cli.tgz"
            digest = hashlib.sha512()
            size = 0
            async with client.get(candidate["url"], allow_redirects=False) as response:
                if response.status != 200:
                    raise ValueError("Download unavailable")
                with archive.open("xb") as output:
                    async for chunk in response.content.iter_chunked(1024 * 1024):
                        size += len(chunk)
                        if size > MAX_ARCHIVE:
                            raise ValueError("Download too large")
                        digest.update(chunk)
                        output.write(chunk)
            self.stage = "verifying"
            if digest.hexdigest() != candidate["sha512"]:
                raise ValueError("Release digest mismatch")
            binary = root / "agy"
            await asyncio.to_thread(extract_binary, archive, binary)
            # The unprivileged probe needs traversal, never directory write access.
            root.chmod(0o755)
            self.stage = "validating"
            await self.probe(binary, candidate["version"])
            # Archive digest and extracted-binary digest are deliberately distinct.
            executable_digest = await asyncio.to_thread(self.hash_file, binary)
            target = self.directory / executable_digest
            if target.is_symlink():
                raise ValueError("Invalid executable destination")
            binary.replace(target)
            return {"version": candidate["version"], "sha512": executable_digest}

    async def activate(self, selection):
        self.stage = "waiting"
        while True:
            async with self.lock:
                if self.idle():
                    old, previous = self.current, self.previous
                    self.current, self.previous = selection, old
                    try:
                        self.save()
                        self.apply(self.path(selection), selection["version"])
                    except Exception:
                        self.current, self.previous = old, previous
                        self.save()
                        self.apply(self.path(old), old["version"])
                        raise
                    self.prune()
                    return
            await asyncio.sleep(1)

    async def run(self, action):
        self.message = ""
        try:
            async with ClientSession(trust_env=False, timeout=ClientTimeout(total=300)) as client:
                if action == "rollback":
                    if not self.previous:
                        raise ValueError("No previous version")
                    selection = dict(self.previous)
                    rolled_from = self.current["version"]
                    self.stage = "validating"
                    await self.validate_saved(selection)
                    await self.activate(selection)
                    self.notified_version = rolled_from
                    try:
                        self.save()
                    except OSError:
                        pass
                else:
                    self.stage = "checking"
                    await self.check(client)
                    if version_tuple(self.latest["version"]) <= version_tuple(self.current["version"]):
                        self.stage, self.message = "idle", "최신 버전을 사용 중입니다."
                        return
                    if action == "check":
                        self.stage, self.message = "idle", f"새 CLI 버전({self.latest['version']})을 사용할 수 있습니다."
                        self.notify_available_once()
                        return
                    selection = await self.download(client, dict(self.latest))
                    await self.activate(selection)
            self.stage, self.message = "idle", f"CLI {self.current['version']} 적용을 완료했습니다."
            self.notify(self.message)
        except asyncio.CancelledError:
            raise
        except Exception:
            # Never expose server responses, exception strings or environment data.
            if action == "check":
                self.stage, self.message = "failed", "CLI 최신 버전을 확인하지 못했습니다. 잠시 후 다시 시도하세요."
            else:
                self.stage, self.message = "failed", "CLI 업데이트를 완료하지 못했습니다. 현재 버전을 확인하고 다시 시도하세요."
                self.notify(self.message)

    async def close(self):
        tasks = [task for task in (self.monitor_task, self.task) if task and not task.done()]
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
