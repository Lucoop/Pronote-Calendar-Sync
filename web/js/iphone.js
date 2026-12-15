/* <iphone-preview> : aperçu d'iPhone 17 Pro avec le cadre officiel d'Apple
   (Apple Design Resources, « Product Bezels »), utilisé tel quel.

   Utilisation :
     <iphone-preview src="img/capture.webp" alt="Ce que montre la capture"></iphone-preview>
     <iphone-preview alt="Vue Épuré"></iphone-preview>          → emplacement « Capture à venir »
     <iphone-preview><div class="ip-screen">…</div></iphone-preview>  → écran recréé en HTML

   Changer l'attribut src (ou alt) remplace la capture sans recharger la page.
   La position de l'écran est mesurée dans le PNG et se règle dans styles.css
   (section « iPhone 17 Pro ») ; ce script ne fait que poser les éléments. */
(() => {
  "use strict";

  const BEZEL = "img/iphone-17-pro-1350.webp";
  const BEZEL_SET = "img/iphone-17-pro-675.webp 675w, img/iphone-17-pro-1350.webp 1350w";

  class IphonePreview extends HTMLElement {
    static get observedAttributes() { return ["src", "alt"]; }

    connectedCallback() {
      if (!this.bezel) {
        this.bezel = document.createElement("img");
        this.bezel.className = "ip-bezel";
        this.bezel.src = BEZEL;
        this.bezel.srcset = BEZEL_SET;
        this.bezel.alt = "";
        this.bezel.decoding = "async";
        this.bezel.draggable = false;
        this.bezel.setAttribute("aria-hidden", "true");
        this.update();
        this.append(this.bezel);
        this.sizeBezel();
        new ResizeObserver(() => this.sizeBezel()).observe(this);
      }
    }

    attributeChangedCallback() { if (this.bezel) this.update(); }

    // le navigateur choisit la bonne image du cadre (nette sur Retina)
    sizeBezel() {
      const w = Math.round(this.getBoundingClientRect().width);
      if (w) this.bezel.sizes = `${w}px`;
    }

    update() {
      const src = this.getAttribute("src");
      const alt = this.getAttribute("alt") || "";
      let screen = this.querySelector(":scope > .ip-screen");
      // écran recréé en HTML : on n'y touche pas
      if (screen && !screen.matches(".ip-auto")) return;
      if (!screen) {
        screen = document.createElement("div");
        screen.className = "ip-screen ip-auto";
        this.prepend(screen);
      }
      screen.replaceChildren();
      if (src) {
        screen.classList.remove("is-placeholder");
        screen.removeAttribute("role");
        screen.removeAttribute("aria-label");
        const img = document.createElement("img");
        img.className = "ip-shot";
        img.src = src;
        img.alt = alt;
        img.width = 1206;
        img.height = 2622;
        img.loading = "lazy";
        img.decoding = "async";
        screen.append(img);
      } else {
        screen.classList.add("is-placeholder");
        screen.setAttribute("role", "img");
        screen.setAttribute("aria-label", `Capture à venir : ${alt}`);
        const label = document.createElement("span");
        label.className = "ph-label";
        label.append("Capture à venir");
        const small = document.createElement("small");
        small.textContent = alt;
        label.append(small);
        screen.append(label);
      }
    }
  }

  customElements.define("iphone-preview", IphonePreview);
})();
