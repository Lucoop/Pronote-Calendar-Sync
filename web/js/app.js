/* =========================================================
   Cloche — rendu des vues & navigation
   Dépend de : data.js (données), pixel-reveal.js (animation),
   calendar-preview.js (aperçu du calendrier)
   ========================================================= */

const VIEWS = {
  accueil: { title: "Accueil", render: renderHome },
  profil: { title: "Profil", render: renderProfile },
  logs: { title: "Logs", render: renderLogs },
  connexion: { title: "Connexion", render: renderLogin },   // hors menu
  avis: { title: "Une idée ? Un bug ?", render: renderFeedback },   // hors menu, sans connexion
};
/* pages visibles sans être connecté */
const PUBLIC_VIEWS = new Set(["connexion", "avis"]);
const DEFAULT_VIEW = "accueil";
/* anciennes adresses encore valides */
const VIEW_ALIASES = { parametres: "profil", journal: "logs" };

const viewEl = document.getElementById("view");

let currentUser = null;            // compte connecté (null = connexion requise)
let serverInfo = { demo: false };

/* ---------- Utilitaires ---------- */

function esc(value) {
  return String(value ?? "").replace(/[&<>"']/g, (c) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  })[c]);
}

function tz() {
  return getSettings().timezone;
}

function formatTime(iso) {
  return new Intl.DateTimeFormat("fr-FR", { hour: "2-digit", minute: "2-digit", timeZone: tz() })
    .format(new Date(iso));
}

function formatDate(iso) {
  return new Intl.DateTimeFormat("fr-FR", {
    weekday: "long", day: "numeric", month: "long", year: "numeric", timeZone: tz(),
  }).format(new Date(iso));
}

function formatDateTime(iso) {
  return new Intl.DateTimeFormat("fr-FR", {
    weekday: "long", day: "numeric", month: "long", hour: "2-digit", minute: "2-digit", timeZone: tz(),
  }).format(new Date(iso));
}

/** Clé AAAA-MM-JJ dans le fuseau choisi (pour regrouper par jour). */
function dayKey(date) {
  return new Intl.DateTimeFormat("en-CA", { timeZone: tz() }).format(date);
}

function dayLabel(iso) {
  const key = dayKey(new Date(iso));
  const today = dayKey(new Date());
  const yesterday = dayKey(new Date(Date.now() - 86400000));
  if (key === today) return "Aujourd'hui";
  if (key === yesterday) return "Hier";
  const label = new Intl.DateTimeFormat("fr-FR", {
    weekday: "long", day: "numeric", month: "long", timeZone: tz(),
  }).format(new Date(iso));
  return label.charAt(0).toUpperCase() + label.slice(1);
}

function capitalize(s) {
  return s.charAt(0).toUpperCase() + s.slice(1);
}

/* Icônes : même grille 24 px, trait 1.75, extrémités arrondies. */
const ICONS = {
  check: '<path d="M5 12.5l4.5 4.5L19 7.5"/>',
  cross: '<path d="M6.5 6.5l11 11M17.5 6.5l-11 11"/>',
  change: '<path d="M4 8h13l-3.5-3.5"/><path d="M20 16H7l3.5 3.5"/>',
  sync: '<path d="M20 12a8 8 0 01-14.3 4.9M4 12a8 8 0 0114.3-4.9"/><path d="M18.5 3v4.2h-4.2M5.5 21v-4.2h4.2"/>',
};

function icon(name, cls = "icon") {
  return `<svg class="${cls}" viewBox="0 0 24 24" aria-hidden="true">${ICONS[name]}</svg>`;
}

const LOG_TYPES = {
  sync_success: { label: "Synchronisation réussie", cls: "is-success", icon: "check" },
  sync_error: { label: "Synchronisation échouée", cls: "is-error", icon: "cross" },
  course_change: { label: "Modification de cours", cls: "is-change", icon: "change" },
};

/* ---------- Accueil ---------- */

/** « Aujourd'hui », « Demain », « Hier » ou « Vendredi 11 décembre ». */
function relDay(iso) {
  const key = dayKey(new Date(iso));
  const day = (offset) => dayKey(new Date(Date.now() + offset * 86400000));
  if (key === day(0)) return "Aujourd'hui";
  if (key === day(1)) return "Demain";
  if (key === day(-1)) return "Hier";
  return capitalize(new Intl.DateTimeFormat("fr-FR", { weekday: "long", day: "numeric", month: "long", timeZone: tz() })
    .format(new Date(iso)));
}

/** « il y a 12 min », « il y a 2 h », sinon rien (la date suffit). */
function ago(iso) {
  const min = Math.round((Date.now() - new Date(iso)) / 60000);
  if (min < 1) return "à l'instant";
  if (min < 60) return `il y a ${min} min`;
  if (min < 24 * 60) return `il y a ${Math.floor(min / 60)} h`;
  return "";
}

/** Quand a eu lieu la dernière synchro, en une phrase. */
function syncWhen(iso) {
  const day = relDay(iso);
  const when = day === "Aujourd'hui" ? `à ${formatTime(iso)}` : `${day.toLowerCase()} à ${formatTime(iso)}`;
  const rel = ago(iso);
  return `Dernière synchronisation ${when}${rel ? `, ${rel}` : ""}`;
}

async function renderHome() {
  const [sync, change] = await Promise.all([getLastSync(), getLastCourseChange()]);

  // Pas d'étiquette au-dessus des cartes : le contenu dit lui-même de quoi il s'agit.
  const syncCard = sync
    ? `
    <section class="card hero ${sync.ok ? "is-success" : "is-error"}" data-px aria-label="Dernière synchronisation">
      <span class="hero-ring" aria-hidden="true">${icon(sync.ok ? "check" : "cross", "hero-icon")}</span>
      <p class="hero-status">${sync.ok ? "À jour" : "Échec"}</p>
      <p class="muted">${esc(syncWhen(sync.at))}</p>
      ${!sync.ok && sync.detail ? `<p class="status-detail">${esc(sync.detail)}</p>` : ""}
    </section>`
    : `
    <section class="card hero" data-px aria-label="Dernière synchronisation">
      <span class="hero-ring" aria-hidden="true">${icon("sync", "hero-icon")}</span>
      <p class="hero-status">Première synchro…</p>
      <p class="muted">Elle est en cours : reviens dans une minute.</p>
    </section>`;

  const changeCard = change
    ? `
    <section class="card change" data-px aria-label="Dernière modification de cours">
      <h2 class="change-subject">${esc(change.subject)}</h2>
      <p class="muted">${esc(change.kind)} · détecté ${esc(relDay(change.detectedAt).toLowerCase())} à ${esc(formatTime(change.detectedAt))}</p>
      <p class="diff${String(change.before).length > 12 || String(change.after).length > 12 ? " is-long" : ""}">
        <span class="diff-before"><span class="sr-only">Avant : </span>${esc(change.before)}</span>
        <span class="diff-arrow" aria-hidden="true">→</span>
        <span class="diff-after"><span class="sr-only">Après : </span>${esc(change.after)}</span>
      </p>
      <p class="change-when"><span class="muted">Cours concerné</span><span>${esc(relDay(change.courseAt))} · ${esc(formatTime(change.courseAt))}</span></p>
    </section>`
    : `
    <section class="card change" data-px aria-label="Dernière modification de cours">
      <h2 class="change-subject">Aucun changement de cours</h2>
      <p class="muted">Un cours annulé, déplacé ou changé de salle apparaîtra ici.</p>
    </section>`;

  return `
    <h1 class="sr-only">Accueil</h1>
    ${reloginBanner()}
    ${syncCard}
    ${changeCard}`;
}

/* ---------- Paramètres ---------- */

function timezoneList(current) {
  let zones = [];
  try { zones = Intl.supportedValuesOf("timeZone"); } catch { /* navigateur ancien */ }
  if (!zones.length) zones = ["Europe/Paris", "Europe/Brussels", "Europe/Zurich", "America/Montreal", "Indian/Reunion", "Pacific/Noumea", "UTC"];
  if (!zones.includes(current)) zones.unshift(current);
  return zones;
}

function renderSettings() {
  const s = getSettings();
  const zones = timezoneList(s.timezone).map((z) =>
    `<option value="${esc(z)}" ${z === s.timezone ? "selected" : ""}>${esc(z.replace(/_/g, " "))}</option>`).join("");

  return `
    <h2 class="section-title" id="h-settings">Paramètres</h2>
    <form class="card settings" id="settings-form" data-px aria-labelledby="h-settings" novalidate>
      <div class="setting">
        <div class="setting-text">
          <label for="set-tz">Fuseau horaire</label>
          <p class="muted">Utilisé pour afficher les heures sur ce site.</p>
        </div>
        <select id="set-tz" name="timezone">${zones}</select>
      </div>
      <div class="settings-actions">
        <p class="save-status" id="save-status" role="status" aria-live="polite"></p>
        <button type="submit" class="btn">Enregistrer</button>
      </div>
    </form>`;
}

function setStatus(el, text, ok) {
  el.textContent = text;
  el.className = "save-status" + (text ? (ok ? " is-success" : " is-error") : "");
}

function bindSettings() {
  const form = document.getElementById("settings-form");
  const status = document.getElementById("save-status");

  form.addEventListener("input", () => setStatus(status, ""));
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      await saveSettings({ timezone: form.elements.timezone.value });
      setStatus(status, "Paramètres enregistrés", true);
    } catch {
      setStatus(status, "Impossible d'enregistrer les paramètres", false);
    }
  });
}

