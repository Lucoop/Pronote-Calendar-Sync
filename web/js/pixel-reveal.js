/* =========================================================
   PixelReveal — apparition des éléments en pixels lavande
   ---------------------------------------------------------
   Each watched element is built from a grid of small lavender squares
   (with gaps) that switch on in a noisy order, then switch off again to
   reveal the real element.
   Discreet version: short, no glow, and each element plays only once
   per page view. Direction follows the scroll.

   Progress per element runs 0 -> 2:
     0..1  squares switch ON until the shape is a solid grid of light
     1..2  squares switch OFF, revealing the element underneath

   Note: this deliberately ignores the OS "reduce motion" setting,
   because the pixel reveal was explicitly requested.

   After a menu change, the elements already on screen sweep in the
   direction of the change instead: sideways on mobile, vertically on desktop
   (watch(elements, { menuDir: ±1, axis: "x" | "y" })).

   Cascade (data-px="rise", the log lines): elements shown together start
   40 ms apart and, once revealed, settle by sliding 12 px in the reveal direction (skipped when the
   OS asks for reduced motion, like the rest of the interface motion).

   On a phone (watch(..., { all: true })), every element starts at once
   instead of waiting to be scrolled into view.
   A section title placed just before a watched element stays hidden
   until that element appears.

   API:  PixelReveal.watch(elements, { menuDir, axis, all })   PixelReveal.clear()
   ========================================================= */

