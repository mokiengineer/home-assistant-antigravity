#!/usr/bin/env python3
"""PreToolUse hook: fail-closed protection for critical Home Assistant and app files.

Registered by server.py in /data/agent/.gemini/config/hooks.json under "ha-file-guard".
Contract per https://antigravity.google/docs/hooks:
    stdin:  {"toolCall": {"name": ..., "args": {...}}, "cwd": "...", ...}
    stdout: {"decision": "allow"} | {"decision": "deny", "reason": "..."}

IMPORTANT: User/workspace PreToolUse hooks fail open on non-zero exit or crashes,
so this script must always exit 0 and emit {"decision": "deny"} on unexpected errors.
"""

import json
import os
import posixpath
import re
import shlex
import sys


# Tier 1: block all writes, edits, deletes, moves, truncates, and in-place mutations.
STRICT_PROTECTED = (
    ("/config/.storage", "tree", "HA 내부 인증·엔티티·기기 레지스트리"),
    ("/config/.cloud", "tree", "Nabu Casa Cloud 인증 정보"),
    ("/config/.HA_VERSION", "exact", "HA 코어 버전 식별 파일"),
    ("/config/.ha_run.lock", "exact", "HA 코어 실행 락 파일"),
    ("/config/.uuid", "exact", "HA 인스턴스 고유 식별자"),
    ("/config/home-assistant_v2.db", "db", "HA 레코더 데이터베이스"),
    ("/config/secrets.yaml", "exact", "민감정보 파일(사전 백업 제외)"),
    ("/config/secrets.yml", "exact", "민감정보 파일(사전 백업 제외)"),
    ("/data/agent/.gemini/config/hooks.json", "exact", "HA 파일 보호 훅 설정"),
    ("/data/app", "tree", "앱 데이터베이스 및 백업 저장소"),
    ("/opt/antigravity", "tree", "앱 실행 코드 및 보호 훅"),
)

# Tier 2: content edits via write_file/edit_file are allowed; deletion, truncation,
# overwrite redirection, and moving away are blocked.
PROTECTED_FILES_NO_DELETE = (
    ("/config/configuration.yaml", "HA 메인 설정 파일"),
    ("/config/automations.yaml", "사용자 자동화 파일"),
    ("/config/scripts.yaml", "사용자 스크립트 파일"),
    ("/config/scenes.yaml", "사용자 씬 파일"),
    ("/config/customize.yaml", "엔티티 커스터마이징 파일"),
    ("/config/customize_glob.yaml", "엔티티 커스터마이징 파일"),
)

# Tier 3: editing/deleting individual child items is allowed; deleting, moving,
# or wiping the root directory itself (/*, ./*, .*) is blocked.
PROTECTED_ROOT_DIRS_NO_DELETE = (
    ("/config", "HA 설정 루트 디렉터리"),
    ("/config/custom_components", "커스텀 통합구성요소 루트 디렉터리"),
    ("/config/packages", "패키지 설정 루트 디렉터리"),
    ("/config/blueprints", "블루프린트 루트 디렉터리"),
    ("/config/www", "웹 리소스(www) 루트 디렉터리"),
    ("/config/themes", "테마 루트 디렉터리"),
    ("/config/esphome", "ESPHome 설정 루트 디렉터리"),
    ("/config/pyscript", "Pyscript 루트 디렉터리"),
    ("/config/custom_sentences", "음성 대화 문장 루트 디렉터리"),
    ("/data/agent", "에이전트 홈 루트 디렉터리"),
    ("/data/agent/.gemini", "에이전트 설정 루트 디렉터리"),
    ("/data/agent/.gemini/config", "에이전트 글로벌 구성 루트 디렉터리"),
)

