/* <ios-notification> : une notification de l'app Calendrier sur l'écran verrouillé
   d'iOS 26, en Liquid Glass (flou, saturation, reflets sur les bords, ombre douce,
   réfraction des bords dans Chrome et Edge ; un fond opaque si le navigateur ne
   sait pas flouter). Styles dans ios.css.

     <ios-notification theme="dark" day="Mar." date="15"
       title="ANGLAIS LV · E34 (pc-vid)" time="aujourd'hui à 17:05"
       place="E34 (pc-vid)" in="dans 15 min"></ios-notification>

   Changer un attribut met le texte à jour ; arrive() rejoue l'entrée (sauf si le
   système demande moins d'animations). */
(() => {
  "use strict";

  const still = matchMedia("(prefers-reduced-motion: reduce)");
  // backdrop-filter: url(#…) ne marche que dans Chromium ; ailleurs on s'en passe
  const lens = !!navigator.userAgentData && CSS.supports("backdrop-filter", "url(#in-lens) blur(2px)");
  let defs = null;

  // filtre SVG de la lentille, ajouté une seule fois à la page
  function lensFilter() {
    if (defs) return;
    const NS = "http://www.w3.org/2000/svg";
    defs = document.createElementNS(NS, "svg");
    defs.setAttribute("class", "in-lens-defs");
    defs.setAttribute("aria-hidden", "true");
    const filter = document.createElementNS(NS, "filter");
    filter.id = "in-lens";
    filter.setAttribute("x", "0");
    filter.setAttribute("y", "0");
    filter.setAttribute("width", "1");
    filter.setAttribute("height", "1");
    filter.setAttribute("color-interpolation-filters", "sRGB");
    const map = document.createElementNS(NS, "feImage");
    map.setAttribute("href", new URL("img/lens-map.png", document.baseURI).href);
    map.setAttribute("preserveAspectRatio", "none");
    map.setAttribute("result", "map");
    const move = document.createElementNS(NS, "feDisplacementMap");
    move.setAttribute("in", "SourceGraphic");
    move.setAttribute("in2", "map");
    move.setAttribute("scale", "26");
    move.setAttribute("xChannelSelector", "R");
    move.setAttribute("yChannelSelector", "G");
    filter.append(map, move);
    defs.append(filter);
    document.body.append(defs);
  }

  const el = (tag, cls, text) => {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text != null) n.textContent = text;
    return n;
  };

  class IosNotification extends HTMLElement {
    static get observedAttributes() { return ["theme", "day", "date", "title", "time", "place", "in"]; }

    connectedCallback() {
      if (!this.built) this.build();
      this.update();
    }

    attributeChangedCallback() { if (this.built) this.update(); }

    build() {
      this.built = true;
      this.classList.add("ios", "in");
      if (lens) { lensFilter(); this.classList.add("has-lens"); }
      this.glass = el("span", "in-glass");
      this.glass.setAttribute("aria-hidden", "true");
      this.app = el("span", "in-app");
      this.app.setAttribute("aria-hidden", "true");
      this.appDay = el("small");
      this.appDate = el("b");
      this.app.append(this.appDay, this.appDate);
      this.text = el("span", "in-text");
      this.titleEl = el("b");
      this.timeEl = el("span");
      this.placeEl = el("span");
      this.text.append(this.titleEl, this.timeEl, this.placeEl);
      this.inEl = el("span", "in-in");
      this.append(this.glass, this.app, this.text, this.inEl);
    }

    update() {
      const a = (n) => this.getAttribute(n) || "";
      this.classList.toggle("is-light", a("theme") === "light");
      this.appDay.textContent = a("day");
      this.appDate.textContent = a("date");
      this.titleEl.textContent = a("title");
      this.timeEl.textContent = a("time");
      this.placeEl.textContent = a("place");
      this.placeEl.hidden = !a("place");
      this.inEl.textContent = a("in");
      this.setAttribute("role", "group");
      this.setAttribute("aria-label",
        `Notification Calendrier : ${a("title")}, ${a("time")}${a("place") ? `, ${a("place")}` : ""}, ${a("in")}`);
    }

    arrive() {
      if (still.matches) return;
      this.classList.remove("is-arriving");
      void this.offsetWidth;            // relance l'animation
      this.classList.add("is-arriving");
    }
  }

  customElements.define("ios-notification", IosNotification);
})();
