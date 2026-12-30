# -*- coding: utf-8 -*-
"""Sync APEX-FLEET v4.x automations to OpenCode via official HTTP API (`opencode-cli.exe api`).

Zero direct writes to `opencode.db`!
Runs `validate_automations_v3.py` pre-flight schema check before applying ANY patch.
Supports `code_file` (e.g., `browser/wa_channel_bridge.js`) for single-source-of-truth 0-LLM Code-Mode scripts.
"""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(r"C:\COMPUTERUSEAGENT\whatsapp-groups")
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
from hajjbot import opencode_client  # noqa: E402
import validate_automations_v3 as validator  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true", help="Apply updates via OpenCode API")
    ap.add_argument("--create-missing", action="store_true", help="Create new automations")
    ap.add_argument("--resume-created", action="store_true", help="Keep newly created automations active")
    args = ap.parse_args()

    spec_path = ROOT / "config" / "automations.v3.json"
    pre = validator.validate_spec(spec_path)
    if not pre["ok"]:
        print(json.dumps({"ok": False, "preflight_failed": True, "errors": pre["errors"]}, ensure_ascii=False, indent=2))
        raise SystemExit(2)

    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    live = opencode_client.list_automations_api(use_cache=False)
    live_by_id = {a.get("id"): a for a in (live.get("items") or []) if isinstance(a, dict)}
    live_by_name = {a.get("name"): a for a in (live.get("items") or []) if isinstance(a, dict)}

    report = {"ok": True, "apply": args.apply, "live_count": len(live_by_id), "actions": []}

    for item in spec.get("automations") or []:
        aid = item.get("id")
        if not aid and item["name"] in live_by_name:
            aid = live_by_name[item["name"]].get("id")
        code = item.get("code") or ""
        if item.get("code_file"):
            code = (ROOT / item["code_file"]).read_text(encoding="utf-8")
        payload = {
            "name": item["name"],
            "trigger": {"type": "every", "every": item["every"], "tz": spec.get("timezone", "Europe/Istanbul")},
            "action": {"type": item["action_type"], "code": code},
            "directory": spec.get("project_root", str(ROOT)),
        }
        if aid and aid in live_by_id:
            act_rec = {"key": item["key"], "id": aid, "op": "patch", "name": item["name"], "every": item["every"], "code_bytes": len(code)}
            if args.apply:
                res = opencode_client.api_request("PATCH", f"/api/experimental/automation/{aid}", data=payload, timeout=20)
                act_rec["ok"] = bool(res.get("ok"))
                act_rec["error"] = res.get("error")
                if not act_rec["ok"]:
                    report["ok"] = False
            report["actions"].append(act_rec)
        else:
            act_rec = {"key": item["key"], "id": None, "op": "create", "name": item["name"], "every": item["every"], "code_bytes": len(code)}
            if args.apply and args.create_missing:
                create_payload = dict(payload)
                create_payload["sessionID"] = item.get("session_id") or "ses_d63f60c93ffeyNUbYrt1yDdyTc"
                res = opencode_client.api_request("POST", "/api/experimental/automation", data=create_payload, timeout=20)
                act_rec["ok"] = bool(res.get("ok"))
                act_rec["error"] = res.get("error")
                created_id = (res.get("data") or {}).get("id") if isinstance(res.get("data"), dict) else None
                act_rec["created_id"] = created_id
                if created_id and not args.resume_created:
                    opencode_client.automation_pause(created_id)
                if not act_rec["ok"]:
                    report["ok"] = False
            report["actions"].append(act_rec)

    print(json.dumps(report, ensure_ascii=False, indent=2))
    if not report["ok"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