/* ---------- Affichage du calendrier ---------- */

let profileLessons = [];      // cours chargés avec la page Profil, pour l'aperçu

const CAL_SWITCHES = [
  ["canceled", "Cours annulés et profs absents", "Les garder dans le calendrier, avec la raison"],
  ["labels", "Cours spéciaux", "Écrire « Sortie pédagogique », « Cours exceptionnel »… à côté de la matière"],
  ["upper", "Matières en majuscules", "Comme dans Pronote"],
  ["room", "Salle dans le titre", "Visible même là où la salle n'est pas affichée"],
];
const CAL_SLIDERS = [
  ["firstAlarm", "Alerte avant le premier cours", 120, 15],
  ["alarm", "Alerte avant chaque cours", 30, 5],
];

const alarmText = (min) => (min ? CalendarPreview.duration(min) : "Aucune");

function renderCalendarPrefs() {
  const p = currentUser.prefs;
  const switches = CAL_SWITCHES.map(([key, label, hint]) => `
        <div class="setting">
          <div class="setting-text">
            <label for="cal-${key}">${esc(label)}</label>
            <p class="muted">${esc(hint)}</p>
          </div>
          <input type="checkbox" class="switch" id="cal-${key}" name="${key}" ${p[key] ? "checked" : ""} />
        </div>`).join("");
  const sliders = CAL_SLIDERS.map(([key, label, max, step]) => `
        <div class="setting setting-range">
          <div class="setting-text">
            <label for="cal-${key}">${esc(label)}</label>
            <output for="cal-${key}" id="out-${key}">${esc(alarmText(p[key]))}</output>
          </div>
          <input type="range" id="cal-${key}" name="${key}" min="0" max="${max}" step="${step}" value="${p[key]}" />
        </div>`).join("");
  return `
    <h2 class="section-title" id="h-display">Affichage du calendrier</h2>
    <section class="card cal-card" data-px aria-labelledby="h-display">
      <div class="cal" id="cal-preview" aria-label="Aperçu d'une journée dans ton calendrier"></div>
      <form class="cal-opts" id="cal-form" novalidate>
        ${switches}
        ${sliders}
        <p class="note cal-ios" id="cal-ios"${p.alarm || p.firstAlarm ? "" : " hidden"}>Sur iPhone, désactive « Supprimer les alarmes » dans les réglages de l'abonnement, sinon iOS n'affiche pas les alertes.</p>
        <p class="save-status" id="cal-status" role="status" aria-live="polite"></p>
      </form>
    </section>`;
}

function bindCalendarPrefs() {
  const form = document.getElementById("cal-form");
  const status = document.getElementById("cal-status");
  const preview = CalendarPreview.mount(document.getElementById("cal-preview"), profileLessons, { tz: tz() });
  const read = () => {
    const p = {};
    for (const [key] of CAL_SWITCHES) p[key] = form.elements[key].checked;
    for (const [key] of CAL_SLIDERS) {
      p[key] = Number(form.elements[key].value);
      document.getElementById(`out-${key}`).textContent = alarmText(p[key]);
    }
    return p;
  };
  const refresh = () => {
    const p = read();
    preview.update(p);
    document.getElementById("cal-ios").hidden = !(p.alarm || p.firstAlarm);
  };
  refresh();

  /* Seuls les réglages touchés ici sont envoyés : le serveur garde les autres tels
     qu'ils sont, même si un autre appareil les a changés entre-temps. */
  let timer = null, saving = Promise.resolve();
  const pending = {};
  form.addEventListener("input", (e) => {
    const key = e.target.name;
    refresh();                                   // l'aperçu suit tout de suite
    if (!key) return;
    pending[key] = read()[key];
    setStatus(status, "");
    clearTimeout(timer);
    timer = setTimeout(() => {                   // puis enregistrement, une fois le curseur posé
      const changes = { ...pending };
      for (const k of Object.keys(pending)) delete pending[k];
      saving = saving.then(async () => {
        try {
          currentUser = await savePrefs(changes);
          if (!document.body.contains(status)) return;
          if (!Object.keys(pending).length) showPrefs(currentUser.prefs);   // valeurs venues d'ailleurs comprises
          setStatus(status, "Enregistré : ton calendrier changera à sa prochaine mise à jour", true);
        } catch (err) {
          if (document.body.contains(status)) setStatus(status, err.message, false);
        }
      });
    }, 450);
  });
  form.addEventListener("submit", (e) => e.preventDefault());

  /** Affiche des réglages lus sur le serveur (changés depuis un autre appareil). */
  function showPrefs(p) {
    if (Object.keys(pending).length) return;     // ne pas défaire un réglage en cours
    for (const [key] of CAL_SWITCHES) form.elements[key].checked = p[key];
    for (const [key] of CAL_SLIDERS) form.elements[key].value = p[key];
    refresh();
  }
  calendarPrefsView = { form, showPrefs };
}

