// Presentation only: splash cleanup, scroll reveal and image transitions. It reads the DOM that
// main.js and render.js drive and never changes app state, requests or copy.

const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
const EASE = "cubic-bezier(0.2, 0.7, 0.2, 1)";
// Matches the CSS splash timeline: 900 ms hold plus a 400 ms fade.
const SPLASH_END_MS = 1300;
// First-screen content starts rising while the splash fades, not after it.
const FIRST_REVEAL_MS = 950;
const STAGGER_MS = 80;

function removeSplashWhenDone() {
  const splash = document.querySelector(".splash");
  if (!splash) {
    return;
  }
  const remaining = reducedMotion.matches ? 0 : SPLASH_END_MS - performance.now();
  window.setTimeout(() => splash.remove(), Math.max(0, remaining));
}

function setUpReveal() {
  const targets = document.querySelectorAll("[data-reveal]");
  if (reducedMotion.matches || !("IntersectionObserver" in window) || targets.length === 0) {
    return;
  }
  document.documentElement.classList.add("has-reveal");
  const observer = new IntersectionObserver(
    (entries) => {
      const start = Math.max(0, FIRST_REVEAL_MS - performance.now());
      entries
        .filter((entry) => entry.isIntersecting)
        .forEach((entry, index) => {
          entry.target.style.setProperty("--reveal-delay", `${start + index * STAGGER_MS}ms`);
          entry.target.classList.add("is-revealed");
          // Reveal once: scrolling back up must not replay it.
          observer.unobserve(entry.target);
        });
    },
    { rootMargin: "0px 0px -8% 0px", threshold: 0.05 },
  );
  targets.forEach((target) => observer.observe(target));
}

// render.js swaps the src between the original and the overlay; this softens each swap.
function fadeInOnLoad(image, panel) {
  image.addEventListener("load", () => {
    if (reducedMotion.matches) {
      return;
    }
    image.animate([{ opacity: 0.2, transform: "scale(0.985)" }, { opacity: 1, transform: "none" }], {
      duration: 360,
      easing: EASE,
    });
    sweep(panel);
  });
}

function sweep(panel) {
  panel.animate(
    [
      { opacity: 0, transform: "translateY(-100%)" },
      { opacity: 1, offset: 0.2 },
      { opacity: 0, transform: "translateY(100%)" },
    ],
    { duration: 1100, easing: EASE, pseudoElement: "::after" },
  );
}

function playResultEntrance(body) {
  if (reducedMotion.matches) {
    return;
  }
  Array.from(body.children).forEach((child, index) => {
    child.animate([{ opacity: 0, translate: "0 8px" }, { opacity: 1, translate: "0 0" }], {
      duration: 420,
      delay: index * 60,
      easing: EASE,
      fill: "backwards",
    });
  });
  body.querySelectorAll(".band-meter span").forEach((segment, index) => {
    segment.animate([{ transform: "scaleX(0)" }, { transform: "scaleX(1)" }], {
      duration: 420,
      delay: 160 + index * 90,
      easing: EASE,
      fill: "backwards",
    });
  });
}

function watchResult() {
  const body = document.getElementById("result-body");
  new MutationObserver(() => {
    if (!body.hidden) {
      playResultEntrance(body);
    }
  }).observe(body, { attributes: true, attributeFilter: ["hidden"] });
}

removeSplashWhenDone();
setUpReveal();
watchResult();
fadeInOnLoad(document.getElementById("cam-image"), document.querySelector(".cam"));
fadeInOnLoad(document.getElementById("preview-img"), document.getElementById("preview"));
