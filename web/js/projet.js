/* Page « Le projet » : apparition en pixels des blocs marqués data-px, deux
   passages collés à l'écran (pinning) et un écran verrouillé qui suit un curseur.

   - l'intro : au chargement, seule la phrase est visible. Un geste de défilement
     et l'iPhone grandit (« scroll to expand ») ; la vue se bloque, et les cours
     du lundi 14 et du mardi 15 décembre arrivent un par un ;
   - les vues : un geste = une vue, qui glisse de gauche à droite et se bloque.

   Le blocage est du scroll snapping en CSS (html.snap, voir styles.css) : le
   navigateur s'arrête sur chaque point, au doigt comme à la molette. On lit
   l'avancement de chaque passage (0 → 1) au défilement.
   Ce qui bouge suit le défilement (rien ne bouge tout seul) : tout reste actif
   même si le système demande moins d'animations (Windows avec les effets
   d'animation coupés, iPhone avec « Réduire les animations ») ; seules les
   petites animations automatiques (arrivée des cours, flèche, notification)
   sont alors coupées, dans styles.css. La CSP interdit style="…" : tout passe
   par setProperty. */

PixelReveal.watch(document.querySelectorAll("[data-px]"));

const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
const clamp01 = (v) => Math.min(1, Math.max(0, v));
document.documentElement.classList.add("snap");

// avancement d'une section collante : 0 quand elle arrive en haut, 1 quand elle part
function progress(section) {
  const r = section.getBoundingClientRect();
  return clamp01(-r.top / Math.max(1, r.height - innerHeight));
}

const min = (t) => { const [h, m] = t.split(":").map(Number); return h * 60 + m; };

/* ---------- Intro : l'iPhone se remplit ---------- */
const intro = (() => {
  const section = document.getElementById("intro");
  const day = document.getElementById("demo-day");
  if (!section || !day) return null;

  // lundi 14 (colonne 0) et mardi 15 (colonne 1), tels qu'ils sont arrivés dans le calendrier
  const FROM = 10 * 60, TO = 18 * 60;
  const LESSONS = [
    [0, "10:05", "11:00", "Sciences vie & terre"],
    [0, "11:05", "12:00", "Physique-chimie"],
    [0, "14:30", "15:55", "Numérique sc. inform.", "G38"],
    [0, "17:05", "18:00", "Accomp. choix orient."],
    [1, "10:05", "12:00", "Philosophie", "H06"],
    [1, "14:00", "15:55", "Mathématiques", "K98"],
    [1, "16:05", "17:00", "Histoire-géographie", "G48"],
    [1, "17:05", "18:00", "Ens. moral & civique", "G48"],
  ];
  const pct = (m) => `${((m - FROM) / (TO - FROM)) * 100}%`;
  const hour = (t) => t.replace(":", " h ").replace(/ h 00$/, " h");

  for (let h = FROM; h <= TO; h += 60) {
    const line = document.createElement("div");
    line.className = "demo-hour";
    line.style.setProperty("top", pct(h));
    line.dataset.h = h === 12 * 60 ? "Midi" : `${h / 60} h`;
    day.append(line);
  }
  // ordre d'arrivée : de la première heure à la dernière, lundi puis mardi
  const order = [...LESSONS].sort((a, b) => min(a[1]) - min(b[1]) || a[0] - b[0]);
  const events = LESSONS.map((lesson) => {
    const [col, a, b, subject, room] = lesson;
    const ev = document.createElement("div");
    ev.className = "demo-ev";
    ev.style.setProperty("left", col ? "50%" : "0%");
    ev.style.setProperty("top", pct(min(a)));
    ev.style.setProperty("height", `calc(${pct(min(b) - min(a) + FROM)} - 2px)`);
    ev.style.setProperty("--d", `${order.indexOf(lesson) * 110}ms`);
    const t = document.createElement("b");
    t.textContent = room ? `${subject} · ${room}` : subject;
    const s = document.createElement("span");
    s.textContent = `${hour(a)} – ${hour(b)}`;
    ev.append(t, s);
    day.append(ev);
    return ev;
  });

  // la flèche amène sur l'iPhone (la vue suivante de l'intro)
  section.querySelector(".intro-hint")?.addEventListener("click", (e) => {
    e.preventDefault();
    scrollTo({ top: section.offsetTop + innerHeight, behavior: "smooth" });
  });

  // hauteur de la phrase (sans sa réduction) : sert à centrer phrase + téléphone
  const title = section.querySelector(".intro-title");
  const stage = section.querySelector(".intro-stage");
  let lastW = 0;

  // la phrase monte et l'iPhone grandit avec le défilement ; une fois l'iPhone
  // bloqué en place, les cours arrivent l'un après l'autre (animation dans le temps)
  return () => {
    if (title && stage && innerWidth !== lastW) {
      lastW = innerWidth;
      stage.style.setProperty("--title-h", `${title.offsetHeight}px`);
    }
    const p = progress(section);
    section.style.setProperty("--t", p.toFixed(3));
    const filled = p > 0.92;
    if (filled !== section.classList.contains("is-filled")) {
      section.classList.toggle("is-filled", filled);
      events.forEach((ev) => ev.classList.toggle("is-in", filled));
    }
  };
})();