let calendarPrefsView = null;      // formulaire affiché, pour y reporter les réglages relus

/* ---------- Logs ---------- */

async function renderLogs() {
  const logs = await getActivityLogs();
  if (!logs.length) {
    return `
      <h1 class="view-title" tabindex="-1">Logs</h1>
      <div class="card" data-px><p class="empty">Aucune activité enregistrée</p></div>`;
  }

  const groups = new Map();
  for (const log of logs) {
    const key = dayKey(new Date(log.at));
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push(log);
  }

  const html = [...groups.values()].map((items) => `
    <section class="log-day">
      <h2 class="log-date">${esc(dayLabel(items[0].at))}</h2>
      <ol class="log-list">
        ${mergeSyncs(items).map(renderLogEntry).join("")}
      </ol>
    </section>`).join("");

  return `<h1 class="view-title" tabindex="-1">Logs</h1>${html}`;
}

/** Regroupe les synchros réussies qui se suivent (une par heure) en une seule ligne. */
function mergeSyncs(items) {
  const out = [];
  for (const log of items) {
    const prev = out[out.length - 1];
    if (log.type === "sync_success" && prev && prev.type === "sync_success") {
      prev.count += 1;
      prev.firstAt = log.at;
    } else {
      out.push(log.type === "sync_success" ? { ...log, count: 1, firstAt: log.at } : log);
    }
  }
  return out;
}

function renderLogEntry(log) {
  const t = LOG_TYPES[log.type];
  let summary = log.summary;
  let detail = esc(log.detail || "");
  if (log.type === "course_change" && log.change) {
    const { before, after } = log.change;   // « — » : salle ou enseignant non indiqué
    const diff = before === "—" ? esc(after) : `${esc(before)} → ${after === "—" ? "non indiqué" : esc(after)}`;
    detail = `${diff} · cours du ${esc(formatDateTime(log.change.courseAt))}`;
  } else if (log.count > 1) {
    summary = `${log.count} synchronisations réussies`;
    detail = `De ${esc(formatTime(log.firstAt))} à ${esc(formatTime(log.at))}`;
  }
  return `
    <li class="log ${t.cls}" data-px="rise">
      <time class="log-time" datetime="${esc(log.at)}">${esc(formatTime(log.at))}</time>
      <span class="log-icon" aria-hidden="true">${icon(t.icon)}</span>
      <div class="log-body">
        <p class="log-summary">${esc(summary)}</p>
        ${detail ? `<p class="log-detail">${detail}</p>` : ""}
      </div>
    </li>`;
}

/* ---------- Profil ---------- */

function reloginBanner() {
  if (!currentUser || !currentUser.needsLogin) return "";
  return `
    <section class="card banner is-error" data-px role="alert">
      <p><strong>Reconnexion à Pronote nécessaire.</strong> Ton calendrier n'est plus mis à jour.</p>
      <a class="btn" href="#connexion" data-nav="connexion">Me reconnecter</a>
    </section>`;
}

async function renderProfile() {
  // réglages relus à chaque ouverture : ils ont pu changer sur un autre appareil
  const [user, lessons] = await Promise.all([getCurrentUser(), getLessons().catch((e) => {
    if (e.status === 401) throw e;
    return [];
  })]);
  if (!user) throw new ApiError(401);
  currentUser = user;
  profileLessons = lessons;
  const u = currentUser;
  return `
    <h1 class="view-title" tabindex="-1">Profil</h1>
    ${reloginBanner()}
    <section class="card profile" data-px aria-label="Compte connecté">
      <p class="profile-name">${esc(u.name)}</p>
      ${u.detail ? `<p class="muted">${esc(u.detail)}</p>` : ""}
    </section>

    <h2 class="section-title" id="h-ical">Ton calendrier</h2>
    <section class="card ical" data-px aria-labelledby="h-ical">
      <p class="muted">Sur iPhone, touche le bouton puis « S'abonner » : ton emploi du temps apparaît dans l'app Calendrier. Ailleurs (Google Agenda, Mac, Android…), copie le lien et ajoute-le comme abonnement.</p>
      <a class="btn btn-wide" href="${esc(u.webcalUrl)}">Ajouter à mon calendrier</a>
      <div class="link-row">
        <input type="text" id="ical-url" value="${esc(u.icalUrl)}" readonly aria-label="Lien du calendrier" />
        <button type="button" class="btn btn-secondary" id="copy-ical" aria-live="polite">Copier</button>
      </div>
      <p class="note">Ce lien est personnel : toute personne qui l'a peut voir ton emploi du temps.
        <button type="button" class="link-btn" id="rotate-ical" data-confirm="Confirmer : l'ancien lien ne marchera plus">Créer un nouveau lien</button></p>
      <p class="save-status" id="ical-status" role="status" aria-live="polite"></p>
    </section>

    ${renderCalendarPrefs()}

    ${renderSettings()}

    <h2 class="section-title">Compte</h2>
    <section class="card account" data-px>
      <div class="account-actions">
        <button type="button" class="btn btn-secondary" id="logout">Se déconnecter</button>
        <button type="button" class="btn btn-danger" id="delete-account" data-confirm="Confirmer la suppression">Supprimer mon compte</button>
      </div>
      <p class="muted">La suppression efface toutes tes données personnelles de nos serveurs : ton lien, ton historique et ta connexion Pronote.</p>
      <p class="save-status" id="account-status" role="status" aria-live="polite"></p>
    </section>`;
}

/** Bouton à deux clics : le premier demande confirmation (pas de confirm()). */
function confirmButton(btn, action) {
  const label = btn.textContent;
  let timer = null;
  btn.addEventListener("click", async () => {
    if (!btn.dataset.armed) {
      btn.dataset.armed = "1";
      btn.textContent = btn.dataset.confirm;
      timer = setTimeout(() => { delete btn.dataset.armed; btn.textContent = label; }, 5000);
      return;
    }
    clearTimeout(timer);
    delete btn.dataset.armed;
    btn.textContent = label;
    btn.disabled = true;
    try { await action(); } finally { btn.disabled = false; }
  });
}

function bindProfile() {
  bindSettings();
  bindCalendarPrefs();
  const icalStatus = document.getElementById("ical-status");
  const accountStatus = document.getElementById("account-status");

  document.getElementById("copy-ical").addEventListener("click", async () => {
    const input = document.getElementById("ical-url");
    try {
      await navigator.clipboard.writeText(input.value);
    } catch {
      input.select();
      document.execCommand("copy");
    }
    const btn = document.getElementById("copy-ical");
    btn.textContent = "Copié ✓";
    btn.classList.add("is-done");
    clearTimeout(btn._t);
    btn._t = setTimeout(() => { btn.textContent = "Copier"; btn.classList.remove("is-done"); }, 2000);
  });

  confirmButton(document.getElementById("rotate-ical"), async () => {
    try {
      currentUser = await rotateIcal();
      await navigateTo("profil", { replace: true });
      setStatus(document.getElementById("ical-status"), "Nouveau lien créé : abonne-toi à nouveau dans ton calendrier", true);
    } catch (e) {
      setStatus(icalStatus, e.message, false);
    }
  });

  document.getElementById("logout").addEventListener("click", async () => {
    try { await logout(); } catch { /* la session sera de toute façon oubliée */ }
    currentUser = null;
    navigateTo("connexion");
  });

  confirmButton(document.getElementById("delete-account"), async () => {
    try {
      await deleteAccount();
      currentUser = null;
      navigateTo("connexion");
    } catch (e) {
      setStatus(accountStatus, e.message, false);
    }
  });
}

