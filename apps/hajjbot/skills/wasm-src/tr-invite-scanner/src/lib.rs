//! Sandboxed WASM Skill #1: `tr_invite_scanner.wasm`
//! High-speed zero-dependency WhatsApp invite code extractor & Turkish Umre/Hac signal scorer.
//! ABI: `alloc(len: i32) -> i32`, `run(ptr: i32, len: i32) -> i64` (`(out_ptr << 32) | out_len`).

use std::alloc::{Layout, alloc as std_alloc};
use std::slice;

#[unsafe(no_mangle)]
pub extern "C" fn alloc_bytes(len: i32) -> i32 {
    if len <= 0 {
        return 0;
    }
    let layout = Layout::from_size_align(len as usize, 1).unwrap();
    unsafe { std_alloc(layout) as i32 }
}

#[unsafe(no_mangle)]
pub extern "C" fn alloc(len: i32) -> i32 {
    alloc_bytes(len)
}

fn is_alnum(b: u8) -> bool {
    b.is_ascii_alphanumeric()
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

fn extract_codes(text: &str) -> Vec<String> {
    let mut out = Vec::new();
    let needle = "chat.whatsapp.com/";
    let bytes = text.as_bytes();
    let mut pos = 0usize;
    while let Some(rel) = text[pos..].find(needle) {
        let mut start = pos + rel + needle.len();
        if text[start..].starts_with("invite/") {
            start += 7;
        }
        let mut end = start;
        while end < bytes.len() && is_alnum(bytes[end]) {
            end += 1;
        }
        if end > start {
            let cand = &text[start..end];
            if valid_code(cand) && !out.iter().any(|x| x == cand) {
                out.push(cand.to_string());
            }
        }
        pos = end.max(start + 1);
    }
    out
}

fn escape_json(s: &str) -> String {
    let mut out = String::with_capacity(s.len());
    for ch in s.chars() {
        match ch {
            '"' => out.push_str("\\\""),
            '\\' => out.push_str("\\\\"),
            '\n' => out.push_str("\\n"),
            '\r' => out.push_str("\\r"),
            _ => out.push(ch),
        }
    }
    out
}

#[unsafe(no_mangle)]
pub extern "C" fn run(ptr: i32, len: i32) -> i64 {
    let input_bytes = if ptr > 0 && len > 0 {
        unsafe { slice::from_raw_parts(ptr as *const u8, len as usize) }
    } else {
        &[]
    };
    let text = String::from_utf8_lossy(input_bytes);
    let codes = extract_codes(&text);

    let lower = text.to_lowercase();
    let tr_hits: usize = [
        "umre", "hac", "mekke", "medine", "kabe", "ravza", "islami", "islam",
        "kuran", "hatim", "salavat", "dua", "hadis", "diyanet", "kafile", "turkiye",
    ]
    .iter()
    .filter(|&&kw| lower.contains(kw))
    .count();

    let mut json = String::from("{\"ok\":true,\"skill\":\"tr_invite_scanner\",\"codes\":[");
    for (i, c) in codes.iter().enumerate() {
        if i > 0 {
            json.push(',');
        }
        json.push('"');
        json.push_str(&escape_json(c));
        json.push('"');
    }
    json.push_str(&format!(
        "],\"code_count\":{},\"tr_domain_hits\":{}}}",
        codes.len(),
        tr_hits
    ));

    let out_bytes = json.into_bytes();
    let out_len = out_bytes.len();
    let out_ptr = alloc_bytes(out_len as i32);
    unsafe {
        std::ptr::copy_nonoverlapping(out_bytes.as_ptr(), out_ptr as *mut u8, out_len);
    }
    ((out_ptr as u64) << 32 | (out_len as u64)) as i64
}
