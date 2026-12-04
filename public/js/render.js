import { TEXT } from "./text.js";

// The backend validates exactly three bands in metadata.json.
const BAND_COUNT = 3;
const percent = new Intl.NumberFormat("id-ID", { style: "percent", maximumFractionDigits: 0 });

export function formatPercent(value) {
  return percent.format(value);
}

export function getResultElements() {
  const byId = (id) => document.getElementById(id);
  return {
    title: byId("result-title"),
    status: byId("result-status"),
    statusText: byId("status-text"),
    error: byId("result-error"),
    body: byId("result-body"),
    band: byId("band"),
    bandLevel: byId("band-level"),
    bandLabel: byId("band-label"),
    observed: byId("observed-rate"),
    camImage: byId("cam-image"),
    camCaption: byId("cam-caption"),
    camToggle: byId("cam-toggle"),
  };
}

export function showIdle(el) {
  el.error.hidden = true;
  el.body.hidden = true;
  el.status.hidden = false;
  el.statusText.textContent = TEXT.idle;
}

export function showLoading(el) {
  el.error.hidden = true;
  el.body.hidden = true;
  el.status.hidden = false;
  const spinner = document.createElement("span");
  spinner.className = "spinner";
  spinner.setAttribute("aria-hidden", "true");
  el.statusText.replaceChildren(spinner, TEXT.loading);
}

export function showError(el, message) {
  el.body.hidden = true;
  el.status.hidden = true;
  el.error.textContent = message;
  el.error.hidden = false;
  focusResult(el);
}

export function showResult(el, result, originalUrl) {
  el.band.dataset.band = String(result.band_index);
  el.bandLevel.textContent = TEXT.bandLevel(result.band_index, BAND_COUNT);
  el.bandLabel.textContent = result.band;
  renderObservedRate(el.observed, result.observed_rate);

  const overlayUrl = `data:image/png;base64,${result.overlay_png}`;
  el.camToggle.onclick = () => setCamVisible(el, overlayUrl, originalUrl, !isPressed(el.camToggle));
  setCamVisible(el, overlayUrl, originalUrl, true);

  el.status.hidden = true;
  el.error.hidden = true;
  el.body.hidden = false;
  focusResult(el);
}

// Focus alone centres the heading on small screens, pushing the band below the fold; pinning the
// card to the top keeps the F10 disclaimer and the band in view together.
function focusResult(el) {
  el.title.focus({ preventScroll: true });
  el.title.closest(".card").scrollIntoView({ block: "start" });
}

function renderObservedRate(target, rate) {
  if (rate === null || rate === undefined) {
    target.textContent = TEXT.observedMissing;
    return;
  }
  const value = document.createElement("strong");
  value.textContent = formatPercent(rate);
  target.replaceChildren(TEXT.observedPrefix, value, TEXT.observedSuffix);
}

function setCamVisible(el, overlayUrl, originalUrl, visible) {
  const copy = visible ? TEXT.camOn : TEXT.camOff;
  el.camImage.src = visible ? overlayUrl : originalUrl;
  el.camImage.alt = copy.alt;
  el.camCaption.textContent = copy.caption;
  el.camToggle.setAttribute("aria-pressed", String(visible));
}

function isPressed(button) {
  return button.getAttribute("aria-pressed") === "true";
}
