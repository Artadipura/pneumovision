import { formatPercent } from "./render.js";
import { INFO_TEXT, LIMITATIONS_ID } from "./text.js";

const decimal = new Intl.NumberFormat("id-ID", { minimumFractionDigits: 3, maximumFractionDigits: 3 });

export function showModelInfo(info) {
  renderSummary(document.getElementById("evaluation-summary"), info);
  renderLimitations(document.getElementById("limitations-list"), info.limitations);
  renderEvaluation(document.querySelector("#evaluation-table tbody"), info.evaluation, info.variant);
  renderCamShare(document.getElementById("cam-share"), info.cam_central_share);
  renderBands(document.querySelector("#bands-table tbody"), info.bands);
}

export function showModelInfoError() {
  const error = document.getElementById("model-info-error");
  error.textContent = INFO_TEXT.loadFailed;
  error.hidden = false;
  document.getElementById("evaluation-summary").textContent = "";
  document.getElementById("limitations-list").replaceChildren();
  document.getElementById("cam-share").textContent = "";
}

function renderSummary(target, info) {
  const shipped = info.evaluation[info.variant];
  if (!shipped) {
    target.textContent = "";
    return;
  }
  target.textContent = INFO_TEXT.evaluationSummary({
    total: info.bands.reduce((sum, band) => sum + band.n, 0),
    auc: decimal.format(shipped.roc_auc),
    sensitivity: shipped.sensitivity === null ? null : formatPercent(shipped.sensitivity),
    specificity: shipped.specificity === null ? null : formatPercent(shipped.specificity),
    v1Share: info.cam_central_share.v1 === null ? null : formatPercent(info.cam_central_share.v1),
    v2Share: info.cam_central_share.v2 === null ? null : formatPercent(info.cam_central_share.v2),
    sizeOnlyAuc: info.evaluation.size_only ? decimal.format(info.evaluation.size_only.roc_auc) : null,
  });
}

function renderLimitations(list, original) {
  // A count mismatch means metadata changed without a matching translation: show the source text.
  const translated = original.length === LIMITATIONS_ID.length;
  const items = original.map((text, i) => {
    const li = document.createElement("li");
    if (translated) {
      li.textContent = LIMITATIONS_ID[i];
    } else {
      const note = document.createElement("span");
      note.className = "original-text";
      note.textContent = ` ${INFO_TEXT.originalTextNote}`;
      li.lang = "en";
      li.append(text, note);
    }
    return li;
  });
  list.replaceChildren(...items);
}

function renderEvaluation(tbody, evaluation, variant) {
  const rows = INFO_TEXT.models
    .filter(([key]) => evaluation[key])
    .map(([key, label]) => {
      const scores = evaluation[key];
      const shipped = key === variant;
      const row = document.createElement("tr");
      if (shipped) {
        row.className = "is-shipped";
      }
      const name = headerCell(label);
      if (shipped) {
        const tag = document.createElement("span");
        tag.className = "tag";
        tag.textContent = INFO_TEXT.shipped;
        name.append(" ", tag);
      }
      row.append(
        name,
        cell(decimal.format(scores.roc_auc)),
        cell(optionalPercent(scores.sensitivity)),
        cell(optionalPercent(scores.specificity)),
      );
      return row;
    });
  tbody.replaceChildren(...rows);
}

function renderCamShare(target, share) {
  if (share.v1 === null || share.v2 === null) {
    target.textContent = INFO_TEXT.camShareMissing;
    return;
  }
  target.textContent = INFO_TEXT.camShare(formatPercent(share.v1), formatPercent(share.v2));
}

function renderBands(tbody, bands) {
  const rows = bands.map((band, index) => {
    const row = document.createElement("tr");
    row.dataset.band = String(index);
    const rate = band.observed_rate === null ? INFO_TEXT.notEnoughData : formatPercent(band.observed_rate);
    const label = headerCell(INFO_TEXT.bandRow(index, band.label));
    label.prepend(bandMeter(bands.length));
    row.append(label, cell(String(band.n)), cell(rate));
    return row;
  });
  tbody.replaceChildren(...rows);
}

// Same mark as the result card, so a tier reads the same everywhere; the text label carries the meaning.
function bandMeter(segments) {
  const meter = document.createElement("span");
  meter.className = "band-meter band-meter-inline";
  meter.setAttribute("aria-hidden", "true");
  meter.append(...Array.from({ length: segments }, () => document.createElement("span")));
  return meter;
}

function optionalPercent(value) {
  return value === null ? INFO_TEXT.notAvailable : formatPercent(value);
}

function headerCell(text) {
  const th = document.createElement("th");
  th.scope = "row";
  th.textContent = text;
  return th;
}

function cell(text) {
  const td = document.createElement("td");
  td.textContent = text;
  return td;
}
