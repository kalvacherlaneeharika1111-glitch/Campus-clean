"""
Campus Cleanliness Reporter  -  StudentLife Hack, Project #42
Record cleanliness reports by location and summarise recurring problem areas.

Stack: Python 3.10+, FastHTML (web UI), JSON file storage, CSV/Markdown export,
Matplotlib charts. Run with:  python app.py   ->  http://localhost:5001
"""

import csv
import io
import json
import shutil
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # render to PNG bytes, no GUI window
import matplotlib.pyplot as plt

from fasthtml.common import *
from starlette.datastructures import UploadFile
from starlette.responses import RedirectResponse, Response


def Grid(*c, **kw):
    return Div(*c, cls="grid", **kw)


# ----------------------------------------------------------------------------
# Constants
# ----------------------------------------------------------------------------
DATA_FILE = Path(__file__).parent / "reports.json"
CATEGORIES = [
    "Washroom",
    "Classroom",
    "Canteen",
    "Corridor",
    "Library",
    "Lab",
    "Parking",
    "Playground",
    "Outdoor",
]
ISSUES = [
    "None",
    "Overflowing bins",
    "Litter",
    "Dirty floor",
    "Bad smell",
    "Water leakage",
    "Graffiti/Stains",
    "Pests",
    "Broken fixtures",
]
RATING_LABELS = {1: "Very dirty", 2: "Dirty", 3: "Average", 4: "Clean", 5: "Spotless"}

LOW_RATING = 2  # rating <= 2 counts as a "low" report
RECENT_DAYS = 14  # window used to detect recurring problems
RECURRING_MIN = 3  # this many low reports in the window = recurring area
OVERDUE_DAYS = 7  # location not reported for this long = overdue for inspection
MAX_AGE_DAYS = 730  # reject reports older than 2 years


