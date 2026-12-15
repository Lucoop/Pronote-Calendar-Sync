/* Page « Le projet » : apparition en pixels des blocs marqués data-px, deux
   passages collés à l'écran (pinning) et un écran verrouillé qui suit un curseur.

   - l'intro : au chargement, seule la phrase est visible. Un geste de défilement
     et l'iPhone grandit (« scroll to expand ») ; la vue se bloque, et les cours
     du lundi 14 et du mardi 15 décembre arrivent un par un dans l'app Calendrier
     (<ios-calendar>, ios-calendar.js) ;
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

const clamp01 = (v) => Math.min(1, Math.max(0, v));
document.documentElement.classList.add("snap");

// avancement d'une section collante : 0 quand elle arrive en haut, 1 quand elle part
function progress(section) {
  const r = section.getBoundingClientRect();
  return clamp01(-r.top / Math.max(1, r.height - innerHeight));
}

/* ---------- Intro : l'iPhone se remplit ---------- */
const intro = (() => {
  const section = document.getElementById("intro");
  const cal = section?.querySelector("ios-calendar");
  if (!section || !cal) return null;

  // cours du lundi 14 et du mardi 15 (dessinés par ios-calendar.js, données dans
  // ios-data.js), qui arrivent de la première heure à la dernière, lundi puis mardi
  const top = (ev) => parseFloat(ev.style.getPropertyValue("--y"));
  const events = [...cal.querySelectorAll(".ic-col")]
    .flatMap((col, c) => [...col.querySelectorAll(".ic-ev")].map((ev) => ({ ev, c })))
    .sort((a, b) => top(a.ev) - top(b.ev) || a.c - b.c)
    .map(({ ev }, i) => { ev.style.setProperty("--d", `${i * 110}ms`); return ev; });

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
  const notif = document.getElementById("lock-notif");      // <ios-notification>

  const span = (m) => {
    const h = Math.floor(m / 60), r = m % 60;
    return h ? `${h} h${r ? ` ${r}` : ""}` : `${r} min`;
  };
  const render = (pop) => {
    const m = Number(range.value);
    out.textContent = `${span(m)} avant`;
    notif.setAttribute("in", `dans ${span(m)}`);
    if (pop) notif.arrive();           // rien si le système demande moins d'animations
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
