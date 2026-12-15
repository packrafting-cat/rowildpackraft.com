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
  document.querySelectorAll("[data-year]").forEach((el) => (el.textContent = new Date().getFullYear()));
})();
