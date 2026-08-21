"""
CollegeCompass recommendation engine — All Streams After 12th.

Covers: Engineering, Medical, Law, Nursing, BCA, B.Sc, BBA, B.Com, BA,
        Pharmacy, Architecture.

Student inputs:
  - marks_pct   : 12th marks percentage (e.g. 85.5)
  - stream      : "PCM", "PCB", "Commerce", "Arts", "Any"
  - category    : "GM", "OBC", "SC", "ST"
  - area        : "Rural", "Urban"
  - interests   : list of interest tags
  - budget      : max fees_per_year in INR (optional)
  - city        : preferred city (optional, "Anywhere")
"""
import csv
import os

DATA_DIR = os.path.join(os.path.dirname(__file__), "data")

# ---------------------------------------------------------------------------
# Stream eligibility rules per course_type
# Which 12th streams can apply for each course type?
# ---------------------------------------------------------------------------
STREAM_ELIGIBLE = {
    "Engineering":   ["PCM"],
    "Medical":       ["PCB"],
    "Pharmacy":      ["PCB", "PCM"],
    "Nursing":       ["PCB"],
    "Architecture":  ["PCM"],
    "Law":           ["PCM", "PCB", "Commerce", "Arts", "Any"],
    "BCA":           ["PCM", "Commerce"],
    "BSc":           ["PCM", "PCB"],
    "BBA":           ["Commerce", "PCM", "PCB", "Arts", "Any"],
    "BCom":          ["Commerce", "PCM", "Arts", "Any"],
    "BA":            ["Arts", "Commerce", "PCM", "PCB", "Any"],
}

# ---------------------------------------------------------------------------
# Interest → course/branch mapping
# ---------------------------------------------------------------------------
INTEREST_TO_COURSES = {
    "coding":        ["B.E. CSE", "B.Tech CSE", "BCA", "B.Sc Computer Science",
                      "B.E. ISE", "B.E. AI&DS", "B.E. AI&ML", "B.Sc Data Science"],
    "ai_ml":         ["B.E. AI&DS", "B.E. AI&ML", "B.Sc Data Science", "B.E. CSE", "BCA"],
    "data":          ["B.Sc Data Science", "B.E. AI&DS", "B.Com (Analytics)", "BCA"],
    "electronics":   ["B.E. ECE", "B.E. EEE"],
    "hardware":      ["B.E. ECE", "B.E. EEE", "B.E. Mechanical", "B.E. CSE"],
    "mechanical":    ["B.E. Mechanical"],
    "core_engg":     ["B.E. Mechanical", "B.E. Civil", "B.E. ECE", "B.E. EEE",
                      "B.E. Chemical", "B.E. Aerospace"],
    "civil":         ["B.E. Civil", "B.Arch"],
    "design":        ["B.Arch"],
    "business_tech": ["BBA", "B.Com (Analytics)", "B.E. AI&DS", "BCA",
                      "B.Com (Finance)", "B.Tech CSE"],
    "medicine":      ["MBBS", "BDS", "B.Sc Nursing"],
    "nursing":       ["B.Sc Nursing"],
    "pharmacy":      ["B.Pharm"],
    "law":           ["B.A. LL.B", "B.B.A. LL.B"],
    "business":      ["BBA", "B.Com", "B.Com (Hons)", "B.Com (Honours)",
                      "B.Com (Finance)", "B.Com (Analytics)"],
    "finance":       ["B.Com (Finance)", "B.Com (Honours)", "B.Com (Hons)", "BBA"],
    "science":       ["B.Sc Physics", "B.Sc Chemistry", "B.Sc Biotechnology",
                      "B.Sc Microbiology", "B.Sc Computer Science"],
    "biotech":       ["B.Sc Biotechnology", "B.Sc Microbiology", "B.Pharm"],
    "arts_media":    ["B.A. Journalism & Mass Comm", "B.A. Psychology",
                      "B.A. English Literature", "B.A. Sociology"],
    "psychology":    ["B.A. Psychology"],
    "economics":     ["B.A. Economics", "B.Com", "BBA"],
}

