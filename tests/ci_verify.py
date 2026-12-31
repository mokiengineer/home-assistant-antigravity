#!/usr/bin/env python3
"""Cross-platform and in-container verification suite for Antigravity for HA.

Host mode (no --in-container):
  Uses real aiohttp/PyYAML if installed, or minimal stubs so unit tests run on any dev host.

In-container mode (--in-container --expect-machine <x86_64|aarch64>):
  Requires real aiohttp, real PyYAML, Linux O_NOFOLLOW, and the bundled `agy` binary.
  Verifies:
    - platform.machine() matches expected architecture
    - real `agy --version` and `CLIUpdater.probe()` (`agy acp --sandbox` initialize handshake as uid 10001)
    - `server.create_app(...)` starts and serves HTTP 200 ok on `/health`
"""

import argparse
import asyncio
import json
import logging
import os
from pathlib import Path
import platform
import re
import subprocess
import sys
import tempfile
import types
import zipfile


def _install_aiohttp_stub_if_missing(in_container):
    try:
        import aiohttp  # noqa: F401
        return
    except ImportError:
        if in_container:
            raise
    mod = types.ModuleType("aiohttp")

    class ClientError(Exception):
        pass

    class ClientSession:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

    class ClientTimeout:
        def __init__(self, *args, **kwargs):
            pass

    class _HTTPException(Exception):
        pass

    web = types.SimpleNamespace(
        HTTPBadRequest=_HTTPException,
        HTTPForbidden=_HTTPException,
        HTTPNotFound=_HTTPException,
        HTTPBadGateway=_HTTPException,
        HTTPConflict=_HTTPException,
        HTTPRequestEntityTooLarge=_HTTPException,
        RequestKey=lambda name, typ: (name, typ),
        Response=lambda **kw: kw,
        json_response=lambda data, **kw: {"json": data, **kw},
        Application=object,
        AppRunner=object,
        UnixSite=object,
        middleware=lambda fn: fn,
    )
    mod.ClientError = ClientError
    mod.ClientSession = ClientSession
    mod.ClientTimeout = ClientTimeout
    mod.web = web
    sys.modules["aiohttp"] = mod


def test_cli_update_arches(cli_update):
    assert cli_update.detect_arch("x86_64") == "amd64"
    assert cli_update.detect_arch("AMD64") == "amd64"
    assert cli_update.detect_arch("aarch64") == "arm64"
    assert cli_update.detect_arch("arm64") == "arm64"
    try:
        cli_update.detect_arch("riscv64")
        raise AssertionError("Expected ValueError for unsupported arch")
    except ValueError:
        pass

    amd64_digest = "a" * 128
    arm64_digest = "b" * 128
    amd64_rel = {
        "version": "1.6.4",
        "url": "https://storage.googleapis.com/antigravity-public/antigravity-cli/1.6.4-4620199824064512/linux-x64/cli_linux_x64.tar.gz",
        "sha512": amd64_digest,
    }
    arm64_rel = {
        "version": "1.6.4",
        "url": "https://storage.googleapis.com/antigravity-public/antigravity-cli/1.6.4-4620199824064512/linux-arm/cli_linux_arm64.tar.gz",
        "sha512": arm64_digest,
    }
    assert cli_update.release(amd64_rel, arch="amd64")["sha512"] == amd64_digest
    assert cli_update.release(arm64_rel, arch="arm64")["sha512"] == arm64_digest

    # Reject cross-architecture URLs
    for rel, wrong_arch in ((amd64_rel, "arm64"), (arm64_rel, "amd64")):
        try:
            cli_update.release(rel, arch=wrong_arch)
            raise AssertionError(f"Expected ValueError for {wrong_arch} with mismatched URL")
        except ValueError:
            pass

    # Reject bad digest
    try:
        cli_update.release({**arm64_rel, "sha512": "xyz"}, arch="arm64")
        raise AssertionError("Expected ValueError for bad digest")
    except ValueError:
        pass

    print("PASS: cli_update architecture detection & release validation")


def test_connections(connections):
    assert connections.load_external_mcp_servers({}) == []
    assert connections.load_external_mcp_servers({"mcp_servers": []}) == []
    assert connections.load_external_mcp_servers({"mcp_servers": "bad"}) == []

    # Nested mcp.servers takes priority and must not fall back to stale mcp_servers
    assert connections.load_external_mcp_servers({
        "mcp": {"servers": [{"name": "ha-mcp", "url": "http://a0d7b954-ha-mcp:9583/private_abc"}]},
        "mcp_servers": [{"name": "stale", "url": "https://example.com/stale"}],
    }) == [{"name": "ha-mcp", "url": "http://a0d7b954-ha-mcp:9583/private_abc", "bearer_token": ""}]
    assert connections.load_external_mcp_servers({
        "mcp": {"servers": []},
        "mcp_servers": [{"name": "stale", "url": "https://example.com/stale"}],
    }) == []
    assert connections.load_external_mcp_servers({
        "mcp": {},
        "mcp_servers": [{"name": "stale", "url": "https://example.com/stale"}],
    }) == []

    # Legacy flat fallback + no secret leakage in logs
    logs = []
    handler = logging.Handler()
    handler.emit = lambda record: logs.append(record.getMessage())
    connections.LOGGER.addHandler(handler)
    connections.LOGGER.setLevel(logging.WARNING)
    secret_url = "https://example.com/SUPER_SECRET_PATH_999"
    secret_tok = "SUPER_SECRET_TOKEN_888"
    try:
        bad = connections.load_external_mcp_servers({
            "mcp_servers": [
                "not-a-dict",
                {"name": "ha-native", "url": secret_url},
                {"name": "HA-NATIVE", "url": secret_url},
                {"name": "dup", "url": "https://example.com/ok"},
                {"name": "DUP", "url": secret_url},
                {"name": "sup", "url": "http://supervisor/core/api/mcp"},
                {"name": "sup_ip", "url": "http://172.30.32.2:9124/api"},
                {"name": "ctrl_tok", "url": "https://example.com/ok", "bearer_token": f"{secret_tok}\r\nX: 1"},
            ]
        })
    finally:
        connections.LOGGER.removeHandler(handler)
    assert len(bad) == 1 and bad[0]["name"] == "dup"
    joined = "\n".join(logs)
    assert "SUPER_SECRET_PATH_999" not in joined and "SUPER_SECRET_TOKEN_888" not in joined

    # SSH nested + legacy fallback
    assert connections.resolve_ssh_options({
        "ssh": {"host": " ha.local ", "port": 2222, "user": " ha ", "host_key": " ssh-ed25519 AAAA "}
    }) == ("ha.local", 2222, "ha", "ssh-ed25519 AAAA")
    assert connections.resolve_ssh_options({
        "ssh": {},
        "ssh_host": "stale.local",
        "ssh_port": 9999,
        "ssh_user": "stale",
        "ssh_host_key": "ssh-ed25519 STALE",
    }) == ("", 22, "root", "")
    assert connections.resolve_ssh_options({
        "ssh_host": "legacy.local",
        "ssh_port": 2022,
        "ssh_user": "admin",
        "ssh_host_key": "ssh-ed25519 CCCC",
    }) == ("legacy.local", 2022, "admin", "ssh-ed25519 CCCC")

    # SSE JSON-RPC parsing
    sse = (
        'event: message\r\n'
        'data: {"jsonrpc":"2.0","method":"notifications/progress","params":{}}\r\n\r\n'
        'event: message\r\n'
        'data: {"jsonrpc":"2.0","id":2,\r\n'
        'data: "result":{"tools":[]}}\r\n\r\n'
    )
    assert connections.parse_sse_jsonrpc(sse, 2) == {"jsonrpc": "2.0", "id": 2, "result": {"tools": []}}
    assert connections.parse_sse_jsonrpc('data:{"jsonrpc":"2.0","id":0,"result":{"zero":true}}\n\n', 0)["result"] == {"zero": True}
    assert connections.parse_sse_jsonrpc(sse, 99) is None

    # Session ID & redirect helpers
    assert connections._valid_session_id("abc-123_session") == "abc-123_session"
    assert connections._valid_session_id("has space") == ""
    assert connections._same_origin_redirect("http://a0d7b954-ha-mcp:9583/mcp", "/mcp/") == "http://a0d7b954-ha-mcp:9583/mcp/"
    assert connections._same_origin_redirect("https://example.com/mcp", "https://evil.example/mcp/") == ""
    print("PASS: connections (MCP, SSH, SSE, session/redirect)")


