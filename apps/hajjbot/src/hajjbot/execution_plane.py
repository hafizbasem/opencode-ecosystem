# -*- coding: utf-8 -*-
"""Round-16 Kontrol Duzlemi vs Yurutme Duzlemi Ayirici & Kodla Zorunlu Kalkan (v2.27.0).

KALICI KULLANICI KURALI:
- Yurutme Duzlemi (Execution Plane = SADECE OpenCode):
  Tum 14 ajan turu, claim/apply, agent acquire, tab_lease acquire, canli WhatsApp
  mesaj/katilim/outbox tahliyesi ve zero-llm --execute islemleri YALNIZCA OpenCode
  oturumlari/otomasyonlari tarafindan calistirilabilir.
- Altyapi & Gozlem Duzlemi (Infra/Control Plane = Antigravity):
  Antigravity HICBIR ZAMAN ajanlari veya proje islerini dogrudan calistiramaz.
  Sadece kod/altyapi gelistirme, test, salt-okunur gozlem ve resmi OpenCode API
  uzerinden OpenCode'a gorev/compact/otomasyon iletme + dogrulama yapabilir.

Guvenlik Ozellikleri:
1) Cift-sinyalli hiyerarsik tespit (R16-B5): ANTIGRAVITY_* ortam degiskenleri veya
   Antigravity.exe / language_server.exe surec ebeveyn agaci HER ZAMAN miras kalan
   OPENCODE_CLIENT env degiskenini ezer!
2) Pure-ctypes native Win32 CreateToolhelp32Snapshot (<5 ms, 0 alt-surec!) ile
   X-HajjBot-Caller-Pid anti-spoof dogrulamasi (R16-B6).
3) APPEND-ONLY logs/control-plane-audit.jsonl denetim defteri.
4) Rol taklidi (impersonation) kalkanı (R16-B9): Antigravity duzleminden baska
   ajan roluyle (KOORDINATOR/JOIN/KOPRU...) agent_bus mesaji basmak yasaktir.
"""

import contextlib
import ctypes
import json
import os
import sys
import threading
import time
from datetime import timedelta
from pathlib import Path

from . import config

POLICY_VERSION = "r16-strict-v1"
EXIT_CODE_VIOLATION = 42
HTTP_STATUS_VIOLATION = 403

# Kanonik canli uretim koku (gecici unittest kokleriyle karismamasi icin)
CANONICAL_LIVE_ROOT = Path(r"C:\COMPUTERUSEAGENT\whatsapp-groups")

ANTIGRAVITY_ENV_KEYS = (
    "ANTIGRAVITY_AGENT",
    "ANTIGRAVITY_CONVERSATION_ID",
    "ANTIGRAVITY_ROOT_CONVERSATION_ID",
    "ANTIGRAVITY_LS_ADDRESS",
    "ANTIGRAVITY_TRAJECTORY_ID",
    "ANTIGRAVITY_PROJECT_ID",
    "ANTIGRAVITY_AGENTAPI_EXE",
    "AGY_REQUIRE_AUTHENTICATED_UI_BOOTSTRAP",
)

ANTIGRAVITY_PROC_MARKERS = (
    "antigravity.exe",
    "antigravity",
    "language_server.exe",
    "language_server_windows_x64.exe",
)

OPENCODE_PROC_MARKERS = (
    "opencode-cli.exe",
    "opencode-desktop.exe",
    "opencode-pty.exe",
    "opencode.exe",
    "opencode",
)

ALLOWED_ANTIGRAVITY_BUS_ROLES = frozenset({"ANTIGRAVITY", "ALTYAPI"})

_THREAD_CTX = threading.local()
_MCP_VERIFIED_STATE = {"verified": False, "plane": None, "ancestry": [], "checked": False}
_AUDIT_LOCK = threading.Lock()


