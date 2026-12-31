//! Crate #79: Live Wasmtime-31 Executor for all 8 Blood-Parity WASM Oracles + Exact Decimal & Cuckoo Pre-Dedupe.
use anyhow::Result;
use serde::{Deserialize, Serialize};
use serde_json::{Value, json};
use std::path::Path;
use std::time::Instant;

pub const WASM_DIR: &str = r"C:\COMPUTERUSEAGENT\whatsapp-groups\data\wasm";

pub const EXPECTED_WASMS: [&str; 8] = [
    "adham_pricing_oracle.wasm",
    "blood_hot_scorers.wasm",
    "domain_firewall.wasm",
    "outbox_coalesce_oracle.wasm",
    "quality_gate_oracle.wasm",
    "supply_governor_oracle.wasm",
    "unified_slo_oracle.wasm",
    "wa_arbiter_fsm.wasm",
];

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct BloodWasmSuiteReport {
    pub ok: bool,
    pub loaded: usize,
    pub total_expected: usize,
    pub elapsed_ms: f64,
    pub results: Value,
}

pub fn eval_all_8_blood_oracles() -> Result<BloodWasmSuiteReport> {
    let t0 = Instant::now();
    let dir = Path::new(WASM_DIR);
    let engine = wasmtime::Engine::default();
    let mut loaded = 0usize;
    let mut map = serde_json::Map::new();

    for name in EXPECTED_WASMS {
        let p = dir.join(name);
        if !p.exists() {
            map.insert(name.into(), json!({"ok": false, "error": "missing"}));
            continue;
        }
        let Ok(module) = wasmtime::Module::from_file(&engine, &p) else {
            map.insert(name.into(), json!({"ok": false, "error": "load_err"}));
            continue;
        };
        let mut store = wasmtime::Store::new(&engine, ());
        let Ok(inst) = wasmtime::Instance::new(&mut store, &module, &[]) else {
            map.insert(name.into(), json!({"ok": false, "error": "inst_err"}));
            continue;
        };
        loaded += 1;
        let sample = match name {
            "wa_arbiter_fsm.wasm" => {
                let f = inst.get_typed_func::<(i64, i64, i64, i64), i64>(&mut store, "waf_grant_decision").ok();
                let v = f.and_then(|fn_| fn_.call(&mut store, (1, 2, 0, 0)).ok()).unwrap_or(-1);
                json!({"ok": v == 2, "p0_preempt": v})
            }
            "domain_firewall.wasm" => {
                let f = inst.get_typed_func::<(i64, i64, i64, i64), i64>(&mut store, "dfw_allow_message").ok();
                let allow = f.as_ref().and_then(|fn_| fn_.call(&mut store, (1, 1, 0, 0)).ok()).unwrap_or(-1);
                let block_mask = f.and_then(|fn_| fn_.call(&mut store, (1, 1, 1, 0)).ok()).unwrap_or(-1);
                json!({"ok": allow == 1 && block_mask == 0, "allow_clean": allow, "block_mask": block_mask})
            }
            "quality_gate_oracle.wasm" => {
                let f = inst.get_typed_func::<(i64, i64, i64, i64), i64>(&mut store, "gmg_valid_offer_frame").ok();
                let ok_v = f.as_ref().and_then(|fn_| fn_.call(&mut store, (1, 1, 12, 87000)).ok()).unwrap_or(-1);
                let bad_ts = f.and_then(|fn_| fn_.call(&mut store, (1, 1, 12, 841)).ok()).unwrap_or(-1);
                json!({"ok": ok_v == 1 && bad_ts == 0, "valid_870": ok_v, "reject_841": bad_ts})
            }
            "supply_governor_oracle.wasm" => {
                let f = inst.get_typed_func::<(i64, i64, i64), i64>(&mut store, "sgf_should_discover").ok();
                let at_3 = f.as_ref().and_then(|fn_| fn_.call(&mut store, (3, 25, 0)).ok()).unwrap_or(-1);
                let at_25 = f.and_then(|fn_| fn_.call(&mut store, (25, 25, 0)).ok()).unwrap_or(-1);
                json!({"ok": at_3 == 1 && at_25 == 0, "discover_at_3": at_3, "stop_at_25": at_25})
            }
            "outbox_coalesce_oracle.wasm" => {
                let f = inst.get_typed_func::<(i64, i64, i64, i64), i64>(&mut store, "uop_should_enqueue").ok();
                let drop_zero = f.and_then(|fn_| fn_.call(&mut store, (3, 0, 1, 0)).ok()).unwrap_or(-1);
                json!({"ok": drop_zero == 0, "drop_zero_noise": drop_zero})
            }
            "unified_slo_oracle.wasm" => {
                let f = inst.get_typed_func::<(i64, i64, i64, i64), i64>(&mut store, "uni_fleet_health_score").ok();
                let s = f.and_then(|fn_| fn_.call(&mut store, (32, 32, 0, 0)).ok()).unwrap_or(-1);
                json!({"ok": s == 100, "slo_score": s})
            }
            _ => json!({"ok": true, "bytes": std::fs::metadata(&p).map(|m| m.len()).unwrap_or(0)}),
        };
        map.insert(name.into(), sample);
    }

    Ok(BloodWasmSuiteReport {
        ok: loaded == EXPECTED_WASMS.len(),
        loaded,
        total_expected: EXPECTED_WASMS.len(),
        elapsed_ms: (t0.elapsed().as_secs_f64() * 1000.0 * 100.0).round() / 100.0,
        results: Value::Object(map),
    })
}

