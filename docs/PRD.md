# PneumoVision: product requirements

| | |
|---|---|
| Owner | Syafiq Akmal Fauzan |
| Status | Draft v1 |
| Last updated | 2026-12-04 |

This is the requirements document I work from while building PneumoVision. When the code and this document disagree, I fix one of them rather than let them drift.

## 1. Problem

Pneumonia is a leading cause of death in children under five. Reading chest X-rays depends on radiologists, and outside large hospitals there are not enough of them. The public deep-learning demos I found on pediatric X-rays report near-perfect accuracy and hide that their models learn non-clinical shortcuts: image size, laterality markers, borders.

## 2. What I am building

A public web demo that sorts a pediatric chest X-ray (ages 1–5) into one of three risk bands, shows where the model looked with a class activation map, and states its limitations plainly. I want it to be an honest research demo that anyone can audit, not a diagnostic tool.

## 3. Who it is for

| User | What they need from it |
|---|---|
| Recruiters / reviewers | See an end-to-end AI system that works, is honest, and is engineered properly |
| Students / ML practitioners | Understand shortcut learning and evaluation pitfalls through a live example |
| Clinicians (secondary) | Curiosity only; must never be misled into clinical use |

## 4. Goals

What I hold the demo to:

- G1. Upload an X-ray and get a result in under 3 s (warm instance).
- G2. Every result shows a band, the observed pneumonia rate for that band on held-out data, and a heatmap.
- G3. Limitations and evaluation evidence are reachable from every result.
- G4. Fully free to run (Vercel Hobby), no persistent storage of user images.

## 5. Non-goals

Things I am deliberately not building:

- Diagnosis, treatment advice, or triage recommendations.
- Adult X-rays, lateral views, CT, or other modalities.
- User accounts, history, or storage of uploads.
- On-device training or model updates from user data.

## 6. User stories

1. As a visitor, I upload a JPG/PNG chest X-ray and see the band, its observed pneumonia rate, and a heatmap.
2. As a visitor without an X-ray, I pick a sample image and see the same result.
3. As a visitor, I read why the model can be wrong (shortcut findings, single-centre data).
4. As a reviewer, I see the evaluation numbers and the v1 vs v2 comparison.

## 7. Functional requirements

The tests refer to these IDs.

