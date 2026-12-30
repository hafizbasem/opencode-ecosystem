---
name: commander-multimachine-offload
description: BASEMASKA, XBASEMX ve IPHONE173 Tailscale Mesh izleme, HMAC-SHA256 imzalı uzak yürütme zarfı ve yük devri rehberi.
---
# Çok-Makineli Mesh & XBASEMX Yük Devri
- `commander_macro(name="makine-durum")` ile `BASEMASKA`, `XBASEMX` (`100.x.x.x`) ve `IPHONE173` (`100.x.x.x`) sağlık/RTT ve yerel RAM/daemon durumunu tek çağrıda al.
- Ağır iş yükleri için `commander_remote_exec(machine="XBASEMX", job="...", payload={...})` ile HMAC-SHA256 imzalı zarf hazırla (bilinmeyen hostlar Blood `MultiMachineExecCap` sınırıyla reddedilir).