# ----------------------------------------------------------------------------
# Sample data (37 realistic entries incl. boundary and edge cases)
# ----------------------------------------------------------------------------
def seed_data():
    # (days_ago, location, category, rating, issue, reporter, notes)
    raw = [
        (
            0,
            "Main Canteen",
            "Canteen",
            1,
            "Pests",
            "Anil",
            "Cockroaches near the serving counter",
        ),
        (
            1,
            "Main Canteen",
            "Canteen",
            2,
            "Overflowing bins",
            "Anil",
            "Bins full by lunch time",
        ),
        (2, "Main Canteen", "Canteen", 3, "Dirty floor", "Priya", ""),
        (
            4,
            "Main Canteen",
            "Canteen",
            2,
            "Bad smell",
            "Rahul",
            "Drain smell near the wash area",
        ),
        (6, "Main Canteen", "Canteen", 2, "Overflowing bins", "Sneha", ""),
        (9, "Main Canteen", "Canteen", 4, "None", "Anil", ""),
        (
            1,
            "Boys Hostel Washroom A",
            "Washroom",
            1,
            "Water leakage",
            "Karthik",
            "Tap leaking, floor wet",
        ),
        (3, "Boys Hostel Washroom A", "Washroom", 1, "Bad smell", "Vikram", ""),
        (5, "Boys Hostel Washroom A", "Washroom", 2, "Dirty floor", "Karthik", ""),
        (
            8,
            "Boys Hostel Washroom A",
            "Washroom",
            2,
            "Litter",
            "Vikram",
            "Wrappers on the floor",
        ),
        (12, "Boys Hostel Washroom A", "Washroom", 3, "Dirty floor", "Karthik", ""),
        (2, "Library Reading Hall", "Library", 5, "None", "Meera", ""),
        (5, "Library Reading Hall", "Library", 5, "None", "Meera", ""),
        (9, "Library Reading Hall", "Library", 4, "None", "Divya", ""),
        (15, "Library Reading Hall", "Library", 5, "None", "Meera", ""),
        (1, "CSE Block Corridor", "Corridor", 4, "None", "Arjun", ""),
        (
            3,
            "CSE Block Corridor",
            "Corridor",
            3,
            "Litter",
            "Arjun",
            "Paper cups near the stairs",
        ),
        (7, "CSE Block Corridor", "Corridor", 4, "None", "Arjun", ""),
        (13, "CSE Block Corridor", "Corridor", 3, "Dirty floor", "Divya", ""),
        (2, "AI Lab 2", "Lab", 5, "None", "Sneha", ""),
        (10, "AI Lab 2", "Lab", 4, "None", "Sneha", ""),
        (20, "AI Lab 2", "Lab", 5, "None", "Rahul", ""),
        (1, "Girls Hostel Washroom B", "Washroom", 4, "None", "Priya", ""),
        (6, "Girls Hostel Washroom B", "Washroom", 3, "Bad smell", "Priya", ""),
        (11, "Girls Hostel Washroom B", "Washroom", 4, "None", "Meera", ""),
        (2, "Admin Block Lobby", "Corridor", 4, "None", "Divya", ""),
        (14, "Admin Block Lobby", "Corridor", 5, "None", "Divya", ""),
        (3, "Main Gate Parking", "Parking", 3, "Litter", "Vikram", ""),
        (
            8,
            "Main Gate Parking",
            "Parking",
            2,
            "Litter",
            "Vikram",
            "Bottles and plastic covers",
        ),
        (16, "Main Gate Parking", "Parking", 3, "Litter", "Karthik", ""),
        (25, "Sports Ground Pavilion", "Playground", 3, "Litter", "Arjun", ""),
        (
            28,
            "Sports Ground Pavilion",
            "Playground",
            2,
            "Overflowing bins",
            "Arjun",
            "Not cleared after the match",
        ),
        (4, "Block C Classroom 204", "Classroom", 3, "Dirty floor", "Sneha", ""),
        (10, "Block C Classroom 204", "Classroom", 4, "None", "Sneha", ""),
        (
            18,
            "Block C Classroom 204",
            "Classroom",
            2,
            "Graffiti/Stains",
            "Rahul",
            "Marker stains on desks",
        ),
        (
            7,
            "Mango Tree Courtyard",
            "Outdoor",
            4,
            "Litter",
            "Meera",
            "A few leaves and wrappers",
        ),
        (21, "Mango Tree Courtyard", "Outdoor", 5, "None", "Meera", ""),
    ]
    today = date.today()
    out = []
    for n, (ago, loc, cat, rating, issue, who, notes) in enumerate(raw, 1):
        out.append(
            {
                "id": n,
                "date": (today - timedelta(days=ago)).isoformat(),
                "location": loc,
                "category": cat,
                "rating": rating,
                "issue": issue,
                "reporter": who,
                "notes": notes,
                "created": datetime.now().isoformat(timespec="seconds"),
            }
        )
    return out


# ----------------------------------------------------------------------------
# Persistence (JSON) with corrupted / missing file handling
# ----------------------------------------------------------------------------
def save_reports(reports):
    tmp = DATA_FILE.with_suffix(".tmp")
    with tmp.open("w", encoding="utf-8") as f:
        json.dump(reports, f, indent=2, ensure_ascii=False)
    tmp.replace(DATA_FILE)  # write then swap: never leaves a half-written file


def load_reports():
    try:
        with DATA_FILE.open(encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, list):
            raise ValueError("reports.json must contain a list")
        return data
    except FileNotFoundError:
        data = seed_data()
        save_reports(data)
        return data
    except (json.JSONDecodeError, ValueError):
        shutil.copy(
            DATA_FILE, DATA_FILE.with_suffix(".corrupt.bak")
        )  # keep the broken file for inspection
        save_reports([])
        return []


def next_id(reports):
    return max((r["id"] for r in reports), default=0) + 1


def sort_reports(reports):
    return sorted(reports, key=lambda r: (r["date"], r["id"]), reverse=True)