| ID | Requirement |
|---|---|
| F1 | Accept JPEG/PNG up to 4 MB (under Vercel's ~4.5 MB request body cap); reject other types (415), oversize (413), undecodable or < 128 px images (422). |
| F2 | Preprocess exactly as `artefacts/metadata.json` specifies. Preprocessing parity with training is covered by a test. |
| F3 | Run `pneumovision.onnx` on CPU via onnxruntime; outputs `logit` and `cam`. |
| F4 | Map `sigmoid(logit)` to a band using `bands.low` / `bands.high`. |
| F5 | Return band label, band index, observed pneumonia rate for the band, model variant, and a PNG overlay of the CAM on the preprocessed image (base64). |
| F6 | Raw probability is not shown in the UI. |
| F7 | Provide 4–6 sample images from the public test set with attribution. Deferred from M3 until Q1 is resolved. |
| F8 | Limitations and evaluation page sourced from `metadata.json`. |
| F9 | UI in Bahasa Indonesia, mobile-first. |
| F10 | Every result carries a compact, always-present, non-dismissable note under it: "Hasil ini dihasilkan dari analisis pola visual oleh model AI, dilatih khusus pada rontgen dada anak usia 1–5 tahun. Untuk kepastian, konsultasikan ke dokter." No banner above the page. The backend does not detect out-of-domain images. |

## 8. Non-functional requirements

| ID | Requirement |
|---|---|
| N1 | p95 latency < 3 s warm, < 10 s cold on Vercel Hobby. |
| N2 | Function bundle within Vercel Python limits; no PyTorch at runtime. |
| N3 | Uploaded images are processed in memory and never written to disk or logs. |
| N4 | No secrets required at runtime. |
| N5 | WCAG AA contrast, keyboard operable, visible focus, respects reduced motion. |
| N6 | `pytest` suite passes locally and in CI before deploy. |

## 9. API

`GET /api/health` → `200 {"status": "ok", "model": "<variant>", "dummy": false}`

`dummy` is `true` when the server loaded artefacts from `scripts/make_dummy_artefacts.py` (metadata `"dummy": true`); the UI then shows a warning banner and the server logs a warning at startup.

`POST /api/predict` — `multipart/form-data`, field `file`

```json
{
  "band": "perlu diperiksa",
  "band_index": 1,
  "observed_rate": 0.62,
  "variant": "v2",
  "overlay_png": "<base64>"
}
```

`observed_rate` is `null` when the band has no observations in the held-out data.

Errors: `{"detail": "<message in Indonesian>"}` with 413 / 415 / 422.

`GET /api/model-info` → public slice of `metadata.json` for the limitations and evaluation section (F8). Band thresholds, operating thresholds and calibration parameters are probabilities and are not exposed (F6).

```json
{
  "variant": "v2",
  "bands": [{"label": "perlu diperiksa", "n": 89, "observed_rate": 0.607}],
  "evaluation": {
    "v1": {"roc_auc": 0.958, "sensitivity": 0.964, "specificity": 0.812},
    "v2": {"roc_auc": 0.967, "sensitivity": 0.979, "specificity": 0.782},
    "v1_edges_masked": {"roc_auc": 0.903, "sensitivity": 0.997, "specificity": 0.432},
    "size_only": {"roc_auc": 0.880, "sensitivity": null, "specificity": null}
  },
  "cam_central_share": {"v1": 0.472, "v2": 0.676},
  "limitations": ["Research demo, not a diagnostic device.", "..."]
}
```

`limitations` is returned as written in `metadata.json` (English); the frontend shows an Indonesian translation kept item for item in `public/js/text.js` (F9).

## 10. Model contract

I train on Kaggle with `notebooks/pneumovision.ipynb`, which writes to `artefak_final/`. I copy those files unchanged to `api/artefacts/`:

- `pneumovision.onnx` — input `image [N,3,224,224]` float32; outputs `logit [N]`, `cam [N,7,7]`.
- `metadata.json` — `input` (size, crop, mean, std), `bands` (labels, low, high, observed), `calibration`, `evaluation`, `limitations`.

The backend reads every preprocessing and band parameter from `metadata.json`. Nothing is hard-coded, so a retrained model ships by replacing these two files.

## 11. Success metrics

I consider the project done when:

- Test ROC-AUC of the shipped model reported next to the size-only shortcut baseline.
- Preprocessing parity test passes on ≥ 16 real test images.
- Lighthouse mobile: Performance ≥ 85, Accessibility ≥ 95.
- README lets a stranger reproduce training and deployment.

## 12. Milestones

| | Deliverable |
|---|---|
| M1 | Kaggle commit of the notebook → `artefak_final/` |
| M2 | Backend (`api/`) with tests, runs locally |
| M3 | Frontend (`public/`) wired to the API |
| M4 | Vercel deploy, README, GitHub repo public |

## 13. Risks

| Risk | How I handle it |
|---|---|
| Users treat the output as a diagnosis | Note under every result (F10), no raw probability, bands with observed rates |
| Bundle exceeds Vercel limits | onnxruntime only; fall back to a container host if needed |
| Preprocessing drift between notebook and backend | Single spec in `metadata.json` + parity test |
| Non-X-ray uploads | Size/format checks; the F10 note states the model is trained only on pediatric chest X-rays.<br>Observed with the shipped v2 model (2026-12-04): a pure black image, a pure white image and a synthetic texture all received "indikasi kuat" (observed rate 0.962). |

## 14. Open questions

Still undecided on my side:

- Q1. Confirm dataset licence and attribution text for sample images. Blocks F7.
- Q2. ~~Show the CAM by default or behind a toggle?~~ Resolved (2026-12-04): shown by default, with a toggle to view the uploaded image without the heatmap.
