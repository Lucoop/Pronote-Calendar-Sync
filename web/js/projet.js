/* Page « Le projet » : apparition en pixels des blocs marqués data-px,
   et démo de l'accueil : un iPhone dont le calendrier se remplit quand on relie Pronote.

   La démo se lance d'elle-même quand le téléphone est bien visible (une seule fois),
   et l'interrupteur permet de la rejouer. En défilant, le téléphone grandit un peu
   (« scroll to expand »). La CSP interdit style="…" : tout passe par setProperty. */

PixelReveal.watch(document.querySelectorAll("[data-px]"));

(() => {
  const demo = document.getElementById("demo");
  const day = document.getElementById("demo-day");
  const sw = document.getElementById("demo-switch");
  const note = document.getElementById("demo-note");
  if (!demo || !day || !sw) return;
  const still = matchMedia("(prefers-reduced-motion: reduce)");

  // mardi 15 décembre, tel qu'il est arrivé dans le calendrier (capture « Épuré »)
  const FROM = 9 * 60, TO = 18 * 60;
  const LESSONS = [
    ["10:05", "12:00", "Philosophie", "H06"],
    ["14:00", "15:55", "Mathématiques", "K98"],
    ["16:05", "17:00", "Histoire-géographie", "G48"],
    ["17:05", "18:00", "Ens. moral & civique", "G48"],
  ];
  const min = (t) => { const [h, m] = t.split(":").map(Number); return h * 60 + m; };
  const pct = (m) => `${((m - FROM) / (TO - FROM)) * 100}%`;

  for (let h = FROM; h <= TO; h += 60) {
    const line = document.createElement("div");
    line.className = "demo-hour";
    line.style.setProperty("top", pct(h));
    line.dataset.h = h === 12 * 60 ? "Midi" : `${h / 60} h`;
    day.append(line);
  }
  const events = LESSONS.map(([a, b, subject, room], i) => {
    const ev = document.createElement("div");
    ev.className = "demo-ev";
    ev.style.setProperty("top", pct(min(a)));
    ev.style.setProperty("height", `calc(${pct(min(b) - min(a) + FROM)} - 2px)`);
    ev.style.setProperty("--i", i);
    const t = document.createElement("b");
    t.textContent = `${subject} · ${room}`;
    const s = document.createElement("span");
    s.textContent = `${a.replace(":", " h ")} – ${b.replace(":", " h ")}`.replace(/ h 00/g, " h");
    ev.append(t, s);
    day.append(ev);
    return ev;
  });

  let touched = false;
  function set(on) {
    sw.setAttribute("aria-checked", String(on));
    demo.classList.toggle("is-on", on);
    note.textContent = on ? "Tes cours arrivent, et se corrigent tout seuls." : "Ton calendrier, avant Cloche.";
    if (still.matches) return;
    events.forEach((ev, i) => ev.animate(
      on ? [{ opacity: 0, transform: "translateY(10px) scale(0.96)" }, { opacity: 1, transform: "none" }]
         : [{ opacity: 1 }, { opacity: 0 }],
      { duration: on ? 420 : 180, delay: on ? 220 + i * 140 : 0, easing: "cubic-bezier(0.3, 0, 0, 1)", fill: "backwards" }));
  }
  sw.addEventListener("click", () => { touched = true; set(sw.getAttribute("aria-checked") !== "true"); });

  // se lance tout seul la première fois que le téléphone est bien en vue
  new IntersectionObserver((entries, io) => {
    if (entries.some((e) => e.isIntersecting)) {
      io.disconnect();
      if (!touched) setTimeout(() => { if (!touched) set(true); }, 600);
    }
  }, { threshold: 0.6 }).observe(demo.querySelector(".demo-phone"));

  // scroll to expand : le téléphone grandit tant qu'il monte vers le milieu de l'écran
  if (still.matches) return;
  const phone = demo.querySelector(".demo-phone");
  let queued = false;
  function grow() {
    queued = false;
    const r = demo.getBoundingClientRect();
    const p = Math.min(1, Math.max(0, (innerHeight - r.top) / (innerHeight * 0.9)));
    phone.style.setProperty("--grow", p.toFixed(3));
  }
  addEventListener("scroll", () => { if (!queued) { queued = true; requestAnimationFrame(grow); } }, { passive: true });
  addEventListener("resize", grow);
  grow();
})();