/* ---------- Connexion ---------- */

const LOGIN_METHOD_KEY = "cloche.loginMethod";

async function renderLogin() {
  const method = localStorage.getItem(LOGIN_METHOD_KEY) === "qr" ? "qr" : "ent";
  const demoQr = serverInfo.demo
    ? `<p class="note">Mode démo : ouvre « Je n'ai pas d'image », écris <code>{}</code>, puis le code <code>0000</code>.</p>`
    : "";
  const demoEnt = serverInfo.demo
    ? `<p class="note">Mode démo : n'importe quelle adresse (avec « inconnu » : ENT non reconnu) et n'importe quel identifiant, mot de passe <code>demo</code> (identifiant <code>mfa</code> : code personnel <code>1234</code>).</p>`
    : "";
  const ents = (serverInfo.ents || [])
    .map((e) => `<option value="${esc(e.id)}">${esc(e.label)}</option>`).join("");
  const mfa = (id) => `
        <li class="mfa-step" hidden>
          <label class="step-title" for="${id}">Entre ton code personnel Pronote</label>
          <p class="muted">Ton compte a la double authentification. Ce code sert une seule fois, à enregistrer Cloche comme appareil de confiance : il n'est pas conservé.</p>
          <input type="password" id="${id}" class="pin account-pin" inputmode="numeric" maxlength="16" autocomplete="off" autocapitalize="none" autocorrect="off" enterkeyhint="go" />
        </li>`;
  const actions = (demo) => `
      ${demo}
      <div class="login-actions">
        <button type="submit" class="btn" disabled>Se connecter</button>
        <p class="save-status login-status" role="status" aria-live="polite"></p>
      </div>`;
  return `
    <h1 class="view-title" tabindex="-1">${currentUser ? "Reconnexion à Pronote" : "Connexion"}</h1>
    <p class="muted intro">Connecte-toi pour recevoir le lien qui ajoute ton emploi du temps à ton calendrier.</p>
    <div class="method-switch" role="group" aria-label="Façon de se connecter">
      <button type="button" class="method-btn" data-method="ent" aria-pressed="${method === "ent"}">Avec mon ENT</button>
      <button type="button" class="method-btn" data-method="qr" aria-pressed="${method === "qr"}">Avec un QR code</button>
    </div>

    <form class="card login" id="ent-form" data-px novalidate${method === "ent" ? "" : " hidden"}>
      <ol class="steps">
        <li>
          <label class="step-title" for="ent-url">Colle l'adresse de ta page Pronote</label>
          <p class="muted">Ouvre Pronote depuis ton ENT ou ton navigateur, puis copie l'adresse de la page. Elle ressemble à <code>https://0000000a.index-education.net/pronote/</code>.</p>
          <input type="url" id="ent-url" inputmode="url" autocomplete="url" autocapitalize="none" autocorrect="off" spellcheck="false" placeholder="https://…index-education.net/pronote/" />
          <p class="qr-state" id="ent-detect" aria-live="polite"></p>
        </li>
        <li class="ent-fallback" hidden>
          <label class="step-title" for="ent-choice">Choisis ton ENT</label>
          <p class="muted">Cloche n'a pas reconnu ton ENT : choisis celui sur lequel tu te connectes avant d'arriver sur Pronote.</p>
          <select id="ent-choice" class="ent-choice">
            <option value="?" disabled selected>Choisir…</option>
            ${ents}
          </select>
        </li>
        <li>
          <p class="step-title" id="ent-cred-title">Connecte-toi</p>
          <p class="muted">Ton mot de passe sert une seule fois, à demander à Pronote un accès pour Cloche. Il n'est jamais enregistré.</p>
          <div class="cred-fields">
            <label class="sr-only" for="ent-user" id="ent-user-label">Identifiant</label>
            <input type="text" id="ent-user" placeholder="Identifiant" autocomplete="username" autocapitalize="none" autocorrect="off" spellcheck="false" />
            <label class="sr-only" for="ent-pass">Mot de passe</label>
            <div class="pass-wrap">
              <input type="password" id="ent-pass" placeholder="Mot de passe" autocomplete="current-password" autocapitalize="none" autocorrect="off" spellcheck="false" enterkeyhint="go" />
              <button type="button" class="pass-toggle" id="ent-pass-toggle" aria-controls="ent-pass" aria-pressed="false">Afficher</button>
            </div>
          </div>
        </li>
        ${mfa("ent-account-pin")}
      </ol>
      ${actions(demoEnt)}
    </form>

    <form class="card login" id="login-form" data-px novalidate${method === "qr" ? "" : " hidden"}>
      <ol class="steps">
        <li>
          <p class="step-title" id="qr-title">Récupère ton QR code Pronote</p>
          <p class="muted">Sur un ordinateur, connecte-toi à Pronote et clique sur l'icône QR code en haut de la page, puis choisis un code à 4 chiffres. Prends le QR code en photo, fais une capture d'écran, ou copie-le et colle-le ici. Il n'est valable que quelques minutes.</p>
          <div class="qr-actions">
            <button type="button" class="file-pick" id="qr-pick">Choisir une photo</button>
            <input type="file" id="qr-file" class="file-input" accept="image/*" tabindex="-1" aria-hidden="true" />
            <button type="button" class="file-pick" id="qr-paste">Coller le QR code</button>
          </div>
          <p class="qr-state" id="qr-state" aria-live="polite"></p>
          <details class="qr-manual">
            <summary>Je n'ai pas d'image</summary>
            <label for="qr-text" class="muted">Contenu du QR code (texte qui commence par « { »)</label>
            <textarea id="qr-text" rows="3" spellcheck="false" autocomplete="off" autocapitalize="none" autocorrect="off"></textarea>
          </details>
        </li>
        <li>
          <label class="step-title" for="pin">Entre ton code à 4 chiffres</label>
          <input type="text" id="pin" class="pin" inputmode="numeric" maxlength="4" autocomplete="off" enterkeyhint="go" />
        </li>
        ${mfa("account-pin")}
      </ol>
      ${actions(demoQr)}
    </form>`;
}

/** Réduit la photo avant envoi (les photos d'iPhone font plusieurs Mo). */
async function imageToDataUrl(file) {
  const url = URL.createObjectURL(file);
  try {
    const img = await new Promise((resolve, reject) => {
      const i = new Image();
      i.onload = () => resolve(i);
      i.onerror = reject;
      i.src = url;
    });
    const scale = Math.min(1, 1600 / Math.max(img.naturalWidth, img.naturalHeight));
    const canvas = document.createElement("canvas");
    canvas.width = Math.round(img.naturalWidth * scale);
    canvas.height = Math.round(img.naturalHeight * scale);
    canvas.getContext("2d").drawImage(img, 0, 0, canvas.width, canvas.height);
    return canvas.toDataURL("image/jpeg", 0.92);
  } finally {
    URL.revokeObjectURL(url);
  }
}

