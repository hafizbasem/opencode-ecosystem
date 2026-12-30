# -*- coding: utf-8 -*-
"""APEX-FLEET v4.6 — OpenCode Code-Mode Automation Schema Validator & Live Failure Delta Detector.

Validates:
1. Static schema of `config/automations.v3.json` (and any `code_file` like `browser/wa_channel_bridge.js`).
2. Live read-only `opencode.db?mode=ro` audit (`--live-audit`):
   - Validates every active automation's JS return schema.
   - Detects any `+1` failure delta since last baseline (`logs/runtime/automation_failures_baseline.json`).
   - Optionally resets baseline (`--update-baseline`) after verified fixes.

OpenCode Code-Mode legal return contract:
  return;
  return await finish();
  return { state?, done?, send? };
  where `send` ONLY allows `{ prompt }` (NO `to: { session }`, NO top-level `ok`, `skipped`, `wake_session`, `zero_llm`, `error`).
"""

from __future__ import annotations

import argparse
import json
import os
import pathlib
import re
import sqlite3
import sys
from datetime import datetime, timezone

ROOT = pathlib.Path(r"C:\COMPUTERUSEAGENT\whatsapp-groups")
SPEC_PATH = ROOT / "config" / "automations.v3.json"
BASELINE_PATH = ROOT / "logs" / "runtime" / "automation_failures_baseline.json"
ALLOWED_TOP_KEYS = {"state", "done", "send"}
FORBIDDEN_TOP_KEYS = {"ok", "skipped", "wake_session", "zero_llm", "error", "reason", "detail", "mode", "bytes", "check", "dashboard", "sim", "auditor", "output"}


def _locate_opencode_db() -> pathlib.Path | None:
    cands = [
        pathlib.Path(os.environ.get("USERPROFILE", "")) / ".local" / "share" / "opencode" / "opencode.db",
        pathlib.Path(os.environ.get("LOCALAPPDATA", "")) / "ai.opencode.desktop" / "opencode.db",
        pathlib.Path(os.environ.get("APPDATA", "")) / "ai.opencode.desktop" / "opencode.db",
    ]
    return next((p for p in cands if p.exists()), None)


def _strip_comments(code: str) -> str:
    # Remove single-line // comments (outside strings heuristically) and /* */ blocks
    code = re.sub(r"/\*[\s\S]*?\*/", "", code)
    lines = []
    for ln in code.splitlines():
        s = ln.strip()
        if s.startswith("//"):
            continue
        lines.append(ln)
    return "\n".join(lines)


