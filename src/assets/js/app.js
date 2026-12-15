// Rowild Packraft – web estática: solo el menú móvil y el año del pie.
(() => {
  const toggle = document.querySelector(".navtoggle");
  const nav = document.getElementById("nav");
  toggle?.addEventListener("click", () => {
    const abierto = nav.classList.toggle("is-open");
    toggle.setAttribute("aria-expanded", abierto);
  });
  // Cerrar los desplegables al abrir otro o al pulsar fuera
  const menus = [...document.querySelectorAll(".nav__item")];
  menus.forEach((d) => d.addEventListener("toggle", () => {
    if (d.open) menus.forEach((o) => o !== d && (o.open = false));
  }));
  document.addEventListener("click", (e) => {
    if (!e.target.closest(".nav__item")) menus.forEach((d) => (d.open = false));
  });
  // Enlaces a otras webs: siempre en una pestaña nueva
  document.querySelectorAll('a[href^="http"]').forEach((a) => {
    if (a.hostname !== location.hostname) {
      a.target = "_blank";
      a.rel = "noopener noreferrer";
    }
  });
  // Visor de fotos: clic en una imagen del contenido → grande, con navegación por la galería
  const fotos = [...document.querySelectorAll(".content img")].filter((i) => !i.closest("a"));
  if (fotos.length) {
    const ES = document.documentElement.lang === "es";
    const caja = document.createElement("div");
    caja.className = "visor";
    caja.setAttribute("role", "dialog");
    caja.setAttribute("aria-modal", "true");
    caja.hidden = true;
    caja.innerHTML = `
      <button class="visor__btn visor__cerrar" aria-label="${ES ? "Cerrar" : "Close"}">×</button>
      <button class="visor__btn visor__ant" aria-label="${ES ? "Anterior" : "Previous"}">‹</button>
      <figure class="visor__fig"><img alt=""><figcaption></figcaption></figure>
      <button class="visor__btn visor__sig" aria-label="${ES ? "Siguiente" : "Next"}">›</button>`;
    document.body.append(caja);
    const img = caja.querySelector("img"), pie = caja.querySelector("figcaption");
    let actual = 0, origen = null;
    const mostrar = (i) => {
      actual = (i + fotos.length) % fotos.length;
      img.src = fotos[actual].currentSrc || fotos[actual].src;
      img.alt = fotos[actual].alt || "";
      const alt = fotos[actual].alt || "";
      const util = alt && /\s/.test(alt.trim()); // los "alt" tipo nombre-de-fichero no aportan nada
      pie.textContent = `${actual + 1} / ${fotos.length}` + (util ? ` · ${alt}` : "");
      caja.querySelectorAll(".visor__ant, .visor__sig").forEach((b) => (b.hidden = fotos.length < 2));
      // precargar las vecinas
      [actual + 1, actual - 1].forEach((j) => { const f = fotos[(j + fotos.length) % fotos.length]; if (f) new Image().src = f.src; });
    };
    const abrir = (i) => { origen = document.activeElement; mostrar(i); caja.hidden = false; document.body.style.overflow = "hidden"; caja.querySelector(".visor__cerrar").focus(); };
    const cerrar = () => { caja.hidden = true; document.body.style.overflow = ""; origen?.focus?.(); };
    fotos.forEach((f, i) => {
      f.classList.add("ampliable");
      f.tabIndex = 0;
      f.addEventListener("click", () => abrir(i));
      f.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); abrir(i); } });
    });
    caja.querySelector(".visor__cerrar").addEventListener("click", cerrar);
    caja.querySelector(".visor__ant").addEventListener("click", (e) => { e.stopPropagation(); mostrar(actual - 1); });
    caja.querySelector(".visor__sig").addEventListener("click", (e) => { e.stopPropagation(); mostrar(actual + 1); });
    caja.addEventListener("click", (e) => { if (e.target === caja || e.target.classList.contains("visor__fig")) cerrar(); });
    document.addEventListener("keydown", (e) => {
      if (caja.hidden) return;
      if (e.key === "Escape") cerrar();
      if (e.key === "ArrowLeft") mostrar(actual - 1);
      if (e.key === "ArrowRight") mostrar(actual + 1);
    });
    let x0 = null;
    caja.addEventListener("touchstart", (e) => (x0 = e.touches[0].clientX), { passive: true });
    caja.addEventListener("touchend", (e) => {
      if (x0 === null) return;
      const dx = e.changedTouches[0].clientX - x0;
      if (Math.abs(dx) > 40) mostrar(actual + (dx < 0 ? 1 : -1));
      x0 = null;
    });
  }

  document.querySelectorAll("[data-year]").forEach((el) => (el.textContent = new Date().getFullYear()));
})();
