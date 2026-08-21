import os
import re
from collections import defaultdict
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from recommend import Engine, template_explanation, STREAM_ELIGIBLE

app = FastAPI(title="CollegeCompass API — All Streams After 12th")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

FRONTEND_DIR = Path(__file__).parent.parent / "frontend"
app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")

@app.get("/")
def serve_frontend():
    return FileResponse(str(FRONTEND_DIR / "index.html"))

engine = Engine()

GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY")
GEMINI_MODEL   = "gemini-1.5-flash"


# ---------------------------------------------------------------------------
# Request models
# ---------------------------------------------------------------------------
class RecommendRequest(BaseModel):
    marks_pct:      float           # 12th marks percentage, e.g. 85.5
    stream:         str             # "PCM", "PCB", "Commerce", "Arts"
    category:       str = "GM"      # "GM", "OBC", "SC", "ST"
    area:           str = "Urban"   # "Rural" or "Urban"
    interests:      list[str] = []
    city:           str = "Anywhere"
    budget:         int | None = None
    top_n:          int = 12


class ExplainRequest(BaseModel):
    marks_pct:      float
    recommendation: dict


class AskRequest(BaseModel):
    question: str


class CompareRequest(BaseModel):
    colleges: list[dict]   # list of {"college": "...", "course": "..."}


# ---------------------------------------------------------------------------
# /recommend
# ---------------------------------------------------------------------------
@app.post("/recommend")
def recommend(req: RecommendRequest):
    stream = req.stream.upper().strip()
    if stream not in ("PCM", "PCB", "COMMERCE", "ARTS"):
        raise HTTPException(400, "stream must be PCM, PCB, Commerce, or Arts")
    category = req.category.upper().strip()
    if category not in ("GM", "OBC", "SC", "ST"):
        raise HTTPException(400, "category must be GM, OBC, SC, or ST")

    results = engine.recommend(
        marks_pct = req.marks_pct,
        stream    = stream,
        category  = category,
        area      = req.area,
        interests = req.interests,
        city      = req.city,
        budget    = req.budget,
        top_n     = req.top_n,
    )
    return {"count": len(results), "results": results}


# ---------------------------------------------------------------------------
# /explain
# ---------------------------------------------------------------------------
def _call_gemini(prompt: str) -> str | None:
    if not GEMINI_API_KEY:
        return None
    try:
        import requests
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{GEMINI_MODEL}:generateContent?key={GEMINI_API_KEY}"
        )
        resp = requests.post(
            url,
            json={"contents": [{"parts": [{"text": prompt}]}]},
            timeout=15,
        )
        resp.raise_for_status()
        return resp.json()["candidates"][0]["content"]["parts"][0]["text"].strip()
    except Exception as e:
        print("Gemini API call failed:", e)
    return None


@app.post("/explain")
def explain(req: ExplainRequest):
    rec = req.recommendation
    prompt = (
        f"A student with {req.marks_pct}% marks in 12th is considering "
        f"{rec.get('college')} for {rec.get('course')} ({rec.get('course_type')}). "
        f"Entry exam: {rec.get('entry_exam')}. City: {rec.get('city')}. "
        f"Classified as '{rec.get('bucket')}'. Fees: ₹{rec.get('fees_per_year')}/year. "
        f"Placement: {rec.get('placement_pct')}%, avg package {rec.get('avg_placement_lpa')} LPA. "
        "In 2-3 sentences, explain in plain encouraging language why this is a good option. "
        "Mention the entry exam the student needs to take. Do not invent numbers."
    )
    ai_text = _call_gemini(prompt)
    if ai_text:
        return {"explanation": ai_text, "source": "gemini"}
    return {"explanation": template_explanation(rec, req.marks_pct), "source": "template"}


# ---------------------------------------------------------------------------
# /compare — side-by-side college comparison
# ---------------------------------------------------------------------------
@app.post("/compare")
def compare(req: CompareRequest):
    results = []
    for item in req.colleges[:4]:   # max 4
        key = (item.get("college", "").strip(), item.get("course", "").strip())
        info = engine.colleges.get(key)
        if not info:
            results.append({"college": key[0], "course": key[1], "found": False})
            continue
        # Latest cutoffs for GM category
        cutoffs = {}
        for row in engine.cutoffs:
            if row["college"].strip() == key[0] and row["course"].strip() == key[1] \
               and row["year"] == "2025":
                cat = row["category"].strip()
                cutoffs[cat] = {
                    "cutoff_score": row["cutoff_score"],
                    "cutoff_type":  row["cutoff_type"],
                    "entry_exam":   row["entry_exam"],
                    "min_marks_pct": row["min_marks_pct"],
                }
        results.append({
            "found":             True,
            "college":           key[0],
            "course":            key[1],
            "course_type":       info.get("course_type", ""),
            "city":              info.get("city", ""),
            "fees_per_year":     info.get("fees_per_year", ""),
            "placement_pct":     info.get("placement_pct", ""),
            "avg_placement_lpa": info.get("avg_placement_lpa", ""),
            "nirf_rank":         info.get("nirf_rank", ""),
            "rating":            info.get("rating", ""),
            "entry_exam":        info.get("entry_exam", ""),
            "website":           info.get("website", ""),
            "cutoffs":           cutoffs,
        })
    return {"count": len(results), "results": results}


