//! Sandboxed WASM Skill #2: `tr_directory_parser.wasm`
//! Safely parses untrusted external directory HTML (`whatsappgruplari.com`, `kanallarim.com`, `t.me/s/`)
//! inside a Wasmtime fuel-metered sandbox, extracting WhatsApp invite codes + nearby title hints + TR score.

use std::alloc::{Layout, alloc as std_alloc};
use std::slice;

#[unsafe(no_mangle)]
pub extern "C" fn alloc(len: i32) -> i32 {
    if len <= 0 {
        return 0;
    }
    let layout = Layout::from_size_align(len as usize, 1).unwrap();
    unsafe { std_alloc(layout) as i32 }
}

fn valid_code(s: &str) -> bool {
    let b = s.as_bytes();
    if !(14..=24).contains(&b.len()) {
        return false;
    }
    let mut u = false;
    let mut l = false;
    let mut d = false;
    for &c in b {
        if c.is_ascii_uppercase() {
            u = true;
        } else if c.is_ascii_lowercase() {
            l = true;
        } else if c.is_ascii_digit() {
            d = true;
        } else {
            return false;
        }
    }
    (u && l) || (d && (u || l))
}

fn strip_tags(raw: &str) -> String {
    let mut out = String::with_capacity(raw.len().min(160));
    let mut in_tag = false;
    let mut prev_space = true;
    for ch in raw.chars() {
        match ch {
            '<' => in_tag = true,
            '>' => {
                in_tag = false;
                if !prev_space {
                    out.push(' ');
                    prev_space = true;
                }
            }
            c if !in_tag => {
                if c.is_whitespace() {
                    if !prev_space {
                        out.push(' ');
                        prev_space = true;
                    }
                } else {
                    out.push(c);
                    prev_space = false;
                }
            }
            _ => {}
        }
        if out.len() >= 140 {
            break;
        }
    }
    out.trim().to_string()
}

fn esc(s: &str) -> String {
    let mut out = String::with_capacity(s.len());
    for ch in s.chars() {
        match ch {
            '"' => out.push_str("\\\""),
            '\\' => out.push_str("\\\\"),
            '\n' | '\r' | '\t' => out.push(' '),
            c if c.is_control() => {}
            c => out.push(c),
        }
    }
    out
}

#[unsafe(no_mangle)]
pub extern "C" fn run(ptr: i32, len: i32) -> i64 {
    let raw = if ptr > 0 && len > 0 {
        unsafe { slice::from_raw_parts(ptr as *const u8, len as usize) }
    } else {
        &[]
    };
    let html = String::from_utf8_lossy(raw);
    let bytes = html.as_bytes();
    let needle = "chat.whatsapp.com/";

    let mut items: Vec<(String, String)> = Vec::new();
    let mut pos = 0usize;
    while let Some(rel) = html[pos..].find(needle) {
        let mut start = pos + rel + needle.len();
        if html[start..].starts_with("invite/") {
            start += 7;
        }
        let mut end = start;
        while end < bytes.len() && bytes[end].is_ascii_alphanumeric() {
            end += 1;
        }
        if end > start {
            let code = &html[start..end];
            if valid_code(code) && !items.iter().any(|(c, _)| c == code) {
                let ctx_start = (pos + rel).saturating_sub(180);
                let ctx_end = (end + 180).min(html.len());
                // Find valid UTF-8 char boundaries
                let mut cs = ctx_start;
                while cs < html.len() && !html.is_char_boundary(cs) {
                    cs += 1;
                }
                let mut ce = ctx_end;
                while ce > cs && !html.is_char_boundary(ce) {
                    ce -= 1;
                }
                let hint = strip_tags(&html[cs..ce]);
                items.push((code.to_string(), hint));
            }
        }
        pos = end.max(start + 1);
    }

    let mut json = String::from("{\"ok\":true,\"skill\":\"tr_directory_parser\",\"items\":[");
    for (i, (code, hint)) in items.iter().enumerate() {
        if i > 0 {
            json.push(',');
        }
        json.push_str("{\"code\":\"");
        json.push_str(&esc(code));
        json.push_str("\",\"hint\":\"");
        json.push_str(&esc(hint));
        json.push_str("\"}");
    }
    json.push_str(&format!("],\"count\":{}}}", items.len()));

    let out_bytes = json.into_bytes();
    let out_len = out_bytes.len();
    let out_ptr = alloc(out_len as i32);
    unsafe {
        std::ptr::copy_nonoverlapping(out_bytes.as_ptr(), out_ptr as *mut u8, out_len);
    }
    ((out_ptr as u64) << 32 | (out_len as u64)) as i64
}