def _extract_top_level_returns(code: str) -> list[tuple[int, str]]:
    """Extract top-level (brace-depth 0 or inside top-level if/try/for, outside function defs) return statements."""
    # Track function nesting vs top-level blocks simply by tracking `function` / `=> {` depth
    cleaned = _strip_comments(code)
    results: list[tuple[int, str]] = []
    # Find all `return` statements; filter out those clearly inside helper functions
    # Simple reliable heuristic for our Code-Mode scripts:
    # Check both global forbidden patterns (`wake_session`, `to: { session`) AND top-level return objects.
    func_depth = 0
    brace_stack: list[str] = []  # "func" or "block"
    i = 0
    n = len(cleaned)
    line_no = 1
    in_str: str | None = None
    esc = False
    while i < n:
        ch = cleaned[i]
        if ch == "\n":
            line_no += 1
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == in_str:
                in_str = None
            i += 1
            continue
        if ch in ("'", '"', "`"):
            in_str = ch
            i += 1
            continue
        if ch == "{":
            # Look back up to 80 chars on same/prev context to see if this opens a function body
            prefix = cleaned[max(0, i - 120):i]
            is_fn = bool(
                re.search(r"\bfunction\b[^{};]*\)\s*$", prefix)
                or re.search(r"=>\s*$", prefix)
            )
            brace_stack.append("func" if is_fn else "block")
            if is_fn:
                func_depth += 1
            i += 1
            continue
        if ch == "}":
            if brace_stack:
                kind = brace_stack.pop()
                if kind == "func":
                    func_depth = max(0, func_depth - 1)
            i += 1
            continue
        if func_depth == 0 and cleaned[i:i + 6] == "return" and (i == 0 or not (cleaned[i - 1].isalnum() or cleaned[i - 1] == "_")) and (i + 6 == n or not (cleaned[i + 6].isalnum() or cleaned[i + 6] == "_")):
            # Capture until semicolon or balanced brace
            j = i + 6
            while j < n and cleaned[j] in " \t":
                j += 1
            if j < n and cleaned[j] in ";\n":
                results.append((line_no, "return;"))
                i = j + 1
                continue
            # Scan expression until top-level ';' at balanced braces/parens
            depth = 0
            k = j
            s_in: str | None = None
            s_esc = False
            while k < n:
                c2 = cleaned[k]
                if s_in:
                    if s_esc:
                        s_esc = False
                    elif c2 == "\\":
                        s_esc = True
                    elif c2 == s_in:
                        s_in = None
                else:
                    if c2 in ("'", '"', "`"):
                        s_in = c2
                    elif c2 in "{([":
                        depth += 1
                    elif c2 in "})]":
                        depth -= 1
                        if depth < 0:
                            break
                    elif c2 == ";" and depth == 0:
                        break
                k += 1
            expr = cleaned[j:k].strip()
            results.append((line_no, expr))
            i = k + 1
            continue
        i += 1
    return results


def _top_object_keys(obj_expr: str) -> list[str]:
    """Parse top-level keys of a JS object literal `{ a: ..., b: ... }`."""
    s = obj_expr.strip()
    if not (s.startswith("{") and s.endswith("}")):
        return []
    inner = s[1:-1]
    keys: list[str] = []
    depth = 0
    in_str: str | None = None
    esc = False
    token_start = 0
    i = 0
    n = len(inner)
    while i < n:
        ch = inner[i]
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == in_str:
                in_str = None
        else:
            if ch in ("'", '"', "`"):
                in_str = ch
            elif ch in "{([":
                depth += 1
            elif ch in "})]":
                depth -= 1
            elif ch == ":" and depth == 0:
                raw_key = inner[token_start:i].strip()
                # Take last identifier or quoted key after comma
                if "," in raw_key:
                    raw_key = raw_key.rsplit(",", 1)[-1].strip()
                raw_key = raw_key.strip("'\"` ")
                if raw_key:
                    keys.append(raw_key)
            elif ch == "," and depth == 0:
                token_start = i + 1
        i += 1
    return keys


def validate_code(name: str, code: str) -> list[str]:
    errors: list[str] = []
    if not code or not code.strip():
        return [f"{name}: empty code"]

    # Hard global bans inside Code-Mode scripts
    if re.search(r"\bwake_session\s*:", code):
        errors.append(f"{name}: forbidden property `wake_session`")
    if re.search(r"\bto\s*:\s*\{\s*session\s*:", code):
        errors.append(f"{name}: forbidden `send.to.session` (automation already bound to sessionID)")
    if re.search(r"\btypeof\s+tools\b", code):
        errors.append(f"{name}: forbidden bare `typeof tools` (OpenCode requires direct `tools.<ns>.<fn>(...)` calls)")

    rets = _extract_top_level_returns(code)
    for ln, expr in rets:
        if expr == "return;" or expr == "await finish()":
            continue
        if expr.startswith("{") and expr.endswith("}"):
            keys = _top_object_keys(expr)
            bad = [k for k in keys if k not in ALLOWED_TOP_KEYS]
            if bad:
                errors.append(f"{name}:L{ln}: illegal top-level return key(s) {bad} (allowed: state, done, send)")
            if "send" in keys and re.search(r"\bto\s*:", expr):
                errors.append(f"{name}:L{ln}: illegal `to` inside `send`")
        elif expr.startswith("finish(") or expr.startswith("await finish("):
            continue
        else:
            # Allow returning a variable only if named `res`/`out`? Better: warn/fail if clearly primitive or illegal
            if re.match(r"^(true|false|null|\d+|['\"])", expr):
                errors.append(f"{name}:L{ln}: illegal primitive return `{expr[:40]}`")
    return errors