# ---------------------------------------------------------------------------
# /ask — natural language Q&A over the dataset
# ---------------------------------------------------------------------------
def _colleges_by_type(course_type: str) -> list[dict]:
    seen = set()
    results = []
    for (col, course), info in engine.colleges.items():
        if info["course_type"].strip().lower() == course_type.lower() and col not in seen:
            seen.add(col)
            results.append({
                "college": col,
                "course": course,
                "city": info["city"],
                "fees_per_year": info["fees_per_year"],
                "entry_exam": info["entry_exam"],
                "nirf_rank": info.get("nirf_rank", ""),
            })
    return sorted(results, key=lambda x: (x["nirf_rank"] == "" or x["nirf_rank"] is None, x["nirf_rank"]))[:10]


def _top_by_placement() -> list[dict]:
    results = []
    for (col, course), info in engine.colleges.items():
        try:
            pct = float(info.get("placement_pct") or 0)
            lpa = float(info.get("avg_placement_lpa") or 0)
        except ValueError:
            continue
        if pct > 0:
            results.append({"college": col, "course": course, "placement_pct": pct,
                             "avg_placement_lpa": lpa, "fees_per_year": info["fees_per_year"]})
    return sorted(results, key=lambda x: x["placement_pct"], reverse=True)[:8]


def _cheapest_colleges() -> list[dict]:
    results = []
    for (col, course), info in engine.colleges.items():
        try:
            fees = float(info["fees_per_year"])
        except ValueError:
            continue
        results.append({"college": col, "course": course, "city": info["city"],
                         "fees_per_year": fees, "course_type": info["course_type"]})
    return sorted(results, key=lambda x: x["fees_per_year"])[:8]


def _cutoffs_for_category(course_type: str, category: str = "GM") -> list[dict]:
    results = []
    for row in engine.cutoffs:
        col_key = (row["college"].strip(), row["course"].strip())
        col = engine.colleges.get(col_key)
        if not col:
            continue
        if col["course_type"].strip().lower() != course_type.lower():
            continue
        if row["category"].strip() != category:
            continue
        if row["year"] != "2025":
            continue
        results.append({
            "college": row["college"],
            "course":  row["course"],
            "category": row["category"],
            "cutoff_score": row["cutoff_score"],
            "cutoff_type":  row["cutoff_type"],
            "entry_exam":   row["entry_exam"],
            "min_marks_pct": row["min_marks_pct"],
        })
    return results[:10]


SAFE_INTENTS = {
    "engineering_colleges": lambda **kw: _colleges_by_type("Engineering"),
    "medical_colleges":     lambda **kw: _colleges_by_type("Medical"),
    "law_colleges":         lambda **kw: _colleges_by_type("Law"),
    "nursing_colleges":     lambda **kw: _colleges_by_type("Nursing"),
    "pharmacy_colleges":    lambda **kw: _colleges_by_type("Pharmacy"),
    "bca_colleges":         lambda **kw: _colleges_by_type("BCA"),
    "bsc_colleges":         lambda **kw: _colleges_by_type("BSc"),
    "bba_colleges":         lambda **kw: _colleges_by_type("BBA"),
    "bcom_colleges":        lambda **kw: _colleges_by_type("BCom"),
    "ba_colleges":          lambda **kw: _colleges_by_type("BA"),
    "architecture_colleges":lambda **kw: _colleges_by_type("Architecture"),
    "best_placement":       lambda **kw: _top_by_placement(),
    "cheapest_colleges":    lambda **kw: _cheapest_colleges(),
    "cutoffs_by_type":      lambda course_type="Engineering", category="GM", **kw:
                                _cutoffs_for_category(course_type, category),
}


