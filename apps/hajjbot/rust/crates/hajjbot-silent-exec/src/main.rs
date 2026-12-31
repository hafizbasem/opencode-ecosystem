#![cfg_attr(windows, windows_subsystem = "windows")]
//! Zero-Flash Native Windows Launcher (`silent-exec.exe`): spawns any executable with CREATE_NO_WINDOW (0x08000000).
use std::env;
use std::process::{Command, Stdio};

fn main() {
    let mut args = env::args().skip(1);
    let Some(prog) = args.next() else { return; };
    let rest: Vec<String> = args.collect();
    let mut cmd = Command::new(&prog);
    cmd.args(&rest)
        .stdin(Stdio::null())
        .stdout(Stdio::null())
        .stderr(Stdio::null());
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        cmd.creation_flags(0x08000000);
    }
    let _ = cmd.spawn();
}
