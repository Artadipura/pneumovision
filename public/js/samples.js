import { SAMPLE_TEXT } from "./text.js";

const SAMPLE_DIR = "samples/";
// Tier 2 ("perlu diperiksa") starts at the threshold picked for 98% sensitivity, so a screening
// reading treats it as flagged, like tier 3.
const FLAGGED_FROM_BAND = 1;

export async function loadSamples() {
  const response = await fetch(`${SAMPLE_DIR}samples.json`);
  if (!response.ok) {
    throw new Error(`samples.json: HTTP ${response.status}`);
  }
  const { samples } = await response.json();
  return samples.filter((sample) => sample.label in SAMPLE_TEXT.labels);
}

export function renderSamples(list, samples, onPick) {
  const buttons = samples.map((sample, index) => {
    const image = document.createElement("img");
    image.src = SAMPLE_DIR + sample.file;
    image.alt = SAMPLE_TEXT.thumbAlt(index);
    image.width = 160;
    image.height = 160;
    image.loading = "lazy";
    image.decoding = "async";

    const caption = document.createElement("span");
    caption.className = "sample-label";
    caption.textContent = SAMPLE_TEXT.labels[sample.label];

    const button = document.createElement("button");
    button.type = "button";
    button.className = "sample-button";
    button.setAttribute("aria-pressed", "false");
    button.append(image, caption);
    button.addEventListener("click", () => {
      markPicked(buttons, button);
      onPick(sample);
    });

    const item = document.createElement("li");
    item.append(button);
    list.append(item);
    return button;
  });
  return buttons;
}

export function markPicked(buttons, picked = null) {
  for (const button of buttons) {
    button.setAttribute("aria-pressed", String(button === picked));
  }
}

export async function fetchSample(sample) {
  const response = await fetch(SAMPLE_DIR + sample.file);
  if (!response.ok) {
    throw new Error(`${sample.file}: HTTP ${response.status}`);
  }
  const blob = await response.blob();
  return new File([blob], sample.file, { type: blob.type || "image/jpeg" });
}

export function getVerdictElements() {
  const byId = (id) => document.getElementById(id);
  return { box: byId("sample-verdict"), actual: byId("sample-actual"), outcome: byId("sample-outcome") };
}

export function showVerdict(el, sample, bandIndex) {
  if (!sample) {
    el.box.hidden = true;
    return;
  }
  const flagged = bandIndex >= FLAGGED_FROM_BAND;
  const correct = flagged === (sample.label === "PNEUMONIA");
  el.actual.textContent = SAMPLE_TEXT.actual(SAMPLE_TEXT.labels[sample.label]);
  el.outcome.textContent = SAMPLE_TEXT.outcome[sample.label][correct];
  el.box.dataset.correct = String(correct);
  el.box.hidden = false;
}
