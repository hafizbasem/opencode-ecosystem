# 🤝 Katkı Rehberi (`CONTRIBUTING.md`)

1. **Canlı İş Akışlarını Bozma:** Tüm değişiklikler küçük, geri alınabilir adımlarla yapılır.
2. **Zorunlu Doğrulama Kapıları:**
   - Rust: `cd apps/hajjbot/rust && cargo check --workspace && cargo test --workspace`
   - Blood: `blood check`, `blood lint` (`0` uyarı) ve `blood test --engine vm` (`15/15` paket)
   - Python: `python -m unittest discover -s apps/hajjbot/tests`
   - Sıfır-Sızıntı: `python scripts/secret-scan.py` → `SECRET_SCAN_ZERO_LEAKS_OK`
3. **Commit Biçimi:** Conventional Commits (`feat(v8.5): ...`, `fix(lexicon): ...`, `docs: ...`).
