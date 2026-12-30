//! #55 hajjbot-adham-pricing — Multi-Currency (SAR/USD/TRY/EUR), Night/Day Calculator,
//! Room Occupancy Sanity (Quad <= Triple <= Double <= Single) & Price Anomaly Engine.

use chrono::NaiveDate;
use serde::{Deserialize, Serialize};
use std::path::Path;

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct FxRates {
    pub usd_to_sar: f64,
    pub usd_to_try: f64,
    pub usd_to_eur: f64,
    pub updated_at: String,
}

impl Default for FxRates {
    fn default() -> Self {
        Self {
            usd_to_sar: 3.75,
            usd_to_try: 35.50,
            usd_to_eur: 0.92,
            updated_at: "2026-12-30".to_string(),
        }
    }
}

impl FxRates {
    pub fn load_or_default(path: impl AsRef<Path>) -> Self {
        std::fs::read_to_string(path)
            .ok()
            .and_then(|s| serde_json::from_str(&s).ok())
            .unwrap_or_default()
    }

    #[optimize(speed)]
    pub fn to_usd(&self, amount: f64, currency: &str) -> f64 {
        match currency.trim().to_ascii_uppercase().as_str() {
            "USD" | "$" => amount,
            "SAR" | "ريال" | "ر.س" => amount / self.usd_to_sar,
            "TRY" | "TL" | "₺" | "ليرة" => amount / self.usd_to_try,
            "EUR" | "€" => amount / self.usd_to_eur,
            _ => amount,
        }
    }

    pub fn convert_all(&self, amount: f64, currency: &str) -> CurrencyBreakdown {
        let usd = self.to_usd(amount, currency);
        CurrencyBreakdown {
            original_amount: amount,
            original_currency: currency.to_ascii_uppercase(),
            usd: (usd * 100.0).round() / 100.0,
            sar: (usd * self.usd_to_sar * 100.0).round() / 100.0,
            try_tl: (usd * self.usd_to_try * 100.0).round() / 100.0,
            eur: (usd * self.usd_to_eur * 100.0).round() / 100.0,
        }
    }
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct CurrencyBreakdown {
    pub original_amount: f64,
    pub original_currency: String,
    pub usd: f64,
    pub sar: f64,
    pub try_tl: f64,
    pub eur: f64,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct DurationCalc {
    pub date_from: String,
    pub date_to: String,
    pub valid: bool,
    pub days: i64,
    pub nights: i64,
    pub label_ar: String,
}

pub fn calc_duration(date_from: &str, date_to: &str) -> DurationCalc {
    let f = NaiveDate::parse_from_str(date_from.trim(), "%Y-%m-%d");
    let t = NaiveDate::parse_from_str(date_to.trim(), "%Y-%m-%d");
    match (f, t) {
        (Ok(d1), Ok(d2)) if d2 > d1 => {
            let diff = (d2 - d1).num_days();
            let nights = diff;
            let days = diff + 1;
            let label_ar = if nights == 2 {
                "ليلتان (3 أيام)".to_string()
            } else if nights <= 10 {
                format!("{nights} ليالٍ ({days} أيام)")
            } else {
                format!("{days} يوماً ({nights} ليلة)")
            };
            DurationCalc {
                date_from: date_from.into(),
                date_to: date_to.into(),
                valid: true,
                days,
                nights,
                label_ar,
            }
        }
        _ => DurationCalc {
            date_from: date_from.into(),
            date_to: date_to.into(),
            valid: false,
            days: 0,
            nights: 0,
            label_ar: "غير محدد".into(),
        },
    }
}

/// Validates room occupancy monotonicity: Quad <= Triple <= Double <= Single.
pub fn check_occupancy_monotonicity(
    quad: Option<f64>,
    triple: Option<f64>,
    double: Option<f64>,
    single: Option<f64>,
) -> bool {
    let vals: Vec<f64> = [quad, triple, double, single].into_iter().flatten().collect();
    vals.windows(2).all(|w| w[0] <= w[1] + 0.01)
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct PriceAnomalyReport {
    pub delta_pct: f64,
    pub verdict: String, // great_deal | normal | expensive | suspiciously_low
    pub note_ar: String,
}

pub fn analyze_vs_median(price_usd: f64, median_usd: f64) -> PriceAnomalyReport {
    if median_usd <= 0.0 || price_usd <= 0.0 {
        return PriceAnomalyReport {
            delta_pct: 0.0,
            verdict: "normal".into(),
            note_ar: String::new(),
        };
    }
    let delta_pct = ((price_usd - median_usd) / median_usd * 1000.0).round() / 10.0;
    if delta_pct <= -35.0 {
        PriceAnomalyReport {
            delta_pct,
            verdict: "suspiciously_low".into(),
            note_ar: format!("⚠️ تنبيه: السعر أقل بـ {:.0}% من متوسط الأرشيف — يُنصح بالتحقق من ترخيص TÜRSAB", delta_pct.abs()),
        }
    } else if delta_pct <= -12.0 {
        PriceAnomalyReport {
            delta_pct,
            verdict: "great_deal".into(),
            note_ar: format!("💎 فرصة ممتازة: أقل بـ {:.0}% من متوسط الأسعار لدينا", delta_pct.abs()),
        }
    } else if delta_pct >= 20.0 {
        PriceAnomalyReport {
            delta_pct,
            verdict: "expensive".into(),
            note_ar: format!("📈 أعلى بـ {:.0}% من متوسط الأرشيف", delta_pct),
        }
    } else {
        PriceAnomalyReport {
            delta_pct,
            verdict: "normal".into(),
            note_ar: "سعر ضمن المتوسط السوقي".into(),
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn pricing_duration_and_occupancy_work() {
        let dur = calc_duration("2027-01-05", "2027-01-25");
        assert!(dur.valid && dur.nights == 20 && dur.days == 21);
        let fx = FxRates::default();
        let br = fx.convert_all(375.0, "SAR");
        assert!((br.usd - 100.0).abs() < 0.01);
        assert!(check_occupancy_monotonicity(Some(950.0), Some(1050.0), Some(1200.0), Some(1600.0)));
        assert!(!check_occupancy_monotonicity(Some(1300.0), Some(1050.0), None, None));
        let an = analyze_vs_median(600.0, 1000.0);
        assert_eq!(an.verdict, "suspiciously_low");
    }
}