# ----------------------------------------------------------------------------
# Validation
# ----------------------------------------------------------------------------
def validate_report(
    date_s, location, category, rating, issue, reporter, notes, existing=()
):
    """Returns (clean_dict or None, list_of_errors)."""
    errors = []
    today = date.today()

    # date
    d = None
    try:
        d = date.fromisoformat((date_s or "").strip())
        if d > today:
            errors.append("Date cannot be in the future.")
        elif (today - d).days > MAX_AGE_DAYS:
            errors.append("Date is more than 2 years old.")
    except ValueError:
        errors.append("Date must be in YYYY-MM-DD format.")

    # location (collapse spaces, reuse existing spelling so recurring areas group correctly)
    location = " ".join((location or "").split())
    if not (2 <= len(location) <= 50):
        errors.append("Location must be 2-50 characters.")
    else:
        for r in existing:
            if r["location"].lower() == location.lower():
                location = r["location"]
                break

    category = (category or "").strip().title()
    if category not in CATEGORIES:
        errors.append(f"Category must be one of: {', '.join(CATEGORIES)}.")

    try:
        rating = int(str(rating).strip())
        if not (1 <= rating <= 5):
            errors.append("Rating must be between 1 and 5.")
    except ValueError:
        rating = None
        errors.append("Rating must be a whole number from 1 to 5.")

    issue = (issue or "").strip()
    match = next((i for i in ISSUES if i.lower() == issue.lower()), None)
    if match is None:
        errors.append(f"Issue must be one of: {', '.join(ISSUES)}.")
    else:
        issue = match
        if rating is not None and rating <= LOW_RATING and issue == "None":
            errors.append(
                "A rating of 1 or 2 needs an issue type (it can't be 'None')."
            )

    reporter = " ".join((reporter or "").split())
    if not (2 <= len(reporter) <= 40):
        errors.append("Reporter name must be 2-40 characters.")

    notes = (notes or "").strip()
    if len(notes) > 200:
        errors.append("Notes must be 200 characters or fewer.")

    if errors:
        return None, errors
    return {
        "date": d.isoformat(),
        "location": location,
        "category": category,
        "rating": rating,
        "issue": issue,
        "reporter": reporter,
        "notes": notes,
    }, []


# ----------------------------------------------------------------------------
# Business logic: per-location stats, recurring areas, warnings, search
# ----------------------------------------------------------------------------
def status_for(avg):
    return "Clean" if avg >= 4 else "Fair" if avg >= 3 else "Dirty"


def summarize(reports):
    today = date.today()
    by_loc = defaultdict(list)
    for r in reports:
        by_loc[r["location"]].append(r)

    locations = []
    for loc, rs in by_loc.items():
        avg = sum(r["rating"] for r in rs) / len(rs)
        last = max(r["date"] for r in rs)
        days_since = (today - date.fromisoformat(last)).days
        recent_low = [
            r
            for r in rs
            if r["rating"] <= LOW_RATING
            and (today - date.fromisoformat(r["date"])).days <= RECENT_DAYS
        ]
        issues = Counter(r["issue"] for r in rs if r["issue"] != "None")
        locations.append(
            {
                "location": loc,
                "category": rs[0]["category"],
                "n": len(rs),
                "avg": round(avg, 2),
                "last": last,
                "days_since": days_since,
                "recent_low": len(recent_low),
                "top_issue": issues.most_common(1)[0][0] if issues else "-",
                "status": status_for(avg),
                "recurring": len(recent_low) >= RECURRING_MIN,
                "overdue": days_since > OVERDUE_DAYS,
            }
        )
    locations.sort(key=lambda x: (x["avg"], x["location"]))

    warnings = []
    for l in locations:
        if l["recurring"]:
            warnings.append(
                f"RECURRING: {l['location']} had {l['recent_low']} low ratings in the last "
                f"{RECENT_DAYS} days (main issue: {l['top_issue']})."
            )
        if l["overdue"]:
            warnings.append(
                f"OVERDUE: {l['location']} has not been reported for {l['days_since']} days."
            )
    for r in sort_reports(reports):
        if r["rating"] == 1 and (today - date.fromisoformat(r["date"])).days <= 2:
            warnings.append(
                f"CRITICAL: {r['location']} rated 1 on {r['date']} ({r['issue']})."
            )

    trend = defaultdict(list)
    for r in reports:
        trend[r["date"]].append(r["rating"])
    trend = {d: sum(v) / len(v) for d, v in sorted(trend.items())}

    total = len(reports)
    return {
        "total": total,
        "avg": round(sum(r["rating"] for r in reports) / total, 2) if total else 0,
        "n_locations": len(locations),
        "locations": locations,
        "recurring": [l for l in locations if l["recurring"]],
        "warnings": warnings,
        "by_rating": Counter(r["rating"] for r in reports),
        "by_issue": Counter(r["issue"] for r in reports if r["issue"] != "None"),
        "trend": trend,
    }