DESTRUCTIVE_VERBS = {"rm", "unlink", "shred", "truncate", "rmdir"}
DESTRUCTIVE_EXEC_VERBS = DESTRUCTIVE_VERBS | {"mv"}
WRAPPERS = {"env", "command", "nohup", "nice", "timeout", "sudo"}
INTERPRETERS = {"python", "python3", "python3.12", "perl", "ruby"}
SHELLS = {"sh", "bash", "dash", "ash"}
ENV_ASSIGN_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
SQL_MUTATE_RE = re.compile(
    r"(?i)\b(?:INSERT|UPDATE|DELETE|DROP|ALTER|REPLACE|CREATE|VACUUM|REINDEX|ATTACH|DETACH)\b|"
    r"\bPRAGMA\s+\w+\s*="
)
INLINE_WRITE_RE = re.compile(
    r"""(?ix)(?:
        ['"](?:[wax]\+?|r\+|wb|ab|xb|w\+b|a\+b|x\+b|r\+b)['"]
        |mode\s*=\s*['"][waxr+b]*[wax+][waxr+b]*['"]
        |\.(?:write_text|write_bytes|unlink|rmdir)\s*\(
        |(?:os\.(?:remove|unlink|rmdir|rename|replace|truncate|chmod|chown))
        |(?:shutil\.(?:rmtree|move|copy|copy2|copyfile|copytree))
        |(?:open\s*\([^)]*,\s*['"][wax])
        |(?:sed\s+-[A-Za-z]*i)
        |(?:File\.(?:write|delete|rename|open\s*\([^)]*,\s*['"][wax]))
        |(?:unlink\s+)
    )"""
)
WILDCARD_TAIL_RE = re.compile(r"/(?:\*|\*\.\*|\.\*|\.)+$")


def _unwrap(value):
    if not isinstance(value, str):
        return value
    try:
        parsed = json.loads(value)
        if isinstance(parsed, str):
            return parsed
    except (ValueError, TypeError):
        pass
    return value


def _deny(path, why):
    return {
        "decision": "deny",
        "reason": (
            f"[HA 파일 보호] '{path}' 경로는 보호 대상({why})이므로 이 작업이 차단되었습니다. "
            "보호된 시스템/인증/백업 제외 파일과 주요 설정 루트 삭제·덮어쓰기는 허용되지 않습니다. "
            "내용 편집이 필요한 일반 설정 파일은 edit_file/write_file로 수정하고, "
            "보호 영역 작업이 꼭 필요하다면 사용자에게 HA 공식 UI 또는 백업·복원 기능을 안내하세요."
        ),
    }


def _allow():
    return {"decision": "allow"}


def _clean_trailing_slash(path):
    if path == "/":
        return "/"
    return path.rstrip("/") or "/"


def _expand_and_norm(raw, cwd):
    if not isinstance(raw, str):
        return ""
    text = raw.strip()
    if not text:
        return ""
    if text == "~":
        text = "/data/agent"
    elif text.startswith("~/"):
        text = "/data/agent/" + text[2:]
    if not text.startswith("/"):
        base = cwd if isinstance(cwd, str) and cwd.startswith("/") else "/"
        text = posixpath.join(base, text)
    return _clean_trailing_slash(posixpath.normpath(text))


def _candidate_paths(raw, cwd):
    norm = _expand_and_norm(raw, cwd)
    if not norm:
        return []
    candidates = [norm]
    if os.name == "posix":
        try:
            real = _clean_trailing_slash(os.path.realpath(norm))
            if real and real not in candidates:
                candidates.append(real)
        except OSError:
            pass
    return candidates


def _match_strict(path):
    for base, kind, why in STRICT_PROTECTED:
        if kind == "exact" and path == base:
            return base, why
        if kind == "tree" and (path == base or path.startswith(base + "/")):
            return base, why
        if kind == "db" and (
            path == base
            or path in (base + "-wal", base + "-shm", base + "-journal")
            or path.startswith(base + ".")
        ):
            return base, why
    return None


def _match_strict_any(raw, cwd, *, check_wildcard_parent=False):
    text = (raw or "").strip()
    if not text:
        return None
    if check_wildcard_parent:
        stripped = WILDCARD_TAIL_RE.sub("", text)
        if stripped != text:
            base_text = stripped or "/"
            for cand in _candidate_paths(base_text, cwd):
                hit = _match_strict(cand)
                if hit:
                    return hit
                # Wildcard under a parent that contains strict entries (e.g. /config/*)
                for pbase, _kind, why in STRICT_PROTECTED:
                    if pbase.startswith(cand.rstrip("/") + "/") or cand == "/":
                        return pbase, why
    for cand in _candidate_paths(text, cwd):
        hit = _match_strict(cand)
        if hit:
            return hit
    return None