def test_ha_file_guard(ha_file_guard, worker_dir):
    denied = [
        {"toolCall": {"name": "write_file", "args": {"Path": "/config/.storage/auth"}}, "cwd": "/"},
        {"toolCall": {"name": "edit_file", "args": {"Path": "/config/secrets.yaml"}}, "cwd": "/"},
        {"toolCall": {"name": "write_file", "args": {"Path": "/config/home-assistant_v2.db-wal"}}, "cwd": "/"},
        {"toolCall": {"name": "write_file", "args": {"Path": "/data/agent/.gemini/config/hooks.json"}}, "cwd": "/"},
        {"toolCall": {"name": "run_command", "args": {"CommandLine": "cd /config && rm -rf .storage"}}, "cwd": "/data/workspaces/c1"},
        {"toolCall": {"name": "run_command", "args": {"CommandLine": "rm /config/configuration.yaml"}}, "cwd": "/"},
        {"toolCall": {"name": "run_command", "args": {"CommandLine": "echo x >> /config/secrets.yaml"}}, "cwd": "/"},
        {"toolCall": {"name": "run_command", "args": {"CommandLine": "rm -rf /config/packages/*"}}, "cwd": "/"},
        {"toolCall": {"name": "run_command", "args": {"CommandLine": "find /config -delete"}}, "cwd": "/"},
    ]
    allowed = [
        {"toolCall": {"name": "edit_file", "args": {"Path": "/config/configuration.yaml"}}, "cwd": "/"},
        {"toolCall": {"name": "run_command", "args": {"CommandLine": "ls -la /config/.storage"}}, "cwd": "/"},
        {"toolCall": {"name": "run_command", "args": {"CommandLine": "cat /config/configuration.yaml > /tmp/copy.yaml"}}, "cwd": "/"},
        {"toolCall": {"name": "run_command", "args": {"CommandLine": "rm /config/packages/temp_test.yaml"}}, "cwd": "/"},
        {"toolCall": {"name": "run_command", "args": {"CommandLine": "mv /config/configuration.yaml.tmp /config/configuration.yaml"}}, "cwd": "/"},
    ]
    for case in denied:
        assert ha_file_guard.evaluate_payload(case)["decision"] == "deny", f"Expected DENY: {case}"
    for case in allowed:
        assert ha_file_guard.evaluate_payload(case)["decision"] == "allow", f"Expected ALLOW: {case}"

    guard_script = worker_dir / "ha_file_guard.py"
    proc = subprocess.run(
        [sys.executable, str(guard_script)],
        input="{not valid json",
        text=True,
        capture_output=True,
        check=False,
    )
    assert proc.returncode == 0
    assert json.loads(proc.stdout)["decision"] == "deny"
    print("PASS: ha_file_guard (blocked/allowed + fail-closed subprocess)")


def test_ha_worker_and_server(ha_worker, server):
    assert ha_worker.is_tracked_relpath("configuration.yaml") is True
    assert ha_worker.is_tracked_relpath(".storage/lovelace.tablet") is True
    assert ha_worker.is_tracked_relpath("secrets.yaml") is False
    assert ha_worker.is_tracked_relpath(".storage/auth") is False
    assert ha_worker.is_tracked_relpath("../escape.yaml") is False

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "config"
        backups = Path(tmp) / "backups"
        (root / "packages").mkdir(parents=True)
        (root / ".storage").mkdir(parents=True)
        orig_cfg = "homeassistant:\n  name: Home\n"
        (root / "configuration.yaml").write_text(orig_cfg, encoding="utf-8")
        (root / "packages" / "old.yaml").write_text("light: []\n", encoding="utf-8")
        (root / "secrets.yaml").write_text("token: KEEP_ME\n", encoding="utf-8")
        (root / ".storage" / "auth").write_text("{}\n", encoding="utf-8")

        old_root, old_backups = ha_worker.ROOT, ha_worker.BACKUPS
        ha_worker.ROOT = root
        ha_worker.BACKUPS = backups
        try:
            before, backup_path = ha_worker.snapshot(1)
            (root / "configuration.yaml").write_text("homeassistant:\n  name: Updated\n", encoding="utf-8")
            (root / "packages" / "new.yaml").write_text("sensor: []\n", encoding="utf-8")
            (root / "packages" / "old.yaml").unlink()
            after = ha_worker.inventory()
            changed = sorted(k for k in before.keys() | after.keys() if before.get(k) != after.get(k))
            diff_data = ha_worker.build_diff(backup_path, before, after, changed)
            assert diff_data["total"] == 3 and "KEEP_ME" not in json.dumps(diff_data)

            res = ha_worker.restore_backup(1)
            assert res["restored"] == 2 and res["removed"] == 1
            assert (root / "configuration.yaml").read_text(encoding="utf-8") == orig_cfg
            assert (root / "packages" / "old.yaml").is_file()
            assert not (root / "packages" / "new.yaml").exists()
            assert (backups / res["safety_backup"]).is_file()

            bad_zip = backups / "turn-000000000002.zip"
            with zipfile.ZipFile(bad_zip, "w") as z:
                z.writestr("secrets.yaml", "evil")
            try:
                ha_worker.restore_backup(2)
                raise AssertionError("Expected ValueError for disallowed archive entry")
            except ValueError:
                pass
        finally:
            ha_worker.ROOT = old_root
            ha_worker.BACKUPS = old_backups

        # Worker notifications, orchestrator options, hooks registration
        data = Path(tmp) / "data"
        (data / "app").mkdir(parents=True)
        (data / "agent").mkdir(parents=True)
        w = server.Worker(data, ("echo",), {}, None)
        try:
            assert w.notification_mode() == "errors"
            assert w.should_notify_turn("completed") is False
            assert w.should_notify_turn("failed") is True
            w.ensure_hooks_config()
            hooks = json.loads((data / "agent/.gemini/config/hooks.json").read_text(encoding="utf-8"))
            assert hooks["ha-file-guard"] == server.HA_FILE_GUARD_HOOK
            w.sync_cli_orchestrator_settings("Gemini Neon (XHigh)", "Gemini Helium (Low)")
            settings = json.loads((data / "agent/.gemini/antigravity-cli/settings.json").read_text(encoding="utf-8"))
            assert settings["orchestrator"] == {
                "planner": "Gemini Neon (XHigh)",
                "executor": "Gemini Helium (Low)",
            }

            # Default config cache captured from session/new pre-populates new chats
            raw_new_result = {
                "configOptions": [
                    {
                        "id": "model",
                        "type": "select",
                        "currentValue": "gemini-neon",
                        "options": [
                            {"value": "gemini-neon", "name": "Gemini Neon"},
                            {"value": "orchestrator", "name": "Orchestrator (Neon)"},
                        ],
                    },
                    {
                        "id": "thought_level",
                        "type": "select",
                        "currentValue": "high",
                        "options": [
                            {"value": "low", "name": "Low"},
                            {"value": "high", "name": "High"},
                        ],
                    },
                    {
                        "id": "mode",
                        "type": "select",
                        "currentValue": "default",
                        "options": [
                            {"value": "default", "name": "Default"},
                            {"value": "accept-edits", "name": "Accept edits"},
                        ],
                    },
                ]
            }
            defaults = server.Worker.default_options_from(raw_new_result)
            assert defaults["mode"]["current"] == "full"
            assert defaults["mode"]["choices"][0]["value"] == "full"
            w.save_default_config_cache(defaults)

            w.write("INSERT INTO chats(id,title,session) VALUES ('other','Other','sess-other')")
            w.write("INSERT INTO chats(id,title,session) VALUES ('newchat','New','' )")
            w.write("INSERT INTO chats(id,title,session) VALUES ('legacy','Legacy','sess-legacy')")
            other_opts = {
                **defaults,
                "model": {**defaults["model"], "current": "orchestrator"},
            }
            w.save_config_cache("other", other_opts)

            new_snap = w.snapshot("newchat")
            assert new_snap["model_name"] == "Gemini Neon"
            assert new_snap["config_cached"] is True
            assert new_snap["config_options"]["model"]["current"] == "gemini-neon"
            assert new_snap["config_options"]["thought_level"]["current"] == "high"
            assert new_snap["config_options"]["mode"]["current"] == "full"
            assert w.has_authoritative_config_cache("legacy") is False

            rev_before_clear = w.revision
            server.clear_config_caches(w)
            assert w.revision > rev_before_clear
            assert w.default_model_name() == ""
            assert w._read_config_cache("default_config_options_cache") == {}
            assert w._read_config_cache("config_options_cache") == {}
            assert w.has_authoritative_config_cache("other") is False
            assert w.has_authoritative_config_cache("newchat") is False
        finally:
            w.db.close()

    print("PASS: ha_worker (snapshot/diff/restore) & server (notifications/hooks/orchestrator/config cache)")


