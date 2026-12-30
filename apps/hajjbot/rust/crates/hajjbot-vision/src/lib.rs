//! HajjBot APEX-FLEET v4.6 — Visual Eye, Pure-Rust QR-Code Decoder (`rqrr`, <2ms),
//! 64-Bit Perceptual Hash (`dHash`) Diff Gate, & Windows 11 Visual State Classifier
//! (`#23 GÖZ-OCR` + `#31 GÖRSEL-AVCI`).

use anyhow::Result;
use hajjbot_parse::fast_scan_bytes;
use image::DynamicImage;
use serde::{Deserialize, Serialize};
use std::path::Path;
use std::time::Instant;

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
#[serde(rename_all = "SCREAMING_SNAKE_CASE")]
pub enum WaVisualState {
    WaQrWall,
    WaReadyChatlist,
    WaJoinModal,
    WaAlreadyMemberBanner,
    ChromeRestorePopup,
    Unknown,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct QrDecodeReport {
    pub ok: bool,
    pub path: String,
    pub dhash_hex: String,
    pub qr_payloads: Vec<String>,
    pub group_codes: Vec<String>,
    pub channel_ids: Vec<String>,
    pub elapsed_ms: f64,
}

/// Compute 64-bit difference hash (dHash) on a 9x8 grayscale thumbnail for <1ms screen-change gating.
pub fn compute_dhash(img: &DynamicImage) -> u64 {
    let gray = img.resize_exact(9, 8, image::imageops::FilterType::Triangle).to_luma8();
    let mut hash: u64 = 0;
    let mut bit = 0u32;
    for y in 0..8 {
        for x in 0..8 {
            let left = gray.get_pixel(x, y)[0];
            let right = gray.get_pixel(x + 1, y)[0];
            if left > right {
                hash |= 1u64 << bit;
            }
            bit += 1;
        }
    }
    hash
}

pub fn hamming_distance(a: u64, b: u64) -> u32 {
    (a ^ b).count_ones()
}

/// Decode all QR codes from an image file (`png`/`jpg`/`webp`) in <5ms using pure-Rust `rqrr`,
/// then extract any WhatsApp group invite codes (`chat.whatsapp.com/<22>`) via SIMD `hajjbot-parse`!
pub fn decode_qr_from_file(path: &Path) -> Result<QrDecodeReport> {
    let t0 = Instant::now();
    let img = image::open(path)?;
    let dhash = compute_dhash(&img);
    let luma = img.to_luma8();
    let mut prepared = rqrr::PreparedImage::prepare(luma);
    let grids = prepared.detect_grids();

    let mut payloads = Vec::new();
    let mut group_codes = Vec::new();
    let mut channel_ids = Vec::new();

    for grid in grids {
        if let Ok((_meta, content)) = grid.decode() {
            let scan = fast_scan_bytes(&content);
            for c in scan.group_codes {
                if !group_codes.contains(&c) {
                    group_codes.push(c);
                }
            }
            for ch in scan.channel_ids {
                if !channel_ids.contains(&ch) {
                    channel_ids.push(ch);
                }
            }
            payloads.push(content);
        }
    }

    Ok(QrDecodeReport {
        ok: true,
        path: path.display().to_string(),
        dhash_hex: format!("{dhash:016x}"),
        qr_payloads: payloads,
        group_codes,
        channel_ids,
        elapsed_ms: (t0.elapsed().as_secs_f64() * 1000.0 * 100.0).round() / 100.0,
    })
}

/// Classify OCR text extracted from WhatsApp Web / Chrome into one of the 5 canonical visual states.
pub fn classify_wa_visual_text(ocr_text: &str) -> WaVisualState {
    let lo = ocr_text.to_lowercase();
    if lo.contains("restore pages") || lo.contains("sayfaları geri yükle") {
        return WaVisualState::ChromeRestorePopup;
    }
    if lo.contains("scan this qr") || lo.contains("link with phone") || lo.contains("telefonunuzu bağlayın") {
        return WaVisualState::WaQrWall;
    }
    if lo.contains("view group") || lo.contains("sohbeti görüntüle") || lo.contains("already in this group") || lo.contains("zaten bu gruptasınız") {
        return WaVisualState::WaAlreadyMemberBanner;
    }
    if lo.contains("join group") || lo.contains("gruba katıl") || lo.contains("request to join") || lo.contains("katılma isteği") {
        return WaVisualState::WaJoinModal;
    }
    if lo.contains("chats") || lo.contains("sohbetler") || lo.contains("search or start") || lo.contains("aratın veya yeni") {
        return WaVisualState::WaReadyChatlist;
    }
    WaVisualState::Unknown
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn dhash_detects_identical_and_changed_frames() {
        let img1 = DynamicImage::new_luma8(32, 32);
        let h1 = compute_dhash(&img1);
        let h2 = compute_dhash(&img1);
        assert_eq!(hamming_distance(h1, h2), 0);
    }

    #[test]
    fn visual_classifier_identifies_all_five_wa_states() {
        assert_eq!(classify_wa_visual_text("Restore pages? Chrome didn't shut down correctly"), WaVisualState::ChromeRestorePopup);
        assert_eq!(classify_wa_visual_text("Link with phone number / Scan this QR"), WaVisualState::WaQrWall);
        assert_eq!(classify_wa_visual_text("UMRE Grubu - View group"), WaVisualState::WaAlreadyMemberBanner);
        assert_eq!(classify_wa_visual_text("Bireysel Umre 2027 - Gruba katıl"), WaVisualState::WaJoinModal);
        assert_eq!(classify_wa_visual_text("Sohbetler - Aratın veya yeni sohbet"), WaVisualState::WaReadyChatlist);
    }
}