def _classify_intent(question: str):
    q = question.lower()

    if re.search(r"engineering|b\.?e\b|b\.?tech", q):
        return "engineering_colleges", {}
    if re.search(r"mbbs|medical|doctor|neet", q):
        return "medical_colleges", {}
    if re.search(r"\blaw\b|llb|clat", q):
        return "law_colleges", {}
    if re.search(r"nursing|b\.?sc.*nurs", q):
        return "nursing_colleges", {}
    if re.search(r"pharma|b\.?pharm", q):
        return "pharmacy_colleges", {}
    if re.search(r"\bbca\b|computer application", q):
        return "bca_colleges", {}
    if re.search(r"\bb\.?sc\b|bachelor.*science", q):
        return "bsc_colleges", {}
    if re.search(r"\bbba\b|business admin", q):
        return "bba_colleges", {}
    if re.search(r"\bb\.?com\b|commerce", q):
        return "bcom_colleges", {}
    if re.search(r"\bb\.?a\b|bachelor.*arts", q):
        return "ba_colleges", {}
    if re.search(r"architect", q):
        return "architecture_colleges", {}
    if re.search(r"placement|package|salary", q):
        return "best_placement", {}
    if re.search(r"cheap|affordable|low.*fee|inexpensive", q):
        return "cheapest_colleges", {}
    if re.search(r"cutoff|rank|score|eligib", q):
        for ct in ["Engineering", "Medical", "Law", "Nursing", "Pharmacy",
                   "BCA", "BSc", "BBA", "BCom", "BA", "Architecture"]:
            if ct.lower() in q:
                cat = "OBC" if "obc" in q else "SC" if " sc " in q else "ST" if " st " in q else "GM"
                return "cutoffs_by_type", {"course_type": ct, "category": cat}

    return None, {}


@app.post("/ask")
def ask(req: AskRequest):
    intent, kwargs = _classify_intent(req.question)
    if intent is None:
        return {
            "answer": (
                "I can answer questions about any course type after 12th: "
                "Engineering, Medical (MBBS), Law, Nursing, Pharmacy, BCA, B.Sc, BBA, B.Com, BA, Architecture. "
                "Try: 'show me medical colleges', 'law colleges', 'cheapest colleges', "
                "'best placement', or 'engineering cutoffs for OBC'."
            ),
            "data": [],
        }
    data = SAFE_INTENTS[intent](**kwargs)
    ai_text = _call_gemini(
        f"User asked: '{req.question}'. Data: {data}. "
        "Answer in 2 sentences using only the data provided."
    ) if GEMINI_API_KEY else None
    return {
        "answer": ai_text or f"Here are the results:",
        "data": data,
    }


# ---------------------------------------------------------------------------
# Analytics
# ---------------------------------------------------------------------------
@app.get("/analytics/fees-by-stream")
def fees_by_stream():
    by_type = defaultdict(list)
    for (_, __), info in engine.colleges.items():
        try:
            by_type[info["course_type"]].append(float(info["fees_per_year"]))
        except ValueError:
            pass
    return [
        {"course_type": ct, "avg_fees": round(sum(v)/len(v)/1000)*1000, "count": len(v)}
        for ct, v in sorted(by_type.items())
    ]


@app.get("/analytics/placement-by-stream")
def placement_by_stream():
    by_type = defaultdict(list)
    for (_, __), info in engine.colleges.items():
        try:
            pct = float(info.get("placement_pct") or 0)
            if pct > 0:
                by_type[info["course_type"]].append(pct)
        except ValueError:
            pass
    return [
        {"course_type": ct, "avg_placement_pct": round(sum(v)/len(v), 1), "count": len(v)}
        for ct, v in sorted(by_type.items())
    ]


@app.get("/analytics/colleges-by-stream")
def colleges_by_stream():
    by_type = defaultdict(set)
    for (col, _), info in engine.colleges.items():
        by_type[info["course_type"]].add(col)
    return [
        {"course_type": ct, "college_count": len(cols)}
        for ct, cols in sorted(by_type.items(), key=lambda x: -len(x[1]))
    ]


@app.get("/meta")
def meta():
    course_types = sorted({info["course_type"] for (_, __), info in engine.colleges.items()})
    cities = sorted({info["city"] for (_, __), info in engine.colleges.items()})
    streams = list(STREAM_ELIGIBLE.keys())
    return {
        "colleges_count": len(set(col for (col, _) in engine.colleges.keys())),
        "course_types": course_types,
        "cities": cities,
        "streams": streams,
        "categories": ["GM", "OBC", "SC", "ST"],
        "gemini_configured": bool(GEMINI_API_KEY),
    }
