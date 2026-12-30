# AJAN ALTYAPI KITI v3.2 – Kurulum ve Kabul Kontrol Listesi

Profil: `[ ] work (OFIS)`  `[ ] personal (KISISEL)`　　Bilgisayar adı: ______________________　　Tarih: ____/____/2026

## A. Kurulum Öncesi
- [ ] Kit klasörü PC'ye kopyalandı (`AJAN-ALTYAPI-KITI`; OneDrive altındaysa `apply.ps1` otomatik temiz `robocopy /MIR` yerel kopyaya geçer)
- [ ] OpenCode Desktop (`winget install --id Anomaly.OpenCode.Desktop --exact`) kurulu veya `opencode` adımında otomatik kurulacak
- [ ] Chrome kurulu (tercihen 144+), gerekli sitelerde oturum açık
- [ ] `profiles\<profil>.json` içinde etiket, saatler, `whatsapp.mode`, `desktop.*`, `browser.*`, `guardian.*` ve `fleet.peers` gözden geçirildi

## B. Otomatik Adımlar (`BASLAT.cmd` → `1` → profil seç)
- [ ] `preflight` – `logs\preflight.log` incelendi (v3.2 profil özeti, DPAPI kasa durumu, Z8 ofis ağı)
- [ ] `config` – `%USERPROFILE%\.config\opencode\` altına 6 skill, 6 komut, 2 ajan, **`plugins\ajan-guardian\`** (`index.mjs` + `package.json`) ve `opencode.jsonc` (`windows` + `ajan` MCP + `policies`) kopyalandı
- [ ] `research` – Arama anahtarları (`EXA_API_KEY` birincil) ve `OPENROUTER_API_KEY` **DPAPI kasasına** kaydedildi (eski düz-metin `HKCU\Environment` varsa `-PurgePlainEnv` ile temizlendi)
- [ ] `connectivity` – Tailscale + RustDesk + OpenSSH (`sshd_config` global `Match` öncesi anahtar-only) + firewall (yalnız SSH 22; ham `28894` kapalı)
- [ ] `opencode` – DPAPI şifre üretildi, `127.0.0.1:28894` servisi ayakta, `<taskPrefix>-OpenCode` görevi (`RestartCount=3`) yazıldı
- [ ] `tools` – imzalı `winget` ile `uv` + `windows-mcp` ön yüklendi, `@opencode/browse` kuruldu
- [ ] `controlplane` – `<taskPrefix>-ControlPlane` (`RestartCount=5`) sağlıklı, SQLite WAL state aktif, DPAPI tokenlar hazır, `control-plane\panel.html` + `ajan-mcp`/`ajanctl` `PATH` içinde
- [ ] `system` – AC güç ayarları, `<taskPrefix>-Chrome`, `<taskPrefix>-Watchdog` (süresiz, Tailscale Serve + `browse` izlemeli) tamam (Autologon varsayılan kapalı; yalnız fiziksel güvenli makinede `-EnableAutologon`)
- [ ] `verify` – FAIL yok (Guardian eklentisi, `POST /mcp` `2025-11-25`, SQLite WAL, DPAPI hijyen, S7 sertleştirme, `tools-lock` kontrol edildi)

## C. Manuel Adımlar ve Eşleştirme
- [ ] **Tailscale:** giriş + **Unattended mode** açık; telefonda aynı hesap bağlı; `tailnet-policy.example.json` (`grants` + `tests`) uygulandı
- [ ] **Tailscale Serve + Eşleştirme:** `.\pair.ps1 -Tailscale -ConfigureServe -IncludePanel` çalıştırıldı (`443` OpenCode + `8443` `/panel` & `/mcp`)
  - [ ] Diğer PC OpenCode Desktop (*Settings → Connection → Add connection*) bağlandı
  - [ ] Telefon OpenCode Mobile ve Mobil Komuta Merkezi (`https://<pc>.ts.net:8443/panel`) bağlandı (`docs/TELEFON-KURULUM.md`)
- [ ] **RustDesk:** kalıcı şifre + unattended + 2FA + telefondan bağlantı testi geçti
- [ ] **Chrome / Browse:** Chrome Web Store'dan **browse** eklentisi eklendi; `browse status` → `Extension: connected` (veya `paired`)
- [ ] Chrome → Başlangıçta → **Kaldığın yerden devam et**; WhatsApp Web sabitlendi ve bağlı cihaz olarak eşlendi
- [ ] BIOS `AC Power Loss = Power On` (ve gerekirse `access.wakeOnLan.macAddress` + `scripts\wake-on-lan.ps1`) doğrulandı

## D. Kontrol Düzlemi, MCP (`2025-11-25`) ve Filo Doğrulaması
- [ ] `ajanctl status` → `/health` ok, `version: "3.2.0"`, `stateBackend: "sqlite"`, `probes.opencodeMcp.ok: true`, `probes.browse.ok: true`
- [ ] `ajanctl fleet` + `ajanctl guardian --tail 10` → filo ve Guardian telemetrisi doğrulandı
- [ ] `scripts\export-kit.ps1 -Zip` (veya `BASLAT.cmd` [6]) ile iş PC'sine sıfır-sır aktarım paketi hazırlandı
- [ ] `ajanctl acceptance` → tüm adımlar PASS (audit zinciri geçerli, kill switch idempotent)
- [ ] OpenCode içinde `/durum` komutu `ajan_status` + `ajan_fleet_status` + `ajan_desktop_lock` döndürdü
- [ ] OpenCode içinde `ajan_memory_save` + `ajan_memory_search` çalıştı; sır kaydetme ve `secrets\` okuma Guardian eklentisi tarafından engellendi
- [ ] `ajanctl ask "Sadece OK yaz."` yedek modelden (`meta/muse-ember-1.1`) yanıt döndürdü

## E. Telefondan (OpenCode Mobile) Kabul Testleri
- [ ] `/tarayici ...` → `"Agents"` sekme grubunda açtı, özetledi
- [ ] `/whatsapp ...` → `ajan_desktop_lock` aldı, doğru sohbeti teyit etti, `whatsapp.mode` politikasına uydu, kilidi bıraktı
- [ ] `/arastir ...` → `researcher` subagent'larıyla kaynaklı rapor üretti
- [ ] **Reboot testi:** PC yeniden başlatıldı → 1–2 dk sonra OpenCode, Chrome, Tailscale Serve ve `agentd` kendiliğinden ayağa kalktı

## F. Güvenlik & Bakım
- [ ] `secrets\` dosyalarının tamamı DPAPI şifreli ve `HKCU\Environment` içinde düz-metin API anahtarı yok
- [ ] OpenCode Console'a hiçbir sağlayıcı anahtarı girilmedi (W1)
- [ ] `ajanctl backup` alındı (`secrets` ve `logs` hariç)
- [ ] `scripts\tools-lock.ps1 -Generate -LockPath "$env:LOCALAPPDATA\AjanInfra\tools-lock.json"` ile hem stdio hem yerel HTTP MCP araçları makineye özgü kilitlendi
