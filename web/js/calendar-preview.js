/* =========================================================
   Aperçu du calendrier — Cloche
   ---------------------------------------------------------
   Montre une journée telle que l'app Calendrier de l'iPhone l'affichera,
   avec les réglages d'affichage choisis (mis à jour en direct).

   La mise en forme des cours reprend exactement celle du serveur
   (cloche/ical.py : lesson_title, shown, first_of_day) : garder les deux identiques.

   API : CalendarPreview.mount(el, lessons, { tz })  ->  { update(prefs) }
   ========================================================= */

const CalendarPreview = (() => {
  const SCHOOL_TZ = "Europe/Paris";    // jours et alertes calculés comme sur le serveur
  const ACRONYMS = new Set(["EPS", "SVT", "SES", "NSI", "EMC", "SI", "LV", "HGGSP", "HLP", "LLCER",
    "AMC", "DNL", "SPC", "STI", "STMG", "ST2S", "TP", "TD", "PC", "MPS", "SNT", "AP"]);

  /* ---------- Mise en forme (miroir de cloche/ical.py) ---------- */

  function removed(e) {
    const s = (e.status || "").toLowerCase();
    return e.canceled && (!s || s.includes("annul") || s.includes("absent"));
  }

  function soften(subject) {
    const s = subject.replace(/[\p{L}\p{N}]+/gu, (w) => (ACRONYMS.has(w) || /\d/.test(w) ? w : w.toLowerCase()));
    return s.charAt(0).toUpperCase() + s.slice(1);
  }

  function title(e, p) {
    const subject = p.upper ? e.subject : soften(e.subject);
    const label = removed(e) ? (e.status || "Annulé") : (p.labels ? e.status : "");
    let t = label ? `${subject} (${label})` : subject;
    if (p.room && e.room) t += ` · ${e.room}`;
    return t;
  }

  const dayOf = (iso, tz) => new Intl.DateTimeFormat("en-CA", { timeZone: tz }).format(new Date(iso));

  function firstOfDay(lessons) {
    const firsts = new Map();
    for (const e of [...lessons].sort((a, b) => a.start.localeCompare(b.start))) {
      if (removed(e)) continue;
      const d = dayOf(e.start, SCHOOL_TZ);
      if (!firsts.has(d)) firsts.set(d, e.uid);
    }
    return new Set(firsts.values());
  }

  /* ---------- Affichage ---------- */

  const BELL = '<svg class="cal-bell" viewBox="0 0 24 24" aria-hidden="true"><path d="M6 16V11a6 6 0 0112 0v5l1.5 2h-15z"/><path d="M10 20.5a2 2 0 004 0"/></svg>';

  const minutesOf = (iso, tz) => {
    const [h, m] = new Intl.DateTimeFormat("en-GB", { hour: "2-digit", minute: "2-digit", hourCycle: "h23", timeZone: tz })
      .format(new Date(iso)).split(":").map(Number);
    return h * 60 + m;
  };
  const hhmm = (min) => `${String(Math.floor(min / 60)).padStart(2, "0")}:${String(min % 60).padStart(2, "0")}`;
  const duration = (min) => (min < 60 ? `${min} min` : `${Math.floor(min / 60)} h${min % 60 ? ` ${min % 60}` : ""}`);

  /** Colonnes côte à côte pour les cours qui se chevauchent (comme l'app Calendrier). */
  function layout(items) {
    const groups = [];
    for (const it of items.sort((a, b) => a.from - b.from || b.to - a.to)) {
      const g = groups[groups.length - 1];
      if (g && it.from < g.end) { g.items.push(it); g.end = Math.max(g.end, it.to); } else groups.push({ items: [it], end: it.to });
    }
    for (const g of groups) {
      const cols = [];
      for (const it of g.items) {
        let c = cols.findIndex((end) => end <= it.from);
        if (c < 0) { c = cols.length; cols.push(0); }
        cols[c] = it.to;
        it.col = c;
      }
      g.items.forEach((it) => { it.cols = cols.length; });
    }
    return items;
  }

  function el(tag, cls, text) {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text != null) n.textContent = text;
    return n;
  }

  function mount(root, lessons, { tz }) {
    const days = [...new Set(lessons.map((e) => dayOf(e.start, tz)))].sort();
    const today = dayOf(new Date().toISOString(), tz);
    let index = Math.max(0, days.findIndex((d) => d >= today));
    if (days.length && days[index] < today) index = days.length - 1;
    let prefs = null;

    root.innerHTML = "";
    const head = el("div", "cal-head");
    const prev = el("button", "cal-nav", "‹");
    const next = el("button", "cal-nav", "›");
    prev.type = next.type = "button";
    prev.setAttribute("aria-label", "Jour précédent");
    next.setAttribute("aria-label", "Jour suivant");
    const label = el("p", "cal-day");
    label.setAttribute("aria-live", "polite");
    head.append(prev, label, next);
    const body = el("div", "cal-body");
    const alerts = el("p", "cal-alerts");
    root.append(head, body, alerts);

    prev.addEventListener("click", () => { index = Math.max(0, index - 1); draw(); });
    next.addEventListener("click", () => { index = Math.min(days.length - 1, index + 1); draw(); });

    function draw() {
      body.innerHTML = "";
      prev.disabled = index <= 0;
      next.disabled = index >= days.length - 1;
      if (!days.length) {
        label.textContent = "Aucun cours";
        body.append(el("p", "cal-empty", "Ton emploi du temps apparaîtra ici après la première synchronisation."));
        alerts.textContent = "";
        return;
      }
      const day = days[index];
      const date = new Date(`${day}T12:00:00Z`);
      const name = new Intl.DateTimeFormat("fr-FR", { weekday: "long", day: "numeric", month: "long", timeZone: "UTC" }).format(date);
      label.textContent = name.charAt(0).toUpperCase() + name.slice(1);

      const ofDay = lessons.filter((e) => dayOf(e.start, tz) === day);
      const firsts = firstOfDay(lessons);
      const visible = ofDay.filter((e) => prefs.canceled || !removed(e));
      const from = Math.floor(Math.min(...ofDay.map((e) => minutesOf(e.start, tz))) / 60) * 60;
      const to = Math.ceil(Math.max(...ofDay.map((e) => minutesOf(e.end, tz))) / 60) * 60;
      const scale = body.clientWidth < 300 ? 0.7 : 0.8;      // px par minute
      body.style.setProperty("height", `${(to - from) * scale + 16}px`);

      for (let m = from; m <= to; m += 60) {
        const line = el("div", "cal-hour");
        line.append(el("span", null, hhmm(m)));
        line.style.setProperty("top", `${(m - from) * scale + 8}px`);
        body.append(line);
      }

      const items = layout(visible.map((e) => ({ e, from: minutesOf(e.start, tz), to: minutesOf(e.end, tz) })));
      for (const { e, from: a, to: b, col, cols } of items) {
        const ev = el("div", "cal-ev" + (removed(e) ? " is-canceled" : ""));
        ev.style.setProperty("top", `${(a - from) * scale + 8}px`);
        ev.style.setProperty("height", `${Math.max(18, (b - a) * scale - 2)}px`);
        ev.style.setProperty("--col", col);
        ev.style.setProperty("--cols", cols);
        const t = el("p", "cal-ev-title", title(e, prefs));
        ev.append(t);
        if (e.room && !prefs.room) ev.append(el("p", "cal-ev-room", e.room));
        const first = firsts.has(e.uid) && prefs.firstAlarm;
        if (!removed(e) && (first || prefs.alarm)) ev.insertAdjacentHTML("beforeend", BELL);
        body.append(ev);
      }
      if (!visible.length) body.append(el("p", "cal-empty", "Aucun cours affiché ce jour-là."));

      // alertes de la journée, en une phrase
      const parts = [];
      const firstLesson = ofDay.find((e) => firsts.has(e.uid));
      if (prefs.firstAlarm && firstLesson) {
        parts.push(`à ${hhmm(minutesOf(firstLesson.start, tz) - prefs.firstAlarm)} (${duration(prefs.firstAlarm)} avant le premier cours)`);
      }
      if (prefs.alarm) parts.push(`${duration(prefs.alarm)} avant chaque cours`);
      alerts.textContent = parts.length ? `Alertes : ${parts.join(", et ")}` : "Aucune alerte";
    }

    return {
      update(p) { prefs = p; draw(); },
    };
  }

  return { mount, duration };
})();
