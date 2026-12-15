/* <ios-calendar> : l'app Calendrier d'iPhone (iOS 26), recréée en HTML/CSS
   d'après les captures (captures/*.webp, iPhone 17 Pro, 402 × 874 pt).

   Utilisation, dans un <iphone-preview> :
     <ios-calendar class="ip-screen" view="day" theme="dark" prefs="defaut"
                   start="2026-12-15" days="2" now="12:30"></ios-calendar>
     view   : day (Jour, 1 à 7 jours) · month (Mois, étiquettes) · list (Mois + liste du jour)
     theme  : light · dark
     prefs  : défaut · tout · epure (réglages de Cloche, voir IOS_DEMO.views)
     start  : premier jour affiché (vue Jour) ; selected : jour de la liste (vue list)
     now    : heure de la barre d'état et de la ligne rouge
   Les cours viennent de window.IOS_DEMO (ios-data.js). Les tailles sont en points
   d'iPhone (--p = 1 pt = largeur de l'écran / 402) : tout suit la taille du cadre.
   La CSP interdit style="…" : positions et tailles passent par setProperty. */
(() => {
  "use strict";

  const D = () => window.IOS_DEMO;
  const DAY_LETTERS = ["L", "M", "M", "J", "V", "S", "D"];
  const WEEKDAYS = ["lun.", "mar.", "mer.", "jeu.", "ven.", "sam.", "dim."];
  const MONTHS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août",
    "septembre", "octobre", "novembre", "décembre"];
  const MONTHS_SHORT = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août",
    "sept.", "oct.", "nov.", "déc."];
  const HOUR_PT = 50;        // hauteur d'une heure dans la vue Jour
  const COL_PT = 402 / 7;    // une colonne de la semaine

  // mêmes règles que cloche/ical.py (soften, lesson_title, shown)
  const ACRONYMS = new Set(["EPS", "SVT", "SES", "NSI", "EMC", "SI", "LV", "HGGSP", "HLP", "LLCER",
    "AMC", "DNL", "SPC", "STI", "STMG", "ST2S", "TP", "TD", "PC", "MPS", "SNT", "AP"]);
  const soften = (s) => {
    const r = s.replace(/[\p{L}\p{N}]+/gu, (w) => (ACRONYMS.has(w) || /\d/.test(w) ? w : w.toLowerCase()));
    return r.charAt(0).toUpperCase() + r.slice(1);
  };
  const lessonTitle = (e, prefs) => {
    const subject = prefs.upper ? e.subject : soften(e.subject);
    const label = e.canceled ? (e.status || "Annulé") : (prefs.labels ? e.status : "");
    let title = label ? `${subject} (${label})` : subject;
    if (prefs.room && e.room) title += ` · ${e.room}`;
    return title;
  };

  const min = (t) => { const [h, m] = t.split(":").map(Number); return h * 60 + m; };
  const iso = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
  const parse = (s) => { const [y, m, d] = s.split("-").map(Number); return new Date(y, m - 1, d); };
  const addDays = (d, n) => new Date(d.getFullYear(), d.getMonth(), d.getDate() + n);
  const dow = (d) => (d.getDay() + 6) % 7;                    // lundi = 0
  const isoWeek = (d) => {
    const t = new Date(Date.UTC(d.getFullYear(), d.getMonth(), d.getDate()));
    t.setUTCDate(t.getUTCDate() + 3 - ((t.getUTCDay() + 6) % 7));
    const y = new Date(Date.UTC(t.getUTCFullYear(), 0, 4));
    return 1 + Math.round(((t - y) / 864e5 - 3 + ((y.getUTCDay() + 6) % 7)) / 7);
  };

  // cours d'un jour, réglages appliqués (les annulés n'apparaissent qu'avec « Tout voir »)
  function lessons(date, prefs) {
    const key = D().days[date];
    return (D().weeks[key] || [])
      .map(([start, end, subject, room = "", status = "", canceled = false]) =>
        ({ start, end, subject, room, status, canceled }))
      .filter((e) => prefs.canceled || !e.canceled)
      .map((e) => ({ ...e, title: lessonTitle(e, prefs) }));
  }

  /* ---------- petites briques ---------- */
  const el = (tag, cls, text) => {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text != null) n.textContent = text;
    return n;
  };
  const pt = (n, name, v) => n.style.setProperty(name, String(Math.round(v * 100) / 100));
  const svg = (markup, cls = "ic-ico") => {
    const t = document.createElement("template");
    t.innerHTML = markup.trim();
    const s = t.content.firstChild;
    s.setAttribute("class", cls);
    s.setAttribute("aria-hidden", "true");
    return s;
  };
  // icônes dessinées pour l'occasion (pas de SF Symbols, qui ne se distribuent pas)
  const ICONS = {
    back: '<svg viewBox="0 0 24 24"><path d="M15 4 7 12l8 8" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"/></svg>',
    viewDay: '<svg viewBox="0 0 28 24"><path d="M3 5h3M3 9h3M3 13h3M3 17h3M3 21h3" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/><path d="M10 3h6.5a2.5 2.5 0 0 1 2.5 2.5V9M10 3v8.5M21 3h3M10 13v8M10 21h6.5a2.5 2.5 0 0 0 2.5-2.5V15M21 13h3" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>',
    viewStack: '<svg viewBox="0 0 26 24"><rect x="2" y="2.5" width="22" height="8.5" rx="2.4" fill="none" stroke="currentColor" stroke-width="2"/><rect x="2" y="13" width="22" height="8.5" rx="2.4" fill="none" stroke="currentColor" stroke-width="2"/><path d="M6 17.2h7" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg>',
    viewList: '<svg viewBox="0 0 26 24"><rect x="3" y="2" width="20" height="10.5" rx="2.4" fill="none" stroke="currentColor" stroke-width="2"/><path d="M3 15.6h1.2M3 19.8h1.2M8 15.6h15M8 19.8h15" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg>',
    calendar: '<svg viewBox="0 0 28 26"><rect x="2" y="3" width="24" height="21" rx="4.5" fill="none" stroke="currentColor" stroke-width="2.2"/><path d="M2.5 9.5h23" stroke="currentColor" stroke-width="2.4"/><g fill="currentColor"><circle cx="8" cy="13.5" r="1.2"/><circle cx="12" cy="13.5" r="1.2"/><circle cx="16" cy="13.5" r="1.2"/><circle cx="20" cy="13.5" r="1.2"/><circle cx="8" cy="17" r="1.2"/><circle cx="12" cy="17" r="1.2"/><circle cx="16" cy="17" r="1.2"/><circle cx="20" cy="17" r="1.2"/><circle cx="8" cy="20.5" r="1.2"/><circle cx="12" cy="20.5" r="1.2"/><circle cx="16" cy="20.5" r="1.2"/></g></svg>',
    inbox: '<svg viewBox="0 0 30 24"><path d="M3 13.5 7 5.5A3 3 0 0 1 9.7 4h10.6A3 3 0 0 1 23 5.5l4 8V19a3 3 0 0 1-3 3H6a3 3 0 0 1-3-3Z" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linejoin="round"/><path d="M3.5 13.5h6.5a5 4.2 0 0 0 10 0h6.5" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linejoin="round"/></svg>',
    search: '<svg viewBox="0 0 26 26"><circle cx="11" cy="11" r="8" fill="none" stroke="currentColor" stroke-width="2.5"/><path d="m17 17 6.5 6.5" stroke="currentColor" stroke-width="2.8" stroke-linecap="round"/></svg>',
    plus: '<svg viewBox="0 0 24 24"><path d="M12 3v18M3 12h18" stroke="currentColor" stroke-width="2.4" stroke-linecap="round"/></svg>',
    pin: '<svg viewBox="0 0 16 16"><circle cx="8" cy="8" r="6.6" fill="none" stroke="currentColor" stroke-width="1.3"/><path d="M11 5 5.2 7.6l2.4.8.8 2.4Z" fill="none" stroke="currentColor" stroke-width="1.2" stroke-linejoin="round"/></svg>',
    clock: '<svg viewBox="0 0 16 16"><circle cx="8" cy="8" r="6.6" fill="none" stroke="currentColor" stroke-width="1.3"/><path d="M8 4.4V8l2.4 1.6" fill="none" stroke="currentColor" stroke-width="1.3" stroke-linecap="round" stroke-linejoin="round"/></svg>',
    signal: '<svg viewBox="0 0 20 13"><rect x="0" y="8.5" width="3.4" height="4.5" rx="1"/><rect x="5.2" y="6" width="3.4" height="7" rx="1"/><rect x="10.4" y="3.2" width="3.4" height="9.8" rx="1" opacity=".35"/><rect x="15.6" y="0" width="3.4" height="13" rx="1" opacity=".35"/></svg>',
    wifi: '<svg viewBox="0 0 18 13"><path d="M9 12.6 6.2 9.4a4 4 0 0 1 5.6 0Z"/><path d="M3.8 6.9a7.4 7.4 0 0 1 10.4 0l-1.6 1.7a5.1 5.1 0 0 0-7.2 0Z"/><path d="M1.4 4.3a10.8 10.8 0 0 1 15.2 0L15 6a8.5 8.5 0 0 0-12 0Z"/></svg>',
    battery: '<svg viewBox="0 0 28 13"><rect x=".6" y=".6" width="23.8" height="11.8" rx="3.8" opacity=".38"/><rect x="2" y="2" width="15" height="9" rx="2.4"/><path d="M25.8 4.4c.9.3 1.5 1.1 1.5 2.1s-.6 1.8-1.5 2.1Z" opacity=".38"/></svg>',
  };

  /* ---------- parties communes ---------- */
  function statusBar(time) {
    const bar = el("div", "ic-status");
    bar.append(el("span", "ic-clock", time));
    const right = el("span", "ic-sys");
    right.append(svg(ICONS.signal, "ic-signal"), svg(ICONS.wifi, "ic-wifi"), svg(ICONS.battery, "ic-battery"));
    bar.append(right);
    return bar;
  }

  function header(view) {
    const top = el("div", "ic-head");
    const back = el("span", "ic-btn ic-back");
    back.append(svg(ICONS.back));
    const title = el("p", "ic-title");
    const y = D().year;
    title.append(MONTHS[D().month - 1].replace(/^./, (c) => c.toUpperCase()) + " ");
    title.append(el("span", "ic-year", String(y)));
    const switcher = el("span", "ic-btn ic-switch");
    switcher.append(svg(view === "day" ? ICONS.viewDay : view === "list" ? ICONS.viewList : ICONS.viewStack));
    top.append(back, title, switcher);
    return top;
  }

  function letters() {
    const row = el("div", "ic-letters");
    DAY_LETTERS.forEach((l, i) => row.append(el("span", i > 4 ? "is-off" : "", l)));
    return row;
  }

  function dock(today) {
    const bar = el("div", "ic-dock");
    const date = el("span", "ic-glass ic-today");
    date.append(el("small", "", WEEKDAYS[dow(today)].slice(0, 3).toUpperCase()), el("b", "", String(today.getDate())));
    const tabs = el("span", "ic-glass ic-tabs");
    tabs.append(svg(ICONS.calendar), svg(ICONS.inbox), svg(ICONS.search));
    const add = el("span", "ic-glass ic-add");
    add.append(svg(ICONS.plus));
    bar.append(date, tabs, add);
    return bar;
  }

  /* ---------- vue Jour ---------- */
  function dayView(root, o) {
    const start = parse(o.start);
    const days = Array.from({ length: o.days }, (_, i) => addDays(start, i));
    const colW = (402 - 62.5) / o.days;
    root.style.setProperty("--days", String(o.days));

    // semaine en haut : le jour même dans un rond rouge, les jours affichés dans une pilule
    const head = el("div", "ic-top");
    head.append(header("day"), letters());
    const week = el("div", "ic-week");
    const monday = addDays(start, -dow(start));
    const first = dow(start), last = first + o.days - 1;
    const pill = el("span", "ic-range");
    pt(pill, "--a", first * COL_PT + COL_PT / 2 - 18.2);
    pt(pill, "--b", last * COL_PT + COL_PT / 2 + 22.6);
    week.append(pill);
    for (let i = 0; i < 7; i++) {
      const d = addDays(monday, i);
      const n = el("span", "ic-num", String(d.getDate()));
      if (i > 4) n.classList.add("is-off");
      if (iso(d) === o.today) n.classList.add("is-today");
      week.append(n);
    }
    head.append(week);

    const dates = el("div", "ic-dates");
    dates.append(el("span", "ic-wk", `S${isoWeek(start)}`));
    days.forEach((d) => {
      const s = el("span", iso(d) === o.today ? "is-today" : "",
        `${WEEKDAYS[dow(d)]} - ${d.getDate()} ${MONTHS_SHORT[d.getMonth()]}`);
      dates.append(s);
    });
    head.append(dates);

    // grille des heures : la vue commence à o.from (en heures)
    const grid = el("div", "ic-grid");
    const y = (m) => (m / 60 - o.from) * HOUR_PT;
    const nowM = min(o.now);
    for (let h = Math.floor(o.from); h <= 24; h++) {
      const line = el("div", "ic-hour");
      pt(line, "--y", y(h * 60));
      const near = Math.abs(h * 60 - nowM) < 15;
      line.append(el("span", near ? "is-hidden" : "", `${String(h).padStart(2, "0")}:00`));
      grid.append(line);
    }
    days.forEach((d, i) => {
      const col = el("div", "ic-col");
      pt(col, "--x", 62.5 + i * colW);
      pt(col, "--w", colW);
      for (const e of lessons(iso(d), o.prefs)) {
        const ev = el("div", "ic-ev");
        if (e.canceled) ev.classList.add("is-canceled");
        const top = y(min(e.start)) + 2, bottom = y(min(e.end)) - 1.5;
        pt(ev, "--y", top);
        pt(ev, "--h", bottom - top);
        const t = el("p", "ic-ev-t", e.title.replace(/-/g, "‑"));
        ev.append(t);
        if (e.room) {
          const loc = el("p", "ic-ev-m ic-ev-loc");
          loc.append(svg(ICONS.pin), el("span", "", e.room));
          ev.append(loc);
        }
        const time = el("p", "ic-ev-m ic-ev-time");
        time.append(svg(ICONS.clock), el("span", "", `${e.start}\u2009–\u2009${e.end}`));
        ev.append(time);
        col.append(ev);
      }
      // l'heure actuelle : franche aujourd'hui, à peine visible les autres jours
      if (iso(d) === o.today || o.days > 1) {
        const now = el("div", iso(d) === o.today ? "ic-now is-today" : "ic-now");
        pt(now, "--y", y(nowM));
        col.append(now);
      }
      grid.append(col);
    });
    if (days.some((d) => iso(d) === o.today)) {
      const tag = el("span", "ic-now-tag", o.now);
      pt(tag, "--y", y(nowM));
      grid.append(tag);
    }
    root.append(grid, head);
  }

  // place le texte des cours comme iOS : titre (sur plusieurs lignes s'il a des
  // espaces), puis le lieu, puis les horaires, tant qu'il reste de la place
  function fitEvents(root) {
    for (const ev of root.querySelectorAll(".ic-ev")) {
      const t = ev.querySelector(".ic-ev-t");
      const metas = [...ev.querySelectorAll(".ic-ev-m")];
      const lh = parseFloat(getComputedStyle(t).lineHeight);
      if (!lh) continue;
      const pad = parseFloat(getComputedStyle(ev).paddingTop);
      const avail = Math.max(1, Math.floor((ev.clientHeight - pad + lh * 0.25) / lh));
      t.classList.remove("is-one");
      t.style.setProperty("--tl", "9");
      const wide = t.scrollWidth > t.clientWidth + 1;
      const natural = wide ? 1 : Math.max(1, Math.round(t.scrollHeight / lh));
      t.classList.toggle("is-one", wide || avail === 1);
      const tl = Math.min(natural, avail);
      t.style.setProperty("--tl", String(tl));
      let rest = avail - tl;
      for (const m of metas) {
        m.hidden = rest < 1;
        if (!m.hidden) rest--;
      }
    }
  }

  /* ---------- vue Mois, avec étiquettes ---------- */
  function monthRows() {
    const first = new Date(D().year, D().month - 1, 1);
    const last = new Date(D().year, D().month, 0);
    const rows = [];
    for (let d = addDays(first, -dow(first)); d <= last; d = addDays(d, 7)) {
      rows.push(Array.from({ length: 7 }, (_, i) => addDays(d, i)).map((x) => (x.getMonth() === first.getMonth() ? x : null)));
    }
    return rows;
  }

  function weekLine(row, top, isCurrent) {
    const firstCol = row.findIndex(Boolean);
    const lastCol = 6 - [...row].reverse().findIndex(Boolean);
    const from = firstCol > 0 ? firstCol * COL_PT : 19.7;
    const line = el("div", "ic-line");
    pt(line, "--y", top);
    pt(line, "--a", from);
    pt(line, "--b", lastCol === 6 ? 402 : (lastCol + 1) * COL_PT);
    const wk = el("span", isCurrent ? "ic-wkn is-current" : "ic-wkn", String(isoWeek(row[firstCol])));
    pt(wk, "--x", from - 3.5);
    line.append(wk);
    return line;
  }

  function monthView(root, o) {
    const head = el("div", "ic-top is-glass");
    head.append(header("month"), letters());
    const body = el("div", "ic-month");
    const name = el("p", "ic-mname", MONTHS[D().month - 1].replace(/^./, (c) => c.toUpperCase()));
    pt(name, "--x", (monthRows()[0].findIndex(Boolean)) * COL_PT - 18.1);
    body.append(name);
    const ROW = 138.1, TOP = 178.7;
    const todayWeek = isoWeek(parse(o.today));
    monthRows().forEach((row, r) => {
      const top = TOP + r * ROW;
      const firstDay = row.find(Boolean);
      body.append(weekLine(row, top, isoWeek(firstDay) === todayWeek));
      row.forEach((d, c) => {
        if (!d) return;
        const cell = el("div", "ic-cell");
        pt(cell, "--x", c * COL_PT);
        pt(cell, "--y", top);
        const n = el("span", "ic-mnum", String(d.getDate()));
        if (c > 4) n.classList.add("is-off");
        if (iso(d) === o.today) n.classList.add("is-today");
        cell.append(n);
        const evs = lessons(iso(d), o.prefs);
        const shown = evs.length > 4 ? evs.slice(0, 3) : evs;
        shown.forEach((e, i) => {
          const tag = el("span", "ic-tag");
          pt(tag, "--i", i);
          // jour presque vide : le premier cours s'étale (titre entier + heure)
          if (evs.length <= 2 && i === 0) {
            tag.classList.add("is-full");
            tag.append(el("b", "", e.title.replace(/-/g, "​-")), el("small", "", e.start));
          } else {
            tag.append(el("b", "", e.title));
          }
          cell.append(tag);
        });
        if (evs.length > 4) cell.append(el("span", "ic-more", `+${evs.length - 3}`));
        body.append(cell);
      });
    });
    root.append(body, head);
  }

  /* ---------- vue Mois compacte + liste du jour choisi ---------- */
  function listView(root, o) {
    const head = el("div", "ic-top");
    head.append(header("list"), letters());
    const body = el("div", "ic-month is-compact");
    const ROW = 50.95, TOP = 133.7;
    const todayWeek = isoWeek(parse(o.today));
    const rows = monthRows();
    rows.forEach((row, r) => {
      const top = TOP + r * ROW;
      if (r > 0) body.append(weekLine(row, top, isoWeek(row.find(Boolean)) === todayWeek));
      row.forEach((d, c) => {
        if (!d) return;
        const cell = el("div", "ic-cell");
        pt(cell, "--x", c * COL_PT);
        pt(cell, "--y", top);
        const n = el("span", "ic-mnum", String(d.getDate()));
        if (c > 4) n.classList.add("is-off");
        if (iso(d) === o.today) n.classList.add("is-today");
        if (iso(d) === o.selected) n.classList.add("is-selected");
        cell.append(n);
        const count = lessons(iso(d), o.prefs).length;
        if (count) {
          const bar = el("span", "ic-load");
          pt(bar, "--n", count);
          cell.append(bar);
        }
        body.append(cell);
      });
    });
    const end = el("div", "ic-line is-end");
    pt(end, "--y", TOP + rows.length * ROW);
    body.append(end);

    const list = el("ul", "ic-list");
    pt(list, "--y", TOP + rows.length * ROW + 1);
    const sel = o.selected;
    const nowM = min(o.now);
    for (const e of lessons(sel, o.prefs)) {
      const li = el("li");
      if (sel < o.today || (sel === o.today && min(e.end) <= nowM)) li.classList.add("is-past");
      const text = el("div", "ic-li-text");
      text.append(el("b", "", e.title));
      if (e.room) {
        const loc = el("span", "ic-li-loc");
        loc.append(svg(ICONS.pin), el("span", "", e.room));
        text.append(loc);
      }
      const when = el("div", "ic-li-time");
      when.append(el("span", "", e.start), el("span", "", e.end));
      li.append(text, when);
      list.append(li);
    }
    body.append(list);
    root.append(body, head);
  }

  /* ---------- l'élément ---------- */
  class IosCalendar extends HTMLElement {
    static get observedAttributes() { return ["view", "theme", "prefs", "start", "days", "selected", "now"]; }

    connectedCallback() { this.render(); }
    attributeChangedCallback() { if (this.isConnected && this.done) this.render(); }

    options() {
      const a = (n, d) => this.getAttribute(n) || d;
      const prefs = D().views[a("prefs", "defaut")] || D().views.defaut;
      return {
        view: a("view", "day"),
        theme: a("theme", "light") === "dark" ? "dark" : "light",
        prefs,
        today: D().today,
        start: a("start", D().today),
        days: Math.min(7, Math.max(1, Number(a("days", "2")) || 2)),
        selected: a("selected", D().today),
        now: a("now", "12:30"),
        from: Number(a("from", "6.022")),
      };
    }

    label(o) {
      const fmt = (s) => { const d = parse(s); return `${WEEKDAYS[dow(d)].replace(".", "")} ${d.getDate()} ${MONTHS[d.getMonth()]}`; };
      const list = (s) => lessons(s, o.prefs).map((e) => `${e.title} de ${e.start} à ${e.end}`).join(", ");
      if (o.view === "month") return `App Calendrier d'iPhone, vue Mois de ${MONTHS[D().month - 1]} ${D().year} : les cours s'affichent en étiquettes dans chaque jour.`;
      if (o.view === "list") return `App Calendrier d'iPhone, vue Mois avec la liste du ${fmt(o.selected)} : ${list(o.selected)}.`;
      const days = Array.from({ length: o.days }, (_, i) => iso(addDays(parse(o.start), i)));
      return `App Calendrier d'iPhone, vue Jour. ${days.map((d) => `${fmt(d)} : ${list(d) || "aucun cours"}`).join(". ")}.`;
    }

    render() {
      if (!D()) return;
      const o = this.options();
      this.done = true;
      this.classList.add("ios", "ic", `is-${o.theme}`, `ic-${o.view}`);
      this.classList.remove(...["is-light", "is-dark", "ic-day", "ic-month", "ic-list"]
        .filter((c) => c !== `is-${o.theme}` && c !== `ic-${o.view}`));
      this.setAttribute("role", "img");
      this.setAttribute("aria-label", this.label(o));
      const root = el("div", "ic-root");
      root.setAttribute("aria-hidden", "true");
      if (o.view === "month") monthView(root, o);
      else if (o.view === "list") listView(root, o);
      else dayView(root, o);
      root.append(statusBar(o.now), dock(parse(o.today)));
      this.replaceChildren(root);
      if (o.view === "day") {
        const fit = () => fitEvents(root);
        requestAnimationFrame(fit);
        document.fonts?.ready.then(fit);
        if (!this.ro) {
          let w = 0;
          this.ro = new ResizeObserver(([entry]) => {
            const nw = Math.round(entry.contentRect.width);
            if (nw && nw !== w) { w = nw; fitEvents(this); }
          });
          this.ro.observe(this);
        }
      }
    }
  }

  customElements.define("ios-calendar", IosCalendar);
})();
