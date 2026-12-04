# PneumoVision

PneumoVision is a research demo I built that sorts a pediatric chest X-ray (ages 1 to 5) into one of three risk bands and shows where the model looked. It is not a diagnostic tool, and the page says so under every result.

## Why I built it

Pneumonia is a leading cause of death in children under five, and reading chest X-rays depends on radiologists who are scarce outside large hospitals. Most public deep-learning demos on pediatric X-rays report near-perfect accuracy and say nothing about the shortcuts their models learn: image size, laterality markers, film borders. I wanted a demo that works end to end and is honest about where it fails.

## How it works

- I fine-tuned an ImageNet-pretrained ResNet18 (full fine-tune) in `notebooks/pneumovision.ipynb` on Kaggle, then exported it to ONNX. The training data is the Kermany, Zhang and Goldbaum (2018) pediatric chest X-ray set from a single hospital in Guangzhou.
- The first version (v1) leaned on image edges and film labels. Masking the edges dropped its test ROC-AUC from 0.958 to 0.903. The shipped version (v2) only sees the central part of the image, and the share of its attention on the chest area went from 47% to 68%.
- The backend is FastAPI on Vercel. It preprocesses the upload exactly as `api/artefacts/metadata.json` specifies, runs `pneumovision.onnx` on CPU with onnxruntime, maps the score to a band and returns a class activation map (CAM) overlay. No PyTorch at runtime. Uploads stay in memory and are never written to disk or logs.
- The frontend is plain HTML, CSS and JavaScript in `public/`, with no build step. All UI text is in Bahasa Indonesia.
- Instead of a probability, each result shows its band and how often images in that band were actually pneumonia on held-out data:

| Band | Test images | Actually pneumonia |
|---|---|---|
| tidak terlihat indikasi | 194 | 4% |
| perlu diperiksa | 89 | 61% |
| indikasi kuat | 341 | 96% |

On the 624 held-out test images, v2 reaches ROC-AUC 0.967, sensitivity 98% and specificity 78%.

## Running it

```
python -m venv .venv
.venv\Scripts\activate            # macOS/Linux: source .venv/bin/activate
pip install -r requirements-dev.txt
uvicorn api.index:app --reload
```

The app serves the frontend at `http://127.0.0.1:8000` and the API under `/api` (`/api/health`, `/api/predict`, `/api/model-info`). Tests run with `pytest -q`.

The real model lives in `api/artefacts/`. Without it, `scripts/make_dummy_artefacts.py` generates dummy artefacts, and the page then shows a warning that results are meaningless.

Deployment is Vercel: `vercel.json` routes `/api/*` to `api/index.py` as a Python 3.12 function and serves everything else from `public/`.

## Limitations

- It is a research demo, not a diagnostic device.
- All data comes from one hospital, from children aged 1 to 5. I have not tested it on data from anywhere else.
- Validation scores are near perfect but test scores are lower, because the validation images share their acquisition with the training images.
- Image size alone reaches ROC-AUC 0.880 on the test set, so the dataset can be solved without looking at the lungs. v2 reduces that dependence but does not remove it.
- Band thresholds and calibration were set on the same test data reported here, using a 2-fold, patient-grouped cross-fit. AUC shifts by about 0.015 between retraining runs.
- The backend does not detect images that are not chest X-rays. A pure black image, a pure white image and a synthetic texture all came back as "indikasi kuat".
- Uploads are limited to 4 MB to stay under Vercel's request body cap.

Requirements and design decisions are in `docs/PRD.md`.
