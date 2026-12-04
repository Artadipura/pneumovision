// Section navigation: scrolled state, the active section marker and the mobile menu. No app state.
import { NAV_TEXT } from "./text.js";

const header = document.querySelector(".site-header");
const toggle = document.getElementById("nav-toggle");
const menu = document.getElementById("nav-menu");
const links = Array.from(menu.querySelectorAll('a[href^="#"]'));

function watchScrolled() {
  const sentinel = document.getElementById("top");
  new IntersectionObserver(([entry]) => {
    header.classList.toggle("is-scrolled", !entry.isIntersecting);
  }).observe(sentinel);
}

function setActive(id) {
  links.forEach((link) => {
    const active = link.hash === `#${id}`;
    link.classList.toggle("is-active", active);
    if (active) {
      link.setAttribute("aria-current", "location");
    } else {
      link.removeAttribute("aria-current");
    }
  });
}

// A section counts as current while it crosses a thin band just above the middle of the viewport.
// Upload and result sit side by side on wide screens, so when both cross, the one last linked to wins.
function watchSections() {
  const sections = links.map((link) => document.getElementById(link.hash.slice(1))).filter(Boolean);
  const crossing = new Set();
  const update = () => {
    const current =
      sections.find((section) => crossing.has(section.id) && `#${section.id}` === window.location.hash) ??
      sections.find((section) => crossing.has(section.id));
    setActive(current ? current.id : null);
  };
  const observer = new IntersectionObserver(
    (entries) => {
      entries.forEach((entry) => {
        if (entry.isIntersecting) {
          crossing.add(entry.target.id);
        } else {
          crossing.delete(entry.target.id);
        }
      });
      update();
    },
    { rootMargin: "-40% 0px -55% 0px" },
  );
  sections.forEach((section) => observer.observe(section));
  window.addEventListener("hashchange", update);
}

function isMenuOpen() {
  return toggle.getAttribute("aria-expanded") === "true";
}

function setMenuOpen(open) {
  toggle.setAttribute("aria-expanded", String(open));
  toggle.setAttribute("aria-label", open ? NAV_TEXT.close : NAV_TEXT.open);
  menu.classList.toggle("is-open", open);
}

function setUpMenu() {
  toggle.addEventListener("click", () => setMenuOpen(!isMenuOpen()));
  menu.addEventListener("click", (event) => {
    if (event.target.closest("a")) {
      setMenuOpen(false);
    }
  });
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && isMenuOpen()) {
      setMenuOpen(false);
      toggle.focus();
    }
  });
  document.addEventListener("click", (event) => {
    if (isMenuOpen() && !event.target.closest(".site-nav")) {
      setMenuOpen(false);
    }
  });
}

watchScrolled();
watchSections();
setUpMenu();
