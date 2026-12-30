---
name: commander-warroom-ops
description: Axum 0.8 Canlı Başkomutan Savaş Odası (http://127.0.0.1:8766/commander) ve 12 tek-tık Başkomutan makrosu kullanım kılavuzu.
---
# Canlı Savaş Odası & 12 Tek-Tık Makro
- **Savaş Odası:** `http://127.0.0.1:8766/commander` (canlı 2sn SSE, 31-ajan topolojisi, anlık PULSE-PUSH bildirim akışı, tek-tık makro butonları).
- **12 Tek-Tık Makro (`commander_macro`):** `filo-tam-gaz`, `filo-durdur`, `komutan-ozet`, `ajan-bak`, `ajan-kurtar`, `ajan-yonlendir`, `turbo-kesif`, `ekran-duzenle`, `canli-ekran`, `makine-durum`, `kota-modu`, `acil-sifirla`.
- Başlatma ve durdurma işlemlerinde her zaman `filo-tam-gaz` ve `filo-durdur` makrolarını kullan — split-brain riskini sıfırlar.
