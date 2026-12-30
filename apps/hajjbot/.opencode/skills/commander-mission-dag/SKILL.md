---
name: commander-mission-dag
description: Uzun soluklu kullanıcı hedeflerini kalıcı SQLite + petgraph Görev DAG'ına derleme, çift-doğrulama kanıtı işleme ve bağlam sıkıştırması sonrası devam ettirme.
---
# Kalıcı Görev DAG & Çift-Doğrulama
- Kullanıcı *"durmadan TR grupları bul ve katıl"* gibi çok aşamalı hedef verdiğinde `commander_mission_create(goal="...")` ile SQLite (`data/commander_missions.sqlite3`) + `petgraph` döngüsüz DAG oluştur.
- Her düğüm tamamlandığında gerçek kanıtla (`+23 grup`, `joinedChat 125->126`) `commander_mission_advance(mission_id, node_key, status="done", proof="...")` çağır.
- Oturum `/compact` geçirse bile `commander_mission_status()` ile kaldığın tam düğümden devam et.