function bindLogin() {
  bindLoginMethods();
  bindEntLogin();
  bindQrLogin();
}

/** Choix « Avec mon ENT » / « Avec un QR code » (retenu pour la prochaine fois). */
function bindLoginMethods() {
  const forms = { ent: document.getElementById("ent-form"), qr: document.getElementById("login-form") };
  const buttons = document.querySelectorAll(".method-btn");
  buttons.forEach((b) => b.addEventListener("click", () => {
    const method = b.dataset.method;
    buttons.forEach((o) => o.setAttribute("aria-pressed", String(o === b)));
    for (const [k, f] of Object.entries(forms)) f.hidden = k !== method;
    try { localStorage.setItem(LOGIN_METHOD_KEY, method); } catch { /* navigation privée */ }
  }));
}

/** Après un refus « code personnel requis » : l'étape apparaît (ce n'est pas une erreur). */
function askAccountPin(form, status, err) {
  const step = form.querySelector(".mfa-step");
  if (!(err instanceof ApiError && err.data.needsAccountPin && step.hidden)) return false;
  step.hidden = false;
  status.className = "save-status login-status";
  step.querySelector("input").focus();
  return true;
}

function bindEntLogin() {
  const form = document.getElementById("ent-form");
  const status = form.querySelector(".login-status");
  const url = document.getElementById("ent-url");
  const detected = document.getElementById("ent-detect");
  const choice = document.getElementById("ent-choice");
  const fallback = form.querySelector(".ent-fallback");
  const user = document.getElementById("ent-user");
  const pass = document.getElementById("ent-pass");
  const mfaStep = form.querySelector(".mfa-step");
  const accountPin = document.getElementById("ent-account-pin");
  const button = form.querySelector("button[type=submit]");
  const labels = Object.fromEntries((serverInfo.ents || []).map((e) => [e.id, e.label]));

  let failed = false;
  let sending = false;
  let detectTimer = 0;
  let detectSeq = 0;
  let detectedFor = "";    // adresse pour laquelle la page a trouvé l'ENT
  let detectedEnts = [];

  function update() {
    const mfaOk = mfaStep.hidden || /^[0-9A-Za-z]{4,16}$/.test(accountPin.value.trim());
    button.disabled = sending || failed || !url.value.trim() || (!fallback.hidden && choice.value === "?")
      || !user.value.trim() || !pass.value || !mfaOk;
  }

  function changed() {
    failed = false;
    if (!sending) setStatus(status, "");
    update();
  }

  /* L'ENT n'est pas à choisir : le serveur le trouve depuis l'adresse Pronote.
     La liste n'apparaît que s'il n'est pas reconnu. */
  function showFallback(show) {
    fallback.hidden = !show;
    if (!show) choice.value = "?";
  }

  /* Libellés selon l'ENT trouvé : ÉduConnect, compte ENT ou compte Pronote. */
  function syncLabels(entId) {
    const known = entId !== undefined && entId !== "?";
    const who = !known ? "" : entId === "" ? "Pronote" : /ÉduConnect/.test(labels[entId] || "") ? "ÉduConnect" : "de ton ENT";
    document.getElementById("ent-cred-title").textContent = known ? `Connecte-toi avec ton compte ${who}` : "Connecte-toi";
    user.placeholder = known ? `Identifiant ${who}` : "Identifiant";
  }

  async function detect() {
    const value = url.value.trim();
    if (!/\./.test(value)) return;
    const seq = ++detectSeq;
    detected.className = "qr-state muted";
    detected.textContent = "Recherche de ton ENT…";
    try {
      const res = await detectEnt(value);
      if (seq !== detectSeq) return;
      const found = res.ents || [];
      detectedFor = value;
      detectedEnts = found.filter(Boolean);
      detected.className = "qr-state";
      showFallback(!found.length);
      if (found.length && found[0] === "") {
        detected.textContent = "✓ Pas d'ENT : connecte-toi avec ton identifiant Pronote";
      } else if (found.length) {
        detected.textContent = `✓ ${labels[found[0]].replace(/ · .*/, "")}`;
      } else {
        detected.className = "qr-state muted";
        detected.textContent = "ENT non reconnu.";
      }
      syncLabels(found.length ? found[0] : undefined);
      changed();
    } catch (err) {
      if (seq !== detectSeq) return;
      detected.className = "qr-state is-error";
      detected.textContent = err instanceof ApiError ? err.message : "Adresse invalide.";
    }
  }

  url.addEventListener("input", () => {
    clearTimeout(detectTimer);
    detectTimer = setTimeout(detect, 700);
    changed();
  });
  url.addEventListener("change", () => { clearTimeout(detectTimer); detect(); });
  choice.addEventListener("change", () => { syncLabels(choice.value); changed(); });
  [user, pass, accountPin].forEach((el) => el.addEventListener("input", changed));

  /* Afficher / masquer le mot de passe (pour vérifier ce qu'on a tapé). */
  const toggle = document.getElementById("ent-pass-toggle");
  toggle.addEventListener("click", () => {
    const show = pass.type === "password";
    pass.type = show ? "text" : "password";
    toggle.textContent = show ? "Masquer" : "Afficher";
    toggle.setAttribute("aria-pressed", String(show));
    pass.focus();
  });

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (button.disabled) return;
    sending = true;
    update();
    status.className = "save-status login-status";
    // Durées mesurées avec ÉduConnect + Lycée connecté : ~12 s en tout.
    const steps = (!fallback.hidden && choice.value === "")
      ? [[0, "Connexion à Pronote…"], [3000, "Création de l'accès Cloche…"], [7000, "Récupération de ton emploi du temps…"]]
      : [[0, "Connexion à ton ENT…"], [1500, "Connexion à Pronote par ton ENT…"],
         [7500, "Création de l'accès Cloche…"], [11000, "Récupération de ton emploi du temps…"]];
    status.textContent = `${steps[0][1]} Ça peut prendre une quinzaine de secondes.`;
    const stepTimers = steps.slice(1).map(([ms, text]) => setTimeout(() => {
      if (sending) status.textContent = text;
    }, ms));
    try {
      const payload = { method: "ent", url: url.value.trim(), username: user.value.trim(), password: pass.value };
      if (!fallback.hidden) payload.ent = choice.value;
      else if (detectedFor === url.value.trim() && detectedEnts.length) payload.hint = detectedEnts;
      if (!mfaStep.hidden) payload.accountPin = accountPin.value.trim();
      currentUser = await login(payload);
      pass.value = "";
      pass.type = "password";
      navigateTo("profil");
    } catch (err) {
      failed = !askAccountPin(form, status, err);
      if (err instanceof ApiError && err.data.needsEnt && fallback.hidden) {
        showFallback(true);          // ENT non reconnu : la liste apparaît
        failed = false;
        choice.focus();
      }
      setStatus(status, err instanceof ApiError ? err.message : "Connexion impossible", false);
      if (!failed) status.className = "save-status login-status";   // étape de plus, pas une erreur
    } finally {
      stepTimers.forEach(clearTimeout);
      sending = false;
      update();
    }
  });
}