def test_verification_handling(acp, connections, server):
    # Allowlist & rejection
    assert acp.safe_verification_url("https://accounts.google.com/signin/continue?sarp=1") == (
        "https://accounts.google.com/signin/continue?sarp=1"
    )
    assert acp.safe_verification_url("https://myaccount.google.com/age-verification") == (
        "https://myaccount.google.com/age-verification"
    )
    assert acp.safe_verification_url("https://g.co/verify") == "https://g.co/verify"
    assert acp.safe_verification_url(
        "https://accounts.google.com/o/oauth2/auth?client_id=1", exclude_oauth=True
    ) is None
    for bad_url in (
        "http://accounts.google.com/signin/continue",
        "https://evil.example/accounts.google.com",
        "https://user:pass@accounts.google.com/signin/continue",
        "https://accounts.google.com:8443/signin/continue",
        "javascript:alert(1)",
        "",
        None,
    ):
        assert acp.safe_verification_url(bad_url) is None, f"Should reject: {bad_url!r}"

    # Extraction from ANSI text, nested JSON-RPC error.data, and trailing punctuation
    ansi_text = "\x1b[33mVerification Required\x1b[0m: open (https://accounts.google.com/signin/continue?a=1&b=2)."
    assert acp.has_verification_signal(ansi_text) is True
    assert acp.extract_verification_url(ansi_text, exclude_oauth=True) == (
        "https://accounts.google.com/signin/continue?a=1&b=2"
    )
    nested_err = {
        "code": -32000,
        "message": "Request blocked",
        "data": {
            "details": [
                {
                    "reason": "VALIDATION_REQUIRED",
                    "metadata": {
                        "oauth": "https://accounts.google.com/o/oauth2/auth?client_id=abc",
                        "validation_url": "https://accounts.google.com/signin/continue?token=xyz",
                    },
                }
            ]
        },
    }
    assert acp.has_verification_signal(nested_err) is True
    assert acp.extract_verification_url(nested_err, exclude_oauth=True) == (
        "https://accounts.google.com/signin/continue?token=xyz"
    )
    # Host priority: accounts.google.com > myaccount.google.com > g.co
    mixed = "See https://g.co/verify or https://myaccount.google.com/age-verification or https://accounts.google.com/signin/continue?p=1"
    assert acp.extract_verification_url(mixed, exclude_oauth=True) == (
        "https://accounts.google.com/signin/continue?p=1"
    )

    # Reply detection positive cases
    assert acp.detect_verification_reply("Verification Required") == (True, None)
    assert acp.detect_verification_reply(
        "⚠️ **Verification Required**\nPlease open https://accounts.google.com/signin/continue?t=1"
    ) == (True, "https://accounts.google.com/signin/continue?t=1")
    assert acp.detect_verification_reply(
        "",
        stderr_text="403 VALIDATION_REQUIRED https://accounts.google.com/signin/continue?s=2",
    ) == (True, "https://accounts.google.com/signin/continue?s=2")
    assert acp.detect_verification_reply(
        "Please verify your account to continue.",
    ) == (True, None)
    assert acp.detect_verification_reply(
        "Verification Required: Please verify your account to use Antigravity.",
    ) == (True, None)
    assert acp.detect_verification_reply(
        "Error: Verification Required",
    ) == (True, None)

    # Reply detection negative cases (normal replies & explanatory prose)
    assert acp.detect_verification_reply(
        "Verification Required is an error caused by Google account checks.",
    ) == (False, None)
    assert acp.detect_verification_reply(
        "Verification Required\nHere is how to fix it.",
        has_summary=True,
    ) == (False, None)
    assert acp.detect_verification_reply(
        "이 오류는 Verification Required 상태로 Google 2차 확인이 필요합니다.",
    ) == (False, None)
    assert acp.detect_verification_reply(
        "All lights are turned off.",
        stderr_text="",
        has_summary=True,
    ) == (False, None)

    # ACP.read() raises VerificationRequired on VALIDATION_REQUIRED error, keeps ACPError otherwise
    async def check_acp_read():
        class FakeReader:
            def __init__(self, lines):
                self._lines = list(lines)

            async def readline(self):
                return self._lines.pop(0) if self._lines else b""

        class FakeStderr:
            async def read(self, _n):
                return b""

        async def run_one(err_payload):
            line = (json.dumps({"jsonrpc": "2.0", "id": 1, "error": err_payload}) + "\n").encode()
            proc = types.SimpleNamespace(stdout=FakeReader([line]), stderr=FakeStderr())
            client = acp.ACP(proc, lambda _: None, None)
            loop = asyncio.get_running_loop()
            fut = loop.create_future()
            client.pending[1] = fut
            await client.reader
            if client.stderr_reader is not None:
                await client.stderr_reader
            return fut.exception()

        ver_exc = await run_one(nested_err)
        assert isinstance(ver_exc, acp.VerificationRequired), f"Expected VerificationRequired, got {ver_exc!r}"
        assert ver_exc.url == "https://accounts.google.com/signin/continue?token=xyz"

        plain_exc = await run_one({"code": -32603, "message": "Internal error"})
        assert type(plain_exc) is acp.ACPError, f"Expected ACPError, got {plain_exc!r}"

    asyncio.run(check_acp_read())

    # Worker.snapshot() sanitizes verification URLs
    with tempfile.TemporaryDirectory() as tmp:
        data = Path(tmp) / "data"
        (data / "app").mkdir(parents=True)
        (data / "agent").mkdir(parents=True)
        w = server.Worker(data, ("echo",), {}, None)
        try:
            with w.db:
                w.db.execute("INSERT INTO chats(id,title) VALUES ('c1','Test')")
                w.db.execute(
                    "INSERT INTO turns(chat,prompt,reply,status,detail,verification) VALUES (?,?,?,?,?,?)",
                    (
                        "c1", "hi", "Verification Required", "failed",
                        "Google 계정 2차 확인이 필요합니다.",
                        json.dumps({"url": "https://evil.example/steal"}),
                    ),
                )
                w.db.execute(
                    "INSERT INTO turns(chat,prompt,reply,status,detail,verification) VALUES (?,?,?,?,?,?)",
                    (
                        "c1", "hi2", "Verification Required", "failed",
                        "Google 계정 2차 확인이 필요합니다.",
                        json.dumps({"url": "https://accounts.google.com/signin/continue?ok=1"}),
                    ),
                )
            snap = w.snapshot("c1")
            assert snap["turns"][0]["verification"] == {"url": None}
            assert snap["turns"][1]["verification"] == {
                "url": "https://accounts.google.com/signin/continue?ok=1"
            }
        finally:
            w.db.close()

    # Persistent notification summary for secondary verification has no URL
    payload = connections.notice_payload({
        "turn": 7,
        "chat": "abcdef1234567890",
        "status": "failed",
        "detail": "Google 계정 2차 확인이 필요합니다.",
        "summary": "",
        "reply": "",
        "created_at": "2026-12-28T00:00:00Z",
    })
    assert "2차 확인" in payload["message"] and "https://" not in payload["message"]
    print("PASS: verification detection, ACP handling, snapshot sanitization & notice")


