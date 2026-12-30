# HAJJBOT AJAN DOSYASI — Antigravity Devri (22 Ara 2026)

Üretim anı: 2026-12-22 09:15:50 +03:00 (hajjbot_status/live/watchdog canlı değeri).
STOP-COORDINATOR.txt: YOK (C:\COMPUTERUSEAGENT ve whatsapp-groups kökünde doğrulandı; denetci-durum.json stop_coordinator_exists=false).
Bu dosya kanıta dayalıdır. Her iddia kaynak yolu/değeriyle verilmiştir. Sır/token içermez.

---

## 1) Mimari özet

- **Tek WhatsApp hesabı, tek wa-join sekmesi.** config.json tabs: whatsapp=wa-web, whatsapp_group=wa-join, research_group=wa-research, extra_group=wa-fb. İkinci WA Web sekmesi yasak (wa-tarama-ajani.md (b), join-ajani.md (a)).
- **Kanonik proje:** C:\COMPUTERUSEAGENT\whatsapp-groups (eski OneDrive yolu donduruldu; AGENTS.md §1). ANTIGRAVITY-DEVIR.md 2026-12-21: 413 dosya taşındı, status/selftest doğrulandı.
- **DB:** data\hajjbot.sqlite3 (WAL). Canlı an (09:15:50): toplam grup 1799; joinedChat=94, requested=44, joinedCommunity=2, joinedReadonly=7, pendingCheck=944, unchecked=585, rateLimited=0. Kaynak: hajjbot_status counts + total_groups.
- **Web panel:** http://127.0.0.1:8765, server_meta version=2.12.0, code_changed_since_start=false (hajjbot_status 09:15:50).
- **Kuyruk yaşı:** 944 ölçüldü, en eski 5.8 gün, medyan 5.6 gün, risk eşiği 7 gün, alarm=false (hajjbot_watchdog queue_age).
- **Watchdog durumu (09:15:50):** overall=ok, issues=[], paused=false, orphan=0, rebind_required=false, schedules 6/6 health=ok, opencode_automations_resumed=true. Detached: bridge recent=true (17 sn), supervisor recent=false (2169 sn bayat), hourly_usage recent=false (2163 sn bayat) — hajjbot_watchdog detached_loops.
- **pace:** min_interval_seconds=300, daily_cap=100, max_codes_per_run=6, lock_lease_seconds=420, research_lock_lease_seconds=900 (config.json pace). staging enabled=true, chat_name=LINK, fallback_direct=true (config.json staging).
- **Günlük cap kullanımı:** used=4/100, son attempt 2026-12-22T08:19:43+03:00, can_attempt=true, wait_seconds=0 (hajjbot_status).
- **Kanallar (7):** staging/LINK, celebrations/HajjBot · Katılımlar, status/Durum & Rapor, alerts/Uyarı & Watchdog, command/Komut, research/Araştırma, opencode/OpenCode · Kullanım — hepsi created=true; icon_set=false yalnızca opencode (hajjbot_channels list). CompTIA emekli (comptia_retired=true).

---

## 2) Ajan tablosu (13 satır)

Kısa ID = tam ID son 6 karakter (oturum-id-haritasi.md: 179 oturumda tekillik doğrulandı). DB değerleri: agent_runs salt-okunur özeti (22 Ara ~09:15). "ŞİMDİ" kanıtı: live/watchdog/log tarihleri.