def _match_no_delete_file(raw, cwd):
    for cand in _candidate_paths(raw, cwd):
        for base, why in PROTECTED_FILES_NO_DELETE:
            if cand == base:
                return base, why
    return None


def _match_root_dir_delete(raw, cwd):
    text = (raw or "").strip()
    if not text:
        return None
    if text in ("*", "*.*", ".*"):
        targets = _candidate_paths(cwd or "/", cwd)
    else:
        stripped = WILDCARD_TAIL_RE.sub("", text)
        targets = _candidate_paths(stripped or "/", cwd)
    for cand in targets:
        for base, why in PROTECTED_ROOT_DIRS_NO_DELETE:
            if cand == base:
                return base, why
    return None


def _check_delete_target(raw, cwd):
    hit = _match_strict_any(raw, cwd, check_wildcard_parent=True)
    if hit:
        return hit
    hit = _match_no_delete_file(raw, cwd)
    if hit:
        return hit
    hit = _match_root_dir_delete(raw, cwd)
    if hit:
        return hit
    return None


def _check_overwrite_target(raw, cwd):
    hit = _match_strict_any(raw, cwd, check_wildcard_parent=False)
    if hit:
        return hit
    hit = _match_no_delete_file(raw, cwd)
    if hit:
        return hit
    for cand in _candidate_paths(raw, cwd):
        for base, why in PROTECTED_ROOT_DIRS_NO_DELETE:
            if cand == base:
                return base, why
    return None


def _split_shell_segments(cmd):
    """Split a shell command on unquoted &&, ||, ;, |, or newlines."""
    segments = []
    buf = []
    in_single = False
    in_double = False
    escaped = False
    i = 0
    n = len(cmd)
    while i < n:
        ch = cmd[i]
        if escaped:
            buf.append(ch)
            escaped = False
            i += 1
            continue
        if in_single:
            buf.append(ch)
            if ch == "'":
                in_single = False
            i += 1
            continue
        if in_double:
            buf.append(ch)
            if ch == "\\":
                escaped = True
            elif ch == '"':
                in_double = False
            i += 1
            continue
        if ch == "\\":
            buf.append(ch)
            escaped = True
            i += 1
            continue
        if ch == "'":
            buf.append(ch)
            in_single = True
            i += 1
            continue
        if ch == '"':
            buf.append(ch)
            in_double = True
            i += 1
            continue
        if ch in (";", "\n"):
            seg = "".join(buf).strip()
            if seg:
                segments.append(seg)
            buf = []
            i += 1
            continue
        if ch in ("&", "|"):
            if i + 1 < n and cmd[i + 1] == ch:
                seg = "".join(buf).strip()
                if seg:
                    segments.append(seg)
                buf = []
                i += 2
                continue
            if ch == "|":
                # Keep `>|` (clobber redirection) inside the segment.
                if i > 0 and cmd[i - 1] == ">":
                    buf.append(ch)
                    i += 1
                    continue
                seg = "".join(buf).strip()
                if seg:
                    segments.append(seg)
                buf = []
                i += 1
                continue
        buf.append(ch)
        i += 1
    seg = "".join(buf).strip()
    if seg:
        segments.append(seg)
    return segments