def test_generated_media(server):
    import base64
    from urllib.parse import quote

    png_bytes = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDRfake-png-1"
    png_bytes_2 = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDRfake-png-2"
    png_bytes_3 = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDRfake-png-3"
    jpg_bytes = b"\xff\xd8\xff\xe0fake-jpeg"
    gif_bytes = b"GIF89afake-gif"
    webp_bytes = b"RIFF\x10\x00\x00\x00WEBPfake"

    assert server.detect_image_type(png_bytes) == ("image/png", ".png")
    assert server.detect_image_type(jpg_bytes) == ("image/jpeg", ".jpg")
    assert server.detect_image_type(gif_bytes) == ("image/gif", ".gif")
    assert server.detect_image_type(webp_bytes) == ("image/webp", ".webp")
    for bad in (b"", b"<svg></svg>", b"<html>hi</html>", b"plain text"):
        assert server.detect_image_type(bad) is None

    def file_uri(path):
        posix = path.resolve().as_posix()
        return "file://" + ("" if posix.startswith("/") else "/") + quote(posix, safe="/:")

    with tempfile.TemporaryDirectory() as tmp:
        data = Path(tmp) / "data"
        chat = "a" * 32
        ws = data / "workspaces" / chat
        gemini_img_dir = data / "agent" / ".gemini" / "images"
        outside_dir = Path(tmp) / "outside"
        (data / "app").mkdir(parents=True)
        ws.mkdir(parents=True)
        gemini_img_dir.mkdir(parents=True)
        outside_dir.mkdir(parents=True)

        img_ws = ws / "chart.png"
        img_ws.write_bytes(png_bytes)
        img_gemini = gemini_img_dir / "diagram.png"
        img_gemini.write_bytes(png_bytes_2)
        img_bare = ws / "bare.jpg"
        img_bare.write_bytes(jpg_bytes)
        img_cfg = ws / "configuration.yaml"
        img_cfg.write_text("homeassistant: {}\n", encoding="utf-8")
        img_outside = outside_dir / "secret.png"
        img_outside.write_bytes(png_bytes_3)
        allowed_tmp = Path(tmp) / "allowed_tmp"
        allowed_tmp.mkdir(parents=True)
        orig_gettempdir = tempfile.gettempdir
        tempfile.gettempdir = lambda: str(allowed_tmp)

        w = server.Worker(data, ("echo",), {}, None)
        try:
            with w.db:
                w.db.execute("INSERT INTO chats(id,title) VALUES (?, 'Media Test')", (chat,))
                w.db.execute(
                    "INSERT INTO turns(chat,prompt,reply,status) VALUES (?, 'draw', '', 'running')",
                    (chat,),
                )
            turn_id = w.read("SELECT id FROM turns WHERE chat=?", chat)[0]["id"]

            reply = (
                f"![생성된 파일]({file_uri(img_ws)})\n"
                f"[생성된 파일]({img_gemini})\n"
                f"[설정]({img_cfg})\n"
                "![원격](https://example.com/remote.png)\n"
                f"![외부]({file_uri(img_outside)})\n"
                f"`![인라인코드]({file_uri(img_outside)})`\n"
                "```md\n"
                f"![코드블록]({file_uri(img_ws)})\n"
                "```\n"
                f"경로: {file_uri(img_bare)}\n"
            )
            rewritten = w.rewrite_reply_media(chat, reply)
            lines = rewritten.splitlines()
            assert re.fullmatch(rf"!\[생성된 파일\]\(api/chats/{chat}/media/[0-9a-f]{{32}}\.png\)", lines[0]), lines[0]
            assert re.fullmatch(rf"!\[생성된 파일\]\(api/chats/{chat}/media/[0-9a-f]{{32}}\.png\)", lines[1]), lines[1]
            assert re.fullmatch(rf"\[설정\]\(api/chats/{chat}/files/[0-9a-f]{{32}}\.yaml\)", lines[2]), lines[2]
            assert lines[3] == "![원격](https://example.com/remote.png)"
            assert lines[4] == f"![외부]({file_uri(img_outside)})"
            assert lines[5] == f"`![인라인코드]({file_uri(img_outside)})`"
            assert lines[7] == f"![코드블록]({file_uri(img_ws)})"

            # Bare path & ACP inline image chunk capture (with dedup)
            w.collect_bare_reply_media(chat, rewritten)
            b64_dup = base64.b64encode(png_bytes).decode()
            b64_new = base64.b64encode(png_bytes_3).decode()
            assert w._capture_acp_content(chat, {"type": "image", "data": b64_dup, "name": "dup.png"}) is False
            assert w._capture_acp_content(chat, {"type": "image", "data": b64_new, "name": "gen.png"}) is True

            media_json = w.serialize_turn_media()
            w.write("UPDATE turns SET reply=?, media=?, status='completed' WHERE id=?", rewritten, media_json, turn_id)

            snap = w.snapshot(chat)
            turn_media = snap["turns"][0]["media"]
            names = [item["name"] for item in turn_media]
            assert names == ["bare.jpg", "gen.png"], names

            # Check serving & validation
            media_name = turn_media[0]["url"].rsplit("/", 1)[1]
            served = w.media_file(chat, media_name)
            assert served == (jpg_bytes, "image/jpeg")
            assert w.media_file(chat, "../secret.png") is None
            assert w.media_file(chat, "not-a-valid-name.png") is None

            # Delete cleans up media directory
            media_dir = data / "app" / "media" / chat
            assert media_dir.is_dir()
            w.delete_chat_media(chat)
            assert not media_dir.exists()
        finally:
            tempfile.gettempdir = orig_gettempdir
            w.db.close()

    print("PASS: generated media (detect/rewrite/capture/dedup/serve/delete)")