WEIGHTS = {
    "eligibility": 0.40,
    "interest":    0.25,
    "value":       0.20,
    "location":    0.15,
}

# Eligibility bucket thresholds
# For rank-based: ratio = student_rank / cutoff_rank (lower student rank = better)
# For marks-based: ratio = cutoff / student_marks (higher student marks = better)
BUCKET = {
    "safe":      0.80,
    "moderate":  1.10,
}


def _load_csv(name):
    path = os.path.join(DATA_DIR, name)
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _stream_matches(student_stream: str, course_type: str) -> bool:
    """Return True if the student's stream is eligible for the course_type."""
    allowed = STREAM_ELIGIBLE.get(course_type, [])
    if "Any" in allowed:
        return True
    return student_stream in allowed


def _interest_score(course: str, interests: list) -> float:
    """Position-based score: 1st matching course = 1.0, tapering to 0.2."""
    if not interests:
        return 0.5

    seen = set()
    ordered = []
    for tag in interests:
        for c in INTEREST_TO_COURSES.get(tag, []):
            if c not in seen:
                seen.add(c)
                ordered.append(c)

    if not ordered:
        return 0.3

    try:
        idx = [c.lower() for c in ordered].index(course.lower())
        return max(0.2, round(1.0 - idx * 0.08, 2))
    except ValueError:
        return 0.1


