//! #64 hajjbot-adham-media-optimizer — Responsive WebP Generator (30x smaller for mobile PWA)
//! & GitHub Pages 1 GB Storage Budget Guard (<500 MB safe ceiling).

use anyhow::{Context, Result};
use image::{GenericImageView, imageops::FilterType};
use serde::{Deserialize, Serialize};
use std::path::Path;

pub const MAX_SAFE_REPO_BYTES: u64 = 500 * 1024 * 1024; // 500 MB safe ceiling (half of GitHub's 1 GB limit)
pub const MAX_SINGLE_FILE_BYTES: u64 = 5 * 1024 * 1024;

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct MediaOptimizeReport {
    pub orig_bytes: u64,
    pub mobile_webp_path: String,
    pub mobile_bytes: u64,
    pub hd_webp_path: String,
    pub hd_bytes: u64,
    pub compression_ratio: f64,
}

/// Convert any PNG/JPEG ad poster into mobile (800px) + HD zoom (1400px) WebP assets.
pub fn optimize_for_mobile_pwa(
    input_path: impl AsRef<Path>,
    out_dir: impl AsRef<Path>,
    stem: &str,
) -> Result<MediaOptimizeReport> {
    let inp = input_path.as_ref();
    let dir = out_dir.as_ref();
    std::fs::create_dir_all(dir)?;
    let orig_bytes = std::fs::metadata(inp)?.len();
    let img = image::open(inp).with_context(|| format!("open {}", inp.display()))?;
    let (w, h) = img.dimensions();

    let mobile = if w > 800 {
        let nh = (h as f64 * (800.0 / w as f64)).round() as u32;
        img.resize(800, nh.max(1), FilterType::Lanczos3)
    } else {
        img.clone()
    };
    let hd = if w > 1400 {
        let nh = (h as f64 * (1400.0 / w as f64)).round() as u32;
        img.resize(1400, nh.max(1), FilterType::Lanczos3)
    } else {
        img
    };

    let mobile_path = dir.join(format!("{stem}_m.webp"));
    let hd_path = dir.join(format!("{stem}_hd.webp"));
    mobile.save_with_format(&mobile_path, image::ImageFormat::WebP)?;
    hd.save_with_format(&hd_path, image::ImageFormat::WebP)?;

    let mobile_bytes = std::fs::metadata(&mobile_path)?.len();
    let hd_bytes = std::fs::metadata(&hd_path)?.len();
    let ratio = if mobile_bytes > 0 {
        (orig_bytes as f64 / mobile_bytes as f64 * 10.0).round() / 10.0
    } else {
        1.0
    };

    Ok(MediaOptimizeReport {
        orig_bytes,
        mobile_webp_path: mobile_path.display().to_string(),
        mobile_bytes,
        hd_webp_path: hd_path.display().to_string(),
        hd_bytes,
        compression_ratio: ratio,
    })
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct RepoBudgetReport {
    pub repo_dir: String,
    pub total_bytes: u64,
    pub total_mb: f64,
    pub max_file_bytes: u64,
    pub file_count: usize,
    pub within_safe_500mb_budget: bool,
    pub within_single_file_5mb: bool,
}

fn walk_dir_size(dir: &Path, total: &mut u64, max_f: &mut u64, count: &mut usize) {
    let Ok(rd) = std::fs::read_dir(dir) else { return; };
    for entry in rd.flatten() {
        let p = entry.path();
        if p.file_name().is_some_and(|n| n == ".git") { continue; }
        if p.is_dir() {
            walk_dir_size(&p, total, max_f, count);
        } else if let Ok(md) = entry.metadata() {
            let sz = md.len();
            *total += sz;
            if sz > *max_f { *max_f = sz; }
            *count += 1;
        }
    }
}

pub fn check_repo_budget(repo_dir: impl AsRef<Path>) -> RepoBudgetReport {
    let mut total = 0u64;
    let mut max_f = 0u64;
    let mut count = 0usize;
    walk_dir_size(repo_dir.as_ref(), &mut total, &mut max_f, &mut count);
    RepoBudgetReport {
        repo_dir: repo_dir.as_ref().display().to_string(),
        total_bytes: total,
        total_mb: (total as f64 / (1024.0 * 1024.0) * 100.0).round() / 100.0,
        max_file_bytes: max_f,
        file_count: count,
        within_safe_500mb_budget: total <= MAX_SAFE_REPO_BYTES,
        within_single_file_5mb: max_f <= MAX_SINGLE_FILE_BYTES,
    }
}