def test_generated_downloads(server):
    from urllib.parse import quote

    svg_bytes = '<svg xmlns="http://www.w3.org/2000/svg"><text>한글</text></svg>'.encode("utf-8")
    html_bytes = "<!doctype html><html><body>한글 HTML</body></html>".encode("utf-8")
    pdf_bytes = b"%PDF-1.4\n%fake-pdf\n"
    brain_html_bytes = "<html><body>brain artifact</body></html>".encode("utf-8")
    new_csv_bytes = "name,value\n온도,23.5\n".encode("utf-8")

    assert server.validate_download_bytes(svg_bytes, ".svg") is True
    assert server.validate_download_bytes(html_bytes, ".html") is True
    assert server.validate_download_bytes(pdf_bytes, ".pdf") is True
    assert server.validate_download_bytes(b"not a pdf", ".pdf") is False
    assert server.validate_download_bytes(b"\x00binary", ".svg") is False
    assert server.validate_download_bytes(b"\xff\xfe", ".html") is False
    assert server.validate_download_bytes(b"ok", ".exe") is False

    cd_ko = server._content_disposition_attachment('한글 "report";\r\n.svg')
    assert cd_ko.startswith("attachment; ") and "\r" not in cd_ko and "\n" not in cd_ko
    assert "filename*=UTF-8''" in cd_ko

    def file_uri(path):
        posix = path.resolve().as_posix()
        return "file://" + ("" if posix.startswith("/") else "/") + quote(posix, safe="/:")

    with tempfile.TemporaryDirectory() as tmp:
        data = Path(tmp) / "data"
        chat = "b" * 32
        ws = data / "workspaces" / chat
        brain_dir = data / "agent" / ".gemini" / "antigravity" / "brain" / "conv1"
        gemini_root = data / "agent" / ".gemini"
        outside_dir = Path(tmp) / "outside"
        allowed_tmp = Path(tmp) / "allowed_tmp"
        (data / "app").mkdir(parents=True)
        ws.mkdir(parents=True)
        brain_dir.mkdir(parents=True)
        outside_dir.mkdir(parents=True)
        allowed_tmp.mkdir(parents=True)

        svg_path = ws / "aptner_local_ai_threads.svg"
        svg_path.write_bytes(svg_bytes)
        html_path = ws / "aptner_local_ai_threads.html"
        html_path.write_bytes(html_bytes)
        brain_html = brain_dir / "out.html"
        brain_html.write_bytes(brain_html_bytes)
        creds = gemini_root / "oauth_creds.json"
        creds.write_text('{"token":"SECRET"}', encoding="utf-8")
        agents_md = ws / "AGENTS.md"
        agents_md.write_text("# secret rules\n", encoding="utf-8")
        dotenv = ws / ".env"
        dotenv.write_text("KEY=SECRET\n", encoding="utf-8")
        outside_svg = outside_dir / "outside.svg"
        outside_svg.write_bytes(svg_bytes)
        extra_csv = ws / "metrics.csv"
        extra_csv.write_bytes(new_csv_bytes)

        orig_gettempdir = tempfile.gettempdir
        tempfile.gettempdir = lambda: str(allowed_tmp)
        w = server.Worker(data, ("echo",), {}, None)
        try:
            with w.db:
                w.db.execute("INSERT INTO chats(id,title) VALUES (?, 'Download Test')", (chat,))
                w.db.execute(
                    "INSERT INTO turns(chat,prompt,reply,status) VALUES (?, 'make files', '', 'running')",
                    (chat,),
                )
            turn_id = w.read("SELECT id FROM turns WHERE chat=?", chat)[0]["id"]

            reply = (
                f"[aptner_local_ai_threads.svg]({file_uri(svg_path)})\n"
                "[aptner_local_ai_threads.html](aptner_local_ai_threads.html)\n"
                f"![vec]({file_uri(svg_path)})\n"
                f"[brain]({brain_html})\n"
                f"[creds]({creds})\n"
                f"[rules]({agents_md})\n"
                f"[env]({dotenv})\n"
                f"[outside]({file_uri(outside_svg)})\n"
                f"경로: {file_uri(extra_csv)}\n"
            )
            rewritten = w.rewrite_reply_media(chat, reply)
            lines = rewritten.splitlines()
            assert re.fullmatch(rf"\[aptner_local_ai_threads\.svg\]\(api/chats/{chat}/files/[0-9a-f]{{32}}\.svg\)", lines[0]), lines[0]
            assert re.fullmatch(rf"\[aptner_local_ai_threads\.html\]\(api/chats/{chat}/files/[0-9a-f]{{32}}\.html\)", lines[1]), lines[1]
            # SVG referenced with ![] still rewrites to a download link (never inline <img>)
            assert re.fullmatch(rf"\[vec\]\(api/chats/{chat}/files/[0-9a-f]{{32}}\.svg\)", lines[2]), lines[2]
            assert re.fullmatch(rf"\[brain\]\(api/chats/{chat}/files/[0-9a-f]{{32}}\.html\)", lines[3]), lines[3]
            # Sensitive / disallowed paths stay untouched
            assert lines[4] == f"[creds]({creds})"
            assert lines[5] == f"[rules]({agents_md})"
            assert lines[6] == f"[env]({dotenv})"
            assert lines[7] == f"[outside]({file_uri(outside_svg)})"

            w.collect_bare_reply_media(chat, rewritten)
            downloads_json = w.serialize_turn_downloads()
            w.write("UPDATE turns SET reply=?, downloads=?, status='completed' WHERE id=?", rewritten, downloads_json, turn_id)

            snap = w.snapshot(chat)
            downloads = snap["turns"][0]["downloads"]
            assert [d["name"] for d in downloads] == ["metrics.csv"], downloads
            assert downloads[0]["size"] == len(new_csv_bytes)

            # Inline SVG file is downloadable with original name
            inline_svg_name = re.search(rf"api/chats/{chat}/files/([0-9a-f]{{32}}\.svg)", lines[0]).group(1)
            assert w.download_file(chat, inline_svg_name) == (svg_bytes, "aptner_local_ai_threads.svg")
            assert w.download_file(chat, "../outside.svg") is None
            assert w.download_file("c" * 32, inline_svg_name) is None

            # Workspace scanner skips hidden dotfiles and AGENTS.md
            scanned = w._scan_workspace_downloads(ws)
            scanned_names = {Path(p).name for p in scanned}
            assert "aptner_local_ai_threads.svg" in scanned_names
            assert "metrics.csv" in scanned_names
            assert "AGENTS.md" not in scanned_names
            assert ".env" not in scanned_names

            # Delete removes stored files directory
            files_dir = data / "app" / "files" / chat
            assert files_dir.is_dir()
            w.delete_chat_media(chat)
            assert not files_dir.exists()
        finally:
            tempfile.gettempdir = orig_gettempdir
            w.db.close()

    print("PASS: generated downloads (validate/rewrite/roots/serve/delete)")


def test_config_i18n_and_versions(worker_dir, server):
    config_text = (worker_dir / "config.yaml").read_text(encoding="utf-8")
    assert 'version: "0.2.27"' in config_text
    assert "- amd64" in config_text and "- aarch64" in config_text
    assert server.VERSION == "0.2.27"
    assert 'version="0.2.27"' in (worker_dir / "connections.py").read_text(encoding="utf-8")
    assert (worker_dir / "CHANGELOG.md").read_text(encoding="utf-8").startswith("# 0.2.27")

    try:
        import yaml
    except ImportError:
        yaml = None
    if yaml is not None:
        cfg = yaml.safe_load(config_text)
        assert cfg["version"] == "0.2.27"
        assert "amd64" in cfg["arch"] and "aarch64" in cfg["arch"]
        assert "mcp" in cfg["options"] and "ssh" in cfg["options"]
        for name in ("en.yaml", "ko.yaml"):
            tr = yaml.safe_load((worker_dir / "translations" / name).read_text(encoding="utf-8"))
            assert "mcp" in tr["configuration"] and "ssh" in tr["configuration"]
        print("PASS: real PyYAML parsing of config.yaml and translations")
    else:
        print("SKIP: PyYAML not installed on host")

    i18n_text = (worker_dir / "web/assets/i18n.js").read_text(encoding="utf-8")
    ko_block = re.search(r"ko:\s*\{(.*?)\n  \},", i18n_text, re.S).group(1)
    en_block = re.search(r"en:\s*\{(.*?)\n  \},", i18n_text, re.S).group(1)
    ko_keys = set(re.findall(r'"([^"]+)":\s*"', ko_block))
    en_keys = set(re.findall(r'"([^"]+)":\s*"', en_block))
    assert ko_keys == en_keys, f"i18n mismatch: {ko_keys ^ en_keys}"

    html = (worker_dir / "web/index.html").read_text(encoding="utf-8")
    html_keys = set(re.findall(r'data-i18n(?:-[a-z]+)?="([^"]+)"', html))
    assert not (html_keys - ko_keys), f"Missing HTML i18n keys: {html_keys - ko_keys}"

    js = (worker_dir / "web/assets/chat.js").read_text(encoding="utf-8")
    js_keys = set(re.findall(r'\bt\("([^"]+)"(?=\s*[,)])', js))
    assert not (js_keys - ko_keys), f"Missing JS i18n keys: {js_keys - ko_keys}"
    print(f"PASS: config, versions, and i18n ({len(ko_keys)} keys)")