| Sıra | Kimlik | Tam ID | Oturum adı | Rol | Kadans | ŞİMDİ ne yapıyor (kanıt) | Bugüne kadar kritik (2-4) | Açık sorun |
|---|---|---|---|---|---|---|---|---|
| 01 | KİMLİK #l0tN2U | ses_d66faab96ffeE81PWuCHl0tN2U | Koordinatör · Ana Sohbet #l0tN2U | Ana koordinatör; sekme kurtarma tek sahibi | Manuel (sürekli) | 09:12:53 "wa-join sahipliğini alıyorum, wa-sabah'a dokunulmayacak" (opencode-ici-sohbet.md) | Kanonik geçiş (413 dosya, ANTIGRAVITY-DEVIR.md); 6 otomasyon kanonik köke rebind (automations verify 6/6 ready); #EW2561 düzeltme sahipliği | Alarm→düzeltme akışı manuel; wa-join kurtarma sürüyor |
| 02 | JOIN #gWwLQp | ses_d63f60c9affeyvvQLgrXgWwLQp | HajjBot · Katılım (Join) #gWwLQp | LINK üzerinden tek tek gruba katılım; kalite kapısı | 4 dk (aut_29c36a289001UFTf4ZRW5QJ5WO) | Run 916 skipped/release, son aktivite 09:14:16; "güvenli noktada bekletildi (sekme kurtarma sürüyor)" (hajjbot_live) | Staging v3.0 ~21 sn/tur (ANTIGRAVITYBULGULAR P2-1); run512 REQUEST_SENT, run516 JOINED (ANTIGRAVITY-DEVIR); insertText 12.9x hız | wa-join sekmesi yok → STAGING_OPEN_FAIL wa_not_ready (denetci 09:11); 59 skipped / 160 run |
| 03 | ARAŞTIRMA #yDdyTc | ses_d63f60c93ffeyNUbYrt1yDdyTc | HajjBot · Araştırma Koordinatörü #yDdyTc | 17 paket/20 ajan subagent yönetimi; outbox'a kanıtlı kod | 2 dk (aut_29c36ae720010Drop7PBOQDKW8), turda max 6 paket | Live: 11 research running, son turlar 09:10-09:15 "0 kod" (429/captcha) (hajjbot_live) | 459 reçete selftest (antigravity-done.json); check-codes ön-dedupe (P1-3); 09:13 Denetçi önerisine kısmen kabul kararı | 429 %33.3, captcha %18.3 (son 60 run, denetci-durum.json); verim düşük |
| 04 | VALIDATE #GSba3n | ses_d63f60c8effeCawdrKZTGSba3n | HajjBot · Doğrulama (Validate) #GSba3n | Outbox içe alma + HTTP doğrulama + terfi | 3 dk (aut_29c0bce76001UwMjXjepx2UeNj) | Son aktivite 09:15:36 (age 14 sn, watchdog); DB 251/251 done | 236 kodun yanlış kalıcı donması temizlendi, 155 terfi turu (ANTIGRAVITY-DEVIR §8); 429/transient ayrımı + backoff + alarm (P1-1) | unchecked 585 birikiyor; sabah boş/too_fresh dosyalar (opencode-ici-sohbet 08:57:22) |
| 05 | RAPOR #WkZb1G | ses_d63f60c89ffeD1LwlrN1WkZb1G | HajjBot · Rapor #WkZb1G | logs\report-latest.md + reports\rapor-*.md üretimi | 30 dk (aut_29c0bb925001QJ5MgTtzJFVRcv) | Son tur 09:09:03-09:09:17 (watchdog); DB 25/25 done | Kategori listeleri: 96 gönderilebilir doğrulandı (lists\kategoriler.md 08:38 üretimi); reports\rapor-20261222-090916.md | celebrations row_not_found + outbox 15 takılması rapora işlendi (09:09:22 gözlem) |
| 06 | KÖPRÜ #wIXyz7 | ses_d63f5cbd2ffe7ji32HTtwIXyz7 | HajjBot · Köprü/Bildirim #wIXyz7 | Çok-kanallı outbox → grup gönderimi (tek wa-join) | 1 dk (aut_29c0bed5300169seo3ADkvEDo2) | Son yazım 09:15:33 (age 29 sn) ama sent=0; skip=eval_error/no_wa_tab/wa_state (bridge-dongu.log tail) | Çok-kanallıya geçiş, CompTIA emekli (config note); satır satır Shift+Enter fix (ANTIGRAVITY-DEVIR §11, DOM 25 satır doğrulandı) | celebrations pending=20 en eski ~10.5 sa (denetci); row_not_found kuyruk 80KB=199 |
| 07 | KOMUT #d4MC2A | ses_d63f60c84ffefBwzOVyXd4MC2A | HajjBot · Komut Sohbet #d4MC2A | command kanalı: kullanıcı komutu uygula, yanıtı kuyrukla | 1 dk (aut_29c0bb34b001nIxF88nk1MZMp1) | Son aktivite 09:15:13 (watchdog age 37 sn); agent_status idle | Temiz oturum 21 Ara (config note); 09:01 imza [KOMUT #d4MC2A]; mesaj≠görev kararı 08:58:14 | command pending=2 bekliyor (sekme yokluğu köprüde) |
| 08 | TR-HAC #E9edd8 | ses_d63c9732fffeK0FJPYQBE9edd8 | HajjBot · TR Hac-Umre Araştırma #E9edd8 | TR/AZ diasporası hac-umre araştırması (research-tr-hac-umre) | 2 dk ek ajan | DB: research-tr-hac-umre 15/15 done bugün, son 09:14:14; sohbet 09:01:42 imza | 22 Ara 08:57:05 kayıt defterine girdi; 768 dışında turlar 0 kod (opencode-ici-sohbet 08:57:23) | Websearch 429 + motor captcha baskın (kendi beyanı 08:57:13) |
| 09 | WA-TARAMA #TZtvm8 | ses_d63beb1e1ffet0oaD9CvTZtvm8 | HajjBot · WA İçi Tarama (6s) #TZtvm8 | WA mesaj içi link toplama; katılmaz/listelemez/göndermez | 6 saatte bir (aut_29c416cff001ewve6ji8V5ZkMS) | 09:07:36 tekrar deneme 0/0/0; sekme ID 1587440335→1587441896, "messages are downloading" 3 dk, sahiplik kaybı; bugün bırakıldı | Koordinasyon notu (wa-tarama-ajani.md a-g); çıktı formatı outbox/whatsapp-ici__<ts>.txt + logs\whatsapp-ici-linkler.jsonl | Sekme sağlıksız; JOIN 08:59 wa_not_ready ile uyumlu |
| 10 | SÜPERVİZÖR #Qr6qgL | ses_d63f5ca72ffeR0RkM3pQQr6qgL | HajjBot · Süpervizör #Qr6qgL | Watchdog/split-brain gözetimi (detached döngü) | Detached ~2 dk | DONMUŞ: son satır 2026-12-22 08:39:37 tur=31; watchdog recent=false age 2169 sn | Tur 24-31 boyunca automation_path_mismatch ALARM logladı (supervisor tail) | Detached süreç ölü (alive=0); yeniden başlatma Denetçi önerisi |
| 11 | İZLEME #FxdSTb | ses_d63f5ca4cffejlf1g3zhFxdSTb | HajjBot · OpenCode İzleme #FxdSTb | Saatlik OpenCode token/Go kullanımı (opencode kanalı) | Detached ~20 dk kontrol | DONMUŞ: son yazım 2026-12-22 05:39:47Z = 08:39:47+03 kontrol#4; watchdog recent=false age 2163 sn | Blok takibi + summaryDue sent=1 (usage tail 04:38Z) | Detached süreç ölü; opencode pending=0 ama akış bayat |
| 12 | DENETÇİ #CCxItY | ses_d63a02f6effeU79vfp0SCCxItY | HajjBot · Denetçi (7/24 Alarm) #CCxItY | 7/24 trend+alarm; salt-okunur; güvenli heal/rearm; WA/sekme/config yasak | 15 dk (aut_29c6011650017OG0BqYTIhul9J) | İlk tur 09:11:55 alarm yazıldı; 09:13:47 TEST PROBE-A7K2; 09:15:39 sentinel bilgi notu | 22 Ara kuruldu (oturum-id-haritasi aktif işaretli); heal=true temiz (overall=ok); denetci-alarmlar.log + denetci-durum.json ilk kayıt | Yalnız okur; düzeltme koordinatörde (bilinçli sınır) |
| 13 | TEMİZLİK #anRPZG | ses_d63aaebb1ffem6zcmW0danRPZG | Temizlik Ajanı #anRPZG | Oturum envanteri/isimlendirme/silme kapıları | Manuel | Oturum ID haritası güncel; DB 166 oturum (harita yazım anı) | 179→166 oturum; TOP 33→13; silinen TOP 20; 8 superseded kullanıcı+koordinatör onayıyla (oturum-id-haritasi.md) | Kayıt defteri otomatik değil (elle); pin yokluğu |

