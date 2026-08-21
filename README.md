# CollegeCompass

A working prototype: a college recommendation engine (score/rank + location +
interests → best-fit degree & college) plus an analytics dashboard, scoped to
Karnataka engineering admissions (KCET/COMEDK).

## What's included
- `backend/data/build_colleges.py`, `build_cutoffs.py` — generate the datasets
  (already run; `colleges.csv` and `cutoffs.csv` are included)
- `backend/recommend.py` — the recommendation engine (rule-based, weighted,
  fully explainable — no black-box ML)
- `backend/main.py` — FastAPI server: `/recommend`, `/explain`, `/ask`,
  `/analytics/*`
- `frontend/index.html` — a single-file React (via CDN) UI: recommendation
  form, results with a "rank ladder" visual, a dashboard with charts, and a
  natural-language ask box. No build step — just open it in a browser.

## About the data — read this before your viva
Cutoff numbers are a mix of:
- **Real anchor points**, pulled from public reporting on COMEDK UGET 2025
  Round 4 (e.g. MSRIT CSE ≈ 3,422, RVCE CSE ≈ 6,429, JSS STU CSE ≈ 2,384),
  marked `data_source = real`
- **Calibrated estimates** for every other college/branch/year/round,
  built from tier-based multipliers anchored to those real points, marked
  `data_source = estimated`

This is clearly labeled in the CSV and surfaced in the UI (small tag next to
each cutoff). Swap in official COMEDK/KEA PDF data for a production version —
see the "Next steps" section below.

College attribute data (fees, placement %, package, rating) is estimated
based on general public reputation/tiering, not scraped from an official
source — also flagged for the same reason.

## Running it

### 1. Backend
```bash
cd backend
pip install -r requirements.txt
uvicorn main:app --port 8123
```
Runs at `http://127.0.0.1:8123`. Visit `http://127.0.0.1:8123/docs` for the
interactive API docs (FastAPI auto-generates this).

Optional — to make `/explain` and `/ask` use real AI responses instead of
the built-in fallback, set a free Gemini API key before starting the server:
```bash
# Get your free key (no credit card) at: https://aistudio.google.com/app/apikey
# Free tier: 1,500 requests/day, 15 RPM — more than enough for a demo/viva.

export GEMINI_API_KEY=AIza...       # Mac/Linux
set GEMINI_API_KEY=AIza...          # Windows cmd
$env:GEMINI_API_KEY="AIza..."       # Windows PowerShell

uvicorn main:app --port 8123
```
Without a key, both endpoints still work using clear rule-based fallbacks
(templated explanations, keyword-based answers) — nothing breaks.

### 2. Frontend
Just open `frontend/index.html` directly in a browser (double-click it, or
`open frontend/index.html` on Mac / `start frontend/index.html` on Windows).
It talks to the backend at `127.0.0.1:8123` — keep the backend running.

## Regenerating the data
```bash
cd backend/data
python3 build_colleges.py
python3 build_cutoffs.py
```
Edit the tier lists / anchor points in those two scripts to add colleges or
update real cutoff numbers as you source them.

## Tuning the recommendation logic
Everything lives in `backend/recommend.py`:
- `INTEREST_TO_BRANCHES` — which interests map to which branches
- `WEIGHTS` — how much eligibility/location/degree-match/value each count
- `BUCKET_THRESHOLDS` — where Safe/Moderate/Ambitious cut off

## Next steps for a production version
1. Replace `build_cutoffs.py`'s estimated rows with real COMEDK/KEA PDF data
   (parse with `pdfplumber`; the CSV schema is already set up for this —
   just overwrite `estimated` rows with `real` ones as you get them)
2. Move from CSV to SQLite once the dataset grows past a few thousand rows
3. Add auth / rate limiting before deploying `main.py` publicly (CORS is
   currently wide open for local dev)
4. Consider a small interest-classifier (instead of the rule-based lookup)
   if you collect enough labeled interest→degree data
