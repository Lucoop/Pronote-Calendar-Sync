/* Page de secours quand le serveur Cloche est éteint.

   À la première visite, le navigateur garde hors-ligne.html et ses fichiers. Ensuite,
   si une page du site ne peut pas être chargée (pas de réponse, ou erreur 5xx de
   Cloudflare quand le tunnel est coupé), il affiche cette page à la place.
   Rien d'autre n'est mis en cache : le site vient toujours du serveur.
   Limite : quelqu'un qui n'est jamais venu voit l'erreur de Cloudflare.
   Changer CACHE quand hors-ligne.html ou son apparence change. */
const CACHE = "cloche-secours-1";
const PAGE = "/hors-ligne.html";
const FILES = [PAGE, "/styles.css", "/favicon.svg"];

self.addEventListener("install", (e) => {
  e.waitUntil(caches.open(CACHE)
    .then((c) => c.addAll(FILES.map((f) => new Request(f, { cache: "reload" }))))
    .then(() => self.skipWaiting()));
});

self.addEventListener("activate", (e) => {
  e.waitUntil(caches.keys()
    .then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
    .then(() => self.clients.claim()));
});

const fallback = async (path) => (await caches.open(CACHE)).match(path);

self.addEventListener("fetch", (e) => {
  const url = new URL(e.request.url);
  if (e.request.method !== "GET" || url.origin !== location.origin) return;
  if (e.request.mode === "navigate") {
    e.respondWith(fetch(e.request)
      .then(async (res) => (res.status >= 500 ? (await fallback(PAGE)) || res : res))
      .catch(async () => (await fallback(PAGE)) || Response.error()));
  } else if (FILES.includes(url.pathname) && !url.search) {
    // fichiers de la page de secours (demandés sans ?v=, contrairement au site)
    e.respondWith(fetch(e.request)
      .then(async (res) => (res.ok ? res : (await fallback(url.pathname)) || res))
      .catch(async () => (await fallback(url.pathname)) || Response.error()));
  }
});