function bindQrLogin() {
  const form = document.getElementById("login-form");
  const status = form.querySelector(".login-status");
  const file = document.getElementById("qr-file");
  const text = document.getElementById("qr-text");
  const pin = document.getElementById("pin");
  const qrState = document.getElementById("qr-state");
  const mfaStep = form.querySelector(".mfa-step");
  const accountPin = document.getElementById("account-pin");
  const button = form.querySelector("button[type=submit]");

  let image = null;      // photo choisie ou image collée
  let failed = false;    // une tentative a échoué : attendre une modification
  let sending = false;

  function update() {
    const hasQr = Boolean(image) || text.value.trim().startsWith("{");
    const mfaOk = mfaStep.hidden || /^[0-9A-Za-z]{4,16}$/.test(accountPin.value.trim());
    button.disabled = sending || failed || !hasQr || !/^\d{4}$/.test(pin.value.trim()) || !mfaOk;
  }

  function changed() {
    failed = false;
    if (!sending) setStatus(status, "");
    update();
  }

  function setImage(blob, label) {
    image = blob;
    if (blob) text.value = "";
    qrState.textContent = blob ? `✓ ${label}` : "";
    changed();
  }

  function setText(value) {
    image = null;
    file.value = "";
    text.value = value;
    text.closest("details").open = true;
    qrState.textContent = "✓ QR code collé";
    changed();
  }

  /* Bouton → sélecteur de fichier. Sur iPhone, après avoir annulé le choix
     (Photothèque / Prendre une photo / Choisir le fichier), l'ancien <label>
     n'ouvrait plus rien : le bouton rouvre maintenant le sélecteur à chaque fois. */
  document.getElementById("qr-pick").addEventListener("click", () => {
    file.value = "";
    file.click();
  });
  file.addEventListener("change", () => {
    if (file.files[0]) setImage(file.files[0], file.files[0].name);
  });

  /* Bouton « Coller » : lit une image (ou le texte du QR) dans le presse-papiers. */
  document.getElementById("qr-paste").addEventListener("click", async () => {
    try {
      for (const item of await navigator.clipboard.read()) {
        const type = item.types.find((t) => t.startsWith("image/"));
        if (type) return setImage(await item.getType(type), "QR code collé");
        if (item.types.includes("text/plain")) {
          const value = (await (await item.getType("text/plain")).text()).trim();
          if (value.startsWith("{")) return setText(value);
        }
      }
      setStatus(status, "Aucun QR code dans le presse-papiers : copie d'abord l'image du QR code", false);
    } catch {
      setStatus(status, "Ton navigateur ne permet pas ce bouton : utilise Ctrl+V (ou ⌘V)", false);
    }
  });

  /* Ctrl+V / ⌘V n'importe où sur la page. */
  const onPaste = (e) => {
    if (!document.body.contains(form)) return document.removeEventListener("paste", onPaste);
    const img = [...e.clipboardData.files].find((f) => f.type.startsWith("image/"));
    if (img) {
      e.preventDefault();
      return setImage(img, "QR code collé");
    }
    const value = e.clipboardData.getData("text/plain").trim();
    if (value.startsWith("{") && e.target !== text) {
      e.preventDefault();
      setText(value);
    }
  };
  document.addEventListener("paste", onPaste);

  text.addEventListener("input", () => {
    if (text.value.trim()) {
      image = null;
      file.value = "";
      qrState.textContent = "";
    }
    changed();
  });
  accountPin.addEventListener("input", changed);
  pin.addEventListener("input", () => {
    pin.value = pin.value.replace(/\D/g, "").slice(0, 4);
    changed();
  });

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (button.disabled) return;
    sending = true;
    update();
    status.className = "save-status";
    const steps = ["Lecture du QR code…", "Connexion à Pronote…", "Récupération de ton emploi du temps…"];
    status.textContent = steps[0];
    const stepTimers = [1200, 3500].map((ms, i) => setTimeout(() => {
      if (sending) status.textContent = steps[i + 1];
    }, ms));
    try {
      const payload = { pin: pin.value.trim() };
      if (image) payload.image = await imageToDataUrl(image);
      else payload.qrText = text.value.trim();
      if (!mfaStep.hidden) payload.accountPin = accountPin.value.trim();
      currentUser = await login(payload);
      document.removeEventListener("paste", onPaste);
      navigateTo("profil");
    } catch (err) {
      failed = !askAccountPin(form, status, err);
      setStatus(status, err instanceof ApiError ? err.message : "Image illisible", false);
      if (!failed) status.className = "save-status login-status";
    } finally {
      stepTimers.forEach(clearTimeout);
      sending = false;
      update();
    }
  });
}

/* ---------- Une idée ? Un bug ? ---------- */

const FEEDBACK_HINTS = {
  idee: "Ce qui te manque, ou ce qui te simplifierait la vie.",
  bug: "Ce que tu faisais, ce qui s'est passé, et ton appareil (iPhone, Android, ordinateur).",
};

async function renderFeedback() {
  return `
    <h1 class="view-title" tabindex="-1">Une idée ? Un bug ?</h1>
    <p class="muted intro">Propose une fonctionnalité ou signale un problème.</p>
    <form class="card feedback" id="feedback-form" data-px novalidate>
      <div class="method-switch" role="group" aria-label="Type de message">
        <button type="button" class="method-btn" data-kind="idee" aria-pressed="true">Une idée</button>
        <button type="button" class="method-btn" data-kind="bug" aria-pressed="false">Un bug</button>
      </div>
      <div>
        <label class="step-title" for="fb-message">Ton message</label>
        <p class="muted" id="fb-hint">${esc(FEEDBACK_HINTS.idee)}</p>
        <textarea id="fb-message" rows="6" maxlength="2000" aria-describedby="fb-hint"></textarea>
      </div>
      <div>
        <label class="step-title" for="fb-contact">Pour te répondre (facultatif)</label>
        <p class="muted" id="fb-contact-hint">Une adresse e-mail, par exemple. Le message est gardé un an au plus, sans lien avec ton compte.</p>
        <input type="text" id="fb-contact" maxlength="200" autocomplete="email" autocapitalize="none" autocorrect="off" spellcheck="false" aria-describedby="fb-contact-hint" />
      </div>
      <div class="login-actions">
        <button type="submit" class="btn" disabled>Envoyer</button>
        <p class="save-status" role="status" aria-live="polite"></p>
      </div>
    </form>`;
}

function bindFeedback() {
  const form = document.getElementById("feedback-form");
  const message = document.getElementById("fb-message");
  const contact = document.getElementById("fb-contact");
  const submit = form.querySelector("[type=submit]");
  const status = form.querySelector(".save-status");
  const kinds = [...form.querySelectorAll("[data-kind]")];
  let kind = "idee", busy = false;
  const sync = () => { submit.disabled = busy || message.value.trim().length < 10; };

  kinds.forEach((b) => b.addEventListener("click", () => {
    kind = b.dataset.kind;
    kinds.forEach((o) => o.setAttribute("aria-pressed", String(o === b)));
    document.getElementById("fb-hint").textContent = FEEDBACK_HINTS[kind];
  }));
  message.addEventListener("input", () => { status.textContent = ""; sync(); });

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (submit.disabled) return;
    busy = true;
    sync();
    status.className = "save-status";
    status.textContent = "Envoi…";
    try {
      await sendFeedback(kind, message.value, contact.value);
      message.value = "";
      status.className = "save-status is-success";
      status.textContent = "Message envoyé, merci !";
    } catch (err) {                       // le texte reste en place pour réessayer
      status.className = "save-status is-error";
      status.textContent = err.message;
    }
    busy = false;
    sync();
  });
}

