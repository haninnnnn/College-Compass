"""
Builds colleges.csv — static attributes per college.
Tiering and numbers are calibrated to publicly known reputations
(NIRF-ish banding, general fee/placement ranges) but are NOT official
figures. Mark clearly as 'estimated' for the report/viva.
"""
import csv

# name, city, tier(1=top,2=mid,3=newer/affordable), fees_per_year(INR),
# avg_placement_package_lpa, placement_pct, rating_out_of_10, data_source
COLLEGES = [
    ("RV College of Engineering", "Bengaluru", 1, 250000, 12.5, 92, 9.2, "estimated"),
    ("M S Ramaiah Institute of Technology", "Bengaluru", 1, 240000, 11.8, 90, 9.0, "estimated"),
    ("PES University", "Bengaluru", 1, 480000, 13.2, 88, 9.1, "estimated"),
    ("BMS College of Engineering", "Bengaluru", 1, 230000, 11.0, 89, 8.9, "estimated"),
    ("Dayananda Sagar College of Engineering", "Bengaluru", 2, 210000, 8.5, 78, 8.2, "estimated"),
    ("JSS Science and Technology University", "Mysuru", 2, 190000, 8.0, 80, 8.3, "estimated"),
    ("Siddaganga Institute of Technology", "Tumakuru", 2, 170000, 7.8, 82, 8.4, "estimated"),
    ("Nitte Meenakshi Institute of Technology", "Bengaluru", 2, 200000, 7.5, 76, 7.9, "estimated"),
    ("RNS Institute of Technology", "Bengaluru", 2, 195000, 7.2, 75, 7.8, "estimated"),
    ("BNM Institute of Technology", "Bengaluru", 2, 205000, 7.0, 74, 7.7, "estimated"),
    ("Sir M Visvesvaraya Institute of Technology", "Bengaluru", 2, 185000, 6.8, 73, 7.6, "estimated"),
    ("CMR Institute of Technology", "Bengaluru", 2, 180000, 6.5, 72, 7.4, "estimated"),
    ("Sapthagiri College of Engineering", "Bengaluru", 3, 150000, 5.5, 65, 6.9, "estimated"),
    ("AMC Engineering College", "Bengaluru", 3, 155000, 5.2, 63, 6.7, "estimated"),
    ("Reva University", "Bengaluru", 2, 260000, 7.0, 74, 7.5, "estimated"),
    ("Dr Ambedkar Institute of Technology", "Bengaluru", 3, 140000, 5.0, 62, 6.6, "estimated"),
    ("East West Institute of Technology", "Bengaluru", 3, 145000, 4.8, 60, 6.4, "estimated"),
    ("Global Academy of Technology", "Bengaluru", 3, 148000, 4.9, 61, 6.5, "estimated"),
    ("KLE Technological University", "Hubballi", 2, 210000, 7.6, 79, 8.0, "estimated"),
    ("SDM College of Engineering and Technology", "Dharwad", 2, 175000, 6.2, 70, 7.3, "estimated"),
    ("Malnad College of Engineering", "Hassan", 3, 130000, 4.7, 60, 6.5, "estimated"),
    ("Vidyavardhaka College of Engineering", "Mysuru", 3, 155000, 5.3, 64, 6.8, "estimated"),
    ("PES Institute of Technology (Bangalore South)", "Bengaluru", 2, 260000, 8.8, 81, 8.1, "estimated"),
    ("New Horizon College of Engineering", "Bengaluru", 3, 160000, 5.4, 64, 6.7, "estimated"),
]

with open("colleges.csv", "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["college", "city", "tier", "fees_per_year", "avg_placement_package_lpa",
                "placement_pct", "rating", "data_source"])
    for row in COLLEGES:
        w.writerow(row)

print(f"Wrote {len(COLLEGES)} colleges to colleges.csv")
