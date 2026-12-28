/* =========================================================
   Couche de données — Cloche
   ---------------------------------------------------------
   Toutes les données viennent du serveur Python (API /api/...).
   Le rendu (app.js) n'appelle que les fonctions ci-dessous.
   ========================================================= */

const APP_CONFIG = {
  name: "Cloche",
  version: "v0.4.0",
  // Page explicative du projet : web/projet.html, publiée sur todomika.fr
  // par deploy/export-projet.py.
  aboutUrl: "https://todomika.fr/projects/cloche/",   // page de présentation sur OVH
  // Site principal.
  mainSiteUrl: "https://todomika.fr",
  githubUrl: "https://github.com/Lucoop/Pronote-Calendar-Sync",
  storageKey: "cloche:settings",
};

/* La fréquence de rafraîchissement d'un abonnement .ics est décidée
   par Apple (iOS), pas par le site : aucun réglage de synchronisation
   n'est donc proposé. Le fuseau horaire ne sert qu'à l'affichage. */
const DEFAULT_SETTINGS = {
  timezone: "Europe/Paris",
};

/* ---------- Appels au serveur ---------- */

class ApiError extends Error {
  constructor(status, message, data) {
    super(message || "Le serveur ne répond pas. Réessaie dans un instant.");
    this.status = status;
    this.data = data || {};
  }
}

async function api(path, body) {
  let res;
  try {
    res = await fetch(path, body === undefined
      ? { credentials: "same-origin" }
      : { method: "POST", credentials: "same-origin", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  } catch {
    throw new ApiError(0);
  }
  let data = null;
  try { data = await res.json(); } catch { /* réponse vide */ }
  if (!res.ok) throw new ApiError(res.status, data && data.error, data);
  return data;
}

/** Idée (« idee ») ou bug (« bug »), sans connexion. */
function sendFeedback(kind, message, contact) {
  return api("/api/feedback", { kind, message, contact });
}

/* Les logs sont lus une fois par affichage de page (voir refreshData). */
let logsPromise = null;

function refreshData() {
  logsPromise = null;
}

/** Historique complet (30 jours), du plus récent au plus ancien. */
async function getActivityLogs() {
  if (!logsPromise) logsPromise = api("/api/logs").catch((e) => { logsPromise = null; throw e; });
  return logsPromise;
}

/** Dernière tentative de synchronisation (réussie ou échouée), ou null. */
async function getLastSync() {
  const logs = await getActivityLogs();
  const last = logs.find((l) => l.type === "sync_success" || l.type === "sync_error");
  if (!last) return null;
  return { at: last.at, ok: last.type === "sync_success", detail: last.detail || "" };
}

/** Dernière différence de cours détectée entre deux récupérations, ou null. */
async function getLastCourseChange() {
  const logs = await getActivityLogs();
  const last = logs.find((l) => l.type === "course_change");
  if (!last) return null;
  return { detectedAt: last.at, ...last.change };
}

/* ---------- Compte ---------- */

/** Utilisateur connecté, ou null s'il faut se connecter. */
async function getCurrentUser() {
  return api("/api/me");
}

/** Informations publiques (mode démo, version). */
async function getServerInfo() {
  return api("/api/info");
}

/** Connexion avec le QR code Pronote : { pin, image } ou { pin, qrText }. */
async function login(payload) {
  return api("/api/login", payload);
}

/** Adresse Pronote normalisée + ENT probable(s) du lycée ("" = pas d'ENT). */
async function detectEnt(url) {
  return api("/api/ent/detect", { url });
}

async function logout() {
  return api("/api/logout", {});
}

/** Nouveau lien iCal : l'ancien cesse de fonctionner. */
async function rotateIcal() {
  return api("/api/ical/rotate", {});
}

/** Cours enregistrés (mois en cours), pour l'aperçu du calendrier. */
async function getLessons() {
  return api("/api/lessons");
}

/** Réglages d'affichage du calendrier (enregistrés sur le serveur, utilisés pour le lien iCal). */
async function savePrefs(prefs) {
  return api("/api/prefs", { prefs });
}

async function deleteAccount() {
  return api("/api/account/delete", {});
}

/* ---------- Paramètres d'affichage (stockés dans le navigateur) ---------- */

function getSettings() {
  try {
    const raw = localStorage.getItem(APP_CONFIG.storageKey);
    const stored = raw ? JSON.parse(raw) : {};
    const out = { ...DEFAULT_SETTINGS };
    for (const k of Object.keys(DEFAULT_SETTINGS)) if (k in stored) out[k] = stored[k];
    return out;
  } catch {
    return { ...DEFAULT_SETTINGS };
  }
}

async function saveSettings(settings) {
  const clean = { ...DEFAULT_SETTINGS, ...settings };
  localStorage.setItem(APP_CONFIG.storageKey, JSON.stringify(clean));
  return clean;
}
