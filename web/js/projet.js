/* Page « Le projet » : apparition en pixels des blocs marqués data-px,
   et deux passages pilotés par le défilement :

   - l'intro : au chargement, seule la phrase est visible. En descendant
     (« scroll to expand »), elle monte, l'iPhone grandit et les cours du
     mardi 15 décembre arrivent un par un dans l'app Calendrier ;
   - les vues : la page défile de gauche à droite, une vue à la fois.

   Les deux passages sont des sections hautes dont le contenu reste collé à
   l'écran (position: sticky) ; on lit leur avancement (0 → 1) au défilement.
   Si le système demande moins d'animations, tout est affiché d'un coup et la
   page défile normalement. La CSP interdit style="…" : tout passe par setProperty. */

PixelReveal.watch(document.querySelectorAll("[data-px]"));

const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
const clamp01 = (v) => Math.min(1, Math.max(0, v));

// avancement d'une section collante : 0 quand elle arrive en haut, 1 quand elle part
function progress(section) {
  const r = section.getBoundingClientRect();
  return clamp01(-r.top / Math.max(1, r.height - innerHeight));
}

/* ---------- Intro : l'iPhone se remplit ---------- */
const intro = (() => {
  const section = document.getElementById("intro");
  const day = document.getElementById("demo-day");
  if (!section || !day) return null;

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
  const events = LESSONS.map(([a, b, subject, room]) => {
    const ev = document.createElement("div");
    ev.className = "demo-ev";
    ev.style.setProperty("top", pct(min(a)));
    ev.style.setProperty("height", `calc(${pct(min(b) - min(a) + FROM)} - 2px)`);
    const t = document.createElement("b");
    t.textContent = `${subject} · ${room}`;
    const s = document.createElement("span");
    s.textContent = `${a.replace(":", " h ")} – ${b.replace(":", " h ")}`.replace(/ h 00/g, " h");
    ev.append(t, s);
    day.append(ev);
    return ev;
  });

  if (still) {
    section.classList.add("is-still");
    section.style.setProperty("--t", "1");
    events.forEach((ev) => ev.classList.add("is-in"));
    return null;
  }

  // hauteur de la phrase (sans sa réduction) : sert à centrer phrase + téléphone
  const title = section.querySelector(".intro-title");
  const stage = section.querySelector(".intro-stage");
  let lastW = 0;

  // 0 → 0,4 : la phrase monte et le téléphone grandit ; 0,45 → 0,9 : les cours arrivent
  return () => {
    if (title && stage && innerWidth !== lastW) {
      lastW = innerWidth;
      stage.style.setProperty("--title-h", `${title.offsetHeight}px`);
    }
    const p = progress(section);
    section.style.setProperty("--t", clamp01(p / 0.4).toFixed(3));
    events.forEach((ev, i) => ev.classList.toggle("is-in", p > 0.45 + i * 0.12));
  };
})();

/* ---------- Vues : défilement de gauche à droite, avec fondu enchaîné ----------
   Comme sur papillon.bzh : la rangée glisse au rythme du défilement, et chaque vue
   s'efface pendant que la suivante apparaît, sur ordi comme sur téléphone. */
const views = (() => {
  const section = document.getElementById("vues");
  if (!section) return null;
  const items = [...section.querySelectorAll(".view")];
  const n = items.length;
  section.style.setProperty("--n", String(n));
  // Le glissement suit le doigt (rien ne bouge tout seul) : on le garde même
  // avec « Réduire les animations », et à toutes les largeurs.
  if (n < 2) { section.classList.add("is-still"); return null; }

  return () => {
    const x = progress(section) * (n - 1);
    section.style.setProperty("--x", x.toFixed(4));
    items.forEach((v, i) => v.style.setProperty("opacity", clamp01(1 - Math.abs(x - i)).toFixed(3)));
  };
})();

const steps = [intro, views].filter(Boolean);
if (steps.length) {
  let queued = false;
  const run = () => { queued = false; steps.forEach((f) => f()); };
  addEventListener("scroll", () => { if (!queued) { queued = true; requestAnimationFrame(run); } }, { passive: true });
  addEventListener("resize", run);
  run();
}
