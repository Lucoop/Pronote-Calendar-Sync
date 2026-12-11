/* Fond animé de SyncP : PixelBlast (React Bits, porté sans React dans pixel-blast.js).
   Chaque projet du site a son propre fond ; celui-ci est celui de SyncP,
   sur toutes ses pages (application et page « Le projet »).
   La page doit contenir <div class="bg-blast" id="bg-blast" aria-hidden="true"></div>.
   L'animation se met en pause toute seule quand l'onglet est caché. */
(() => {
  const host = document.getElementById("bg-blast");
  if (!host || typeof PixelBlast === "undefined") return;
  PixelBlast.mount(host, {
    variant: "square",
    pixelSize: 3,
    color: "#A5A4FF",          // lavande du site
    patternScale: 2,
    patternDensity: 0.9,
    softness: 0.6,
    glow: 0.3,
    twinkle: 0.2,
    drift: 0.15,
    speed: 0.4,
    hoverEffect: "reveal",
    enableRipples: true,
    edgeFade: 0.3,
  });
  host.classList.add("is-on");
})();