class Engine:
    def __init__(self):
        self.colleges = {}  # key: (college_name, course) -> dict
        self.cutoffs  = []  # all cutoff rows

        for row in _load_csv("colleges.csv"):
            key = (row["college"].strip(), row["course"].strip())
            self.colleges[key] = row

        self.cutoffs = _load_csv("cutoffs.csv")

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    def recommend(
        self,
        marks_pct: float,
        stream: str,
        category: str = "GM",
        area: str = "Urban",
        interests: list = None,
        city: str = "Anywhere",
        budget: int = None,
        top_n: int = 12,
    ) -> list[dict]:
        """
        Return ranked recommendations across all course types.

        Parameters
        ----------
        marks_pct : float  — 12th marks percentage (0–100)
        stream    : str    — "PCM", "PCB", "Commerce", "Arts"
        category  : str    — "GM", "OBC", "SC", "ST"
        area      : str    — "Rural" or "Urban"
        interests : list   — interest tags
        city      : str    — preferred city or "Anywhere"
        budget    : int    — max fees_per_year in INR (None = no limit)
        top_n     : int    — max results
        """
        if interests is None:
            interests = []

        # Effective category for cutoff lookup:
        # Rural students can use Rural cutoff (if available) or their caste cutoff
        lookup_categories = [category]
        if area == "Rural" and category == "GM":
            lookup_categories = ["Rural", "GM"]
        elif area == "Rural":
            lookup_categories = ["Rural", category]

        results = []

        for cutoff_row in self.cutoffs:
            col_name = cutoff_row["college"].strip()
            course   = cutoff_row["course"].strip()
            cat      = cutoff_row["category"].strip()
            year     = cutoff_row["year"].strip()

            # Only use the student's applicable category row
            if cat not in lookup_categories:
                continue

            # Only use most recent year
            if year != "2025":
                continue

            col_key = (col_name, course)
            college = self.colleges.get(col_key)
            if not college:
                continue

            course_type = college["course_type"].strip()

            # Stream eligibility check
            if not _stream_matches(stream, course_type):
                continue

            # 12th marks eligibility check
            try:
                min_marks = float(cutoff_row["min_marks_pct"])
            except (ValueError, KeyError):
                min_marks = 45.0
            if marks_pct < min_marks:
                continue

            # Budget filter
            try:
                fees = float(college["fees_per_year"])
            except (ValueError, KeyError):
                fees = 0
            if budget is not None and fees > budget:
                continue

            # Eligibility score vs cutoff
            elig_score, bucket = self._eligibility(marks_pct, cutoff_row)
            if bucket is None:
                continue

            # Interest match
            int_score = _interest_score(course, interests)

            # Location score
            loc_score = self._location_score(college.get("city", ""), city)

            # Value score
            val_score = self._value_score(college)

            fit = round(
                WEIGHTS["eligibility"] * elig_score
                + WEIGHTS["interest"]   * int_score
                + WEIGHTS["value"]      * val_score
                + WEIGHTS["location"]   * loc_score,
                3,
            )

            # NIRF rank
            nirf_raw = college.get("nirf_rank", "").strip()
            nirf_rank = int(nirf_raw) if nirf_raw.isdigit() else None

            results.append({
                "college":       col_name,
                "course":        course,
                "course_type":   course_type,
                "entry_exam":    college.get("entry_exam", ""),
                "city":          college.get("city", ""),
                "bucket":        bucket,
                "fit_score":     fit,
                "category_used": cat,
                "cutoff_score":  cutoff_row["cutoff_score"],
                "cutoff_type":   cutoff_row["cutoff_type"],
                "fees_per_year": college.get("fees_per_year", ""),
                "avg_placement_lpa": college.get("avg_placement_lpa", ""),
                "placement_pct": college.get("placement_pct", ""),
                "nirf_rank":     nirf_rank,
                "rating":        college.get("rating", ""),
                "website":       college.get("website", ""),
                "data_source":   cutoff_row["data_source"],
                "score_breakdown": {
                    "eligibility": round(elig_score, 2),
                    "interest":    round(int_score, 2),
                    "value":       round(val_score, 2),
                    "location":    round(loc_score, 2),
                },
            })

        # Deduplicate: keep best category row per college+course
        best = {}
        for r in results:
            key = (r["college"], r["course"])
            if key not in best or r["fit_score"] > best[key]["fit_score"]:
                best[key] = r

        ranked = sorted(best.values(), key=lambda x: x["fit_score"], reverse=True)
        return ranked[:top_n]

    # ------------------------------------------------------------------
    # Scoring helpers
    # ------------------------------------------------------------------
    def _eligibility(self, marks_pct: float, cutoff_row: dict):
        """
        Compute eligibility score and bucket.

        cutoff_type:
          rank      → student needs low rank (KCET/COMEDK). We use marks as proxy.
                      Treat marks_pct >= 90 as rank ~1000, 80=5000, 70=15000 etc.
                      But since we don't have student rank here, we use marks% >= min as pass.
                      Eligibility is determined solely by min_marks check (done before).
                      Score is based on how far above the min the student is.
          marks     → NEET/CLAT/NATA score — cutoff_score is the score threshold.
                      We map marks_pct to approximate score for comparison.
          percentile → cutoff_score is percentile. We use marks_pct as proxy percentile.
          marks_pct  → direct 12th % comparison.
        """
        try:
            cutoff_score = float(cutoff_row["cutoff_score"])
        except (ValueError, KeyError):
            return 0.5, "Moderate"

        cutoff_type = cutoff_row.get("cutoff_type", "marks_pct").strip()

        if cutoff_type == "rank":
            # For rank-based: higher marks% → better rank. We estimate:
            # marks_pct 95+ → excellent (safe), 80-95 → moderate, 60-80 → ambitious
            # We don't know actual rank, so give score based purely on marks %
            min_marks = float(cutoff_row.get("min_marks_pct", 45))
            margin = marks_pct - min_marks
            if margin >= 30:   return 1.0, "Safe"
            if margin >= 15:   return 0.7, "Moderate"
            if margin >= 0:    return 0.4, "Ambitious"
            return None, None

        elif cutoff_type == "marks":
            # Map marks_pct to approximate exam score (NEET max 720, CLAT 120, NATA 200)
            # Estimate: student_score ≈ marks_pct / 100 * exam_max
            exam = cutoff_row.get("entry_exam", "").upper()
            if "NEET" in exam:
                student_score = (marks_pct / 100) * 720
            elif "CLAT" in exam or "KLEAT" in exam or "SLAT" in exam or "MET" in exam:
                student_score = (marks_pct / 100) * 120
            elif "NATA" in exam:
                student_score = (marks_pct / 100) * 200
            else:
                student_score = (marks_pct / 100) * 100

            ratio = cutoff_score / student_score if student_score > 0 else 999
            if ratio <= BUCKET["safe"]:      return 1.0, "Safe"
            if ratio <= BUCKET["moderate"]:  return 0.7, "Moderate"
            if ratio <= 1.25:                return 0.4, "Ambitious"
            return None, None

        elif cutoff_type in ("percentile", "marks_pct"):
            # Direct comparison with student's marks%
            ratio = cutoff_score / marks_pct if marks_pct > 0 else 999
            if ratio <= BUCKET["safe"]:      return 1.0, "Safe"
            if ratio <= BUCKET["moderate"]:  return 0.7, "Moderate"
            if ratio <= 1.25:                return 0.4, "Ambitious"
            return None, None

        return 0.5, "Moderate"

    def _location_score(self, college_city: str, preferred_city: str) -> float:
        if not preferred_city or preferred_city.lower() == "anywhere":
            return 0.5
        if college_city.lower() == preferred_city.lower():
            return 1.0
        # partial match
        if preferred_city.lower() in college_city.lower():
            return 0.8
        return 0.1

    def _value_score(self, college: dict) -> float:
        try:
            fees    = float(college.get("fees_per_year", 0) or 0)
            pkg     = float(college.get("avg_placement_lpa", 0) or 0)
            pct     = float(college.get("placement_pct", 0) or 0)
        except ValueError:
            return 0.5
        if fees <= 0:
            return 0.5
        # value = (placement_pct/100 * package) / (fees_in_lakhs + 0.1)
        fees_l = fees / 100000
        score = (pct / 100) * pkg / (fees_l + 0.1)
        return min(1.0, round(score / 5.0, 3))