def _extract_redirects(segment):
    """Return (overwrite_targets, append_targets, segment_without_redirects)."""
    overwrite_targets = []
    append_targets = []
    cleaned = []
    in_single = False
    in_double = False
    escaped = False
    i = 0
    n = len(segment)
    while i < n:
        ch = segment[i]
        if escaped:
            cleaned.append(ch)
            escaped = False
            i += 1
            continue
        if in_single:
            cleaned.append(ch)
            if ch == "'":
                in_single = False
            i += 1
            continue
        if in_double:
            cleaned.append(ch)
            if ch == "\\":
                escaped = True
            elif ch == '"':
                in_double = False
            i += 1
            continue
        if ch == "\\":
            cleaned.append(ch)
            escaped = True
            i += 1
            continue
        if ch == "'":
            cleaned.append(ch)
            in_single = True
            i += 1
            continue
        if ch == '"':
            cleaned.append(ch)
            in_double = True
            i += 1
            continue
        is_amp_redir = ch == "&" and i + 1 < n and segment[i + 1] == ">"
        if ch == ">" or is_amp_redir:
            prev = segment[i - 1] if i > 0 else ""
            prev_prev = segment[i - 2] if i > 1 else ""
            is_fd_digit = prev in ("0", "1", "2") and (prev_prev == "" or prev_prev.isspace())
            fd = prev if is_fd_digit else ""
            if is_amp_redir:
                j = i + 2
                is_append = j < n and segment[j] == ">"
                if is_append:
                    j += 1
            else:
                j = i + 1
                is_append = j < n and segment[j] == ">"
                if is_append:
                    j += 1
                elif j < n and segment[j] == "|":
                    j += 1
            # fd duplication such as >&2, 2>&1
            if not is_append and j < n and segment[j] == "&":
                cleaned.append(ch)
                i += 1
                continue
            while j < n and segment[j].isspace():
                j += 1
            tok_buf = []
            t_single = False
            t_double = False
            t_esc = False
            while j < n:
                tc = segment[j]
                if t_esc:
                    tok_buf.append(tc)
                    t_esc = False
                elif t_single:
                    if tc == "'":
                        t_single = False
                    else:
                        tok_buf.append(tc)
                elif t_double:
                    if tc == "\\":
                        t_esc = True
                    elif tc == '"':
                        t_double = False
                    else:
                        tok_buf.append(tc)
                elif tc == "\\":
                    t_esc = True
                elif tc == "'":
                    t_single = True
                elif tc == '"':
                    t_double = True
                elif tc.isspace():
                    break
                else:
                    tok_buf.append(tc)
                j += 1
            target = "".join(tok_buf)
            if fd == "2" and target == "/dev/null":
                pass
            elif target and target != "/dev/null":
                if is_append:
                    append_targets.append(target)
                else:
                    overwrite_targets.append(target)
            if is_fd_digit and cleaned:
                cleaned.pop()
            cleaned.append(" ")
            i = j
            continue
        cleaned.append(ch)
        i += 1
    return overwrite_targets, append_targets, "".join(cleaned).strip()


def _safe_split(text):
    try:
        return shlex.split(text, posix=True)
    except ValueError:
        return text.split()


def _strip_wrappers(tokens):
    i = 0
    while i < len(tokens):
        tok = tokens[i]
        if ENV_ASSIGN_RE.match(tok):
            i += 1
            continue
        base = posixpath.basename(tok)
        if base in WRAPPERS:
            i += 1
            while i < len(tokens):
                arg = tokens[i]
                if arg == "--":
                    i += 1
                    break
                if base == "env" and ENV_ASSIGN_RE.match(arg):
                    i += 1
                    continue
                if arg.startswith("-"):
                    i += 1
                    # Skip value for common options taking an argument.
                    if base in ("timeout", "nice") and arg in ("-k", "-s", "-n") and i < len(tokens):
                        i += 1
                    elif base == "sudo" and arg in ("-u", "-g", "-C", "-h", "-p") and i < len(tokens):
                        i += 1
                    continue
                if base == "timeout" and re.fullmatch(r"\d+(?:\.\d+)?[smhd]?", arg):
                    i += 1
                    continue
                break
            continue
        break
    return tokens[i:]


def _positional_args(args, value_flags=()):
    pos = []
    target_dir = None
    skip_next = False
    after_dd = False
    for arg in args:
        if skip_next:
            skip_next = False
            continue
        if after_dd:
            pos.append(arg)
            continue
        if arg == "--":
            after_dd = True
            continue
        if arg.startswith("--target-directory="):
            target_dir = arg.split("=", 1)[1]
            continue
        if arg == "-t":
            skip_next = True
            continue
        if arg in value_flags:
            skip_next = True
            continue
        if arg.startswith("-") and arg != "-":
            continue
        pos.append(arg)
    return pos, target_dir


def _extract_target_dir(args):
    for i, arg in enumerate(args):
        if arg == "--":
            break
        if arg == "-t" and i + 1 < len(args):
            return args[i + 1]
        if arg.startswith("--target-directory="):
            return arg.split("=", 1)[1]
    return None