async def test_in_container_live(expect_machine, cli_update, server):
    actual_machine = platform.machine()
    assert actual_machine == expect_machine, f"Expected machine {expect_machine}, got {actual_machine}"
    bundled_ver = os.environ["AGY_VERSION"]
    ver_out = subprocess.check_output(["/usr/local/bin/agy", "--version"], text=True).strip()
    assert bundled_ver in ver_out, f"Expected {bundled_ver} in {ver_out}"
    print(f"PASS: container arch={actual_machine}, agy={ver_out}")

    # Test real CLIUpdater.probe() (agy acp --sandbox initialize handshake as uid 10001)
    with tempfile.TemporaryDirectory() as tmp:
        data = Path(tmp)
        os.chmod(data, 0o755)
        cli_dir = data / "cli"
        cli_dir.mkdir(mode=0o755)
        (data / "app").mkdir(mode=0o700)
        updater = cli_update.CLIUpdater(
            data, bundled_ver, lambda *_: None, lambda: True, asyncio.Lock(), lambda *_: None,
        )
        assert updater.arch == ("arm64" if expect_machine == "aarch64" else "amd64")
        await updater.probe(Path("/usr/local/bin/agy"), bundled_ver)
        print(f"PASS: real agy acp --sandbox probe ({updater.arch})")

    # Test real aiohttp server startup and /health endpoint
    from aiohttp import ClientSession, web

    with tempfile.TemporaryDirectory() as tmp:
        data = Path(tmp)
        (data / "app").mkdir(mode=0o700)
        (data / "agent").mkdir(mode=0o700)
        (data / "workspaces").mkdir(mode=0o711)
        app = server.create_app(data, ("/usr/local/bin/agy", "acp"), agent_uid=10001)
        runner = web.AppRunner(app, access_log=None)
        await runner.setup()
        try:
            site = web.TCPSite(runner, "127.0.0.1", 0)
            await site.start()
            port = site._server.sockets[0].getsockname()[1]
            async with ClientSession() as client:
                async with client.get(f"http://127.0.0.1:{port}/health") as resp:
                    body = await resp.text()
                    assert resp.status == 200 and body == "ok", f"Unexpected /health: {resp.status} {body!r}"
        finally:
            await runner.cleanup()
    print("PASS: aiohttp server /health returned 200 ok")

    # Test bundled Korean fonts, Pillow rendering, and rsvg-convert SVG->PNG conversion
    ko_fonts = subprocess.check_output(["fc-list", ":lang=ko"], text=True).strip()
    assert ko_fonts, "No Korean fonts reported by fc-list :lang=ko"

    from io import BytesIO
    from PIL import Image, ImageDraw, ImageFont

    nanum_ttfs = sorted(Path("/usr/share/fonts/truetype/nanum").glob("*.ttf"))
    assert nanum_ttfs, "No Nanum TTF fonts found under /usr/share/fonts/truetype/nanum"
    font = ImageFont.truetype(str(nanum_ttfs[0]), 24)
    img = Image.new("RGB", (240, 64), "white")
    ImageDraw.Draw(img).text((10, 16), "한글 테스트", fill="black", font=font)
    buf = BytesIO()
    img.save(buf, format="PNG")
    assert buf.getvalue().startswith(b"\x89PNG\r\n\x1a\n")

    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" width="160" height="60">'
        '<rect width="160" height="60" fill="#ffffff"/>'
        '<text x="12" y="36" font-family="NanumGothic" font-size="20" fill="#000000">한글</text>'
        '</svg>'
    ).encode("utf-8")
    rsvg_out = subprocess.check_output(["rsvg-convert", "-f", "png"], input=svg)
    assert rsvg_out.startswith(b"\x89PNG\r\n\x1a\n")
    print(f"PASS: Korean fonts ({nanum_ttfs[0].name}), Pillow PNG, and rsvg-convert verified")