class ExecutionPlaneViolationError(PermissionError):
    """OpenCode disi (orn. Antigravity) duzlemden dogrudan ajan/proje isi calistirma girisimi engellendi."""

    exit_code = EXIT_CODE_VIOLATION
    http_status = HTTP_STATUS_VIOLATION

    def __init__(self, action, plane_info, reason=None, suggestion=None):
        self.action = str(action or "unknown")
        self.plane_info = dict(plane_info or {})
        self.caller_plane = str(self.plane_info.get("plane") or "unknown")
        self.spoof_detected = bool(self.plane_info.get("spoof_detected", False))
        self.reason = str(
            reason
            or (
                f"KALICI KURAL (Round-16 / {POLICY_VERSION}): '{self.action}' yalnizca OpenCode yurutme duzleminden "
                f"calistirilabilir; mevcut cagiran duzlem='{self.caller_plane}'."
            )
        )
        self.suggestion = str(
            suggestion
            or "Ajan/proje isini dogrudan calistirmak yerine resmi OpenCode kontrol duzlemini kullanin: "
            "wa.ps1 control-plane dispatch|automation|compact|observe"
        )
        super().__init__(self.reason)

    def to_dict(self):
        return {
            "ok": False,
            "blocked": True,
            "error_code": "EXECUTION_PLANE_VIOLATION",
            "policy_version": POLICY_VERSION,
            "exit_code": self.exit_code,
            "http_status": self.http_status,
            "action": self.action,
            "caller_plane": self.caller_plane,
            "spoof_detected": self.spoof_detected,
            "error": self.reason,
            "suggestion": self.suggestion,
            "markers": self.plane_info.get("markers") or [],
            "ancestry": self.plane_info.get("ancestry") or [],
        }


# ------------------------------------------------------------------ Native Win32 Process Ancestry (<5 ms, 0 subprocess)
def _win32_process_table():
    """Windows CreateToolhelp32Snapshot ile {pid: (ppid, exe_name)} haritasini ~3 ms'de okur."""
    if os.name != "nt":
        return {}
    try:
        TH32CS_SNAPPROCESS = 0x00000002
        INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value

        class PROCESSENTRY32W(ctypes.Structure):
            _fields_ = [
                ("dwSize", ctypes.c_uint32),
                ("cntUsage", ctypes.c_uint32),
                ("th32ProcessID", ctypes.c_uint32),
                ("th32DefaultHeapID", ctypes.c_size_t),
                ("th32ModuleID", ctypes.c_uint32),
                ("cntThreads", ctypes.c_uint32),
                ("th32ParentProcessID", ctypes.c_uint32),
                ("pcPriClassBase", ctypes.c_long),
                ("dwFlags", ctypes.c_uint32),
                ("szExeFile", ctypes.c_wchar * 260),
            ]

        k32 = ctypes.windll.kernel32
        k32.CreateToolhelp32Snapshot.restype = ctypes.c_void_p
        k32.CreateToolhelp32Snapshot.argtypes = [ctypes.c_uint32, ctypes.c_uint32]
        k32.Process32FirstW.restype = ctypes.c_int
        k32.Process32FirstW.argtypes = [ctypes.c_void_p, ctypes.POINTER(PROCESSENTRY32W)]
        k32.Process32NextW.restype = ctypes.c_int
        k32.Process32NextW.argtypes = [ctypes.c_void_p, ctypes.POINTER(PROCESSENTRY32W)]
        k32.CloseHandle.argtypes = [ctypes.c_void_p]

        snap = k32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
        if not snap or snap == INVALID_HANDLE_VALUE:
            return {}
        table = {}
        try:
            entry = PROCESSENTRY32W()
            entry.dwSize = ctypes.sizeof(PROCESSENTRY32W)
            ok = k32.Process32FirstW(snap, ctypes.byref(entry))
            while ok:
                table[int(entry.th32ProcessID)] = (
                    int(entry.th32ParentProcessID),
                    str(entry.szExeFile or "").strip(),
                )
                ok = k32.Process32NextW(snap, ctypes.byref(entry))
        finally:
            k32.CloseHandle(snap)
        return table
    except Exception:
        return {}


def get_process_ancestry(pid=None, max_depth=14):
    """Verilen PID'nin ebeveyn surec zincirini [{'pid': ..., 'ppid': ..., 'name': ...}, ...] olarak dondurur."""
    target = int(pid if pid is not None else os.getpid())
    if target <= 0:
        return []
    if os.name == "nt":
        table = _win32_process_table()
        chain = []
        seen = set()
        cur = target
        for _ in range(max_depth):
            if cur <= 0 or cur in seen or cur not in table:
                break
            seen.add(cur)
            ppid, name = table[cur]
            chain.append({"pid": cur, "ppid": ppid, "name": name})
            if ppid <= 0 or ppid == cur:
                break
            cur = ppid
        return chain
    return [{"pid": target, "ppid": os.getppid(), "name": "posix"}]


