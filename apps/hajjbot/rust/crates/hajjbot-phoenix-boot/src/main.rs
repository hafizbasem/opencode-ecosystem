#![cfg_attr(windows, windows_subsystem = "windows")]
//! Zero-Flash Win32 GUI-Subsystem Phoenix Boot & Shutdown Freeze Binary (`bin/hajjbot-phoenix.exe`).
use hajjbot_phoenix_boot::{execute_cold_boot, execute_pre_shutdown_freeze};
use std::path::PathBuf;

fn main() {
    let args: Vec<String> = std::env::args().collect();
    let root = PathBuf::from(r"C:\COMPUTERUSEAGENT\whatsapp-groups");
    if args.iter().any(|a| a == "--freeze") {
        let _ = execute_pre_shutdown_freeze(&root, "manual_clean_freeze");
        return;
    }
    if args.iter().any(|a| a == "--cold-boot") || args.len() <= 1 {
        let _ = execute_cold_boot(&root, true);
    }
}