def _check_inline_script(segment, cwd):
    if not INLINE_WRITE_RE.search(segment):
        return None
    for base, kind, why in STRICT_PROTECTED:
        if base in segment:
            return base, why
        # Check relative basename when cwd sits inside /config or its parent.
        if kind in ("exact", "db") and cwd:
            norm_cwd = _expand_and_norm(cwd, "/")
            rel = posixpath.relpath(base, norm_cwd) if norm_cwd.startswith("/") else ""
            if rel and not rel.startswith("..") and re.search(r"(?:^|['\"/\s])" + re.escape(rel) + r"(?:$|['\"\s,])", segment):
                return base, why
        elif kind == "tree" and cwd:
            norm_cwd = _expand_and_norm(cwd, "/")
            rel = posixpath.relpath(base, norm_cwd) if norm_cwd.startswith("/") else ""
            if rel and not rel.startswith("..") and re.search(r"(?:^|['\"/\s])" + re.escape(rel) + r"(?:$|['\"/\s,])", segment):
                return base, why
    return None


def _check_segment(segment, cwd):
    """Return (deny_tuple_or_None, next_cwd)."""
    overwrite_targets, append_targets, clean_seg = _extract_redirects(segment)
    for target in overwrite_targets:
        hit = _check_overwrite_target(target, cwd)
        if hit:
            return hit, cwd
    for target in append_targets:
        hit = _match_strict_any(target, cwd, check_wildcard_parent=False)
        if hit:
            return hit, cwd
    if not clean_seg:
        return None, cwd
    raw_tokens = _safe_split(clean_seg)
    tokens = _strip_wrappers(raw_tokens)
    if not tokens:
        return None, cwd
    cmd = posixpath.basename(tokens[0])
    args = tokens[1:]

    if cmd == "cd":
        target = args[0] if args else "/data/agent"
        return None, _expand_and_norm(target, cwd)

    if cmd in SHELLS:
        for i, arg in enumerate(args):
            if arg == "-c" and i + 1 < len(args):
                nested = _evaluate_command(args[i + 1], cwd)
                if nested:
                    return nested, cwd
                break
        hit = _check_inline_script(clean_seg, cwd)
        return hit, cwd

    if cmd in INTERPRETERS:
        hit = _check_inline_script(clean_seg, cwd)
        return hit, cwd

    if cmd in DESTRUCTIVE_VERBS:
        pos, _ = _positional_args(args)
        for arg in pos:
            hit = _check_delete_target(arg, cwd)
            if hit:
                return hit, cwd
        return None, cwd

    if cmd == "mv":
        target_dir = _extract_target_dir(args)
        pos, _ = _positional_args(args, value_flags=("-S", "--suffix"))
        if target_dir is not None:
            sources = pos
            dest = target_dir
        elif len(pos) >= 2:
            sources = pos[:-1]
            dest = pos[-1]
        else:
            sources = pos
            dest = None
        for src in sources:
            hit = _check_delete_target(src, cwd)
            if hit:
                return hit, cwd
        if dest:
            hit = _match_strict_any(dest, cwd, check_wildcard_parent=False)
            if hit:
                return hit, cwd
        return None, cwd

    if cmd in ("cp", "install"):
        target_dir = _extract_target_dir(args)
        pos, _ = _positional_args(args, value_flags=("-S", "--suffix", "-m", "-o", "-g"))
        dest = target_dir if target_dir is not None else (pos[-1] if len(pos) >= 2 else None)
        if dest:
            hit = _match_strict_any(dest, cwd, check_wildcard_parent=False)
            if hit:
                return hit, cwd
        return None, cwd

    if cmd == "dd":
        for arg in args:
            if arg.startswith("of="):
                dest = arg[3:]
                hit = _check_overwrite_target(dest, cwd)
                if hit:
                    return hit, cwd
        return None, cwd

    if cmd == "tee":
        is_append = any(
            arg == "--append" or (arg.startswith("-") and not arg.startswith("--") and "a" in arg[1:])
            for arg in args
        )
        if not is_append:
            pos, _ = _positional_args(args)
            for dest in pos:
                hit = _check_overwrite_target(dest, cwd)
                if hit:
                    return hit, cwd
        return None, cwd

    if cmd == "find":
        has_delete = "-delete" in args
        has_destructive_exec = False
        for i, arg in enumerate(args):
            if arg in ("-exec", "-execdir") and i + 1 < len(args):
                exec_cmd = posixpath.basename(args[i + 1])
                if exec_cmd in DESTRUCTIVE_EXEC_VERBS:
                    has_destructive_exec = True
                    break
        if has_delete or has_destructive_exec:
            roots = []
            for arg in args:
                if arg.startswith(("-", "(", "!")):
                    break
                roots.append(arg)
            if not roots:
                roots = [cwd or "/"]
            for root in roots:
                hit = _check_delete_target(root, cwd)
                if hit:
                    return hit, cwd
                for cand in _candidate_paths(root, cwd):
                    for pbase, _kind, why in STRICT_PROTECTED:
                        if pbase.startswith(cand.rstrip("/") + "/") or cand == "/":
                            return (pbase, why), cwd
        return None, cwd

    if cmd == "sed":
        has_inplace = any(
            arg == "--in-place"
            or arg.startswith("--in-place=")
            or (arg.startswith("-") and not arg.startswith("--") and "i" in arg[1:])
            for arg in args
        )
        if has_inplace:
            has_expr = any(arg in ("-e", "-f", "--expression", "--file") for arg in args)
            pos, _ = _positional_args(args, value_flags=("-e", "-f", "--expression", "--file"))
            files = pos if has_expr else pos[1:]
            for target in files:
                hit = _match_strict_any(target, cwd, check_wildcard_parent=False)
                if hit:
                    return hit, cwd
        return None, cwd

    if cmd == "sqlite3":
        is_readonly = any(arg in ("-readonly", "--readonly") for arg in args)
        pos, _ = _positional_args(args, value_flags=("-cmd", "-init", "-separator", "-newline"))
        for arg in pos:
            hit = _match_strict_any(arg, cwd, check_wildcard_parent=False)
            if hit and "home-assistant_v2.db" in hit[0]:
                if not is_readonly:
                    return hit, cwd
                if any(SQL_MUTATE_RE.search(other) for other in pos if other != arg):
                    return hit, cwd
        return None, cwd

    return None, cwd