def _ancestry_has(ancestry, markers):
    hits = []
    for item in ancestry or []:
        nm = str(item.get("name") or "").strip().lower()
        if any(nm == m or m in nm for m in markers):
            hits.append(f"proc:{item.get('name')}({item.get('pid')})")
    return hits


def init_mcp_plane_from_parent():
    """hajjbot.mcp_server.serve_stdio() baslangicinda ebeveyn sureci dogrular (OpenCode MCP vs Antigravity)."""
    anc = get_process_ancestry(os.getpid())
    ag_hits = _ancestry_has(anc, ANTIGRAVITY_PROC_MARKERS)
    oc_hits = _ancestry_has(anc, OPENCODE_PROC_MARKERS)
    env_ag = [k for k in ANTIGRAVITY_ENV_KEYS if os.environ.get(k)]
    if env_ag or ag_hits:
        _MCP_VERIFIED_STATE.update(
            {"verified": False, "plane": "antigravity", "ancestry": anc, "checked": True}
        )
    elif oc_hits:
        _MCP_VERIFIED_STATE.update(
            {"verified": True, "plane": "opencode_mcp", "ancestry": anc, "checked": True}
        )
    else:
        _MCP_VERIFIED_STATE.update(
            {"verified": False, "plane": "external_mcp", "ancestry": anc, "checked": True}
        )
    return dict(_MCP_VERIFIED_STATE)


@contextlib.contextmanager
def request_plane_context(http_headers=None, override_plane=None, enforce=None):
    """Web/HTTP veya test istekleri icin thread-local cagiran duzlem baglami."""
    prev_hdrs = getattr(_THREAD_CTX, "http_headers", None)
    prev_ovr = getattr(_THREAD_CTX, "override_plane", None)
    prev_enf = getattr(_THREAD_CTX, "enforce", None)
    _THREAD_CTX.http_headers = dict(http_headers) if http_headers is not None else None
    _THREAD_CTX.override_plane = override_plane
    _THREAD_CTX.enforce = enforce
    try:
        yield
    finally:
        _THREAD_CTX.http_headers = prev_hdrs
        _THREAD_CTX.override_plane = prev_ovr
        _THREAD_CTX.enforce = prev_enf


def _is_live_canonical_root():
    try:
        return config.ROOT.resolve() == CANONICAL_LIVE_ROOT.resolve()
    except Exception:
        return str(config.ROOT).strip().lower().rstrip("\\/") == str(CANONICAL_LIVE_ROOT).lower()


def _is_test_harness_context(env=None):
    e = env if env is not None else os.environ
    if e.get("HAJJBOT_ENFORCE_EXECUTION_PLANE") == "1":
        return False
    if getattr(_THREAD_CTX, "enforce", None) is True:
        return False
    if e.get("HAJJBOT_TESTING") == "1":
        return True
    if "unittest" in sys.modules or "pytest" in sys.modules:
        if not _is_live_canonical_root():
            return True
        # Canli kokte calisan salt-okunur/fixture unittest'leri ancak acik override yoksa koru
        if e.get("HAJJBOT_CALLER_PLANE") is None and getattr(_THREAD_CTX, "override_plane", None) is None:
            return True
    return False