def template_explanation(rec: dict, marks_pct: float) -> str:
    """Template-based explanation when no Gemini key is configured."""
    reasons = []
    sb = rec.get("score_breakdown", {})

    if sb.get("eligibility", 0) >= 0.7:
        reasons.append(
            f"your {marks_pct}% marks comfortably clears the eligibility for this programme"
        )
    else:
        reasons.append(
            f"your marks are close to the required cutoff — it's a {rec['bucket'].lower()} option"
        )

    if sb.get("location", 0) >= 0.8:
        reasons.append(f"it's in your preferred city ({rec['city']})")

    if sb.get("interest", 0) >= 0.7:
        reasons.append(f"{rec['course']} aligns well with your interests")

    if sb.get("value", 0) >= 0.5:
        reasons.append("it offers good placement value for the fees charged")

    nirf = rec.get("nirf_rank")
    if nirf:
        reasons.append(f"it holds NIRF rank #{nirf}")

    return (
        f"{rec['college']} ({rec['course']}) is a {rec['bucket']} match: "
        + ", and ".join(reasons) + "."
    )


if __name__ == "__main__":
    engine = Engine()
    print("=== PCM student, 85%, GM, Urban, coding+ai_ml ===")
    results = engine.recommend(
        marks_pct=85, stream="PCM", category="GM", area="Urban",
        interests=["coding", "ai_ml"], top_n=8
    )
    for r in results:
        nirf = f"NIRF#{r['nirf_rank']}" if r["nirf_rank"] else "unranked"
        print(f"  {r['fit_score']:.3f} {r['bucket']:10} {r['college']:45} {r['course']:30} {nirf}")

    print()
    print("=== PCB student, 78%, OBC, Rural, medicine+nursing ===")
    results = engine.recommend(
        marks_pct=78, stream="PCB", category="OBC", area="Rural",
        interests=["medicine", "nursing"], top_n=8
    )
    for r in results:
        print(f"  {r['fit_score']:.3f} {r['bucket']:10} {r['college']:45} {r['course']}")

    print()
    print("=== Commerce student, 72%, SC, Urban, business+finance ===")
    results = engine.recommend(
        marks_pct=72, stream="Commerce", category="SC", area="Urban",
        interests=["business", "finance"], top_n=8
    )
    for r in results:
        print(f"  {r['fit_score']:.3f} {r['bucket']:10} {r['college']:45} {r['course']}")