def _evaluate_command(cmd, cwd):
    cur_cwd = _expand_and_norm(cwd, "/") if isinstance(cwd, str) and cwd.strip() else "/"
    for seg in _split_shell_segments(cmd):
        hit, cur_cwd = _check_segment(seg, cur_cwd)
        if hit:
            return hit
    return None


def evaluate_payload(payload):
    """Evaluate a PreToolUse JSON payload and return an allow/deny decision dict."""
    if not isinstance(payload, dict):
        return _deny("PreToolUse", "잘못된 훅 입력 형식")
    cwd = payload.get("cwd") or "/"
    tool_call = payload.get("toolCall")
    if not isinstance(tool_call, dict):
        return _allow()
    name = tool_call.get("name", "")
    args = tool_call.get("args")
    if isinstance(args, str):
        args = _unwrap(args)
        if isinstance(args, str):
            try:
                args = json.loads(args)
            except (ValueError, TypeError):
                args = {}
    if not isinstance(args, dict):
        args = {}

    if name in ("write_file", "edit_file", "write_to_file", "replace_file_content"):
        raw_path = args.get("Path") if "Path" in args else args.get("AbsolutePath", "")
        target = _unwrap(raw_path) or ""
        hit = _match_strict_any(target, cwd, check_wildcard_parent=False)
        if hit:
            return _deny(hit[0], hit[1])
        return _allow()

    if name == "run_command":
        cmd = _unwrap(args.get("CommandLine", "")) or ""
        if not isinstance(cmd, str):
            return _deny("run_command", "잘못된 명령 형식")
        hit = _evaluate_command(cmd, cwd)
        if hit:
            return _deny(hit[0], hit[1])
        return _allow()

    return _allow()


def main():
    try:
        payload = json.load(sys.stdin)
        decision = evaluate_payload(payload)
    except Exception:
        decision = _deny("PreToolUse", "보호 훅 실행 중 예기치 않은 오류가 발생해 안전 차단되었습니다")
    print(json.dumps(decision, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
