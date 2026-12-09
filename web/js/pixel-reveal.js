/* =========================================================
   PixelReveal — apparition des éléments en pixels lumineux
   ---------------------------------------------------------
   Each watched element is built from a grid of small glowing white
   squares (with gaps) that switch on in place in a noisy, dithered
   order, then switch off again to reveal the real element.

   - An element plays the reveal the first time it scrolls into view,
     then stays visible.
   - Direction follows the scroll: scrolling down builds top -> bottom,
     scrolling up builds bottom -> top.
   - Hitting the very top or bottom of the page resets every element
     that is off screen at that moment, so they reveal again next time.

   Progress per element runs 0 -> 2:
     0..1  squares switch ON until the shape is a solid grid of light
     1..2  squares switch OFF, revealing the element underneath

   Note: this deliberately ignores the OS "reduce motion" setting,
   because the pixel reveal was explicitly requested.

   API:  PixelReveal.watch(elements)   PixelReveal.clear()
   ========================================================= */

const PixelReveal = (() => {
  const CELL = 8;              // grid pitch (CSS px)
  const SQ = 6;                // square size -> 2px gap between squares
  const GLOW = 6;              // glow radius around each square
  const P_MAX = 2;
  const BUILD_TIME = 1;        // seconds for one reveal
  const DRIFT = 0.1;           // progress window where a square steps into place
  const DRIFT_STEPS = 1;       // how many grid cells it steps
  const ORDER = 0.55;          // 1 = strict sweep, 0 = pure random noise
  const STAGGER = 0.12;        // progress delay between elements revealed together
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
    s.shadowColor = "rgba(255,255,255,0.9)";
    s.shadowBlur = GLOW;
    s.fillStyle = "#fff";
    s.fillRect(GLOW, GLOW, SQ, SQ);
    s.shadowBlur = 0;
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
      const lead = card.dir > 0 ? rowFrac : 1 - rowFrac;
      for (let c = 0; c < cols; c++) {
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

    for (let i = 0; i < n; i++) {
      let alpha = 1, dy = 0;
      if (p < 1) {
        const k = a[i] - p;               // > 0 means not lit yet
        if (k > DRIFT) continue;
        if (k > 0) {
          const f = k / DRIFT;
          dy = -dir * Math.round(f * DRIFT_STEPS) * CELL;
          alpha = 1 - f;
          if (Math.random() < 0.15) continue;   // flicker
        }
      } else if (p - 1 > b[i]) {
        continue;
      }
      ctx.globalAlpha = alpha;
      ctx.drawImage(sprite, ox + x[i], oy + y[i] + dy, SPRITE, SPRITE);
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
      if (card.p >= 1) card.el.classList.remove(HIDDEN);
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

  /* ---------- Scroll direction & edge reset ---------- */
  let scrollDir = 1, lastY = scrollY, atEdge = false;

  function onScroll() {
    const y = scrollY;
    if (y > lastY) scrollDir = 1;
    else if (y < lastY) scrollDir = -1;
    lastY = y;

    const max = document.documentElement.scrollHeight - innerHeight;
    const edge = max > 0 && (y <= 0 || y >= max - 1);
    if (edge && !atEdge) resetOffscreen();
    atEdge = edge;
  }
  addEventListener("scroll", onScroll, { passive: true });

  function resetOffscreen() {
    for (const card of cards) {
      if (!card.started) continue;
      const r = card.el.getBoundingClientRect();
      if (r.bottom > 0 && r.top < innerHeight) continue;   // on screen: keep
      card.started = false;
      card.p = 0;
      card.el.classList.add(HIDDEN);
      io.observe(card.el);
    }
  }

  /* ---------- Trigger ---------- */
  const io = new IntersectionObserver(
    (entries) => {
      const hits = entries
        .filter((e) => e.isIntersecting && e.intersectionRatio >= 0.25)
        .sort((m, n) => (m.boundingClientRect.top - n.boundingClientRect.top) * scrollDir);
      hits.forEach((e, k) => {
        const card = cards.find((c) => c.el === e.target);
        if (!card) return;
        card.dir = scrollDir;
        card.started = true;
        card.p = -k * STAGGER;
        card.w = 0;                       // rebuild grid for this direction
        io.unobserve(card.el);
      });
      if (hits.length) kick();
    },
    { rootMargin: "-4% 0px -4% 0px", threshold: [0, 0.25] }
  );

  function watch(elements) {
    for (const el of elements) {
      el.classList.add(HIDDEN);
      cards.push({ el, started: false, dir: 1, p: 0, w: 0, h: 0, n: 0 });
      io.observe(el);
    }
  }

  /** Forget every element (call before replacing a view). */
  function clear() {
    io.disconnect();
    cards = [];
    scrollDir = 1;
    lastY = scrollY;
    atEdge = false;
    ctx.clearRect(0, 0, W, H);
  }

  resize();
  return { watch, clear };
})();
