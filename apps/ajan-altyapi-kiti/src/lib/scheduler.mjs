function localDateKey(d) {
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
}
function hm(d) {
  return `${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`;
}

// B9: IANA zaman dilimi formatter cache'i (orn. 'Europe/Istanbul'), ust sinir 64.
const MAX_FORMATTERS = 64;
const formatterCache = new Map();

export function zonedParts(date, tz) {
  let dtf = formatterCache.get(tz);
  if (!dtf) {
    // Gecersiz tz adi RangeError firlatir (cagiran tarafindan ele alinir).
    dtf = new Intl.DateTimeFormat('en-US', {
      timeZone: tz,
      year: 'numeric', month: '2-digit', day: '2-digit',
      hour: '2-digit', minute: '2-digit', hourCycle: 'h23'
    });
    if (formatterCache.size >= MAX_FORMATTERS) {
      const oldest = formatterCache.keys().next().value;
      if (oldest !== undefined) formatterCache.delete(oldest);
    }
    formatterCache.set(tz, dtf);
  }
  const parts = {};
  for (const p of dtf.formatToParts(date)) parts[p.type] = p.value;
  const year = Number(parts.year);
  const month = Number(parts.month);
  const day = Number(parts.day);
  // h23'te bazi ICU surumleri gece yarisinda '24' donebilir; 0'a cek.
  const hour = Number(parts.hour) % 24;
  const minute = Number(parts.minute);
  const weekday = new Date(Date.UTC(year, month - 1, day)).getUTCDay(); // 0=Pazar
  return {
    dateKey: `${year}-${String(month).padStart(2, '0')}-${String(day).padStart(2, '0')}`,
    time: `${String(hour).padStart(2, '0')}:${String(minute).padStart(2, '0')}`,
    weekday
  };
}

// Gunluk basit zamanlayici: { id, at: "HH:MM", days?: [0..6] (0=Pazar), prompt, agent,
//                             tz?: "Europe/Istanbul" (yoksa yerel saat), enabled?: bool (false=atla) }
export class DailyScheduler {
  constructor({ schedules = [], state, onDue = async () => {}, logger, now = () => new Date() }) {
    this.schedules = Array.isArray(schedules) ? schedules : [];
    this.state = state;
    this.onDue = onDue;
    this.logger = logger;
    this.now = now;
    this.timer = null;
    this._ticking = null;
  }

  tick() {
    if (this._ticking) return this._ticking;
    const p = this._tickInner().finally(() => {
      if (this._ticking === p) this._ticking = null;
    });
    this._ticking = p;
    return p;
  }

  async _tickInner() {
    const now = this.now();
    const localDay = now.getDay();
    const localToday = localDateKey(now);
    const localTime = hm(now);
    const due = [];
    for (const s of this.schedules) {
      if (!s || !s.id || !s.at || !s.prompt) continue;
      // B9: enabled=false ise gorev atlanir (undefined/true = aktif, geriye uyum).
      if (s.enabled === false) continue;
      if (!/^([01]\d|2[0-3]):[0-5]\d$/.test(s.at)) continue;

      // B9: tz verilmisse gun/saat/hafta gunu o bolgede hesaplanir; yoksa yerel saat.
      let day = localDay;
      let today = localToday;
      let time = localTime;
      if (s.tz) {
        let zp;
        try {
          zp = zonedParts(now, s.tz);
        } catch (err) {
          this.logger?.warn?.('zamanlanmis gorev gecersiz tz ile atlandi', { id: s.id, tz: s.tz, error: err && err.message ? err.message : String(err) });
          continue;
        }
        day = zp.weekday;
        today = zp.dateKey;
        time = zp.time;
      }

      if (Array.isArray(s.days) && s.days.length && !s.days.includes(day)) continue;
      const last = this.state.data.schedules ? this.state.data.schedules[s.id] : undefined;
      if (last === today) continue;
      if (time >= s.at) {
        // Atomik kontrol+isaret: paralel tetikleme olasiligini sifirlar.
        const claimed = await this.state.mutate((d) => {
          d.schedules = d.schedules || {};
          if (d.schedules[s.id] === today) return false;
          d.schedules[s.id] = today;
          return true;
        });
        if (claimed) due.push({ schedule: s, ctx: { dateKey: today, time, weekday: day } });
      }
    }
    for (const { schedule: s, ctx } of due) {
      try {
        await this.onDue(s, ctx);
        this.logger?.info?.('zamanlanmis gorev tetiklendi', { id: s.id, dateKey: ctx.dateKey });
      } catch (err) {
        this.logger?.error?.('zamanlanmis gorev hata', { id: s.id, error: err && err.message ? err.message : String(err) });
      }
    }
    return due.map((x) => x.schedule.id);
  }

  start(intervalMs = 30000) {
    if (this.timer) return;
    this.timer = setInterval(() => { this.tick().catch(() => {}); }, intervalMs);
    if (this.timer.unref) this.timer.unref();
  }

  stop() {
    if (this.timer) { clearInterval(this.timer); this.timer = null; }
  }
}