/* ---------- Vues : une vue à la fois, avec fondu enchaîné ----------
   La rangée glisse au rythme du défilement et chaque vue s'efface pendant que la
   suivante arrive ; le scroll snapping arrête la page sur chaque vue. */
const views = (() => {
  const section = document.getElementById("vues");
  if (!section) return null;
  const items = [...section.querySelectorAll(".view")];
  const n = items.length;
  section.style.setProperty("--n", String(n));
  if (n < 2) { section.classList.add("is-still"); return null; }

  return () => {
    const x = progress(section) * (n - 1);
    section.style.setProperty("--x", x.toFixed(4));
    items.forEach((v, i) => v.style.setProperty("opacity", clamp01(1 - Math.abs(x - i)).toFixed(3)));
  };
})();

/* ---------- Alerte avant le premier cours : la notification suit le curseur ---------- */
(() => {
  const range = document.getElementById("lock-alarm");
  if (!range) return;
  const out = document.getElementById("lock-out");
  const notif = document.getElementById("lock-notif");
  const inText = document.getElementById("lock-in");

  const span = (m) => {
    const h = Math.floor(m / 60), r = m % 60;
    return h ? `${h} h${r ? ` ${r}` : ""}` : `${r} min`;
  };
  const render = (pop) => {
    const m = Number(range.value);
    out.textContent = `${span(m)} avant`;
    inText.textContent = `dans ${span(m)}`;
    if (pop && !still) {
      notif.classList.remove("is-pop");
      void notif.offsetWidth;            // relance l'animation
      notif.classList.add("is-pop");
    }
  };
  range.addEventListener("input", () => render(true));
  render(false);
})();

const steps = [intro, views].filter(Boolean);
if (steps.length) {
  let queued = false;
  const run = () => { queued = false; steps.forEach((f) => f()); };
  addEventListener("scroll", () => { if (!queued) { queued = true; requestAnimationFrame(run); } }, { passive: true });
  addEventListener("resize", run);
  run();
}

/* ---------- Molette : un geste = un arrêt ----------
   Avec le scroll snapping seul, un petit coup de molette (1 à 3 crans) revient
   à l'arrêt de départ : il fallait plusieurs gestes pour en sortir. Ici, dès
   qu'on est sur un arrêt, un geste de molette mène à l'arrêt suivant (ou
   précédent) ; l'élan du pavé tactile qui suit est absorbé. Dans les blocs de
   texte plus hauts que l'écran (.flow), la molette défile librement, et le
   geste qui en sort mène à l'arrêt d'après. Le doigt (iPhone) n'est pas touché. */
(() => {
  const root = document.documentElement;
  let busy = false, quiet = 0, started = 0;

  const top = (el) => el.getBoundingClientRect().top + scrollY;
  function zones() {
    const max = root.scrollHeight - innerHeight;
    const targets = [...document.querySelectorAll(".snap-point")].map(top);
    const free = [];
    document.querySelectorAll(".flow").forEach((f) => {
      const start = top(f) - parseFloat(getComputedStyle(f).scrollMarginTop || 0);
      const end = Math.min(max, top(f) + f.offsetHeight - innerHeight);
      targets.push(start);
      if (end > start + 4) { free.push([start, end]); targets.push(end); }
    });
    targets.push(max);
    return { free, targets: [...new Set(targets.map(Math.round))].filter((t) => t >= 0 && t <= max).sort((a, b) => a - b) };
  }

  function release() {
    if (performance.now() - started > 450) busy = false;
    else quiet = setTimeout(release, 120);
  }

  addEventListener("wheel", (e) => {
    if (e.ctrlKey || !root.classList.contains("snap") || Math.abs(e.deltaY) < Math.abs(e.deltaX)) return;
    if (busy) {                                   // élan du geste précédent
      e.preventDefault();
      clearTimeout(quiet);
      quiet = setTimeout(release, 160);
      return;
    }
    const dir = Math.sign(e.deltaY);
    if (!dir) return;
    const y = scrollY;
    const { free, targets } = zones();
    // dans un bloc de texte haut : défilement libre tant qu'on n'en sort pas
    if (free.some(([s, end]) => dir > 0 ? y >= s - 2 && y < end - 2 : y > s + 2 && y <= end + 2)) return;
    const next = dir > 0 ? targets.find((t) => t > y + 2) : [...targets].reverse().find((t) => t < y - 2);
    if (next === undefined) return;
    e.preventDefault();
    busy = true;
    started = performance.now();
    quiet = setTimeout(release, 160);
    scrollTo({ top: next, behavior: "smooth" });
  }, { passive: false });
})();