def detect_caller_plane(pid=None, env=None, http_headers=None, allow_web_ui=False):
    """Cagiran surecin/istegin kontrol duzlemini cift-sinyalli + anti-spoof olarak belirler.

    Oncelik sirasi (R16-B5 & R16-B6):
    1) Thread-local acik override (testler icin)
    2) HTTP basliklari + X-HajjBot-Caller-Pid native Win32 anti-spoof dogrulamasi
    3) Acik HAJJBOT_CALLER_PLANE ortam degiskeni
    4) Dogrulanmis OpenCode MCP sunucu sureci (_MCP_VERIFIED_STATE)
    5) Negatif kesin isaret: ANTIGRAVITY_* ortam degiskenleri VEYA Antigravity.exe/language_server ebeveyn zinciri
       (Daima miras kalan OPENCODE_CLIENT env degiskenini ezer!)
    6) Pozitif kesin isaret: opencode-cli.exe / opencode-desktop.exe / opencode-pty.exe ebeveyn zinciri
    7) Aksi halde 'external_cli' (fail-closed: OpenCode degilse yurutme yasak!)
    """
    e = env if env is not None else os.environ
    hdrs_in = http_headers if http_headers is not None else getattr(_THREAD_CTX, "http_headers", None)
    ovr = getattr(_THREAD_CTX, "override_plane", None)

    if ovr:
        ov = str(ovr).strip().lower()
        allowed = ov in ("opencode", "opencode_mcp", "opencode_automation") or (allow_web_ui and ov == "web_ui")
        return {
            "plane": ov,
            "allowed_execution": allowed,
            "spoof_detected": False,
            "reason": f"override_plane={ov}",
            "markers": [f"override:{ov}"],
            "ancestry": [],
        }

    # 2) HTTP istek baglami (web.py /api/cli, /api/tab-lease, /api/validate vb.)
    if hdrs_in is not None:
        h = {str(k).lower(): str(v).strip() for k, v in hdrs_in.items() if v is not None}
        claimed_plane = h.get("x-hajjbot-caller-plane", "").lower()
        claimed_pid_raw = h.get("x-hajjbot-caller-pid", "")
        origin_hdr = h.get("x-hajjbot-origin", "").lower()
        markers = []
        anc = []
        spoof = False

        if claimed_pid_raw:
            try:
                cpid = int(claimed_pid_raw)
                if cpid > 0:
                    anc = get_process_ancestry(cpid)
                    ag_hits = _ancestry_has(anc, ANTIGRAVITY_PROC_MARKERS)
                    oc_hits = _ancestry_has(anc, OPENCODE_PROC_MARKERS)
                    if ag_hits:
                        markers.extend(ag_hits)
                        if claimed_plane in ("opencode", "opencode_mcp", "opencode_automation"):
                            spoof = True
                            markers.append("anti_spoof:claimed_opencode_but_antigravity_pid")
                        return {
                            "plane": "antigravity",
                            "allowed_execution": False,
                            "spoof_detected": spoof,
                            "reason": "HTTP X-HajjBot-Caller-Pid ebeveyn agacinda Antigravity tespit edildi"
                            + (" (SPOOF ENGELLENDI!)" if spoof else ""),
                            "markers": markers,
                            "ancestry": anc,
                        }
                    if oc_hits:
                        markers.extend(oc_hits)
                        return {
                            "plane": "opencode",
                            "allowed_execution": True,
                            "spoof_detected": False,
                            "reason": "HTTP X-HajjBot-Caller-Pid ebeveyn agaci OpenCode olarak dogrulandi",
                            "markers": markers,
                            "ancestry": anc,
                        }
            except Exception:
                pass

        if claimed_plane == "antigravity":
            return {
                "plane": "antigravity",
                "allowed_execution": False,
                "spoof_detected": False,
                "reason": "HTTP X-HajjBot-Caller-Plane=antigravity",
                "markers": ["header:antigravity"],
                "ancestry": anc,
            }
        if claimed_plane in ("opencode", "opencode_mcp", "opencode_automation"):
            # PID verildiyse ama OpenCode sureci bulunamadiysa yine de fail-closed kontrolu:
            # Sadece gecersiz/sahte PID degilse veya test/dogrulanmis ise izin ver
            if claimed_pid_raw and anc and not _ancestry_has(anc, OPENCODE_PROC_MARKERS):
                return {
                    "plane": "external_cli",
                    "allowed_execution": False,
                    "spoof_detected": True,
                    "reason": "HTTP X-HajjBot-Caller-Plane=opencode iddia edildi ama PID ebeveyninde OpenCode yok (SPOOF)",
                    "markers": ["anti_spoof:no_opencode_ancestor"],
                    "ancestry": anc,
                }
            return {
                "plane": claimed_plane,
                "allowed_execution": True,
                "spoof_detected": False,
                "reason": f"HTTP header={claimed_plane}",
                "markers": [f"header:{claimed_plane}"],
                "ancestry": anc,
            }
        if origin_hdr == "web-ui" or (not claimed_plane and h.get("user-agent", "").lower().startswith("mozilla/")):
            return {
                "plane": "web_ui",
                "allowed_execution": bool(allow_web_ui),
                "spoof_detected": False,
                "reason": "Web Panel tarayici istegi",
                "markers": ["header:web_ui"],
                "ancestry": [],
            }
        return {
            "plane": "external_http",
            "allowed_execution": False,
            "spoof_detected": False,
            "reason": "HTTP isteginde dogrulanmis OpenCode caller-plane yok (fail-closed)",
            "markers": ["header:missing_caller_plane"],
            "ancestry": anc,
        }

    # 3) Acik ortam degiskeni override (test veya explicit etiketleme)
    explicit_env = str(e.get("HAJJBOT_CALLER_PLANE") or "").strip().lower()
    if explicit_env:
        allowed = explicit_env in ("opencode", "opencode_mcp", "opencode_automation")
        return {
            "plane": explicit_env,
            "allowed_execution": allowed,
            "spoof_detected": False,
            "reason": f"HAJJBOT_CALLER_PLANE={explicit_env}",
            "markers": [f"env:HAJJBOT_CALLER_PLANE={explicit_env}"],
            "ancestry": [],
        }

    # 4) Dogrulanmis MCP sunucu sureci (OpenCode'un baslattigi hajjbot.mcp_server)
    if _MCP_VERIFIED_STATE.get("checked") and _MCP_VERIFIED_STATE.get("verified"):
        return {
            "plane": "opencode_mcp",
            "allowed_execution": True,
            "spoof_detected": False,
            "reason": "Dogrulanmis OpenCode MCP sunucusu (ebeveyn: opencode-cli)",
            "markers": ["mcp:opencode_verified"],
            "ancestry": _MCP_VERIFIED_STATE.get("ancestry") or [],
        }

    # 5) Negatif kesin isaret (R16-B5: ANTIGRAVITY_* ve Antigravity.exe HER ZAMAN oncelikli!)
    env_ag = [f"env:{k}" for k in ANTIGRAVITY_ENV_KEYS if e.get(k)]
    anc = get_process_ancestry(pid if pid is not None else os.getpid())
    proc_ag = _ancestry_has(anc, ANTIGRAVITY_PROC_MARKERS)
    if env_ag or proc_ag:
        markers = env_ag + proc_ag
        if e.get("OPENCODE_CLIENT"):
            markers.append("ignored_inherited:OPENCODE_CLIENT=" + str(e.get("OPENCODE_CLIENT")))
        return {
            "plane": "antigravity",
            "allowed_execution": False,
            "spoof_detected": False,
            "reason": "Antigravity kontrol/altyapi duzlemi tespit edildi (ajan/proje yurutme yasak)",
            "markers": markers,
            "ancestry": anc,
        }

    # 6) Pozitif kesin isaret: OpenCode surec ebeveyn agaci
    proc_oc = _ancestry_has(anc, OPENCODE_PROC_MARKERS)
    if proc_oc:
        return {
            "plane": "opencode",
            "allowed_execution": True,
            "spoof_detected": False,
            "reason": "OpenCode surec ebeveyn agaci dogrulandi",
            "markers": proc_oc,
            "ancestry": anc,
        }

    # 7) Bilinmeyen harici CLI (fail-closed)
    return {
        "plane": "external_cli",
        "allowed_execution": False,
        "spoof_detected": False,
        "reason": "Ebeveyn agacinda dogrulanmis OpenCode sureci bulunamadi (fail-closed)",
        "markers": ["no_opencode_ancestor"],
        "ancestry": anc,
    }