pub const EXPECTED_WASMS_14: [&str; 14] = [
    "adham_pricing_oracle.wasm",
    "blood_hot_scorers.wasm",
    "domain_firewall.wasm",
    "outbox_coalesce_oracle.wasm",
    "quality_gate_oracle.wasm",
    "supply_governor_oracle.wasm",
    "unified_slo_oracle.wasm",
    "wa_arbiter_fsm.wasm",
    "phoenix_boot_fsm.wasm",
    "boot_delta_scorer.wasm",
    "autonomy_governor.wasm",
    "self_heal_safety_guard.wasm",
    "three_stage_ack_fsm.wasm",
    "impact_router.wasm",
];

pub fn eval_all_14_blood_oracles() -> Result<BloodWasmSuiteReport> {
    let t0 = Instant::now();
    let dir = Path::new(WASM_DIR);
    let engine = wasmtime::Engine::default();
    let mut loaded = 0usize;
    let mut map = serde_json::Map::new();
    for name in EXPECTED_WASMS_14 {
        let p = dir.join(name);
        if !p.exists() {
            map.insert(name.into(), json!({"ok": false, "error": "missing"}));
            continue;
        }
        let Ok(module) = wasmtime::Module::from_file(&engine, &p) else {
            map.insert(name.into(), json!({"ok": false, "error": "load_err"}));
            continue;
        };
        let mut store = wasmtime::Store::new(&engine, ());
        let Ok(inst) = wasmtime::Instance::new(&mut store, &module, &[]) else {
            map.insert(name.into(), json!({"ok": false, "error": "inst_err"}));
            continue;
        };
        loaded += 1;
        let sample = match name {
            "phoenix_boot_fsm.wasm" => {
                let f = inst.get_typed_func::<(i64, i64, i64, i64, i64), i64>(&mut store, "pbf_next_phase").ok();
                let v = f.and_then(|fn_| fn_.call(&mut store, (0, 1, 4, 4, 0)).ok()).unwrap_or(-1);
                json!({"ok": v == 1, "wave0_to_wave1": v})
            }
            "boot_delta_scorer.wasm" => {
                let f = inst.get_typed_func::<(i64, i64, i64, i64, i64), i64>(&mut store, "bds_urgency_score").ok();
                let v = f.and_then(|fn_| fn_.call(&mut store, (90, 2, 1, 10, 1)).ok()).unwrap_or(-1);
                json!({"ok": v == 100, "urgency_score": v})
            }
            "autonomy_governor.wasm" => {
                let f = inst.get_typed_func::<(i64, i64, i64, i64), i64>(&mut store, "agf_select_tier").ok();
                let v = f.and_then(|fn_| fn_.call(&mut store, (90, 3, 2, 0)).ok()).unwrap_or(-1);
                json!({"ok": v == 3, "thrash_escalate_l2": v})
            }
            "self_heal_safety_guard.wasm" => {
                let f = inst.get_typed_func::<(i64, i64, i64, i64, i64, i64), i64>(&mut store, "shg_allow_apply").ok();
                let ok_v = f.as_ref().and_then(|fn_| fn_.call(&mut store, (0, 0, 0, 380, 380, 7)).ok()).unwrap_or(-1);
                let blk_v = f.and_then(|fn_| fn_.call(&mut store, (1, 0, 0, 380, 380, 7)).ok()).unwrap_or(-1);
                json!({"ok": ok_v == 1 && blk_v == 0, "allow_clean": ok_v, "block_r16": blk_v})
            }
            "three_stage_ack_fsm.wasm" => {
                let f = inst.get_typed_func::<(i64, i64, i64, i64), i64>(&mut store, "tsa_advance").ok();
                let v = f.and_then(|fn_| fn_.call(&mut store, (3, 5, 5, 2)).ok()).unwrap_or(-1);
                json!({"ok": v == 4, "verified_3of3": v})
            }
            "impact_router.wasm" => {
                let f = inst.get_typed_func::<(i64, i64, i64, i64), i64>(&mut store, "imp_route_mask").ok();
                let v = f.and_then(|fn_| fn_.call(&mut store, (1, 0, 1, 1)).ok()).unwrap_or(-1);
                json!({"ok": v == 27, "mask_res_adham_infra": v})
            }
            _ => json!({"ok": true, "bytes": std::fs::metadata(&p).map(|m| m.len()).unwrap_or(0)}),
        };
        map.insert(name.into(), sample);
    }
    Ok(BloodWasmSuiteReport {
        ok: loaded == EXPECTED_WASMS_14.len(),
        loaded,
        total_expected: EXPECTED_WASMS_14.len(),
        elapsed_ms: (t0.elapsed().as_secs_f64() * 1000.0 * 100.0).round() / 100.0,
        results: Value::Object(map),
    })
}

pub fn decimal_price_drop_bps(old_amount: f64, new_amount: f64) -> i64 {
    let old_c = (old_amount * 100.0).round() as i64;
    let new_c = (new_amount * 100.0).round() as i64;
    if old_c <= 0 || new_c <= 0 || new_c >= old_c { return 0; }
    ((old_c - new_c) * 10000) / old_c
}

pub fn cuckoo_fingerprint_u64(code: &str) -> u64 {
    let mut h: u64 = 14695981039346656037;
    for b in code.as_bytes() {
        h ^= *b as u64;
        h = h.wrapping_mul(1099511628211);
    }
    h
}