def test_sticky_model_inheritance(server):
    def make_raw_config(model_current="gemini-neon", thought_current="high", mode_current="default", include_opus=True):
        model_choices = [
            {"value": "gemini-neon", "name": "Gemini Neon"},
            {"value": "gemini-helium", "name": "Gemini Helium"},
            {"value": "orchestrator", "name": "Orchestrator (Neon)"},
        ]
        if include_opus:
            model_choices.append({"value": "claude-opus", "name": "Claude Opus"})
        return {
            "sessionId": "sess-fake",
            "configOptions": [
                {
                    "id": "model",
                    "type": "select",
                    "currentValue": model_current,
                    "options": model_choices,
                },
                {
                    "id": "thought_level",
                    "type": "select",
                    "currentValue": thought_current,
                    "options": [
                        {"value": "low", "name": "Low"},
                        {"value": "high", "name": "High"},
                    ],
                },
                {
                    "id": "mode",
                    "type": "select",
                    "currentValue": mode_current,
                    "options": [
                        {"value": "default", "name": "Default"},
                        {"value": "accept-edits", "name": "Accept edits"},
                    ],
                },
            ],
        }

    class FakeACP:
        def __init__(self, include_opus=True):
            self.include_opus = include_opus
            self.calls = []
            self.current_model = "gemini-neon"
            self.current_thought = "high"
            self.current_mode = "default"
            self.closed = False

        async def request(self, method, params, timeout=30):
            self.calls.append((method, params))
            if method == "initialize":
                return {
                    "protocolVersion": 1,
                    "agentCapabilities": {"loadSession": True, "sessionCapabilities": {"close": True}},
                }
            if method in ("session/new", "session/load"):
                return make_raw_config(
                    self.current_model, self.current_thought, self.current_mode, include_opus=self.include_opus,
                )
            if method == "session/set_config_option":
                cid = params["configId"]
                val = params["value"]
                if cid == "model":
                    self.current_model = val
                elif cid == "thought_level":
                    self.current_thought = val
                elif cid == "mode":
                    self.current_mode = val
                return make_raw_config(
                    self.current_model, self.current_thought, self.current_mode, include_opus=self.include_opus,
                )
            if method == "session/close":
                return {}
            raise AssertionError(f"Unexpected ACP method: {method}")

        async def close(self):
            self.closed = True

    with tempfile.TemporaryDirectory() as tmp:
        data = Path(tmp) / "data"
        (data / "app").mkdir(parents=True)
        (data / "agent").mkdir(parents=True)
        (data / "workspaces").mkdir(parents=True)
        w = server.Worker(data, ("echo",), {}, None)
        try:
            # 1. Fresh install without any caches: no model leaked even if another chat writes config_options_cache
            w.write("INSERT INTO chats(id,title,session) VALUES ('other','Other','sess-other')")
            other_opts = server.Worker.default_options_from(make_raw_config("claude-opus", "low", "accept-edits"))
            w.save_config_cache("other", other_opts)
            w.remember_model_name("other", other_opts)

            fresh = w.create_chat("새 대화")
            fresh_settings = w.settings(fresh)
            assert "model" not in fresh_settings
            assert w.default_model_name() == ""
            fresh_snap = w.snapshot(fresh)
            assert fresh_snap["model_name"] == ""
            assert "config_options" not in fresh_snap
            assert w.has_authoritative_config_cache(fresh) is False

            # 2. Fresh install with default_config_options_cache (e.g. captured via account() session/new)
            fake_account_acp = FakeACP()

            async def fake_start_agent(chat, *, orchestrator=None):
                cwd = data / "workspaces" / chat
                cwd.mkdir(mode=0o700, exist_ok=True)
                return fake_account_acp, cwd

            w.start_agent = fake_start_agent
            acct = asyncio.run(w.account(logout=False))
            assert acct["signed_in"] is True
            assert fake_account_acp.closed is True
            assert w.default_model_name() == "Gemini Neon"

            fresh_with_default = w.create_chat("새 대화")
            assert "model" not in w.settings(fresh_with_default)
            default_snap = w.snapshot(fresh_with_default)
            assert default_snap["model_name"] == "Gemini Neon"
            assert default_snap["config_cached"] is True
            assert default_snap["config_options"]["model"]["current"] == "gemini-neon"
            assert default_snap["config_options"]["mode"]["current"] == "full"

            # 3. Inherit most recently chatted model (orchestrator + custom thought & planner/executor, mode reset to full)
            orch_opts = server.Worker.default_options_from(make_raw_config("orchestrator", "low", "accept-edits"))
            orch_opts["mode"]["current"] = "accept-edits"
            orch_choices = {
                "orchestrator_planner_model": "Gemini Neon",
                "orchestrator_planner_effort": "xhigh",
                "orchestrator_executor_model": "Gemini Helium",
                "orchestrator_executor_effort": "low",
            }
            w.save_last_model_preference(orch_opts, orch_choices)

            # Viewing/loading an older chat on Neon does NOT overwrite last_model_settings
            w.write("INSERT INTO chats(id,title,session) VALUES ('legacy','Legacy','sess-legacy')")
            neon_opts = server.Worker.default_options_from(make_raw_config("gemini-neon", "high", "default"))
            w.save_config_cache("legacy", neon_opts)
            w.remember_model_name("legacy", neon_opts)

            inherited = w.create_chat("새 대화")
            inh_settings = w.settings(inherited)
            assert inh_settings["model"] == "orchestrator"
            assert inh_settings["model_name"] == "Orchestrator (Neon)"
            assert inh_settings["thought_level"] == "low"
            assert inh_settings["mode"] == "full"
            assert inh_settings["orchestrator_planner_model"] == "Gemini Neon"
            assert inh_settings["orchestrator_planner_effort"] == "xhigh"
            assert inh_settings["orchestrator_executor_model"] == "Gemini Helium"
            assert inh_settings["orchestrator_executor_effort"] == "low"
            assert inh_settings["orchestrator_planner"] == "Gemini Neon (XHigh)"
            assert inh_settings["orchestrator_executor"] == "Gemini Helium (Low)"

            inh_snap = w.snapshot(inherited)
            assert inh_snap["full_access"] is True
            assert inh_snap["config_cached"] is True
            assert inh_snap["model_name"] == "Orchestrator (Neon)"
            assert inh_snap["config_options"]["model"]["current"] == "orchestrator"
            assert inh_snap["config_options"]["thought_level"]["current"] == "low"
            assert inh_snap["config_options"]["mode"]["current"] == "full"
            assert inh_snap["config_options"]["orchestrator"]["planner_effort"]["current"] == "xhigh"

            # 4. Switching to a non-orchestrator model strips stale orchestrator keys
            opus_opts = server.Worker.default_options_from(make_raw_config("claude-opus", "high", "accept-edits"))
            w.save_last_model_preference(opus_opts, inh_settings)
            opus_chat = w.create_chat("새 대화")
            opus_settings = w.settings(opus_chat)
            assert opus_settings["model"] == "claude-opus"
            assert opus_settings["model_name"] == "Claude Opus"
            assert opus_settings["mode"] == "full"
            for orch_key in server.ORCHESTRATOR_SETTING_KEYS:
                assert orch_key not in opus_settings

            # 5. CLI update (clear_preferred_model=False) clears option caches but keeps last_model_settings
            server.clear_config_caches(w)
            assert w._read_config_cache("last_model_options_cache") == {}
            assert w._read_config_cache("default_config_options_cache") == {}
            assert w._read_config_cache("config_options_cache") == {}

            post_update = w.create_chat("새 대화")
            assert w.settings(post_update)["model"] == "claude-opus"
            post_snap = w.snapshot(post_update)
            assert post_snap["model_name"] == "Claude Opus"
            assert "config_options" not in post_snap
            assert w.has_authoritative_config_cache(post_update) is False

            # Mock ACP configure(chat, None, None) applies saved claude-opus and warms last_model_options_cache
            fake_cfg_acp = FakeACP(include_opus=True)

            async def fake_start_cfg(chat, *, orchestrator=None):
                cwd = data / "workspaces" / chat
                cwd.mkdir(mode=0o700, exist_ok=True)
                return fake_cfg_acp, cwd

            w.start_agent = fake_start_cfg
            applied = asyncio.run(w.configure(post_update, None, None))
            assert applied["model"]["current"] == "claude-opus"
            assert any(
                m == "session/set_config_option" and p.get("configId") == "model" and p.get("value") == "claude-opus"
                for m, p in fake_cfg_acp.calls
            )
            assert w._read_config_cache("last_model_options_cache")["model"]["current"] == "claude-opus"

            # Changing mode only does NOT alter last_model_settings
            prev_pref = w._read_setting("last_model_settings")
            asyncio.run(w.configure(post_update, "mode", "accept-edits"))
            assert w._read_setting("last_model_settings") == prev_pref

            # If a previously preferred model disappears from a newer CLI, configure falls back gracefully
            missing_model_chat = w.create_chat("새 대화")
            fake_missing_acp = FakeACP(include_opus=False)

            async def fake_start_missing(chat, *, orchestrator=None):
                cwd = data / "workspaces" / chat
                cwd.mkdir(mode=0o700, exist_ok=True)
                return fake_missing_acp, cwd

            w.start_agent = fake_start_missing
            fallback_opts = asyncio.run(w.configure(missing_model_chat, None, None))
            assert fallback_opts["model"]["current"] == "gemini-neon"

            # Logout / auth start (clear_preferred_model=True) clears last_model_settings too
            server.clear_config_caches(w, clear_preferred_model=True)
            assert w._read_last_model_settings() == {}
            after_logout = w.create_chat("새 대화")
            assert "model" not in w.settings(after_logout)
        finally:
            w.db.close()

    print("PASS: sticky model inheritance (fresh install/mru/orchestrator/cli update/logout)")


