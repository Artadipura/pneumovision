import { ApiError, getHealth, getModelInfo, predict } from "./api.js";
import { showModelInfo, showModelInfoError } from "./info.js";
import { getResultElements, showError, showIdle, showLoading, showResult } from "./render.js";
import { fetchSample, getVerdictElements, loadSamples, markPicked, renderSamples, showVerdict } from "./samples.js";
import { SAMPLE_TEXT, TEXT } from "./text.js";

const ALLOWED_TYPES = new Set(["image/jpeg", "image/png"]);

const input = document.getElementById("file-input");
const dropzone = document.getElementById("dropzone");
const preview = document.getElementById("preview");
const previewImage = document.getElementById("preview-img");
const previewName = document.getElementById("preview-name");
const result = getResultElements();
const verdict = getVerdictElements();
let sampleButtons = [];

let previewUrl = null;
let latestRequest = 0;

// `sample` is the samples.json entry when the file came from the gallery, so its label can be shown.
async function analyse(file, sample = null) {
  // Some platforms report an empty type; the server is the authority on format, size and dimensions.
  if (!sample) {
    markPicked(sampleButtons);
  }
  if (file.type && !ALLOWED_TYPES.has(file.type)) {
    showError(result, TEXT.unsupportedType);
    return;
  }
  showPreview(file);
  const requestId = ++latestRequest;
  setBusy(true);
  showLoading(result);
  try {
    const prediction = await predict(file);
    if (requestId === latestRequest) {
      showVerdict(verdict, sample, prediction.band_index);
      showResult(result, prediction, previewUrl);
    }
  } catch (error) {
    if (requestId === latestRequest) {
      showError(result, error instanceof ApiError ? error.message : TEXT.generic);
    }
  } finally {
    if (requestId === latestRequest) {
      setBusy(false);
    }
  }
}

function showPreview(file) {
  if (previewUrl) {
    URL.revokeObjectURL(previewUrl);
  }
  previewUrl = URL.createObjectURL(file);
  previewImage.src = previewUrl;
  previewName.textContent = TEXT.previewCaption(file.name);
  preview.hidden = false;
}

async function trySample(sample) {
  let file;
  try {
    file = await fetchSample(sample);
  } catch {
    markPicked(sampleButtons);
    showError(result, SAMPLE_TEXT.loadFailed);
    return;
  }
  analyse(file, sample);
}

function setBusy(busy) {
  input.disabled = busy;
  for (const button of sampleButtons) {
    button.disabled = busy;
  }
  dropzone.setAttribute("aria-busy", String(busy));
}

input.addEventListener("change", () => {
  const [file] = input.files;
  // Reset so choosing the same file again still fires "change".
  input.value = "";
  if (file) {
    analyse(file);
  }
});

dropzone.addEventListener("dragover", (event) => {
  event.preventDefault();
  dropzone.classList.add("is-dragover");
});

dropzone.addEventListener("dragleave", () => dropzone.classList.remove("is-dragover"));

dropzone.addEventListener("drop", (event) => {
  event.preventDefault();
  dropzone.classList.remove("is-dragover");
  const [file] = event.dataTransfer.files;
  if (file && !input.disabled) {
    analyse(file);
  }
});

// A file dropped outside the drop zone must not navigate away from the page.
window.addEventListener("dragover", (event) => event.preventDefault());
window.addEventListener("drop", (event) => event.preventDefault());

showIdle(result);
loadSamples().then(
  (samples) => {
    if (samples.length) {
      sampleButtons = renderSamples(document.getElementById("sample-list"), samples, trySample);
      document.getElementById("samples").hidden = false;
    }
  },
  () => {},
);
getModelInfo().then(showModelInfo, showModelInfoError);
// A failed health check is not shown here: the upload flow reports server problems itself.
getHealth().then(
  (health) => {
    document.getElementById("dummy-banner").hidden = health.dummy !== true;
  },
  () => {},
);
