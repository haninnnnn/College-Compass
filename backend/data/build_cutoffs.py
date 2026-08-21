"""
Builds cutoffs.csv — college x branch x exam x year x round x category closing ranks.

Real anchor points (COMEDK UGET 2025 Round 4, General Merit, from public reporting):
  - MSRIT   CSE -> 3422
  - RVCE    CSE -> 6429
  - JSSSTU  CSE -> 2384
  - AI&DS branches broadly close ~800-950 at top colleges
  - ISE broadly closes ~1000-1200 at top colleges
  - ECE broadly closes ~1500-2000 at top colleges

KCET category-wise rank multipliers (higher multiplier = more relaxed cutoff = higher rank number):
  GM    -> 1.00  (base)
  OBC   -> 1.35  (OBC cutoff rank ~35% higher than GM — more seats available)
  SC    -> 2.20  (SC cutoff rank ~120% higher than GM)
  ST    -> 3.00  (ST cutoff rank ~200% higher than GM)
  Rural -> 1.50  (Rural quota rank ~50% higher than GM) — KCET only

COMEDK is purely merit-based (no caste reservations), so only GM applies.
"""
import csv
import random
import sys
sys.path.insert(0, ".")
from build_colleges import COLLEGES

random.seed(42)

BRANCHES = ["CSE", "ISE", "AI&DS", "ECE", "EEE", "ME", "CV"]
EXAMS = ["COMEDK", "KCET"]
YEARS = [2023, 2024, 2025]
ROUNDS = [1, 2, 3, 4]

# COMEDK is merit-only; KCET has reservations
COMEDK_CATEGORIES = ["GM"]
KCET_CATEGORIES   = ["GM", "OBC", "SC", "ST", "Rural"]

# Category multiplier: how much more relaxed is the cutoff vs GM?
# (higher closing rank number = easier to get in for that category)
CATEGORY_MULTIPLIER = {
    "GM":    1.00,
    "OBC":   1.35,
    "SC":    2.20,
    "ST":    3.00,
    "Rural": 1.50,
}

# branch difficulty multiplier relative to CSE (lower = more competitive)
BRANCH_FACTOR = {
    "CSE": 1.00, "AI&DS": 0.85, "ISE": 1.10, "ECE": 1.55,
    "EEE": 2.10, "ME": 2.60, "CV": 2.90,
}

# base CSE closing rank (COMEDK, round 4, 2025, GM) per tier, anchored to real data
TIER_BASE_CSE = {1: 4700, 2: 14000, 3: 32000}

# known real anchors override the synthetic formula exactly (all GM category)
REAL_ANCHORS = {
    ("M S Ramaiah Institute of Technology", "CSE", "COMEDK", 2025, 4, "GM"): 3422,
    ("RV College of Engineering",           "CSE", "COMEDK", 2025, 4, "GM"): 6429,
    ("JSS Science and Technology University","CSE","COMEDK", 2025, 4, "GM"): 2384,
}

def round_factor(rnd):
    # Round 3 tightens, Round 4 relaxes (per COMEDK counselling pattern)
    return {1: 0.55, 2: 0.65, 3: 0.50, 4: 1.00}[rnd]

def year_factor(year):
    return {2023: 0.90, 2024: 0.95, 2025: 1.00}[year]

def kcet_shift(exam):
    # KCET (govt/aided) tends to run tighter than COMEDK at same tier
    return 0.75 if exam == "KCET" else 1.00

rows = []
for name, city, tier, *_ in COLLEGES:
    base_cse_r4_2025 = TIER_BASE_CSE[tier] * random.uniform(0.85, 1.15)

    for branch in BRANCHES:
        for exam in EXAMS:
            categories = KCET_CATEGORIES if exam == "KCET" else COMEDK_CATEGORIES

            for year in YEARS:
                for rnd in ROUNDS:
                    for cat in categories:
                        key = (name, branch, exam, year, rnd, cat)

                        if key in REAL_ANCHORS:
                            rank = REAL_ANCHORS[key]
                            source = "real"
                        else:
                            # Base GM rank for this college/branch/exam/year/round
                            gm_rank = (
                                base_cse_r4_2025
                                * BRANCH_FACTOR[branch]
                                * round_factor(rnd)
                                * year_factor(year)
                                * kcet_shift(exam)
                                * random.uniform(0.95, 1.05)
                            )
                            gm_rank = max(50, round(gm_rank))

                            # Apply category relaxation
                            rank = round(gm_rank * CATEGORY_MULTIPLIER[cat])
                            rank = max(50, rank)
                            source = "estimated"

                        rows.append([name, branch, exam, year, rnd, cat, rank, source])

with open("cutoffs.csv", "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["college", "branch", "exam", "year", "round", "category",
                "closing_rank", "data_source"])
    w.writerows(rows)

print(f"Wrote {len(rows)} cutoff rows to cutoffs.csv")
cats = set(r[5] for r in rows)
print(f"Categories present: {sorted(cats)}")
exams_present = set(r[2] for r in rows)
print(f"Exams present: {sorted(exams_present)}")