/* ---------- Footer ---------- */

function footerLink(label, url, missing) {
  return url
    ? `<a href="${esc(url)}"${/^https?:/.test(url) ? ' target="_blank" rel="noopener noreferrer"' : ""}>${esc(label)}</a>`
    : `<span title="${esc(missing)}">${esc(label)}</span>`;
}

function renderFooter() {
  const sep = `<span class="sep" aria-hidden="true">·</span>`;
  document.getElementById("footer").innerHTML = [
    footerLink(APP_CONFIG.name, APP_CONFIG.aboutUrl, ""),
    footerLink(APP_CONFIG.mainSiteUrl.replace(/^https?:\/\//, ""), APP_CONFIG.mainSiteUrl, ""),
    footerLink("GitHub", APP_CONFIG.githubUrl, "Lien GitHub à configurer"),
    `<a href="#avis" data-nav="avis">Une idée ? Un bug ?</a>`,
  ].join(sep);
}

/* ---------- Navigation ---------- */

let renderToken = 0;

/* Transition « slider » entre Accueil, Profil et Logs : l'ancienne page part
   d'un côté pendant que la nouvelle arrive de l'autre, comme des pages posées
   côte à côte dans l'ordre du menu (vers la droite → la nouvelle vient de la droite).
   Les pixels suivent la page, car l'apparition mesure les cartes à chaque image. */
const MENU_ORDER = ["accueil", "profil", "logs"];
const EASE = "cubic-bezier(0.3, 0, 0, 1)";   // courbe commune (comme --ease dans styles.css)
const SLIDE = { duration: 300, easing: EASE };
let previousView = null;
let slide = null;   // { ghost, anims } de la transition en cours

/** Le menu est horizontal sur mobile (en haut), vertical sur ordi (à droite) :
    les pages glissent dans le même axe que le menu. */
const MOBILE = matchMedia("(max-width: 640px)");
const slideAxis = () => (MOBILE.matches ? "X" : "Y");

/** Sens du changement de menu : +1 vers la droite (ou le bas), -1 vers la gauche (ou le haut), 0 sinon. */
function menuDirection(from, to) {
  const a = MENU_ORDER.indexOf(from), b = MENU_ORDER.indexOf(to);
  return a < 0 || b < 0 || a === b ? 0 : Math.sign(b - a);
}

/** Copie figée de la page affichée, posée exactement au même endroit. */
function freezeView() {
  const r = viewEl.getBoundingClientRect();
  const ghost = viewEl.cloneNode(true);
  ghost.removeAttribute("id");
  ghost.querySelectorAll("[id]").forEach((n) => n.removeAttribute("id"));
  ghost.setAttribute("aria-hidden", "true");
  ghost.inert = true;
  ghost.classList.add("view-ghost");
  Object.assign(ghost.style, { top: `${r.top}px`, left: `${r.left}px`, width: `${r.width}px` });
  document.body.append(ghost);
  return ghost;
}

function finishSlide() {
  if (!slide) return;
  slide.anims.forEach((a) => a.cancel());
  slide.ghost.remove();
  slide = null;
}

/** À appeler juste avant de remplacer la page : renvoie une fonction qui lance le glissement. */
function prepareSlide(dir) {
  finishSlide();                                   // une transition encore en cours se termine net
  if (!dir || !viewEl.firstElementChild) return () => {};
  const ghost = freezeView();
  return () => {
    const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
    const axis = slideAxis();
    // sur ordi, les pages sont empilées comme le menu : elles glissent de haut en bas
    const size = axis === "X"
      ? Math.min(viewEl.offsetWidth + 24, innerWidth)
      : Math.min(Math.max(viewEl.offsetHeight, ghost.offsetHeight) + 24, innerHeight);
    const dist = dir * size;
    const move = (d) => `translate${axis}(${d}px)`;
    const anims = reduce
      ? [ghost.animate([{ opacity: 1 }, { opacity: 0 }], { duration: 150, easing: EASE, fill: "forwards" }),
         viewEl.animate([{ opacity: 0 }, { opacity: 1 }], { duration: 150, easing: EASE })]
      : [ghost.animate([{ transform: "none" }, { transform: move(-dist), opacity: 0.4 }], { ...SLIDE, fill: "forwards" }),
         viewEl.animate([{ transform: move(dist) }, { transform: "none" }], SLIDE)];
    const current = { ghost, anims };
    slide = current;
    anims[1].finished.then(() => { if (slide === current) finishSlide(); }, () => {});
  };
}

/* Menu : l'icône active change avec une petite transition, dans le sens du changement.
   Sur mobile, la pilule lavande glisse d'un onglet à l'autre pendant que l'onglet
   choisi s'élargit pour montrer son nom (et que l'ancien se resserre).
   Sur ordi, la même pilule glisse verticalement (les onglets n'affichent pas leur nom). */
const railList = document.querySelector(".rail ul");
const railPill = document.createElement("li");
railPill.className = "rail-pill";
railPill.setAttribute("aria-hidden", "true");
railList.prepend(railPill);
const railBtns = [...document.querySelectorAll(".rail-btn")];
let railView = null;
let railAnims = [];
const RAIL = { duration: 280, easing: EASE };

/** Place la pilule sous l'onglet actif (sans animation). */
function placeRailPill() {
  const btn = railBtns.find((b) => b.hasAttribute("aria-current"));
  railPill.classList.toggle("is-on", !!btn);
  if (!btn) return;
  railPill.style.setProperty("width", `${btn.offsetWidth}px`);
  railPill.style.setProperty("transform", MOBILE.matches ? `translateX(${btn.offsetLeft}px)` : `translateY(${btn.offsetTop}px)`);
}

function setActiveRail(view) {
  const dir = menuDirection(railView, view);
  railView = view;
  const shown = railList.offsetParent !== null;       // menu caché tant qu'on n'est pas connecté
  const animate = dir && shown && !matchMedia("(prefers-reduced-motion: reduce)").matches;
  railAnims.forEach((a) => a.cancel());
  railAnims = [];
  const before = railBtns.map((b) => b.offsetWidth);
  const pillFrom = { w: railPill.offsetWidth, x: railPill.style.transform };

  railBtns.forEach((btn) => {
    if (btn.dataset.view === view) btn.setAttribute("aria-current", "page");
    else btn.removeAttribute("aria-current");
  });
  placeRailPill();
  if (!animate) return;

  const active = railBtns.find((b) => b.dataset.view === view);
  railAnims.push(railPill.animate(
    [{ width: `${pillFrom.w}px`, transform: pillFrom.x }, { width: railPill.style.width, transform: railPill.style.transform }], RAIL));
  if (MOBILE.matches) {
    // chaque onglet passe de son ancienne largeur à la nouvelle, la pilule suit
    railBtns.forEach((btn, i) => {
      const to = btn.offsetWidth;
      if (to !== before[i]) railAnims.push(btn.animate([{ width: `${before[i]}px` }, { width: `${to}px` }], RAIL));
    });
    const label = active?.querySelector(".rail-label");
    if (label) railAnims.push(label.animate([{ opacity: 0 }, { opacity: 1 }], { duration: 200, delay: 80, easing: EASE, fill: "backwards" }));
  }
}
addEventListener("resize", placeRailPill);
document.fonts?.ready.then(placeRailPill);

/* Squelettes : la forme exacte de chaque page, affichée pendant le chargement. */
/* La CSP du site (style-src 'self') bloque les attributs style="…" : les tailles
   passent par data-sk et sont appliquées en JS (autorisé) une fois la page insérée. */
const sk = (w, h, extra = "") => `<span class="sk" data-sk="width:${w};height:${h}px${extra}"></span>`;
function sizeSkeleton(root) {
  root.querySelectorAll("[data-sk]").forEach((el) => {
    for (const decl of el.dataset.sk.split(";")) {
      const [prop, value] = decl.split(":");
      if (prop && value) el.style.setProperty(prop.trim(), value.trim());
    }
  });
}
const SKELETONS = {
  accueil: `<div class="skeleton" aria-busy="true" aria-label="Chargement">
    <div class="card hero">${sk("72px", 72, ";border-radius:50%;margin-bottom:16px")}${sk("40%", 38)}${sk("75%", 16, ";margin-top:10px")}</div>
    <div class="card">${sk("45%", 24)}${sk("60%", 16, ";margin-top:8px")}${sk("100%", 52, ";margin-top:16px")}</div></div>`,
  profil: `<div class="skeleton" aria-busy="true" aria-label="Chargement">
    ${sk("30%", 28, ";margin-bottom:12px")}
    <div class="card">${sk("50%", 22)}${sk("70%", 16, ";margin-top:8px")}</div>
    <div class="card">${sk("90%", 16)}${sk("100%", 44, ";margin-top:16px")}${sk("100%", 40, ";margin-top:16px")}</div></div>`,
  logs: `<div class="skeleton" aria-busy="true" aria-label="Chargement">
    ${sk("25%", 28, ";margin-bottom:12px")}
    ${[0, 1, 2].map(() => `<div class="card">${sk("20%", 14)}${sk("60%", 18, ";margin-top:8px")}</div>`).join("")}</div>`,
};
const BINDERS = { profil: bindProfile, connexion: bindLogin, avis: bindFeedback };

async function navigateTo(view, { focus = true, replace = false } = {}) {
  view = VIEW_ALIASES[view] || view;
  if (!VIEWS[view]) view = DEFAULT_VIEW;
  if (!currentUser && !PUBLIC_VIEWS.has(view)) view = "connexion";
  if (location.hash !== `#${view}`) {
    if (replace) history.replaceState(null, "", `#${view}`);
    else history.pushState(null, "", `#${view}`);
  }

  document.body.classList.toggle("logged-out", !currentUser);
  setActiveRail(view);
  document.title = `${VIEWS[view].title} — ${APP_CONFIG.name}`;

  const token = ++renderToken;
  refreshData();
  // Si les données tardent, on montre tout de suite la forme de la page.
  const skeletonTimer = SKELETONS[view] && setTimeout(() => {
    if (token === renderToken) { viewEl.innerHTML = SKELETONS[view]; sizeSkeleton(viewEl); }
  }, 150);
  let html;
  try {
    html = await VIEWS[view].render();
  } catch (e) {
    if (e instanceof ApiError && e.status === 401) {   // session expirée
      currentUser = null;
      return navigateTo("connexion", { replace: true });
    }
    html = `<h1 class="view-title" tabindex="-1">${esc(VIEWS[view].title)}</h1>
      <div class="card"><p class="empty">${esc(e.message || "Erreur inattendue")}</p></div>`;
  }
  clearTimeout(skeletonTimer);
  if (token !== renderToken) return;          // une navigation plus récente a eu lieu

  const dir = menuDirection(previousView, view);
  previousView = view;
  window.scrollTo(0, 0);
  const startSlide = prepareSlide(dir);
  PixelReveal.clear();
  viewEl.innerHTML = html;
  if (BINDERS[view] && viewEl.querySelector("form, button")) BINDERS[view]();
  // pixels : dans le sens du changement de menu (côté sur mobile, vertical sur ordi) ;
  // sans changement de menu, de haut en bas (défilement)
  // sur téléphone, tous les blocs apparaissent d'un coup, sans attendre le défilement
  PixelReveal.watch(viewEl.querySelectorAll("[data-px]"), { menuDir: dir, axis: slideAxis() === "X" ? "x" : "y", all: MOBILE.matches });
  startSlide();

  if (focus) {
    const heading = viewEl.querySelector("h1");
    heading.setAttribute("tabindex", "-1");
    heading.focus({ preventScroll: true });
  }
}

/* liens internes : menu et boutons marqués data-nav */
document.addEventListener("click", (e) => {
  const link = e.target.closest("[data-view], [data-nav]");
  if (!link) return;
  e.preventDefault();
  navigateTo(link.dataset.view || link.dataset.nav);
});

/* Téléphone : le logo disparaît dès qu'on descend et revient tout en haut de la page.
   Le menu, lui, reste flottant. */
const onTopbarScroll = () => document.body.classList.toggle("is-scrolled", scrollY > 8);
addEventListener("scroll", onTopbarScroll, { passive: true });
onTopbarScroll();

addEventListener("popstate", () => navigateTo(location.hash.slice(1), { focus: false }));

/* Retour sur la page sans rechargement (onglet rouvert, page restaurée par Safari,
   connexion faite dans un autre onglet) : l'écran affiché peut être périmé.
   On redemande au serveur qui est connecté, et on ne change d'écran que si ça a changé,
   pour ne pas effacer un formulaire en cours. */
let started = false;
async function recheckSession() {
  if (!started) return;
  let user;
  try { user = await getCurrentUser(); } catch { return; }
  const wasLoggedIn = Boolean(currentUser);
  currentUser = user;
  if (Boolean(user) === wasLoggedIn) {
    // même compte : la page Profil reprend les réglages du serveur
    if (user && calendarPrefsView && document.body.contains(calendarPrefsView.form)) calendarPrefsView.showPrefs(user.prefs);
    return;
  }
  const view = location.hash.slice(1);
  navigateTo(user && (!view || view === "connexion") ? DEFAULT_VIEW : view, { focus: false, replace: true });
}
addEventListener("pageshow", (e) => { if (e.persisted) recheckSession(); });
document.addEventListener("visibilitychange", () => {
  if (document.visibilityState === "visible") recheckSession();
});

/* Garde une page de secours dans le navigateur, affichée si le serveur est éteint (sw.js) */
if ("serviceWorker" in navigator) {
  addEventListener("load", () => navigator.serviceWorker.register("/sw.js").catch(() => {}));
}

async function start() {
  renderFooter();
  try {
    [serverInfo, currentUser] = await Promise.all([getServerInfo(), getCurrentUser()]);
  } catch {
    viewEl.innerHTML = `<div class="card"><p class="empty">Le serveur Cloche ne répond pas. Réessaie dans un instant.</p></div>`;
    return;
  }
  started = true;
  navigateTo(location.hash.slice(1) || DEFAULT_VIEW, { focus: false, replace: true });
}

start();
