//! HajjBot APEX-FLEET v3.0 — Sandboxed Hot-Reloadable `.wasm` Skill Engine (`wasmtime`).
//!
//! Loads `.wasm` skill modules from `skills/wasm/*.wasm` with strict fuel metering (anti-infinite-loop),
//! deterministic execution, and simple JSON-in / JSON-out linear-memory ABI:
//! - Guest exports: `memory`, `alloc(len: i32) -> i32`, `run(ptr: i32, len: i32) -> i64`
//!   where return `i64` packs `(out_ptr << 32) | out_len`.

use anyhow::{Context, Result, anyhow};
use parking_lot::RwLock;
use serde::{Deserialize, Serialize};
use serde_json::Value;
use std::collections::BTreeMap;
use std::fs;
use std::path::{Path, PathBuf};
use std::time::{Instant, SystemTime};
use wasmtime::{Config, Engine, Linker, Module, Store};

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct WasmSkillInfo {
    pub name: String,
    pub path: String,
    pub bytes: u64,
    pub mtime_secs: u64,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct WasmRunOutput {
    pub ok: bool,
    pub skill: String,
    pub fuel_consumed: u64,
    pub elapsed_ms: f64,
    pub output: Value,
}

struct CachedSkill {
    module: Module,
    info: WasmSkillInfo,
}

pub struct WasmSkillHost {
    engine: Engine,
    skills_dir: PathBuf,
    cache: RwLock<BTreeMap<String, CachedSkill>>,
    default_fuel: u64,
}

impl WasmSkillHost {
    pub fn new(skills_dir: impl AsRef<Path>) -> Result<Self> {
        let mut cfg = Config::new();
        cfg.consume_fuel(true);
        let engine = Engine::new(&cfg)?;
        let dir = skills_dir.as_ref().to_path_buf();
        let _ = fs::create_dir_all(&dir);
        let host = Self {
            engine,
            skills_dir: dir,
            cache: RwLock::new(BTreeMap::new()),
            default_fuel: 20_000_000,
        };
        host.reload_all()?;
        Ok(host)
    }

    pub fn reload_all(&self) -> Result<usize> {
        let mut fresh = BTreeMap::new();
        if self.skills_dir.exists() {
            for entry in fs::read_dir(&self.skills_dir)? {
                let entry = entry?;
                let p = entry.path();
                if p.extension().and_then(|e| e.to_str()) != Some("wasm") {
                    continue;
                }
                let name = p
                    .file_stem()
                    .and_then(|s| s.to_str())
                    .unwrap_or("unnamed")
                    .to_string();
                let meta = entry.metadata()?;
                let mtime_secs = meta
                    .modified()
                    .ok()
                    .and_then(|t| t.duration_since(SystemTime::UNIX_EPOCH).ok())
                    .map(|d| d.as_secs())
                    .unwrap_or(0);
                let module = Module::from_file(&self.engine, &p)
                    .with_context(|| format!("compiling wasm skill {}", p.display()))?;
                fresh.insert(
                    name.clone(),
                    CachedSkill {
                        module,
                        info: WasmSkillInfo {
                            name,
                            path: p.display().to_string(),
                            bytes: meta.len(),
                            mtime_secs,
                        },
                    },
                );
            }
        }
        let n = fresh.len();
        *self.cache.write() = fresh;
        Ok(n)
    }

    pub fn list(&self) -> Vec<WasmSkillInfo> {
        self.cache.read().values().map(|c| c.info.clone()).collect()
    }

    pub fn run_json(&self, skill_name: &str, input: &Value) -> Result<WasmRunOutput> {
        let t0 = Instant::now();
        let module = {
            let guard = self.cache.read();
            guard
                .get(skill_name)
                .map(|c| c.module.clone())
                .ok_or_else(|| anyhow!("wasm skill '{}' not loaded", skill_name))?
        };

        let mut store = Store::new(&self.engine, ());
        store.set_fuel(self.default_fuel)?;
        let linker = Linker::new(&self.engine);
        let instance = linker.instantiate(&mut store, &module)?;

        let memory = instance
            .get_memory(&mut store, "memory")
            .ok_or_else(|| anyhow!("wasm skill missing `memory` export"))?;
        let alloc = instance
            .get_typed_func::<i32, i32>(&mut store, "alloc")
            .context("wasm skill missing `alloc(i32) -> i32`")?;
        let run_fn = instance
            .get_typed_func::<(i32, i32), i64>(&mut store, "run")
            .context("wasm skill missing `run(i32, i32) -> i64`")?;

        let payload = serde_json::to_vec(input)?;
        let in_len = payload.len() as i32;
        let in_ptr = alloc.call(&mut store, in_len)?;
        memory.write(&mut store, in_ptr as usize, &payload)?;

        let packed = run_fn.call(&mut store, (in_ptr, in_len))?;
        let out_ptr = ((packed as u64) >> 32) as usize;
        let out_len = ((packed as u64) & 0xFFFF_FFFF) as usize;
        let mut out_buf = vec![0u8; out_len];
        memory.read(&store, out_ptr, &mut out_buf)?;

        let remaining = store.get_fuel().unwrap_or(0);
        let consumed = self.default_fuel.saturating_sub(remaining);
        let output: Value = serde_json::from_slice(&out_buf)
            .unwrap_or_else(|_| Value::String(String::from_utf8_lossy(&out_buf).to_string()));

        Ok(WasmRunOutput {
            ok: true,
            skill: skill_name.to_string(),
            fuel_consumed: consumed,
            elapsed_ms: (t0.elapsed().as_secs_f64() * 1000.0 * 100.0).round() / 100.0,
            output,
        })
    }
}