def search_reports(reports, q="", category="", max_rating=None):
    q = q.strip().lower()
    out = []
    for r in reports:
        if category and r["category"] != category:
            continue
        if max_rating is not None and r["rating"] > max_rating:
            continue
        if (
            q
            and q
            not in " ".join(
                [r["location"], r["issue"], r["reporter"], r["notes"]]
            ).lower()
        ):
            continue
        out.append(r)
    return out


# ----------------------------------------------------------------------------
# Charts (Matplotlib -> PNG bytes)
# ----------------------------------------------------------------------------
STATUS_COLOR = {"Clean": "#4c9f70", "Fair": "#f0ad4e", "Dirty": "#d9534f"}


def render_chart(kind, reports):
    s = summarize(reports)
    fig, ax = plt.subplots(figsize=(6.5, 3.6))
    if not reports:
        ax.text(0.5, 0.5, "No data yet", ha="center", va="center")
        ax.axis("off")
    elif kind == "trend":
        days = list(s["trend"].keys())
        ax.plot(
            [d[5:] for d in days],
            list(s["trend"].values()),
            marker="o",
            color="#5b8def",
        )
        ax.set_ylim(0.5, 5.5)
        ax.set_title("Average cleanliness rating by day")
        ax.set_ylabel("rating (1-5)")
        ax.tick_params(axis="x", rotation=60, labelsize=7)
        step = max(1, len(days) // 12)
        for i, label in enumerate(ax.get_xticklabels()):
            label.set_visible(i % step == 0)
    elif kind == "ratings":
        counts = [s["by_rating"].get(i, 0) for i in range(1, 6)]
        ax.bar(
            [f"{i}" for i in range(1, 6)],
            counts,
            color=["#d9534f", "#e8833a", "#f0ad4e", "#9ccc65", "#4c9f70"],
        )
        ax.set_title("Distribution of ratings")
        ax.set_xlabel("rating")
        ax.set_ylabel("reports")
    elif kind == "locations":
        worst = s["locations"][:8][::-1]
        ax.barh(
            [l["location"] for l in worst],
            [l["avg"] for l in worst],
            color=[STATUS_COLOR[l["status"]] for l in worst],
        )
        ax.set_xlim(0, 5)
        ax.set_title("Lowest-rated locations (average)")
        ax.tick_params(axis="y", labelsize=8)
    else:  # issues
        top = s["by_issue"].most_common(8)[::-1]
        if top:
            ax.barh([n for n, _ in top], [c for _, c in top], color="#9b6bd6")
        ax.set_title("Most reported issues")
    fig.tight_layout()
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=110)
    plt.close(fig)
    return buf.getvalue()


# ----------------------------------------------------------------------------
# Export helpers
# ----------------------------------------------------------------------------
def reports_csv(reports):
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["date", "location", "category", "rating", "issue", "reporter", "notes"])
    for r in sort_reports(reports):
        w.writerow(
            [
                r["date"],
                r["location"],
                r["category"],
                r["rating"],
                r["issue"],
                r["reporter"],
                r["notes"],
            ]
        )
    return buf.getvalue()


