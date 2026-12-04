// Hero lung illustration: pause control, pausing while off screen, and a pointer-driven 3D tilt.
// The drawing and its loops are CSS and SMIL in index.html; this file only starts and stops them.
import { LUNGS_TEXT } from "./text.js";

const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
const finePointer = window.matchMedia("(hover: hover) and (pointer: fine)");
const MAX_TILT_DEG = 6;
const MAX_SHIFT_PX = 8;

const figure = document.getElementById("lungs");
const panel = figure.querySelector(".lungs-panel");
const svg = figure.querySelector("svg");
const toggle = document.getElementById("lungs-toggle");

let pausedByUser = reducedMotion.matches;
let inView = true;

function applyPlayback() {
  const paused = pausedByUser || !inView || document.hidden;
  figure.classList.toggle("is-paused", paused);
  if (paused) {
    svg.pauseAnimations();
  } else {
    svg.unpauseAnimations();
  }
}

function setUpToggle() {
  // With reduced motion the drawing is static, so there is nothing to pause.
  if (reducedMotion.matches) {
    toggle.hidden = true;
    return;
  }
  toggle.addEventListener("click", () => {
    pausedByUser = !pausedByUser;
    toggle.textContent = pausedByUser ? LUNGS_TEXT.play : LUNGS_TEXT.pause;
    applyPlayback();
  });
}

function watchVisibility() {
  new IntersectionObserver(([entry]) => {
    inView = entry.isIntersecting;
    applyPlayback();
  }).observe(figure);
  document.addEventListener("visibilitychange", applyPlayback);
}

function setTilt(x, y) {
  panel.style.setProperty("--tilt-y", `${x * MAX_TILT_DEG}deg`);
  panel.style.setProperty("--tilt-x", `${-y * MAX_TILT_DEG}deg`);
  panel.style.setProperty("--sx", `${x * MAX_SHIFT_PX}px`);
  panel.style.setProperty("--sy", `${y * MAX_SHIFT_PX}px`);
}

function setUpTilt() {
  if (reducedMotion.matches || !finePointer.matches) {
    return;
  }
  let frame = 0;
  let pointer = null;
  panel.addEventListener("pointermove", (event) => {
    pointer = event;
    if (frame) {
      return;
    }
    frame = requestAnimationFrame(() => {
      frame = 0;
      const box = panel.getBoundingClientRect();
      setTilt((pointer.clientX - box.left) / box.width - 0.5, (pointer.clientY - box.top) / box.height - 0.5);
    });
  });
  panel.addEventListener("pointerleave", () => {
    cancelAnimationFrame(frame);
    frame = 0;
    setTilt(0, 0);
  });
}

setUpToggle();
watchVisibility();
setUpTilt();
applyPlayback();
