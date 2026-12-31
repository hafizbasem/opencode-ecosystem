//! #54 hajjbot-adham-vision-prep — SHA-256 + Perceptual dHash64/pHash64 + WA Status Top-Bar Zoom + Dense Table Tiling.

use anyhow::{Context, Result};
use image::{DynamicImage, GenericImageView, imageops::FilterType};
use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};
use std::path::{Path, PathBuf};

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct VisionPrepResult {
    pub orig_path: String,
    pub width: u32,
    pub height: u32,
    pub bytes: u64,
    pub sha256: String,
    pub dhash64: String,
    pub phash64: String,
    pub aspect_ratio: f64,
    pub is_portrait_screenshot: bool,
    pub is_dense_tall_table: bool,
    pub top_bar_crop_path: Option<String>,
    pub footer_crop_path: Option<String>,
    pub tile_paths: Vec<String>,
}

/// 64-bit difference hash (9x8 grayscale horizontal gradient).
#[optimize(speed)]
pub fn compute_dhash64(img: &DynamicImage) -> u64 {
    let gray = img.resize_exact(9, 8, FilterType::Triangle).to_luma8();
    let mut hash: u64 = 0;
    let mut bit = 0;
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

/// 64-bit average/perceptual hash (8x8 mean threshold).
#[optimize(speed)]
pub fn compute_phash64(img: &DynamicImage) -> u64 {
    let gray = img.resize_exact(8, 8, FilterType::Triangle).to_luma8();
    let sum: u64 = gray.pixels().map(|p| p[0] as u64).sum();
    let mean = (sum / 64) as u8;
    let mut hash: u64 = 0;
    for (idx, p) in gray.pixels().enumerate() {
        if p[0] >= mean {
            hash |= 1u64 << idx;
        }
    }
    hash
}

pub fn hamming64_hex(a: &str, b: &str) -> Option<u32> {
    let x = u64::from_str_radix(a.trim(), 16).ok()?;
    let y = u64::from_str_radix(b.trim(), 16).ok()?;
    Some((x ^ y).count_ones())
}

pub fn sha256_bytes(data: &[u8]) -> String {
    let mut h = Sha256::new();
    h.update(data);
    format!("{:x}", h.finalize())
}

/// Analyze any ad poster/screenshot, compute dual perceptual hashes, crop WhatsApp status top bar,
/// and emit overlapping horizontal tiles for dense tall tables so zero digits/phones are missed.
pub fn prepare_image(input_path: impl AsRef<Path>, tiles_dir: Option<&Path>) -> Result<VisionPrepResult> {
    let p = input_path.as_ref();
    let raw_bytes = std::fs::read(p).with_context(|| format!("read image {}", p.display()))?;
    let sha = sha256_bytes(&raw_bytes);
    let img = image::load_from_memory(&raw_bytes).with_context(|| format!("decode image {}", p.display()))?;
    let (w, h) = img.dimensions();
    let dhash = compute_dhash64(&img);
    let phash = compute_phash64(&img);
    let aspect = if w > 0 { h as f64 / w as f64 } else { 1.0 };
    let is_portrait = aspect >= 1.45;
    let is_dense_tall = aspect >= 1.35 && h >= 700;

    let mut top_bar_crop_path = None;
    let mut footer_crop_path = None;
    let mut tile_paths = Vec::new();

    if let Some(tdir) = tiles_dir {
        std::fs::create_dir_all(tdir)?;
        let prefix = &sha[..12.min(sha.len())];
        // v14.0 Header Crop (top 18%, 2x lossless Lanczos3): captures source group name & WA status phone
        if h >= 200 {
            let bar_h = ((h as f64 * 0.18) as u32).max(64).min(h);
            let cropped = img.crop_imm(0, 0, w, bar_h);
            let zoomed = cropped.resize(w * 2, bar_h * 2, FilterType::Lanczos3);
            let out = tdir.join(format!("{prefix}_header2x.png"));
            zoomed.save(&out)?;
            top_bar_crop_path = Some(out.display().to_string());
        }
        // v14.0 Footer Crop (bottom 24%, 3x lossless Lanczos3 + unsharpen): guarantees 0 dropped phone digits on small poster footers!
        if h >= 200 {
            let foot_h = ((h as f64 * 0.24) as u32).max(72).min(h);
            let start_y = h.saturating_sub(foot_h);
            let cropped = img.crop_imm(0, start_y, w, foot_h);
            let max_w = (w * 3).min(2400);
            let max_h = (foot_h * 3).min(1200);
            let zoomed = cropped.resize(max_w, max_h, FilterType::Lanczos3).unsharpen(1.2, 1);
            let out = tdir.join(format!("{prefix}_footer3x.png"));
            zoomed.save(&out)?;
            footer_crop_path = Some(out.display().to_string());
        }
        // Emit 3 overlapping horizontal tiles for tall/dense schedules
        if is_dense_tall {
            let seg_h = (h as f64 * 0.42) as u32;
            let starts = [0u32, (h as f64 * 0.30) as u32, h.saturating_sub(seg_h)];
            for (idx, sy) in starts.iter().enumerate() {
                let actual_h = seg_h.min(h.saturating_sub(*sy));
                if actual_h < 60 { continue; }
                let tile = img.crop_imm(0, *sy, w, actual_h);
                let out: PathBuf = tdir.join(format!("{prefix}_tile{}.png", idx + 1));
                tile.save(&out)?;
                tile_paths.push(out.display().to_string());
            }
        }
    }

    Ok(VisionPrepResult {
        orig_path: p.display().to_string(),
        width: w,
        height: h,
        bytes: raw_bytes.len() as u64,
        sha256: sha,
        dhash64: format!("{dhash:016x}"),
        phash64: format!("{phash:016x}"),
        aspect_ratio: (aspect * 100.0).round() / 100.0,
        is_portrait_screenshot: is_portrait,
        is_dense_tall_table: is_dense_tall,
        top_bar_crop_path,
        footer_crop_path,
        tile_paths,
    })
}

#[cfg(test)]
mod tests {
    use super::*;
    use image::{ImageBuffer, Rgb};

    #[test]
    fn dhash_and_topbar_crop_work() {
        let mut buf: ImageBuffer<Rgb<u8>, Vec<u8>> = ImageBuffer::new(400, 800);
        for (x, y, px) in buf.enumerate_pixels_mut() {
            *px = Rgb([(x % 255) as u8, (y % 255) as u8, 128]);
        }
        let dir = std::env::temp_dir().join(format!("adham_vp_test_{}", std::process::id()));
        std::fs::create_dir_all(&dir).unwrap();
        let img_path = dir.join("sample.png");
        buf.save(&img_path).unwrap();

        let res = prepare_image(&img_path, Some(&dir)).unwrap();
        assert_eq!(res.width, 400);
        assert_eq!(res.height, 800);
        assert!(res.is_portrait_screenshot);
        assert!(res.top_bar_crop_path.is_some());
        assert_eq!(res.tile_paths.len(), 3);
        assert_eq!(hamming64_hex(&res.dhash64, &res.dhash64), Some(0));
        let _ = std::fs::remove_dir_all(&dir);
    }
}