def locations_csv(reports):
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(
        [
            "location",
            "category",
            "reports",
            "avg_rating",
            "status",
            "last_report",
            "recent_low_reports",
            "top_issue",
            "recurring",
            "overdue",
        ]
    )
    for l in summarize(reports)["locations"]:
        w.writerow(
            [
                l["location"],
                l["category"],
                l["n"],
                l["avg"],
                l["status"],
                l["last"],
                l["recent_low"],
                l["top_issue"],
                l["recurring"],
                l["overdue"],
            ]
        )
    return buf.getvalue()


def summary_markdown(reports):
    s = summarize(reports)
    lines = [
        "# Campus Cleanliness Summary",
        f"_Generated {datetime.now():%Y-%m-%d %H:%M}_",
        "",
        f"- Total reports: **{s['total']}**",
        f"- Locations covered: **{s['n_locations']}**",
        f"- Overall average rating: **{s['avg']} / 5**",
        "",
        "## Recurring problem areas",
    ]
    lines += [
        f"- **{l['location']}** - {l['recent_low']} low ratings in {RECENT_DAYS} days, "
        f"main issue: {l['top_issue']}"
        for l in s["recurring"]
    ] or ["- None"]
    lines += [
        "",
        "## Locations (worst first)",
        "| Location | Reports | Avg | Status | Last report |",
        "|---|---|---|---|---|",
    ]
    lines += [
        f"| {l['location']} | {l['n']} | {l['avg']} | {l['status']} | {l['last']} |"
        for l in s["locations"]
    ]
    lines += ["", "## Warnings"] + ([f"- {w}" for w in s["warnings"]] or ["- None"])
    return "\n".join(lines) + "\n"


def summary_text(reports):
    s = summarize(reports)
    lines = [
        "CAMPUS CLEANLINESS AUDIT LOG",
        f"Generated: {datetime.now():%Y-%m-%d %H:%M}",
        "=" * 60,
        f"Total reports      : {s['total']}",
        f"Locations covered  : {s['n_locations']}",
        f"Average rating     : {s['avg']} / 5",
        "",
        "WARNINGS",
    ]
    lines += [f"  * {w}" for w in s["warnings"]] or ["  (none)"]
    lines += ["", "LOCATIONS (worst first)"]
    lines += [
        f"  {l['location']:<28} reports={l['n']:<3} avg={l['avg']:<5} {l['status']}"
        for l in s["locations"]
    ]
    return "\n".join(lines) + "\n"