# ------------------------------------------------------------------ APPEND-ONLY Audit Ledger
def audit_log_path():
    p = config.ROOT / "logs" / "control-plane-audit.jsonl"
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def record_audit_event(
    event_type,
    action,
    decision,
    caller_plane="unknown",
    role=None,
    detail=None,
    spoof_detected=False,
    markers=None,
):
    """APPEND-ONLY logs/control-plane-audit.jsonl kaydi yazar."""
    rec = {
        "ts": config.now_iso(),
        "ts_utc": config.now_utc_iso(),
        "policy_version": POLICY_VERSION,
        "event_type": str(event_type or "plane_check"),
        "action": str(action or ""),
        "decision": str(decision or ""),
        "caller_plane": str(caller_plane or "unknown"),
        "role": str(role or "") or None,
        "spoof_detected": bool(spoof_detected),
        "pid": os.getpid(),
        "markers": list(markers or [])[:8],
        "detail": detail if isinstance(detail, (dict, list, str, int, float, bool)) else str(detail or ""),
    }
    p = audit_log_path()
    try:
        with _AUDIT_LOCK:
            with p.open("a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    except Exception:
        pass
    return rec


def read_audit_tail(limit=50):
    p = audit_log_path()
    if not p.exists():
        return []
    rows = []
    try:
        for ln in p.read_text(encoding="utf-8", errors="ignore").splitlines():
            ln = ln.strip()
            if not ln:
                continue
            try:
                rows.append(json.loads(ln))
            except Exception:
                continue
    except Exception:
        return []
    return rows[-max(1, int(limit or 50)) :]


def audit_summary(hours=24.0):
    rows = read_audit_tail(limit=2000)
    cutoff = config.now() - timedelta(hours=float(hours or 24.0))
    recent = []
    for r in rows:
        dt = config.parse_iso(r.get("ts"))
        if dt is None or dt >= cutoff:
            recent.append(r)
    by_decision = {}
    by_plane = {}
    spoof_count = 0
    recent_denies = []
    recent_dispatches = []
    for r in recent:
        dec = str(r.get("decision") or "unknown")
        pl = str(r.get("caller_plane") or "unknown")
        by_decision[dec] = by_decision.get(dec, 0) + 1
        by_plane[pl] = by_plane.get(pl, 0) + 1
        if r.get("spoof_detected"):
            spoof_count += 1
        if dec in ("deny", "spoof_deny"):
            recent_denies.append(r)
        if str(r.get("event_type") or "").startswith("opencode_"):
            recent_dispatches.append(r)
    return {
        "ok": True,
        "policy_version": POLICY_VERSION,
        "audit_path": str(audit_log_path()),
        "window_hours": float(hours or 24.0),
        "total_events": len(recent),
        "by_decision": by_decision,
        "by_plane": by_plane,
        "deny_count": len(recent_denies),
        "spoof_deny_count": spoof_count,
        "opencode_dispatch_count": len(recent_dispatches),
        "recent_denies": recent_denies[-10:],
        "recent_dispatches": recent_dispatches[-10:],
    }


# ------------------------------------------------------------------ Enforcement Gates
def require_opencode_plane(
    action,
    role=None,
    detail=None,
    allow_web_ui=False,
    enforce_in_tests=False,
    log_allows=False,
):
    """Ajan/proje yurutme kapisi: OpenCode disindan gelen tum dogrudan yurutme girisimlerini SERT engeller."""
    if not enforce_in_tests and _is_test_harness_context():
        return {
            "plane": "test_harness",
            "allowed_execution": True,
            "spoof_detected": False,
            "reason": "unittest_fixture_bypass",
        }

    info = detect_caller_plane(allow_web_ui=allow_web_ui)
    if info.get("allowed_execution"):
        if log_allows:
            record_audit_event(
                event_type="plane_gate",
                action=action,
                decision="allow",
                caller_plane=info["plane"],
                role=role,
                detail=detail,
                markers=info.get("markers"),
            )
        return info

    dec = "spoof_deny" if info.get("spoof_detected") else "deny"
    record_audit_event(
        event_type="plane_gate",
        action=action,
        decision=dec,
        caller_plane=info["plane"],
        role=role,
        detail=detail or info.get("reason"),
        spoof_detected=bool(info.get("spoof_detected")),
        markers=info.get("markers"),
    )
    raise ExecutionPlaneViolationError(action=action, plane_info=info)


def require_valid_bus_sender(sender_role, session_id=None, enforce_in_tests=False):
    """R16-B9: Antigravity duzleminden baska ajan rolu (KOORDINATOR/JOIN/KOPRU...) taklidini engeller."""
    if not enforce_in_tests and _is_test_harness_context():
        return {"allowed": True, "plane": "test_harness"}

    info = detect_caller_plane(allow_web_ui=True)
    if info.get("plane") != "antigravity":
        return {"allowed": True, "plane": info.get("plane")}

    norm = str(sender_role or "").strip().upper()
    if norm in ALLOWED_ANTIGRAVITY_BUS_ROLES:
        return {"allowed": True, "plane": "antigravity", "role": norm}

    record_audit_event(
        event_type="role_impersonation_gate",
        action=f"agent_bus.post_message:{norm}",
        decision="deny",
        caller_plane="antigravity",
        role=norm,
        detail=f"Antigravity yalniz {sorted(ALLOWED_ANTIGRAVITY_BUS_ROLES)} rolleriyle bus mesaji yazabilir (session={session_id})",
        markers=info.get("markers"),
    )
    raise ExecutionPlaneViolationError(
        action=f"agent_bus.post_message:{norm}",
        plane_info=info,
        reason=(
            f"KALICI KURAL (Round-16 / R16-B9): Antigravity duzleminden '{norm}' ajan rolu taklit edilemez! "
            f"Yalniz {sorted(ALLOWED_ANTIGRAVITY_BUS_ROLES)} rolleriyle altyapi/plan bildirimi yazilabilir."
        ),
        suggestion="sender_role='ANTIGRAVITY' ve session_id='ses_antigravity_f8365f' kullanin.",
    )


# ------------------------------------------------------------------ Static + Live Surface Audit (S1..S10)
DIRECT_EXECUTION_SURFACES = [
    ("S1", "scripts/live_wa_agents_chat.py", "require_opencode_plane", "Dogrudan WA mesaj gonderimi & outbox tahliye kuryesi"),
    ("S2", "src/hajjbot/core.py", "require_opencode_plane", "Join claim_run & apply_result"),
    ("S3", "src/hajjbot/agents.py", "require_opencode_plane", "Cok-ajanli acquire/finish yurutme kilidi"),
    ("S4", "src/hajjbot/tab_lease.py", "require_opencode_plane", "wa-join tek-sahip sekme kilidi acquire"),
    ("S5", "src/hajjbot/comptia.py", "require_opencode_plane", "Canli WA teslimat makbuzu ack_outbox / inbox ack"),
    ("S6", "src/hajjbot/zero_llm.py", "require_opencode_plane", "Deterministik ajan yurutme (--execute)"),
    ("S7", "scripts/wa.ps1", "X-HajjBot-Caller-Plane", "CLI -> Panel HTTP cagiran duzlem & PID iletimi"),
    ("S8", "src/hajjbot/web.py", "request_plane_context", "Web Panel /api/cli anti-spoof HTTP 403 kapisi"),
    ("S9", "src/hajjbot/agent_bus.py", "require_valid_bus_sender", "Antigravity rol taklidi (impersonation) kalkanı"),
    ("S10", "src/hajjbot/opencode_client.py", "prompt_session", "Resmi OpenCode HttpApi koprusu (/api/session & /api/experimental/automation)"),
]


def audit_direct_execution_surfaces(root=None):
    """S1..S10 dogrudan calistirma yuzeylerinin tamaminda kalkan kodunun kurulu oldugunu dogrular."""
    base = Path(root) if root else config.ROOT
    items = []
    protected = 0
    for sid, rel, marker, desc in DIRECT_EXECUTION_SURFACES:
        fp = base / rel
        exists = fp.is_file()
        has_marker = False
        if exists:
            try:
                has_marker = marker in fp.read_text(encoding="utf-8", errors="ignore")
            except Exception:
                has_marker = False
        if has_marker:
            protected += 1
        items.append(
            {
                "id": sid,
                "path": rel,
                "marker": marker,
                "description": desc,
                "exists": exists,
                "protected": has_marker,
            }
        )
    return {
        "ok": protected == len(DIRECT_EXECUTION_SURFACES),
        "policy_version": POLICY_VERSION,
        "protected_count": protected,
        "total_surfaces": len(DIRECT_EXECUTION_SURFACES),
        "surfaces": items,
    }