def test_backup_exclusions(ha_worker, server):
    # 1. Built-in default patterns
    defaults = ha_worker.DEFAULT_EXCLUDE_PATTERNS
    for path in (
        "homenet2mqtt/states_cache_kocom_main.json",
        "foo/bar_cache.json",
        "foo/bar_cache_v2.json",
        "zigbee2mqtt/state.json",
        "zigbee2mqtt/coordinator_backup.json",
    ):
        assert ha_worker.is_excluded_relpath(path, defaults) is True, f"Expected excluded: {path}"
    for path in (
        "configuration.yaml",
        "homenet2mqtt/config.yaml",
        "zigbee2mqtt/configuration.yaml",
        "custom_components/demo/manifest.json",
        ".storage/lovelace",
    ):
        assert ha_worker.is_excluded_relpath(path, defaults) is False, f"Expected kept: {path}"

    # 2. Custom pattern syntax & literal escaping
    custom = ha_worker.parse_exclude_patterns(
        "# comment line\n"
        "\n"
        "homenet2mqtt/custom.json\n"
        "/runtime.json\n"
        "*.tmp.json\n"
        "noisy_dir/\n"
        "a/b/\n"
        "deep/**/state_*.json\n"
        + ha_worker.format_exact_exclude_pattern("packages/test[1].json") + "\n"
    )
    assert ha_worker.is_excluded_relpath("homenet2mqtt/custom.json", custom) is True
    assert ha_worker.is_excluded_relpath("other/custom.json", custom) is False
    assert ha_worker.is_excluded_relpath("runtime.json", custom) is True
    assert ha_worker.is_excluded_relpath("sub/runtime.json", custom) is False
    assert ha_worker.is_excluded_relpath("x/y.tmp.json", custom) is True
    assert ha_worker.is_excluded_dir("noisy_dir", custom) is True
    assert ha_worker.is_excluded_dir("sub/noisy_dir", custom) is True
    assert ha_worker.is_excluded_relpath("noisy_dir/nested/file.json", custom) is True
    assert ha_worker.is_excluded_dir("a/b", custom) is True
    assert ha_worker.is_excluded_dir("x/a/b", custom) is False
    assert ha_worker.is_excluded_relpath("a/b/c.yaml", custom) is True
    assert ha_worker.is_excluded_relpath("deep/state_1.json", custom) is True
    assert ha_worker.is_excluded_relpath("deep/x/y/state_2.json", custom) is True
    assert ha_worker.is_excluded_relpath("packages/test[1].json", custom) is True
    assert ha_worker.is_excluded_relpath("packages/test1.json", custom) is False

    # 3. Validation errors
    for bad in ("../escape.yaml", "a\\b.json", "bad\x00.json", "*", "**", "**/*", "/*", "*/"):
        try:
            ha_worker.parse_exclude_patterns(bad)
            raise AssertionError(f"Expected ValueError for bad pattern: {bad!r}")
        except ValueError:
            pass
    try:
        ha_worker.parse_exclude_patterns("a" * (ha_worker.MAX_EXCLUDE_TEXT_CHARS + 1))
        raise AssertionError("Expected ValueError for oversized exclude text")
    except ValueError:
        pass
    try:
        ha_worker.parse_exclude_patterns(
            "\n".join(f"dir/file_{i}.json" for i in range(ha_worker.MAX_EXCLUDE_PATTERNS + 1))
        )
        raise AssertionError("Expected ValueError for too many exclude patterns")
    except ValueError:
        pass

    # 4 & 5. Turn lifecycle & backward-compatible restore_backup
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "config"
        backups = Path(tmp) / "backups"
        (root / "homenet2mqtt").mkdir(parents=True)
        (root / "configuration.yaml").write_text("homeassistant:\n  name: Orig\n", encoding="utf-8")
        cache_file = root / "homenet2mqtt" / "states_cache_kocom_main.json"
        cache_file.write_text('{"state": 1}\n', encoding="utf-8")

        old_root, old_backups = ha_worker.ROOT, ha_worker.BACKUPS
        ha_worker.ROOT = root
        ha_worker.BACKUPS = backups
        try:
            # Mutating only an excluded cache file yields no diff and cleans up turn zip
            snap = ha_worker.snapshot(10, excludes=defaults)
            cache_file.write_text('{"state": 2}\n', encoding="utf-8")
            note, failed, diff_data = asyncio.run(ha_worker.finish(snap, None, excludes=defaults))
            assert (note, failed, diff_data) == ("", False, None)
            assert not snap[1].exists()

            # Backward-compatible restore: snapshot #1 taken with no excludes includes cache file
            ha_worker.snapshot(1, excludes=())
            (root / "configuration.yaml").write_text("homeassistant:\n  name: Changed\n", encoding="utf-8")
            cache_file.write_text('{"state": 99}\n', encoding="utf-8")
            extra_cache = root / "homenet2mqtt" / "states_cache_extra.json"
            extra_cache.write_text('{"extra": true}\n', encoding="utf-8")
            res = ha_worker.restore_backup(1, excludes=defaults)
            assert res["restored"] == 1 and res["removed"] == 0
            assert (root / "configuration.yaml").read_text(encoding="utf-8") == "homeassistant:\n  name: Orig\n"
            assert cache_file.read_text(encoding="utf-8") == '{"state": 99}\n'
            assert extra_cache.is_file()

            # Disallowed secret path in archive still fails security validation
            bad_zip = backups / "turn-000000000002.zip"
            with zipfile.ZipFile(bad_zip, "w") as z:
                z.writestr("secrets.yaml", "evil")
            try:
                ha_worker.restore_backup(2, excludes=defaults)
                raise AssertionError("Expected ValueError for disallowed archive entry")
            except ValueError:
                pass
        finally:
            ha_worker.ROOT = old_root
            ha_worker.BACKUPS = old_backups

        # 6. Worker settings, add_backup_exclude, and snapshot annotation
        data = Path(tmp) / "data"
        (data / "app").mkdir(parents=True)
        (data / "agent").mkdir(parents=True)
        w = server.Worker(data, ("echo",), {}, None)
        try:
            assert w.backup_excludes() == ha_worker.DEFAULT_BACKUP_EXCLUDES
            # Saving empty string must persist "" rather than falling back to defaults
            empty_res = w.set_backup_excludes("")
            assert empty_res == {"text": "", "patterns": []}
            assert w.backup_excludes() == ""
            assert w.backup_exclude_patterns() == ()

            reset_res = w.reset_backup_excludes()
            assert reset_res["text"] == ha_worker.DEFAULT_BACKUP_EXCLUDES
            assert len(reset_res["patterns"]) == len(defaults)

            rev_before = w.revision
            added = w.add_backup_exclude("homenet2mqtt/custom.json")
            assert added["added"] is True and added["already_excluded"] is False
            assert w.revision > rev_before
            assert "homenet2mqtt/custom.json" in added["patterns"]
            again = w.add_backup_exclude("homenet2mqtt/custom.json")
            assert again["added"] is False and again["already_excluded"] is True

            root_added = w.add_backup_exclude("runtime.json")
            assert root_added["added"] is True and "/runtime.json" in root_added["patterns"]

            for bad_path in ("secrets.yaml", "../x.yaml"):
                try:
                    w.add_backup_exclude(bad_path)
                    raise AssertionError(f"Expected APIError for {bad_path!r}")
                except server.APIError as err:
                    assert err.status == 400 and err.code == "invalid_backup_exclude"

            diff_json = json.dumps({
                "backup": "turn-000000000001.zip",
                "total": 2,
                "truncated": False,
                "files": [
                    {"path": "homenet2mqtt/custom.json", "status": "modified", "added": 1, "removed": 1, "binary": False, "truncated": False, "diff": ""},
                    {"path": "configuration.yaml", "status": "modified", "added": 1, "removed": 1, "binary": False, "truncated": False, "diff": ""},
                ],
            })
            with w.db:
                w.db.execute("INSERT INTO chats(id,title) VALUES ('c-ex','Exclude Test')")
                w.db.execute(
                    "INSERT INTO turns(chat,prompt,reply,status,diff) VALUES ('c-ex','hi','ok','completed',?)",
                    (diff_json,),
                )
            snap = w.snapshot("c-ex")
            by_path = {f["path"]: f["excluded"] for f in snap["turns"][0]["changes"]["files"]}
            assert by_path == {"homenet2mqtt/custom.json": True, "configuration.yaml": False}
        finally:
            w.db.close()

    print("PASS: backup exclusions (defaults/syntax/validation/lifecycle/restore/worker)")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--in-container", action="store_true")
    parser.add_argument("--expect-machine", default="")
    parser.add_argument("--worker-dir", default="")
    args = parser.parse_args()

    repo_root = Path(__file__).resolve().parent.parent
    worker_dir = Path(args.worker_dir) if args.worker_dir else (repo_root / "antigravity_worker")
    code_dir = Path("/opt/antigravity") if args.in_container else worker_dir
    sys.path.insert(0, str(code_dir))

    _install_aiohttp_stub_if_missing(args.in_container)

    import acp
    import cli_update
    import connections
    import ha_file_guard
    import ha_worker
    import server

    test_cli_update_arches(cli_update)
    test_connections(connections)
    test_ha_file_guard(ha_file_guard, code_dir)
    test_ha_worker_and_server(ha_worker, server)
    test_backup_exclusions(ha_worker, server)
    test_sticky_model_inheritance(server)
    test_verification_handling(acp, connections, server)
    test_generated_media(server)
    test_generated_downloads(server)
    test_config_i18n_and_versions(worker_dir, server)

    if args.in_container:
        asyncio.run(test_in_container_live(args.expect_machine, cli_update, server))

    print("ALL CI CHECKS PASSED")


if __name__ == "__main__":
    main()