def download(text, filename, media_type):
    return Response(
        text,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


# ----------------------------------------------------------------------------
# UI helpers (FastHTML)
# ----------------------------------------------------------------------------
app, rt = fast_app()

NAV = [
    ("Dashboard", "/"),
    ("Reports", "/reports"),
    ("New Report", "/add"),
    ("Locations", "/locations"),
    ("Data", "/data"),
]

STATUS_STYLE = {
    "Clean": "color:#2e7d32;font-weight:bold",
    "Fair": "color:#ef6c00;font-weight:bold",
    "Dirty": "color:#c62828;font-weight:bold",
}


def page(title, *body):
    return (
        Title(f"{title} | Campus Cleanliness Reporter"),
        Main(
            Nav(
                Ul(Li(Strong("🧹 Campus Cleanliness Reporter"))),
                Ul(*[Li(A(label, href=href)) for label, href in NAV]),
            ),
            *body,
            cls="container",
        ),
    )


def flash(msg):
    return Article(msg, style="border-left:6px solid #4c9f70;") if msg else None


def error_box(errors):
    if not errors:
        return None
    return Article(
        P(Strong("Please fix the following:")),
        Ul(*[Li(e) for e in errors]),
        style="border-left:6px solid #d9534f;",
    )


def stat(label, value):
    return Article(
        H3(str(value), style="margin:0"),
        P(label, style="margin:0"),
        style="text-align:center",
    )


def stars(n):
    return "★" * n + "☆" * (5 - n)


def report_form(values=None, locations=()):
    v = values or {}
    return Form(
        Label(
            "Date",
            Input(
                name="date",
                type="date",
                value=v.get("date", date.today().isoformat()),
                max=date.today().isoformat(),
                required=True,
            ),
        ),
        Label(
            "Location (pick an existing one or type a new one)",
            Input(
                name="location",
                list="locs",
                value=v.get("location", ""),
                required=True,
                placeholder="e.g. Main Canteen",
                maxlength=50,
            ),
            Datalist(*[Option(value=l) for l in locations], id="locs"),
        ),
        Label(
            "Category",
            Select(
                *[Option(c, selected=(c == v.get("category"))) for c in CATEGORIES],
                name="category",
            ),
        ),
        Label(
            "Cleanliness rating",
            Select(
                *[
                    Option(
                        f"{n} - {t}",
                        value=str(n),
                        selected=(str(n) == str(v.get("rating", "3"))),
                    )
                    for n, t in RATING_LABELS.items()
                ],
                name="rating",
            ),
        ),
        Label(
            "Main issue",
            Select(
                *[Option(i, selected=(i == v.get("issue"))) for i in ISSUES],
                name="issue",
            ),
        ),
        Label(
            "Your name",
            Input(
                name="reporter",
                value=v.get("reporter", ""),
                required=True,
                maxlength=40,
            ),
        ),
        Label(
            "Notes (optional, max 200 chars)",
            Textarea(v.get("notes", ""), name="notes", rows=3, maxlength=200),
        ),
        Button("Submit report"),
        method="post",
        action="/add",
    )


# ----------------------------------------------------------------------------
# Routes
# ----------------------------------------------------------------------------
@rt("/")
def get(msg: str = ""):
    reports = load_reports()
    s = summarize(reports)

    recurring = (
        Article(
            H4("🔁 Recurring problem areas"),
            Table(
                Thead(
                    Tr(
                        Th("Location"),
                        Th("Low ratings (14d)"),
                        Th("Main issue"),
                        Th("Avg"),
                    )
                ),
                Tbody(
                    *[
                        Tr(
                            Td(l["location"]),
                            Td(l["recent_low"]),
                            Td(l["top_issue"]),
                            Td(l["avg"]),
                        )
                        for l in s["recurring"]
                    ]
                ),
            ),
            style="border-left:6px solid #d9534f;",
        )
        if s["recurring"]
        else Article(
            "✅ No recurring problem areas right now.",
            style="border-left:6px solid #4c9f70;",
        )
    )

    warn = (
        Article(
            H4("⚠️ Warnings"),
            Ul(*[Li(w) for w in s["warnings"]]),
            style="border-left:6px solid #ef6c00;",
        )
        if s["warnings"]
        else None
    )

    return page(
        "Dashboard",
        flash(msg),
        H2("Campus cleanliness overview"),
        Grid(
            stat("Total reports", s["total"]),
            stat("Locations", s["n_locations"]),
            stat("Average rating", f"{s['avg']} / 5"),
            stat("Recurring areas", len(s["recurring"])),
        ),
        recurring,
        warn,
        H2("Charts"),
        Grid(
            Img(src="/chart/trend", alt="Trend"),
            Img(src="/chart/ratings", alt="Ratings"),
        ),
        Grid(
            Img(src="/chart/locations", alt="Locations"),
            Img(src="/chart/issues", alt="Issues"),
        ),
    )


@rt("/reports")
def get(q: str = "", category: str = "", max_rating: str = "", msg: str = ""):
    mr = int(max_rating) if max_rating.isdigit() and 1 <= int(max_rating) <= 5 else None
    rows_data = sort_reports(search_reports(load_reports(), q, category, mr))
    search = Form(
        Grid(
            Input(
                name="q",
                value=q,
                placeholder="Search location, issue, reporter, notes...",
            ),
            Select(
                Option("All categories", value=""),
                *[Option(c, selected=(c == category)) for c in CATEGORIES],
                name="category",
            ),
            Select(
                Option("Any rating", value=""),
                *[
                    Option(f"Rating ≤ {n}", value=str(n), selected=(mr == n))
                    for n in range(1, 5)
                ],
                name="max_rating",
            ),
            Button("Search"),
        ),
        method="get",
        action="/reports",
    )
    rows = [
        Tr(
            Td(r["date"]),
            Td(r["location"]),
            Td(r["category"]),
            Td(stars(r["rating"])),
            Td(r["issue"]),
            Td(r["reporter"]),
            Td(r["notes"]),
            Td(
                Form(
                    Button(
                        "Delete",
                        cls="outline secondary",
                        style="padding:2px 10px;margin:0",
                    ),
                    method="post",
                    action=f"/delete/{r['id']}",
                )
            ),
        )
        for r in rows_data
    ]
    return page(
        "Reports",
        flash(msg),
        H2("All reports"),
        search,
        P(f"{len(rows_data)} result(s)"),
        Div(
            Table(
                Thead(
                    Tr(
                        Th("Date"),
                        Th("Location"),
                        Th("Category"),
                        Th("Rating"),
                        Th("Issue"),
                        Th("Reporter"),
                        Th("Notes"),
                        Th(""),
                    )
                ),
                Tbody(*rows),
            ),
            style="overflow-x:auto",
        ),
    )


@rt("/add")
def get():
    locs = sorted({r["location"] for r in load_reports()})
    return page(
        "New Report", H2("Submit a cleanliness report"), report_form(locations=locs)
    )


@rt("/add")
def post(
    date: str = "",
    location: str = "",
    category: str = "",
    rating: str = "",
    issue: str = "",
    reporter: str = "",
    notes: str = "",
):
    reports = load_reports()
    clean, errors = validate_report(
        date, location, category, rating, issue, reporter, notes, reports
    )
    if errors:
        values = {
            "date": date,
            "location": location,
            "category": category,
            "rating": rating,
            "issue": issue,
            "reporter": reporter,
            "notes": notes,
        }
        locs = sorted({r["location"] for r in reports})
        return page(
            "New Report",
            H2("Submit a cleanliness report"),
            error_box(errors),
            report_form(values, locs),
        )
    clean["id"] = next_id(reports)
    clean["created"] = datetime.now().isoformat(timespec="seconds")
    reports.append(clean)
    save_reports(reports)
    return RedirectResponse("/reports?msg=Report+saved", status_code=303)


@rt("/delete/{rid}")
def post(rid: int):
    save_reports([r for r in load_reports() if r["id"] != rid])
    return RedirectResponse("/reports?msg=Report+deleted", status_code=303)


@rt("/locations")
def get():
    s = summarize(load_reports())
    rows = []
    for l in s["locations"]:
        flags = []
        if l["recurring"]:
            flags.append("🔁 recurring")
        if l["overdue"]:
            flags.append("⏰ overdue")
        rows.append(
            Tr(
                Td(Strong(l["location"])),
                Td(l["category"]),
                Td(l["n"]),
                Td(l["avg"]),
                Td(Span(l["status"], style=STATUS_STYLE[l["status"]])),
                Td(l["last"]),
                Td(l["top_issue"]),
                Td(" ".join(flags) or "-"),
            )
        )
    return page(
        "Locations",
        H2("Location summary (worst first)"),
        P(
            f"🔁 recurring = {RECURRING_MIN}+ ratings of {LOW_RATING} or lower in {RECENT_DAYS} days.  "
            f"⏰ overdue = no report for more than {OVERDUE_DAYS} days."
        ),
        Div(
            Table(
                Thead(
                    Tr(
                        Th("Location"),
                        Th("Category"),
                        Th("Reports"),
                        Th("Avg"),
                        Th("Status"),
                        Th("Last report"),
                        Th("Main issue"),
                        Th("Flags"),
                    )
                ),
                Tbody(*rows),
            ),
            style="overflow-x:auto",
        ),
    )


@rt("/data")
def get(msg: str = ""):
    return page(
        "Data",
        flash(msg),
        H2("Export"),
        Div(
            A("Reports CSV", href="/export/reports.csv", role="button"),
            " ",
            A("Locations CSV", href="/export/locations.csv", role="button"),
            " ",
            A("Summary (Markdown)", href="/export/summary.md", role="button"),
            " ",
            A("Audit log (Text)", href="/export/summary.txt", role="button"),
        ),
        H2("Bulk import (CSV)"),
        P(
            "Required columns: ",
            Code("date,location,category,rating,issue,reporter"),
            " (optional: ",
            Code("notes"),
            "). Dates are YYYY-MM-DD. Tip: export Reports CSV first to see the format.",
        ),
        Form(
            Input(type="file", name="file", accept=".csv", required=True),
            Button("Import"),
            method="post",
            action="/data/import",
            enctype="multipart/form-data",
        ),
        H2("Reset"),
        P("Replace everything with the 37 sample reports."),
        Form(
            Button(
                "Reset to sample data",
                cls="secondary",
                onclick="return confirm('Replace all data?')",
            ),
            method="post",
            action="/data/reset",
        ),
    )


@rt("/data/import")
async def post(file: UploadFile):
    errors, added = [], 0
    try:
        raw = (await file.read()).decode("utf-8-sig", errors="replace")
        reader = csv.DictReader(io.StringIO(raw))
        headers = {(h or "").strip().lower() for h in (reader.fieldnames or [])}
        required = {"date", "location", "category", "rating", "issue", "reporter"}
        if not required <= headers:
            errors.append(f"Missing columns: {', '.join(sorted(required - headers))}")
        else:
            reports = load_reports()
            for n, row in enumerate(reader, 2):  # row 1 is the header
                row = {(k or "").strip().lower(): (v or "") for k, v in row.items()}
                clean, errs = validate_report(
                    row["date"],
                    row["location"],
                    row["category"],
                    row["rating"],
                    row["issue"],
                    row["reporter"],
                    row.get("notes", ""),
                    reports,
                )
                if errs:
                    errors += [f"Row {n}: {e}" for e in errs]
                    continue
                clean["id"] = next_id(reports)
                clean["created"] = datetime.now().isoformat(timespec="seconds")
                reports.append(clean)
                added += 1
            save_reports(reports)
    except Exception as e:  # unreadable file, bad encoding, etc.
        errors.append(f"Could not read file: {e}")

    return page(
        "Import result",
        H2("Import result"),
        Article(
            f"✅ Imported {added} report(s). ❌ {len(errors)} problem(s) found.",
            style="border-left:6px solid #4c9f70;",
        ),
        Article(
            H4("Row-by-row error log"),
            Ul(*[Li(e) for e in errors]),
            style="border-left:6px solid #d9534f;",
        )
        if errors
        else None,
        A("← Back to Data", href="/data"),
    )


@rt("/data/reset")
def post():
    save_reports(seed_data())
    return RedirectResponse("/?msg=Sample+data+restored", status_code=303)


@rt("/chart/{kind}")
def get(kind: str):
    kind = kind if kind in ("trend", "ratings", "locations", "issues") else "trend"
    return Response(
        render_chart(kind, load_reports()),
        media_type="image/png",
        headers={"Cache-Control": "no-store"},
    )


@rt("/export/reports.csv")
def get():
    return download(reports_csv(load_reports()), "cleanliness_reports.csv", "text/csv")


@rt("/export/locations.csv")
def get():
    return download(locations_csv(load_reports()), "location_summary.csv", "text/csv")


@rt("/export/summary.md")
def get():
    return download(summary_markdown(load_reports()), "summary.md", "text/markdown")


@rt("/export/summary.txt")
def get():
    return download(summary_text(load_reports()), "audit_log.txt", "text/plain")


serve()