def validate_spec(spec_path: pathlib.Path = SPEC_PATH) -> dict:
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    errors: list[str] = []
    checked = 0
    for item in spec.get("automations") or []:
        checked += 1
        code = item.get("code") or ""
        if item.get("code_file"):
            cf = ROOT / item["code_file"]
            if not cf.exists():
                errors.append(f"{item.get('key')}: missing code_file {cf}")
                continue
            code = cf.read_text(encoding="utf-8")
        errors.extend(validate_code(f"spec:{item.get('key')}", code))
    return {"ok": len(errors) == 0, "checked": checked, "errors": errors}


def live_audit(update_baseline: bool = False) -> dict:
    oc_db = _locate_opencode_db()
    if not oc_db:
        return {"ok": False, "error": "opencode_db_not_found"}

    con = sqlite3.connect(f"file:{oc_db}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    rows = con.execute(
        "SELECT id, name, status, run_count, failures, last_outcome, last_output, action "
        "FROM automation WHERE status = 'active' ORDER BY name"
    ).fetchall()
    con.close()

    baseline: dict[str, int] = {}
    if BASELINE_PATH.exists():
        try:
            baseline = json.loads(BASELINE_PATH.read_text(encoding="utf-8")).get("failures", {})
        except Exception:
            baseline = {}

    schema_errors: list[str] = []
    failure_deltas: list[dict] = []
    current_failures: dict[str, int] = {}

    for r in rows:
        aid = r["id"]
        name = r["name"]
        fails = int(r["failures"] or 0)
        current_failures[aid] = fails
        prev = int(baseline.get(aid, fails if not baseline else 0))
        if fails > prev:
            failure_deltas.append({
                "id": aid,
                "name": name,
                "prev_failures": prev,
                "failures": fails,
                "delta": fails - prev,
                "last_outcome": r["last_outcome"],
                "last_output": str(r["last_output"] or "")[:180],
            })
        try:
            act = json.loads(r["action"]) if isinstance(r["action"], str) else r["action"]
            if isinstance(act, dict) and act.get("type") == "code":
                schema_errors.extend(validate_code(f"live:{aid}:{name[:28]}", act.get("code") or ""))
        except Exception as exc:
            schema_errors.append(f"live:{aid}: action parse error: {exc}")

    if update_baseline or not BASELINE_PATH.exists():
        BASELINE_PATH.parent.mkdir(parents=True, exist_ok=True)
        BASELINE_PATH.write_text(
            json.dumps(
                {"updated_at": datetime.now(timezone.utc).isoformat(), "failures": current_failures},
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )

    return {
        "ok": len(schema_errors) == 0 and len(failure_deltas) == 0,
        "active_count": len(rows),
        "schema_errors_count": len(schema_errors),
        "schema_errors": schema_errors,
        "failure_deltas_count": len(failure_deltas),
        "failure_deltas": failure_deltas,
        "baseline_updated": bool(update_baseline or not BASELINE_PATH.exists()),
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--spec-only", action="store_true")
    ap.add_argument("--live-audit", action="store_true")
    ap.add_argument("--update-baseline", action="store_true")
    args = ap.parse_args()

    out: dict = {}
    if not args.live_audit:
        out["spec"] = validate_spec()
    if args.live_audit or not args.spec_only:
        out["live"] = live_audit(update_baseline=args.update_baseline)

    ok = all(v.get("ok", False) for v in out.values())
    out["ok"] = ok
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if ok else 2


if __name__ == "__main__":
    raise SystemExit(main())
