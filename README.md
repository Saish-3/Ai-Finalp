# VisioAI — AI Visual Interpretation Assistant

A working prototype for interpreting diagrams, flowcharts, educational images, and screenshots using Google's Gemini vision-capable API.

## Features
- PNG/JPEG image upload through Streamlit.
- FastAPI backend with image validation and `/analyze` endpoint.
- Three prompt strategies: visual identification, relationship extraction, complete interpretation.
- Structured JSON output validated with Pydantic.
- SQLite analysis history.
- Automatic Markdown and PDF reports.
- Five generated sample test images and evaluation templates.

## Setup
Requires Python 3.10+ and a Gemini API key.

```bash
python -m venv .venv
# macOS/Linux
source .venv/bin/activate
# Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -r requirements.txt
cp .env.example .env
```

Edit `.env` and set `GEMINI_API_KEY`. The default model is configurable through `GEMINI_MODEL`; check Google's current model availability in the official documentation.

## Run
Terminal 1:
```bash
uvicorn backend.main:app --reload
```
Terminal 2:
```bash
streamlit run frontend/app.py
```
Open the Streamlit URL (usually http://localhost:8501). API docs: http://127.0.0.1:8000/docs.

## API example
```bash
curl -X POST "http://127.0.0.1:8000/analyze" \
  -F "file=@tests/test_images/01_basic_flowchart.png" \
  -F "prompt_type=complete"
```

## Prompt modes
- `identification`: visible text, shapes, symbols and objects.
- `relationships`: nodes, arrows, direction and branches.
- `complete`: full interpretation with steps, uncertainties and limitations.

## Outputs
Each successful analysis is stored in SQLite and creates `outputs/analysis_<id>.md` and `.pdf`.

## Tests
```bash
python -m unittest discover -s tests -v
```
Unit tests do not call Gemini. For end-to-end testing, use all five sample images and fill in `tests/test_results_template.csv`.

## Limitations
AI interpretations can be wrong, especially with blurry text, dense diagrams, overlapping arrows, unusual notation, and ambiguous connections. Treat output as an assistant interpretation, not ground truth. Do not upload confidential images to a third-party model without permission.