const PixelReveal = (() => {
  const CELL = 8;              // grid pitch (CSS px)
  const SQ = 6;                // square size -> 2px gap between squares
  const GLOW = 0;              // no halo: discreet version
  const P_MAX = 2;
  const BUILD_TIME = 0.55;     // seconds for one reveal (short, discreet)
  const DRIFT = 0.1;           // progress window where a square steps into place
  const DRIFT_STEPS = 1;       // how many grid cells it steps
  const ORDER = 0.55;          // 1 = strict sweep, 0 = pure random noise
  const STAGGER = 0.12;        // progress delay between elements revealed together
  const RISE_STAGGER = (0.04 * P_MAX) / BUILD_TIME;   // cascade : 40 ms entre deux lignes
  const RISE = { duration: 300, easing: "cubic-bezier(0.3, 0, 0, 1)" };   // courbe commune
  const HIDDEN = "px-hidden";

  const canvas = document.createElement("canvas");
  canvas.className = "px-canvas";
  canvas.setAttribute("aria-hidden", "true");
  document.body.prepend(canvas);
  const ctx = canvas.getContext("2d");
  let W = 0, H = 0;

  function resize() {
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    W = innerWidth;
    H = innerHeight;
    canvas.width = W * dpr;
    canvas.height = H * dpr;
    canvas.style.width = W + "px";
    canvas.style.height = H + "px";
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    kick();
  }
  addEventListener("resize", resize);

  /* One pre-rendered glowing square, reused for every pixel. */
  const SPRITE = SQ + GLOW * 2;
  const sprite = document.createElement("canvas");
  sprite.width = sprite.height = SPRITE * 2;
  {
    const s = sprite.getContext("2d");
    s.scale(2, 2);
    s.fillStyle = "rgba(165, 164, 255, 0.5)";   /* lavande, sans halo */
    s.fillRect(GLOW, GLOW, SQ, SQ);
  }

  let cards = [];

  /* ---------- Grid ---------- */
  function outsideRoundedCorner(cx, cy, w, h, r) {
    if (r <= 0) return false;
    const dx = cx < r ? r - cx : cx > w - r ? cx - (w - r) : 0;
    const dy = cy < r ? r - cy : cy > h - r ? cy - (h - r) : 0;
    return dx > 0 && dy > 0 && dx * dx + dy * dy > r * r;
  }

  function buildGrid(card, w, h) {
    const radius = parseFloat(getComputedStyle(card.el).borderTopLeftRadius) || 0;
    const cols = Math.max(1, Math.floor(w / CELL));
    const rows = Math.max(1, Math.floor(h / CELL));
    const padX = (w - cols * CELL) / 2 + (CELL - SQ) / 2;
    const padY = (h - rows * CELL) / 2 + (CELL - SQ) / 2;
    const x = [], y = [], a = [], b = [];
    for (let r = 0; r < rows; r++) {
      const rowFrac = r / (rows - 1 || 1);
      for (let c = 0; c < cols; c++) {
        // ordre d'allumage : lignes (de haut en bas, ou l'inverse) ou colonnes (balayage latéral)
        const frac = card.axis === "x" ? c / (cols - 1 || 1) : rowFrac;
        const lead = card.dir > 0 ? frac : 1 - frac;
        const px = padX + c * CELL, py = padY + r * CELL;
        if (outsideRoundedCorner(px + SQ / 2, py + SQ / 2, w, h, radius)) continue;
        x.push(px);
        y.push(py);
        a.push(DRIFT + (1 - DRIFT) * (ORDER * lead + (1 - ORDER) * Math.random()));
        b.push(0.5 * lead + 0.5 * Math.random());
      }
    }
    Object.assign(card, { w, h, n: x.length, x, y, a, b });
  }

  function drawCard(card) {
    const rect = card.el.getBoundingClientRect();
    if (rect.bottom < -200 || rect.top > H + 200) return;
    const w = Math.round(rect.width), h = Math.round(rect.height);
    if (w !== card.w || h !== card.h) buildGrid(card, w, h);

    const { p, n, x, y, a, b, dir } = card;
    const ox = rect.left - GLOW, oy = rect.top - GLOW;

    const sideways = card.axis === "x";
    for (let i = 0; i < n; i++) {
      let alpha = 1, dx = 0, dy = 0;
      if (p < 1) {
        const k = a[i] - p;               // > 0 means not lit yet
        if (k > DRIFT) continue;
        if (k > 0) {
          const f = k / DRIFT;
          const step = -dir * Math.round(f * DRIFT_STEPS) * CELL;
          if (sideways) dx = step; else dy = step;
          alpha = 1 - f;
          if (Math.random() < 0.15) continue;   // flicker
        }
      } else if (p - 1 > b[i]) {
        continue;
      }
      ctx.globalAlpha = alpha;
      ctx.drawImage(sprite, ox + x[i] + dx, oy + y[i] + dy, SPRITE, SPRITE);
    }
  }

  /* ---------- Loop (only runs while something animates) ---------- */
  let running = false, last = 0;

  function kick() {
    if (!running) {
      running = true;
      last = performance.now();
      requestAnimationFrame(frame);
    }
  }

  function frame(now) {
    const dt = Math.min(0.05, (now - last) / 1000);
    last = now;
    ctx.clearRect(0, 0, W, H);

    let active = false;
    for (const card of cards) {
      if (!card.started || card.p >= P_MAX) continue;
      card.p = Math.min(P_MAX, card.p + (P_MAX / BUILD_TIME) * dt);
      if (card.p >= 1 && card.el.classList.contains(HIDDEN)) {
        card.el.classList.remove(HIDDEN);
        card.title?.classList.remove(HIDDEN);
        if (card.el.dataset.px === "rise" && !matchMedia("(prefers-reduced-motion: reduce)").matches) {
          card.el.animate([{ transform: `translate${card.axis === "x" ? "X" : "Y"}(${card.dir * 12}px)`, opacity: 0.4 }, { transform: "none", opacity: 1 }], RISE);
        }
      }
      if (card.p < P_MAX) {
        if (card.p > 0) drawCard(card);
        active = true;
      }
    }

    ctx.globalAlpha = 1;
    if (active) requestAnimationFrame(frame);
    else {
      ctx.clearRect(0, 0, W, H);
      running = false;
    }
  }

  /* ---------- Scroll direction ---------- */
  let scrollDir = 1, lastY = scrollY;

  function onScroll() {
    const y = scrollY;
    if (y > lastY) scrollDir = 1;
    else if (y < lastY) scrollDir = -1;
    lastY = y;
  }
  addEventListener("scroll", onScroll, { passive: true });

  /* ---------- Trigger ---------- */
  const io = new IntersectionObserver(
    (entries) => {
      const hits = entries
        .filter((e) => e.isIntersecting && e.intersectionRatio >= 0.25)
        .sort((m, n) => (m.boundingClientRect.top - n.boundingClientRect.top) * scrollDir);
      hits.forEach((e, k) => {
        const card = cards.find((c) => c.el === e.target);
        if (!card) return;
        if (card.menuDir) { card.axis = card.menuAxis; card.dir = card.menuDir; }
        else { card.axis = "y"; card.dir = scrollDir; }
        card.started = true;
        card.p = -k * (card.el.dataset.px === "rise" ? RISE_STAGGER : STAGGER);
        card.w = 0;                       // rebuild grid for this direction
        io.unobserve(card.el);
      });
      if (hits.length) kick();
    },
    { rootMargin: "-4% 0px -4% 0px", threshold: [0, 0.25] }
  );

  /* menuDir : +1 (vers la droite / le bas) ou -1 après un changement de menu,
     axis : "x" (menu horizontal, mobile) ou "y" (menu vertical, ordi).
     Seuls les éléments déjà à l'écran suivent le menu ; ceux qu'on
     découvre ensuite en faisant défiler suivent le défilement. */
  function watch(elements, { menuDir = 0, axis = "x", all = false } = {}) {
    let k = 0;
    for (const el of elements) {
      el.classList.add(HIDDEN);
      // titre juste avant le bloc, ou titre de la section dont c'est le premier bloc
      const prev = el.previousElementSibling;
      const sec = el.closest("section");
      const head = sec?.querySelector(":scope > .section-title");
      const title = prev?.classList.contains("section-title") ? prev
        : head && sec.querySelector("[data-px]") === el ? head : null;
      title?.classList.add(HIDDEN);
      const onScreen = menuDir && el.getBoundingClientRect().top < innerHeight;
      const card = { el, title, started: false, dir: 1, axis: "y", menuDir: onScreen ? menuDir : 0, menuAxis: axis, p: 0, w: 0, h: 0, n: 0 };
      cards.push(card);
      if (all) {
        // tout de suite, dans l'ordre de la page (les blocs hors écran sont prêts quand on y arrive)
        if (menuDir) { card.axis = axis; card.dir = menuDir; }
        card.started = true;
        card.p = -k++ * (el.dataset.px === "rise" ? RISE_STAGGER : STAGGER);
      } else {
        io.observe(el);
      }
    }
    if (all && k) kick();
  }

  /** Forget every element (call before replacing a view). */
  function clear() {
    io.disconnect();
    cards = [];
    scrollDir = 1;
    lastY = scrollY;
    ctx.clearRect(0, 0, W, H);
  }

  resize();
  return { watch, clear };
})();
