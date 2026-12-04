import requests
from bs4 import BeautifulSoup
from icalendar import Calendar, Event
import json, datetime, re, sys

# ─── 1. Scrape FIDE major events ───────────────────────────────────
def fetch_fide():
    url = "https://calendar.fide.com/majorcalendar.php"
    params = {
        "name_filter": "",
        "from_date": "2026-01-01",
        "to_date": "2030-12-31",
        "country": "all",
        "show": "showYear",
        "cat_filter": "wfe",
        "cat_cont": "0",
        "event_type": "all",
        "time_control": "all",
    }
    r = requests.get(url, params=params, timeout=30)
    soup = BeautifulSoup(r.text, "html.parser")

    events = []
    # FIDE calendar uses a table structure; adjust selectors if page changes
    for row in soup.select("tr"):
        cells = row.select("td")
        if len(cells) < 3:
            continue
        name = cells[0].get_text(strip=True)
        dates = cells[1].get_text(strip=True)
        loc = cells[2].get_text(strip=True) if len(cells) > 2 else ""
        if name and dates:
            events.append({"name": name, "dates": dates, "location": loc})
    return events

# ─── 2. Static list for non-FIDE elite events ─────────────────────
EXTRA_EVENTS = [
    {"name": "Tata Steel Chess Tournament", "month": 1, "day_start": 10, "day_end": 26, "location": "Wijk aan Zee, NL"},
    {"name": "Norway Chess", "month": 5, "day_start": 20, "day_end": 30, "location": "Stavanger, NO"},
    {"name": "Sinquefield Cup", "month": 8, "day_start": 1, "day_end": 12, "location": "St. Louis, USA"},
    {"name": "Dortmund Chess Days", "month": 9, "day_start": 20, "day_end": 29, "location": "Dortmund, DE"},
    {"name": "London Chess Classic", "month": 11, "day_start": 25, "day_end": 4, "location": "London, UK"},
]

# ─── 3. Build the ICS ─────────────────────────────────────────────
def build_ics(fide_events):
    cal = Calendar()
    cal.add("prodid", "-//chess-ics//EN")
    cal.add("version", "2.0")
    cal.add("x-wr-calname", "Major Chess Events")

    # FIDE events (confirmed dates)
    for ev in fide_events:
        e = Event()
        e.add("summary", ev["name"])
        e.add("dtstart", datetime.datetime(2026, 1, 1))  # placeholder; refine below
        e.add("location", ev["location"])
        e.add("uid", f"chess-fide-{abs(hash(ev['name']))}@chess-ics")
        # Try to parse real dates from the text
        m = re.search(r'(\d{1,2})\s*(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\w*\s*(\d{4})', ev["dates"])
        if m:
            month_names = {'Jan':1,'Feb':2,'Mar':3,'Apr':4,'May':5,'Jun':6,
                          'Jul':7,'Aug':8,'Sep':9,'Oct':10,'Nov':11,'Dec':12}
            month = month_names.get(ev["dates"].split()[0][:3].title(), 1)
            e["dtstart"] = datetime.datetime(2026, month, int(m.group(1)))
        cal.add_component(e)

    # Static events (estimated, next 3 years)
    for ev in EXTRA_EVENTS:
        for year in range(2026, 2029):
            e = Event()
            e.add("summary", f"{ev['name']} {year} (est.)")
            start_month = ev["month"]
            end_month = ev["month"] if ev["day_end"] >= ev["day_start"] else ev["month"] + 1
            e.add("dtstart", datetime.datetime(year, start_month, ev["day_start"]))
            e.add("dtend", datetime.datetime(year, end_month, ev["day_end"]))
            e.add("location", ev["location"])
            e.add("uid", f"chess-{ev['name'].lower().replace(' ','-')}-{year}@chess-ics")
            cal.add_component(e)

    return cal.to_ical()

# ─── Main ─────────────────────────────────────────────────────────
try:
    fide_events = fetch_fide()
    print(f"Found {len(fide_events)} FIDE events")
except Exception as ex:
    print(f"FIDE scrape failed: {ex}", file=sys.stderr)
    fide_events = []

if len(fide_events) < 3:
    print("WARNING: fewer than 3 events found — FIDE page may have changed", file=sys.stderr)
    sys.exit(1)

ics_data = build_ics(fide_events)
with open("chess.ics", "wb") as f:
    f.write(ics_data)
print("chess.ics written successfully")   