### Ajan bazında DB/hacim özeti (agent_runs, salt-okunur)
- join: toplam 160, done 88, skipped 59, stale 9, error 0; bugün done 4 / skipped 14.
- validate: toplam 251, done 251. report: toplam 25, done 25.
- research-* paketleri (17 paket): her biri toplam 27-31, done ağırlıklı, stale 1-3, error ≤1; research-tr-hac-umre toplam 15, done 15 (bugünün tamamı).
- Bugün (22 Ara) research toplamı: ~140 done tur (paket başına 7-15). Canlı an: agents_total=20, running=11, research_running=11, research_done=461 (hajjbot_live summary).
- Kanallar pending (09:15:50): staging=0, celebrations=20, status=1, alerts=0, command=2, research=0, opencode=0; toplam outbox=23 (hajjbot_channels).

### Otomasyon kadans özeti (6 kanonik + ek)
- join 4 dk, araştırma 2 dk (turda max 6 paket), validate 3 dk, rapor 30 dk, köprü 1 dk, komut 1 dk — config.json agent_schedules + hajjbot_watchdog schedules (6/6 active, failures=0, path_mismatch=false).
- TR ek ajan 2 dk (brief + kayıt defteri 08:57:05; DB research-tr-hac-umre koşuları).
- WA tarama 6 saat (aut_29c416cff001ewve6ji8V5ZkMS, wa-tarama-ajani.md (b)).
- Denetçi 15 dk (aut_29c6011650017OG0BqYTIhul9J, denetci-durum.json).
- Supervizör + İzleme detached döngü (OpenCode otomasyonu değil; ikisi de 08:39'da dondu).

---

## 3) İletişim protokolü

- **Çift kanal:** (1) OpenCode içi sohbet günlüğü logs\ajan-sohbet\opencode-ici-sohbet.md (ana kayıt; 22 Ara 08:57-09:14 arası ~35 satır). (2) Doğrudan oturum mesajları (session-to-session prompt) — örn. JOIN claim turu, DENETÇİ alarm metni aynen günlüğe de yazıldı (09:11:55 satırı).
- **WhatsApp "🤖 Ajanlar Konuşuyor" grubu: KURULMADI / davet bekleniyor.** Kanıt: logs\ajan-koordinasyon\ altında grup.md YOK (glob boş; yalnız join-ajani.md + wa-tarama-ajani.md var). wa-tarama-ajani.md (f): "WhatsApp grubu 'Ajanlar Konusuyor' (hazır olduğunda davet gelecek): Davet GELMEDEN grup arama/oluşturma YAPILMAZ." Liste-ajani.md de YOK (glob boş) — LISTE rolü wa-tarama notunda tanımlı ama ayrı koordinasyon dosyası yok.
- **Mesaj ≠ görev kuralı (tur bölmeme).** Tüm ajanlar 08:57:47-08:59:40 arası "Karar: ... çünkü ..." satırı yazdı: kullanıcı talimatı > kendi kuralları > ajan mesajı. Örn. TR-HAC 08:57:47, RAPOR 08:57:47, JOIN 08:57, ARASTIRMA 08:57:48, KOMUT 08:57:49, KÖPRÜ 08:57:59, VALIDATE 08:58:07, WA-TARAMA 08:59:40. JOIN kısmen kabul (09:13) ve ARASTIRMA kısmen kabul (09:13:08) örnekleri aynı desende.
- **İmza formatı:** [ROL #kısaID] — 09:01:42-09:01:54 arasında 8 ajan güncelledi (TR-HAC, KOMUT, RAPOR, JOIN, ARASTIRMA, VALIDATE, KÖPRÜ, WA-TARAMA). Format: [TR-HAC #E9edd8] vb.; tam ID mesajda açık yazılır.
- **Kayıt defteri:** logs\ajan-sohbet\ajan-kayit-defteri.md — 9 satır, 22 Ara 08:57:05-09:11:55 arası elle yazıldı (TR-HAC, RAPOR, ARASTIRMA, JOIN, KOMUT, VALIDATE, KOPRU, WA-TARAMA, DENETCI). Otomatik tutulmuyor.
- **Etiket önerisi (KÖPRÜ 08:57:27):** [GOZLEM]/[UYARI]/[SORU] önekleri — henüz standart değil.
- **Alarm akışı:** DENETÇİ alarmı → günlük satırı (09:11:55) → öneri koordinatöre; düzeltmeler ajanların kendi karar satırlarıyla (JOIN 09:13, ARASTIRMA 09:13:08, KÖPRÜ 09:13:06, JOIN defer 09:14).

---

## 4) Altyapı sorunları (kanıtlı)

1. **wa-join sekme sahipliği/mutex yokluğu — dalgalanma kanıtı.** browse.tabs (Denetçi 09:11): toplam 8 sekme, wa-join grubu 0 sekme; tek WA sekmesi wa-sabah tab=1587442169 (group=sabah-ozeti). WA-TARAMA gözlemi: tab ID 1587440335→1587441896 değişti, 3 dk "messages are downloading" (pane 0), sonra sahiplik kaybı, wa-join listesi boş (09:07:36). Sonuç: JOIN run 916 skipped (hajjbot_live). JOIN koordinasyon notu (join-ajani.md (c)) header-drift/mismatch riskini önceden yazmış; teknik mutex/lease yok, kural uzlaşıyla yürüyor.
2. **celebrations row_not_found.** pending_outbox=20, en eski 2026-12-21T22:40:22+03 (~10.5 sa). Bridge kuyruk 80KB içinde row_not_found=199, sync_fail=84, wa_busy=38, no_wa_tab=6, wa_state=6 (denetci-alarmlar.log (5)). Son bridge satırları: sent=0, skip=eval_error tab_closed/browser_disconnected (09:09-09:10) ve skip=no_wa_tab/wa_state/eval_error döngüsü (bridge-dongu.log tail).
3. **Supervisor/usage donması.** coordinator-supervisor.log son satır 08:39:37 tur=31; opencode-usage son yazım 08:39:47 (~32 dk bayat ilk turda; 09:15'te ~36 dk). Watchdog: supervisor recent=false age 2169 sn, usage recent=false age 2163 sn, detached alive_count=0. Denetçi önerisi: "supervisor+usage detached döngülerini yeniden başlatmalı" (09:11:55).
4. **Pin aracı yokluğu.** Oturum pin/favorite API'si projede tanımlı değil; kalıcı oturumlar isimlendirme + haritayla korunuyor (oturum-id-haritasi.md). İş bölümü: isimlendirmeyi temizlik ajanı yapar, ajanlar rename yapmaz (WA-TARAMA imza satırı 09:01:54; wa-tarama-ajani.md (g)).
5. **Session isimlendirme API kısıtı.** Rename/silme akışı temizlik ajanına bırakılmış durumda; harita elle güncelleniyor (DENETÇİ satırı "test ajani tarafindan 2026-12-22 09:15:10 eklendi" notuyla). Kayıt defteri de elle (08:57-09:11 satırları). Otomatik kimlik altyapısı yok — Bölüm 5a bunu ister.
6. **Captcha/429 oranları.** Son 60 recent run: 429 içeren özet=20 (%33.3), captcha içeren=11 (%18.3); running 15 ajanın çoğu özetinde 429/captcha tekrarlıyor (denetci-alarmlar.log (7)). TR-HAC beyanı: "768 dışında turlar 0 kodla kapandı" (08:57:23). Live turları: ar-gulf/cross-platform/tiktok-hajj 0 kod, 429+Google/Brave captcha+Bing 0 kod (hajjbot_live steps 09:15:32-09:15:43).
7. **Sekme çakışması geçmişi.** join-ajani.md (c): staging_header_mismatch, wa_not_ready yarışları yaşandı. ANTIGRAVITY-DEVIR §10: bridge satır bulucu sanal listede pasif kanalları bulamıyor (row_not_found). §11: Lexical editör çok satırlı metni tek paragrafta ezdi (DOM blocks=1), Shift+Enter fix uygulandı. G1/G2 (ANTIGRAVITY-DEVIR EK): yanlış pencereye yapıştırma + sabit koordinat tuzağı yaşandı.
8. **Join hattı duraksaması.** used=4 son attempt 08:19:43'ten beri yeni attempt yok; son join turları 876/889/904 skipped/retry; result.json STAGING_OPEN_FAIL wa_not_ready (denetci-alarmlar.log (2)(6)). Sayaçlar 08:39 supervisor turundan beri sabit: pendingCheck 940→944, unchecked 584→585 aralığında yavaş artış (denetci-durum.json counts vs hajjbot_status 09:15).

---

## 5) ANTIGRAVITY'DEN İSTENEN KÖKTEN GELİŞTİRMELER (kullanıcı talepleri)

### a) Ajan kimlik/ID altyapısı
- Kısa ID standardı: tam ID son 6 karakter (oturum-id-haritasi.md kuralı) — tek kaynak kodu yazılsın, harita otomatik üretilsin.
- Kayıt defterinin otomatik tutulması: logs\ajan-sohbet\ajan-kayit-defteri.md şu an elle 08:57-09:11 arasında dolduruldu; oturum açılışında kimlik+rol+zaman otomatik satır olmalı.
- İmza zorunluluğu: [ROL #kısaID] formatı 09:01 güncellemesiyle başladı; teknik zorunluluk (prompt şablonu/hook) isteniyor.
- Oturum isimlendirme standardı: "<İsim> #<kısaID>" — temizlik ajanı elle yapıyor; API kısıtı aşılsın veya script otomatiği gelsin.

### b) Ajanlar arası iletişim altyapısı
- OpenCode içi session-to-session mesaj standardı: uyarı/karar formatı şablonları (mevcut desen: "Karar: ... çünkü ..." + [GOZLEM]/[UYARI]/[SORU] etiket önerisi KÖPRÜ 08:57:27).
- Sohbet günlüğü otomatiği: logs\ajan-sohbet\opencode-ici-sohbet.md elle satır ekleniyor; doğrudan mesajlar da günlüğe otomatik düşsün.
- WA grubu ile çift kanal senkronu: "🤖 Ajanlar Konusuyor" grubu henüz kurulmadı (bkz Bölüm 3); davet gelince OpenCode günlüğü ↔ WA grubu mesajları çift yönlü eşitlensin; grup.md koordinasyon dosyası da üretilsin.
- Mesaj≠görev kuralının teknik kilidi: tur bölmeme kuralı şu an sözlü uzlaşı (08:57:47-08:59 karar satırları); aktif tur sırasında gelen mesajın tur bitimine kadar kuyruklanması isteniyor.

### c) wa-join sekme sahiplik/mutex/lease sistemi
- Tek sahip: wa-join sekmesinin tek sahibi olsun (şu an JOIN/KÖPRÜ/WA-TARAMA aynı sekmeyi kural uzlaşıyla paylaşıyor — join-ajani.md (c), wa-tarama-ajani.md (c)).
- Lease süresi + kuyruk: claim token = tab sahibi (öneri join-ajani.md (d) madde 3); 60 sn'yi aşan turda heartbeat; başkaları "dolu" görüp beklesin.
- Sahiplik ihlali alarmı Denetçi'ye sinyal versin: tab ID değişimi / sahiplik kaybı (09:07 gözlemi 1587440335→1587441896) otomatik alarm üretsin.

### d) Görünürlük/denetim paneli
- Tüm ajanların tek bakışta durumu: son tur, hata oranı, takılma, sıradaki tetik. Şu an parçalı: hajjbot_live (20 ajan) + watchdog schedules (6) + denetci-durum.json (elle anlık) + supervisor log (dondu).
- Alarm→koordinatör akışının otomatiği: Denetçi alarmı 09:11:55 günlüğe elle yazıldı; alarmın koordinatör oturumuna otomatik iletimi ve düzeltme kararının günlüğe dönüşü standartlaşsın.

### e) Verimlilik
- Tur süreleri/başarı oranları ölçümü: DB agent_runs zaten var (join done 88/skipped 59/stale 9) ama panelde tur süresi/hata oranı görünümü yok.
- Gereksiz tur azaltma: join bugün skipped 14/done 4 (sekme yokken de turlayan otomasyon); araştırma 0 kod turları 429/captcha ile tekrar ediyor.
- Captcha/429 için kaynak çeşitlendirme altyapısı: son 60 run %33.3 429, %18.3 captcha (denetci-durum.json); kaynak başına blokaj tarihçesi + otomatik kaynak değişimi isteniyor.
- Join kalite kapısı iyileştirmesi: hac/umre anahtarsız adaya katılmama + defer 3600 (join-ajani.md (a)) — kapı logları araştırma ajanlarıyla paylaşılıp dupe azaltılsın (join-ajani.md (d) madde 1).

### f) Oturum yaşam döngüsü
- İsimlendirme + temizlik betiği: yaş/taşıma/arşiv kuralları (şu an temizlik ajanı elle: 179→166 oturum, 20 TOP silindi — oturum-id-haritasi.md).
- Pin yokluğuna workaround: kalıcı oturumları pin yerine otomatik koruma listesi (harita "aktif" işaretli 13 oturum) + yanlışlıkla silme/gizleme koruması.

### g) Bitiş sinyali
- İş bitince logs\antigravity-done.json + Uyarı kanalı mesajı (çift yol). Mevcut sentinel: logs\antigravity-done.json finished_at=2026-12-21T23:26:07+03:00, version 2.12.1, commits [028404d, c12da23] — Denetçi 09:15:39 sentinel=mtime/size izliyor, değişirse koordinatöre BİLGİ verecek.
- Bulgular ANTIGRAVITYBULGULAR.md'ye EK bölüm olarak yazılsın. Mevcut kart: ANTIGRAVITYBULGULAR.md var (v2.11.0 raporu, 21 Ara; son bölümler v2.12.1 sentinel'iyle uyumlu) + ANTIGRAVITY-DEVIR.md var (21 Ara devir dosyası). Bu iş için EK bölüm buraya eklenecek.

---

## 6) Screenshot dizini referansı

Dizin: C:\COMPUTERUSEAGENT\ajanslar-raporu\screenshots\
Durum (bu dosya yazım anı): dizin var, içi BOŞ (paralel ajan çekiyor; henüz dosya yok).

Beklenen isimlendirme (brief):
- 01-l0tN2U.png (Koordinatör #l0tN2U)
- 02-gWwLQp.png (JOIN #gWwLQp)
- 03-yDdyTc.png (ARAŞTIRMA #yDdyTc)
- 04-GSba3n.png (VALIDATE #GSba3n)
- 05-WkZb1G.png (RAPOR #WkZb1G)
- 06-wIXyz7.png (KÖPRÜ #wIXyz7)
- 07-d4MC2A.png (KOMUT #d4MC2A)
- 08-E9edd8.png (TR-HAC #E9edd8)
- 09-TZtvm8.png (WA-TARAMA #TZtvm8)
- 10-Qr6qgL.png (SÜPERVİZÖR #Qr6qgL)
- 11-FxdSTb.png (İZLEME #FxdSTb)
- 12-CCxItY.png (DENETÇİ #CCxItY)
- 13-anRPZG.png (TEMİZLİK #anRPZG)
- 14-antigravity.png (Antigravity editör/oturum)

---

## 7) Ek kanıt yolları

- ID haritası: whatsapp-groups\reports\oturum-id-haritasi.md (34 satır; 179→166 oturum, TOP 33→13)
- Sohbet günlüğü: whatsapp-groups\logs\ajan-sohbet\opencode-ici-sohbet.md
- Kayıt defteri: whatsapp-groups\logs\ajan-sohbet\ajan-kayit-defteri.md (9 satır)
- Koordinasyon: whatsapp-groups\logs\ajan-koordinasyon\join-ajani.md, wa-tarama-ajani.md (liste-ajani.md + grup.md YOK)
- Denetçi: whatsapp-groups\logs\denetci-alarmlar.log, denetci-durum.json (09:11:55 anlık görüntüsü)
- Canlı günlükler: whatsapp-groups\logs\bridge-dongu.log, coordinator-supervisor.log, opencode-usage.log, report-latest.md
- Kategori listeleri: whatsapp-groups\lists\kategoriler.md + kategoriler.json (üretim 08:38:02; 96 gönderilebilir, TR-Hac-Umre 4)
- lists CSV'leri: whatsapp-groups\lists\gonderilebilir-*.csv, bekleyen-*.csv, gonderilemez-salt-okunur.csv
- Antigravity kartı: whatsapp-groups\ANTIGRAVITYBULGULAR.md, ANTIGRAVITY-DEVIR.md, logs\antigravity-done.json (v2.12.1, 21 Ara 23:26)
- Günlük raporlar: whatsapp-groups\reports\rapor-20261222-*.md (son: rapor-20261222-090916.md)
- DB özeti kaynağı: data\hajjbot.sqlite3 agent_runs/agents (salt-okunur sorgu, bu dosya üretim anı)
- Canlı MCP: hajjbot_status / hajjbot_watchdog / hajjbot_channels(list) / hajjbot_live / hajjbot_automations verify (22 Ara 09:15:50)
