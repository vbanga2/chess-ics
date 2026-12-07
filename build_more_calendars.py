#!/usr/bin/env python3
"""
More calendars for Clarity  ->  calendars/*.ics

  calendars/sports.ics        NFL Combine & Draft, NBA Draft & All-Star, Selection Sunday, Final Fours
  calendars/elections.ics     US, California and Sacramento election dates and deadlines
  calendars/movies.ics        the most popular upcoming movies in US theaters      (needs TMDB key)
  calendars/tv.ics            premieres of the most popular TV shows               (needs TMDB key)
  calendars/games.ics         the most anticipated video game releases             (needs Twitch/IGDB keys)
  calendars/local-events.ics  the top concerts, comedy and shows around Sacramento  (needs SeatGeek and/or
                              Ticketmaster key)

Keys are read from GitHub secrets (never written in this file). A calendar whose key isn't set
yet is simply left empty. Uses only Python's built-in tools.
"""

import datetime as dt
import json
import math
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

try:
    from zoneinfo import ZoneInfo
except ImportError:
    ZoneInfo = None

# ============================== SETTINGS ==============================
CALENDARS = {
    "sports": True,
    "elections": True,
    "movies": True,
    "tv": True,
    "games": True,
    "local-events": True,
}

# Local events: centre point and radius (downtown Sacramento, 25 miles).
# Events come from SeatGeek (SEATGEEK_CLIENT_ID secret) and, if you add it later, Ticketmaster
# (TICKETMASTER_API_KEY secret). Either one is enough; with both, duplicates are merged.
LOCAL_LATLONG = "38.5816,-121.4944"
LOCAL_RADIUS_MILES = 25
LOCAL_DAYS_AHEAD = 90
TOP_EVENTS_PER_DAY = 5
INCLUDE_SPORTS_GAMES_IN_LOCAL_EVENTS = False

# Releases: how far ahead to look and how many titles to keep.
RELEASE_DAYS_AHEAD = 180
MOVIES_MAX = 20
TV_MAX = 20
GAMES_MAX = 20

# Sports: also show the women's Final Four and championship.
INCLUDE_WOMENS_TOURNAMENT = True

# Elections: your county and city (as Google's election data names them).
ELECTION_STATE = "ca"
ELECTION_COUNTY = "sacramento"
ELECTION_CITY = "sacramento"
# ======================================================================

HERE = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.join(HERE, "calendars")
D = dt.date
DAY = dt.timedelta(days=1)
UTC = dt.timezone.utc
PACIFIC = ZoneInfo("America/Los_Angeles") if ZoneInfo else UTC
USER_AGENT = "chess-ics calendar feeds (https://github.com/%s)" % os.environ.get("GITHUB_REPOSITORY", "unknown")

WIKI_SUMMARY = os.environ.get("WIKI_SUMMARY", "https://en.wikipedia.org/api/rest_v1/page/summary")
TMDB_BASE = os.environ.get("TMDB_BASE", "https://api.themoviedb.org/3")
TWITCH_TOKEN_URL = os.environ.get("TWITCH_TOKEN_URL", "https://id.twitch.tv/oauth2/token")
IGDB_BASE = os.environ.get("IGDB_BASE", "https://api.igdb.com/v4")
TICKETMASTER_BASE = os.environ.get("TICKETMASTER_BASE", "https://app.ticketmaster.com/discovery/v2")
SEATGEEK_BASE = os.environ.get("SEATGEEK_BASE", "https://api.seatgeek.com/2")
CIVIC_BASE = os.environ.get("CIVIC_BASE", "https://www.googleapis.com/civicinfo/v2")

TITLES = {
    "sports": "Sports Milestones", "elections": "Elections (US, California, Sacramento)",
    "movies": "Big Movie Releases", "tv": "Big TV Premieres", "games": "Big Video Game Releases",
    "local-events": "Top Sacramento Events",
}


class FetchError(Exception):
    pass


def secret(name):
    return (os.environ.get(name) or "").strip()


def fetch_json(url, headers=None, data=None, attempts=3):
    """GET (or POST when data is given) a URL and parse JSON. Returns None for 404."""
    hdrs = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    hdrs.update(headers or {})
    body = data.encode("utf-8") if isinstance(data, str) else data
    problem = ""
    for attempt in range(1, attempts + 1):
        req = urllib.request.Request(url, data=body, headers=hdrs, method="POST" if body is not None else "GET")
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            problem = "HTTP %s" % e.code
            if e.code in (401, 403):
                raise FetchError(problem + " (check the key)")
            if e.code != 429 and e.code < 500:
                raise FetchError(problem)
        except (OSError, ValueError) as e:
            problem = str(e)
        if attempt < attempts:
            time.sleep(5 * attempt)
    raise FetchError(problem or "no response")


def first_sentence(text, limit=220):
    text = re.sub(r"\s+", " ", text or "").strip()
    m = re.match(r"(.+?[.!?])(\s|$)", text)
    s = m.group(1) if m else text
    return s if len(s) <= limit else s[: limit - 1].rsplit(" ", 1)[0] + "\u2026"


def wiki_link(term):
    return "https://en.wikipedia.org/w/index.php?" + urllib.parse.urlencode({"search": term, "go": "Go"})


def nth_weekday(year, month, weekday, n):
    first = D(year, month, 1)
    return first + dt.timedelta(days=(weekday - first.weekday()) % 7 + 7 * (n - 1))


# Notes layout (same rules in every calendar):
#   1. what it is / the most useful fact, 2. short details ("Label: value" lines, or one compact
#   line of facts joined by " · "), 3. background, 4. links, each on its own labelled line,
#   5. source.  One blank line between sections. Never repeat the title, date, time or place
#   (the calendar shows those; the full address goes in the place field), never show a link twice.
DOT = " \u00b7 "
SENTENCE_END = re.compile(r"(?<!\bSt)(?<!\bMt)(?<!\bDr)(?<!\bMr)(?<!\bMs)(?<!\bJr)(?<!\bSr)(?<!\bvs)"
                          r"(?<!\.[A-Z])(?<!\s[A-Z])[.!?]\s+(?=[A-Z\"\u201c])")


def notes(*sections):
    """Join sections (a string or a list of lines) with one blank line between them."""
    out = []
    for sec in sections:
        lines = [sec] if isinstance(sec, str) else list(sec or [])
        text = "\n".join(l.rstrip() for l in lines if l).strip()
        if text:
            out.append(text)
    return "\n\n".join(out)


def paragraphs(text):
    """Split background text after its first sentence, so it reads as two short paragraphs."""
    m = SENTENCE_END.search(text or "")
    return [text or ""] if not m else [text[:m.start() + 1].strip(), text[m.end():].strip()]


def names(items, limit, joiner=", "):
    items = [x for x in items if x]
    more = len(items) - limit
    return joiner.join(items[:limit]) + (" + %d more" % more if more > 0 else "")


def runtime(minutes):
    h, m = divmod(int(minutes), 60)
    return ("%d hr %d min" % (h, m) if m else "%d hr" % h) if h else "%d min" % m


def ev(start, title, notes, days=1, end=None, url="", location=""):
    """All-day event when start is a date; timed event when start is a datetime (then give end)."""
    return {"start": start, "days": days, "end": end, "title": title, "notes": notes,
            "url": url, "location": location}


# --------------------------------------------------------------- date reading (Wikipedia)

_MON = (r"\b(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|"
        r"sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\b\.?")
_D = r"(?<!\d)(\d{1,2})(?:st|nd|rd|th)?(?!\d)"
_Y = r"(?:,?\s*(\d{4}))?"
_SEP = r"\s*,?\s*(?:-|\u2013|\u2014|to|until|through|and)\s*"
_MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}
RANGE_RX = [
    ("DMDM", re.compile(_D + r"\s+" + _MON + _Y + _SEP + _D + r"\s+" + _MON + _Y, re.I)),
    ("MDMD", re.compile(_MON + r"\s+" + _D + _Y + _SEP + _MON + r"\s+" + _D + _Y, re.I)),
    ("DDM", re.compile(_D + _SEP + _D + r"\s+" + _MON + _Y, re.I)),
    ("MDD", re.compile(_MON + r"\s+" + _D + _SEP + _D + _Y, re.I)),
]
SINGLE_RX = [
    ("MD", re.compile(_MON + r"\s+" + _D + _Y, re.I)),
    ("DM", re.compile(_D + r"\s+" + _MON + _Y, re.I)),
]


def _mk(year, mon, day):
    try:
        return D(int(year), _MONTHS[mon[:3].lower()], int(day))
    except (ValueError, KeyError):
        return None


def date_ranges(text, year):
    out = []
    for kind, rx in RANGE_RX:
        for m in rx.finditer(text):
            g = m.groups()
            if kind == "DMDM":
                d1, m1, y1, d2, m2, y2 = g
            elif kind == "MDMD":
                m1, d1, y1, m2, d2, y2 = g
            elif kind == "DDM":
                d1, d2, m1, y2 = g
                m2, y1 = m1, None
            else:
                m1, d1, d2, y2 = g
                m2, y1 = m1, None
            y2 = int(y2) if y2 else (int(y1) if y1 else year)
            y1 = int(y1) if y1 else y2
            a, b = _mk(y1, m1, d1), _mk(y2, m2, d2)
            if a and b and 0 < (b - a).days <= 14:
                out.append((m.start(), a, b))
    return sorted(out)


def single_dates(text, year):
    out = []
    for kind, rx in SINGLE_RX:
        for m in rx.finditer(text):
            g = m.groups()
            mon, day, y = (g[0], g[1], g[2]) if kind == "MD" else (g[1], g[0], g[2])
            d = _mk(int(y) if y else year, mon, day)
            if d:
                out.append((m.start(), d))
    return sorted(out)


def sentence_at(text, pos):
    """The sentence of text that contains position pos."""
    starts = [0] + [m.end() for m in re.finditer(SENT_END, text)]
    begin = max(s for s in starts if s <= pos)
    return text[begin:]


def wiki_extract(title):
    data = fetch_json("%s/%s" % (WIKI_SUMMARY, urllib.parse.quote(title.replace(" ", "_"))))
    if not isinstance(data, dict) or data.get("type") != "standard":
        return ""
    if str(data.get("title", "")).replace("_", " ").lower() != title.lower():
        return ""  # redirected to some other article
    return re.sub(r"\s+", " ", data.get("extract") or "")


# End of a sentence: a period + space + capital, but not "St. Louis", "U.S. Bank" or "J. Smith".
SENT_END = r"(?<!St)(?<!Mt)(?<!Ft)(?<!\.[A-Z])(?<!\s[A-Z])\.\s+(?=[A-Z])"
_CAP = r"[A-Z][\w.'&-]*(?: (?:of |de |the )?[A-Z][\w.'&-]*)*"


def place_in(text):
    """'... at Ford Field in Detroit, Michigan' -> 'Ford Field, Detroit, Michigan'."""
    text = re.split(SENT_END, text, 1)[0]  # this sentence only
    m = re.search(r"\bat (?:the )?(" + _CAP + r")(?:,? in (" + _CAP + r"(?:, " + _CAP + r")?))?", text)
    if not m:
        m = re.search(r"\b()in (" + _CAP + r"(?:, " + _CAP + r")?)", text)
    if not m:
        return ""
    place = ", ".join(p.strip().rstrip(".") for p in m.groups() if p)
    return re.sub(r"\bD\.C$", "D.C.", place)


# --------------------------------------------------------------- 1. sports

# Officially announced dates (checked December 2026). Wikipedia fills in the other years.
SPORTS_KNOWN = {
    ("combine", 2027): {"start": D(2027, 3, 1), "end": D(2027, 3, 8), "place": "Indianapolis, Indiana"},
    ("nfl_draft", 2027): {"start": D(2027, 4, 29), "end": D(2027, 5, 1), "place": "National Mall, Washington, D.C."},
    ("all_star", 2027): {"start": D(2027, 2, 21), "place": "Mortgage Matchup Center, Phoenix, Arizona"},
    ("mens", 2027): {"start": D(2027, 4, 5), "place": "Ford Field, Detroit, Michigan", "selection": D(2027, 3, 14)},
    ("mens", 2028): {"start": D(2028, 4, 3), "place": "Allegiant Stadium, Las Vegas, Nevada"},
    ("nba_draft", 2026): {"start": D(2026, 6, 23), "end": D(2026, 6, 24), "place": "Barclays Center, Brooklyn, New York"},
    ("all_star", 2026): {"start": D(2026, 2, 15), "place": "Intuit Dome, Inglewood, California"},
}

SPORTS_ABOUT = {
    "NFL Scouting Combine": "Top college prospects run drills like the 40-yard dash, lift, and interview with all 32 "
                            "NFL teams ahead of the draft.",
    "NFL Draft": "NFL teams pick college players over seven rounds, with the worst teams picking first. "
                 "Round 1 is on the first night, rounds 2\u20133 the next day and rounds 4\u20137 on the last day.",
    "NBA Draft": "NBA teams pick new players over two rounds, on two nights. A lottery sets the order of the top picks.",
    "NBA Rising Stars": "Opening night of All-Star weekend, showcasing the league's best rookies and second-year players.",
    "NBA All-Star Saturday Night": "The Skills Challenge, Three-Point Contest and Slam Dunk Contest.",
    "NBA All-Star Game": "Exhibition game of the league's top players, chosen by fans, players, media and coaches.",
    "Selection Sunday": "The men's NCAA tournament bracket (March Madness) is revealed: who's in, seeds and matchups.",
    "Men's Final Four": "National semifinals of the NCAA men's basketball tournament: the last four teams play.",
    "Men's National Championship": "Title game of the NCAA men's tournament, traditionally followed by "
                                   "\"One Shining Moment.\"",
    "Women's Final Four": "National semifinals of the NCAA women's basketball tournament.",
    "Women's National Championship": "Title game of the NCAA women's basketball tournament.",
}


def sports_from_wikipedia(key, year):
    """Find the dates for one event in one year from its Wikipedia article. None if not found."""
    if key == "nfl_draft":
        text = wiki_extract("%d NFL draft" % year)
        for pos, a, b in date_ranges(text, year):
            if a.month in (4, 5) and a.weekday() == 3:
                return {"start": a, "end": b, "place": place_in(sentence_at(text, pos))}
    elif key == "nba_draft":
        text = wiki_extract("%d NBA draft" % year)
        for pos, a, b in date_ranges(text, year):
            if a.month in (6, 7):
                return {"start": a, "end": b, "place": place_in(sentence_at(text, pos))}
    elif key == "combine":
        text = wiki_extract("%d NFL Scouting Combine" % year)
        for pos, a, b in date_ranges(text, year):
            if a.month in (2, 3):
                return {"start": a, "end": b, "place": place_in(sentence_at(text, pos))}
    elif key == "all_star":
        text = wiki_extract("%d NBA All-Star Game" % year)
        for pos, d in single_dates(text, year):
            if d.month in (2, 3) and d.year == year and d.weekday() == 6:
                return {"start": d, "place": place_in(sentence_at(text, pos))}
    elif key in ("mens", "womens"):
        text = wiki_extract("%d NCAA Division I %s basketball tournament" % (year, "men's" if key == "mens" else "women's"))
        found = {}
        for sentence in re.split(SENT_END, text):
            low = sentence.lower()
            if "championship" in low:
                idx = low.find("championship")
                for pos, d in single_dates(sentence, year):
                    want = 0 if key == "mens" else 6  # Monday / Sunday
                    if pos > idx and d.month in (3, 4) and d.weekday() == want:
                        found = {"start": d, "place": place_in(sentence[pos:])}
                        break
            if "selection sunday" in low and found is not None:
                for pos, d in single_dates(sentence, year):
                    if d.month == 3 and d.weekday() == 6:
                        found.setdefault("selection", d)
        if found.get("start"):
            return found
    return None


def build_sports(today):
    keys = ["combine", "nfl_draft", "nba_draft", "all_star", "mens"] + (["womens"] if INCLUDE_WOMENS_TOURNAMENT else [])
    out, problems, wiki_down = [], 0, False
    for year in range(today.year - 1, today.year + 3):
        for key in keys:
            info = SPORTS_KNOWN.get((key, year))
            if info is None and not wiki_down:
                try:
                    info = sports_from_wikipedia(key, year)
                except FetchError as e:
                    problems += 1
                    wiki_down = True  # don't keep retrying Wikipedia this run
                    print("  sports: Wikipedia unavailable this run (%s)" % e)
                time.sleep(0.5)
            if not info:
                continue
            place = info.get("place", "")
            s = info["start"]

            def add(start, name, days=1):
                link = "Learn more: " + wiki_link(name.replace("Men's ", "NCAA ").replace("Women's ", "NCAA women's "))
                out.append(ev(start, name, notes(*paragraphs(SPORTS_ABOUT[name]), link), days=days, location=place))
            if key == "combine":
                add(s, "NFL Scouting Combine", (info["end"] - s).days + 1)
            elif key == "nfl_draft":
                add(s, "NFL Draft", (info["end"] - s).days + 1)
            elif key == "nba_draft":
                add(s, "NBA Draft", (info.get("end", s) - s).days + 1)
            elif key == "all_star":
                add(s - 2 * DAY, "NBA Rising Stars")
                add(s - DAY, "NBA All-Star Saturday Night")
                add(s, "NBA All-Star Game")
            elif key == "mens":
                add(s - 2 * DAY, "Men's Final Four")
                add(s, "Men's National Championship")
                if info.get("selection"):
                    add(info["selection"], "Selection Sunday")
            elif key == "womens":
                add(s - 2 * DAY, "Women's Final Four")
                add(s, "Women's National Championship")
    return out, problems


# --------------------------------------------------------------- 2. elections

LINK = {
    "status": "Check your registration: https://voterstatus.sos.ca.gov",
    "register": "Register to vote: https://registertovote.ca.gov",
    "track": "Track your ballot: https://wheresmyballot.sos.ca.gov",
    "county": "Vote centers, drop boxes and sample ballot: https://elections.saccounty.gov",
    "results": "Results: https://electionresults.sos.ca.gov",
}


def links(*keys):
    return [LINK[k] for k in keys]


def first_tuesday_after_first_monday(year, month):
    return nth_weekday(year, month, 0, 1) + DAY


def offices(year, primary):
    """What's on the ballot, by the regular election cycle (neutral, no candidates)."""
    parts = []
    if year % 4 == 0:
        parts.append("President (party primaries)" if primary else "President and Vice President")
    if (year - 2028) % 6 == 0 or (year - 2024) % 6 == 0:
        parts.append("one of California's U.S. Senate seats")
    if year % 4 == 2:
        parts.append("Governor and the other statewide offices")
    parts.append("all U.S. House seats")
    parts.append("all State Assembly seats and half of the State Senate")
    parts.append("local offices and measures (see your sample ballot)")
    return ["On the ballot"] + ["\u2022 " + p[0].upper() + p[1:] for p in parts]


def build_elections(today):
    out = []
    by_date = {}
    for year in range(today.year - 1, today.year + 5):
        if year % 2:
            if year - 1 >= today.year - 1 and (year - 1) % 4 == 0:
                inaug = D(year, 1, 20)
                out.append(ev(inaug, "Presidential Inauguration Day", notes(
                    "The President-elect and Vice President-elect are sworn in at noon Eastern time, beginning a "
                    "four-year term.", "Learn more: " + wiki_link("United States presidential inauguration"))))
            continue
        presidential = year % 4 == 0
        primary = first_tuesday_after_first_monday(year, 3 if presidential else 6)
        general = first_tuesday_after_first_monday(year, 11)
        for day, name, is_primary in (
                (primary, "California %s Primary" % ("Presidential" if presidential else "Statewide"), True),
                (general, "%s General Election" % ("Presidential" if presidential else "Midterm"), False)):
            kind = ("Top-two primary: for state and congressional offices, the two leading candidates advance to "
                    "November, whatever their party." + (" Parties also hold their presidential primaries." if presidential else "")
                    ) if is_primary else (
                    "Federal, state and local general election." +
                    (" Americans choose the President." if presidential else " Midterm: halfway through the President's term."))
            by_date[day] = name
            out += [
                ev(day - 29 * DAY, "%s: mail ballots go out" % name, notes(
                    "Every active registered California voter is mailed a ballot starting today, and official drop "
                    "boxes open.", links("track", "county"))),
                ev(day - 15 * DAY, "%s: registration deadline" % name, notes(
                    "Last day to register online or by mail.",
                    "After today you can still register and vote in person at any vote center (same-day registration).",
                    links("status", "register"))),
                ev(day - 10 * DAY, "%s: early vote centers open" % name, notes(
                    "Sacramento County's 11-day vote centers open today; every vote center opens 3 days before "
                    "Election Day.", "You can vote at any vote center in the county.", links("county"))),
                ev(day, name, notes(
                    kind, offices(year, is_primary),
                    "Polls and vote centers close at 8 PM. Mail ballots must be postmarked today or dropped off by 8 PM.",
                    links("results", "county", "track"))),
            ]
    # Special and local elections from Google's election data (needs a key).
    key = secret("GOOGLE_CIVIC_API_KEY")
    problems = 0
    if key:
        try:
            data = fetch_json("%s/elections?%s" % (CIVIC_BASE, urllib.parse.urlencode({"key": key}))) or {}
            state = "ocd-division/country:us/state:%s" % ELECTION_STATE
            for e in data.get("elections", []):
                ocd, name = str(e.get("ocdDivisionId", "")), str(e.get("name", ""))
                if "test" in name.lower() or not ocd.startswith(state):
                    continue
                if ocd != state and "county:%s" % ELECTION_COUNTY not in ocd and "place:%s" % ELECTION_CITY not in ocd:
                    continue
                try:
                    day = D.fromisoformat(str(e.get("electionDay")))
                except ValueError:
                    continue
                if day in by_date:
                    continue  # already on the calendar
                out.append(ev(day, name, notes(
                    "Special or local election, listed by the Voting Information Project.",
                    "Check your sample ballot to see whether it covers your address.",
                    links("results", "county"))))
                out.append(ev(day - 15 * DAY, "%s: registration deadline" % name, notes(
                    "Last day to register online or by mail.",
                    "After today you can still register and vote in person (same-day registration).",
                    links("status", "register"))))
        except FetchError as e:
            problems += 1
            print("  elections: Google election data unavailable (%s)" % e)
    else:
        print("  elections: GOOGLE_CIVIC_API_KEY not set; special/local elections not included")
    return out, problems


# --------------------------------------------------------------- 3. movies, TV, games

def tmdb(path, params=None):
    key = secret("TMDB_API_KEY")
    params = dict(params or {})
    headers = {}
    if key.startswith("eyJ"):  # "API Read Access Token"
        headers["Authorization"] = "Bearer " + key
    else:
        params["api_key"] = key
    time.sleep(0.1)
    return fetch_json("%s%s?%s" % (TMDB_BASE, path, urllib.parse.urlencode(params)), headers=headers) or {}


def build_movies(today):
    end = today + dt.timedelta(days=RELEASE_DAYS_AHEAD)
    candidates = []
    for page in (1, 2, 3):
        data = tmdb("/discover/movie", {
            "region": "US", "with_release_type": "2|3", "release_date.gte": today.isoformat(),
            "release_date.lte": end.isoformat(), "sort_by": "popularity.desc", "include_adult": "false",
            "language": "en-US", "page": page})
        candidates += data.get("results") or []
    out, seen = [], set()
    for m in sorted(candidates, key=lambda m: -(m.get("popularity") or 0)):
        if len(out) >= MOVIES_MAX or m.get("id") in seen:
            continue
        seen.add(m.get("id"))
        info = tmdb("/movie/%s" % m["id"], {"append_to_response": "release_dates,credits", "language": "en-US"})
        us = [r for r in (info.get("release_dates") or {}).get("results", []) if r.get("iso_3166_1") == "US"]
        dates = sorted((r.get("type"), r.get("release_date", "")[:10], r.get("certification", ""))
                       for c in us for r in c.get("release_dates", []) if r.get("type") in (2, 3))
        wide = [x for x in dates if x[0] == 3] or dates
        try:
            release = D.fromisoformat(min(x[1] for x in wide))
        except ValueError:
            continue
        if not (today <= release <= end):
            continue
        cert = next((x[2] for x in wide if x[2]), "")
        cast = [c["name"] for c in (info.get("credits") or {}).get("cast", [])[:3] if c.get("name")]
        directors = [c["name"] for c in (info.get("credits") or {}).get("crew", []) if c.get("job") == "Director"][:2]
        genres = [g["name"] for g in info.get("genres", []) if g.get("name")]
        facts = DOT.join(x for x in ["In theaters", "Rated " + cert if cert else "",
                                     runtime(info["runtime"]) if info.get("runtime") else "",
                                     ", ".join(genres[:3])] if x)
        people = [("Starring: " + ", ".join(cast)) if cast else "",
                  ("Director: " if len(directors) == 1 else "Directors: ") + " and ".join(directors) if directors else ""]
        link = "https://www.themoviedb.org/movie/%s" % m["id"]
        out.append(ev(release, "\U0001f3ac " + (info.get("title") or m.get("title", "")), notes(
            first_sentence(info.get("overview")), [facts] + people, "More info: " + link, "Source: TMDB")))
    return out


def build_tv(today):
    end = today + dt.timedelta(days=120)
    candidates = []
    for page in (1, 2, 3):
        data = tmdb("/discover/tv", {
            "air_date.gte": today.isoformat(), "air_date.lte": end.isoformat(), "sort_by": "popularity.desc",
            "language": "en-US", "include_null_first_air_dates": "false",
            "without_genres": "10763,10767,10766", "page": page})  # skip news, talk and soap shows
        candidates += data.get("results") or []
    out, seen = [], set()
    for s in sorted(candidates, key=lambda s: -(s.get("popularity") or 0)):
        if len(out) >= TV_MAX or s.get("id") in seen:
            continue
        seen.add(s.get("id"))
        info = tmdb("/tv/%s" % s["id"], {"language": "en-US"})
        nxt = info.get("next_episode_to_air") or {}
        if nxt.get("episode_number") != 1 or not nxt.get("air_date"):
            continue  # only season and series premieres
        try:
            day = D.fromisoformat(nxt["air_date"])
        except ValueError:
            continue
        if not (today <= day <= end):
            continue
        season = nxt.get("season_number") or 1
        name = info.get("name") or s.get("name", "")
        title = "\U0001f4fa %s (series premiere)" % name if season == 1 else "\U0001f4fa %s: Season %d premiere" % (name, season)
        networks = [n["name"] for n in info.get("networks", []) if n.get("name")]
        genres = [g["name"] for g in info.get("genres", []) if g.get("name")]
        facts = DOT.join(x for x in [", ".join(networks[:2]), ", ".join(genres[:3])] if x)
        link = "https://www.themoviedb.org/tv/%s" % s["id"]
        out.append(ev(day, title, notes(first_sentence(info.get("overview")), facts,
                                        "More info: " + link, "Source: TMDB")))
    return out


def build_games(today):
    token_data = fetch_json(TWITCH_TOKEN_URL, data=urllib.parse.urlencode({
        "client_id": secret("TWITCH_CLIENT_ID"), "client_secret": secret("TWITCH_CLIENT_SECRET"),
        "grant_type": "client_credentials"}), headers={"Content-Type": "application/x-www-form-urlencoded"}) or {}
    token = token_data.get("access_token")
    if not token:
        raise FetchError("no Twitch access token (check TWITCH_CLIENT_ID / TWITCH_CLIENT_SECRET)")
    start = int(dt.datetime(today.year, today.month, today.day, tzinfo=UTC).timestamp())
    end = start + RELEASE_DAYS_AHEAD * 86400
    query = ("fields name,first_release_date,hypes,summary,url,platforms.abbreviation,genres.name,"
             "involved_companies.developer,involved_companies.company.name,"
             "release_dates.date,release_dates.human;"
             " where first_release_date >= %d & first_release_date <= %d & hypes > 0"
             " & version_parent = null & parent_game = null; sort hypes desc; limit 60;" % (start, end))
    games = fetch_json(IGDB_BASE + "/games", data=query, headers={
        "Client-ID": secret("TWITCH_CLIENT_ID"), "Authorization": "Bearer " + token,
        "Content-Type": "text/plain"}) or []
    out = []
    for g in games:
        if len(out) >= GAMES_MAX:
            break
        ts = g.get("first_release_date")
        if not isinstance(ts, int):
            continue
        same = [r for r in g.get("release_dates", []) if r.get("date") == ts and r.get("human")]
        exact = [r for r in same if re.match(r"^[A-Z][a-z]{2} \d{1,2}, \d{4}$", r["human"])]
        if same and not exact:
            continue  # only a year or quarter is known (e.g. "2027" or "Q3 2027"), not the real day
        day = dt.datetime.fromtimestamp(ts, UTC).date()
        platforms = [p.get("abbreviation") for p in g.get("platforms", []) if p.get("abbreviation")]
        genres = [x.get("name") for x in g.get("genres", []) if x.get("name")]
        devs = [c["company"]["name"] for c in g.get("involved_companies", [])
                if c.get("developer") and isinstance(c.get("company"), dict) and c["company"].get("name")]
        facts = DOT.join(x for x in [names(platforms, 6), ", ".join(genres[:3])] if x)
        dev = (("Developer: " if len(devs) == 1 else "Developers: ") + " and ".join(devs[:2])) if devs else ""
        out.append(ev(day, "\U0001f3ae " + g.get("name", ""), notes(
            first_sentence(g.get("summary")), [facts, dev], ("More info: " + g["url"]) if g.get("url") else "",
            "Source: IGDB")))
    return out


# --------------------------------------------------------------- 4. local events
# Two possible sources. Either one is enough; with both, shows listed on both appear once.
#   SeatGeek      free key from any SeatGeek account (personal email is fine)  -> SEATGEEK_CLIENT_ID
#   Ticketmaster  optional, add later if you get a key                          -> TICKETMASTER_API_KEY

BIG_VENUES = {"golden 1 center": 3, "memorial auditorium": 2, "safe credit union": 2, "sutter health park": 2,
              "cal expo": 1, "crest theatre": 1, "channel 24": 1, "ace of spades": 1, "punch line": 1,
              "harris center": 1, "mondavi center": 1, "hard rock live": 2}
JUNK = re.compile(r"parking|suite|upgrade|vip package|add-on|addon|voucher|gift card|locker|shuttle|camping|"
                  r"merchandise|fast lane|premium seat", re.I)
ICONS = {"music": "\U0001f3b5 ", "comedy": "\U0001f3a4 ", "theater": "\U0001f3ad ", "family": "\U0001f3aa ",
         "sports": "\U0001f3df ", "film": "\U0001f3ac ", "other": "\U0001f39f "}
SHOW_HOURS = {"theater": 2.0, "comedy": 2.0}  # everything else is blocked as 3 hours
SAME_SHOW = dt.timedelta(minutes=15)

TM_GROUP = {"Music": "music", "Arts & Theatre": "theater", "Family": "family", "Sports": "sports", "Film": "film"}
SG_KIND = {"concert": ("music", "Concert"), "music_festival": ("music", "Music festival"),
           "classical": ("music", "Classical music"), "classical_orchestral_instrumental": ("music", "Classical music"),
           "classical_opera": ("theater", "Opera"), "opera": ("theater", "Opera"), "comedy": ("comedy", "Comedy show"),
           "theater": ("theater", "Theater"), "broadway_tickets_national": ("theater", "Broadway show"),
           "musical": ("theater", "Musical"), "dance_performance_tour": ("theater", "Dance"),
           "family": ("family", "Family show"), "circus": ("family", "Circus"), "film": ("film", "Film"),
           "literary": ("other", "Talk")}
SG_SPORTS = re.compile(r"(?:^|_)(?:sports|nba|nfl|mlb|nhl|mls|wnba|nwsl|ncaa|minor_league|baseball|basketball|"
                       r"football|hockey|soccer|wrestling|boxing|mma|ufc|motorsports?|racing|rodeo|monster_truck|"
                       r"tennis|golf|volleyball|lacrosse)(?:_|$)", re.I)


def norm(text):
    t = re.sub(r"[^a-z0-9]+", " ", (text or "").lower()).strip()
    return re.sub(r"^the ", "", t)


def venue_bonus(name):
    return max([v for k, v in BIG_VENUES.items() if k in (name or "").lower()] or [0])


def show(name, day, timed, score, group, kind, venue, address, lineup, url, source,
         status="", act="", price_lo=None, price_hi=None):
    return {"name": name, "day": day, "timed": timed, "score": score, "group": group, "kind": kind,
            "venue": venue, "venue_n": norm(venue), "address": address, "lineup": lineup, "status": status,
            "act": norm(act or name), "price_lo": price_lo, "price_hi": price_hi,
            "links": [(source, url)] if url else [], "sources": [source], "also": []}


def from_ticketmaster(now, endt):
    key = secret("TICKETMASTER_API_KEY")
    events = []
    for page in range(5):  # Ticketmaster returns at most 1,000 results per search
        params = {"apikey": key, "latlong": LOCAL_LATLONG, "radius": LOCAL_RADIUS_MILES, "unit": "miles",
                  "startDateTime": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "endDateTime": endt.strftime("%Y-%m-%dT%H:%M:%SZ"),
                  "size": 200, "page": page, "sort": "date,asc", "locale": "*"}
        data = fetch_json("%s/events.json?%s" % (TICKETMASTER_BASE, urllib.parse.urlencode(params))) or {}
        events += (data.get("_embedded") or {}).get("events", [])
        if page + 1 >= ((data.get("page") or {}).get("totalPages") or 0):
            break
        time.sleep(0.3)

    items = []
    for e in events:
        name = (e.get("name") or "").strip()
        dates = e.get("dates") or {}
        status = ((dates.get("status") or {}).get("code") or "").lower()
        cls = (e.get("classifications") or [{}])[0]
        segment = (cls.get("segment") or {}).get("name", "")
        genre = (cls.get("genre") or {}).get("name", "")
        if not name or JUNK.search(name) or status in ("cancelled", "canceled"):
            continue
        start = dates.get("start") or {}
        try:
            local_day = D.fromisoformat(start.get("localDate", ""))
        except ValueError:
            continue
        timed = None
        if start.get("dateTime") and not start.get("timeTBA") and not start.get("noSpecificTime"):
            try:
                timed = dt.datetime.strptime(start["dateTime"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)
            except ValueError:
                timed = None
        venue = ((e.get("_embedded") or {}).get("venues") or [{}])[0]
        venue_name = venue.get("name", "")
        attractions = (e.get("_embedded") or {}).get("attractions") or []
        upcoming = max([(a.get("upcomingEvents") or {}).get("_total", 0) or 0 for a in attractions] or [0])
        group = "comedy" if genre == "Comedy" else TM_GROUP.get(segment, "other")
        genre = "" if genre in ("Undefined", "Other") else genre
        if group == "music":
            kind = "%s concert" % genre if genre else "Concert"
        elif group == "comedy":
            kind = "Comedy show"
        else:
            kind = genre or segment
        price = (e.get("priceRanges") or [{}])[0]
        address = ", ".join(x for x in [(venue.get("address") or {}).get("line1", ""),
                                        (venue.get("city") or {}).get("name", "")] if x)
        items.append(show(name, local_day, timed, 2 * math.log10(1 + upcoming) + venue_bonus(venue_name), group, kind,
                          venue_name, address, [a.get("name") for a in attractions if a.get("name")],
                          e.get("url", ""), "Ticketmaster", status=status,
                          act=attractions[0].get("name") if attractions else name,
                          price_lo=price.get("min"), price_hi=price.get("max") or price.get("min")))
    return items


def seatgeek_kind(e):
    typ = (e.get("type") or "").lower()
    taxes = [str(t.get("name") or "").lower() for t in e.get("taxonomies") or []]
    if SG_SPORTS.search(typ) or any(SG_SPORTS.search(t) for t in taxes):
        return "sports", "Sports"
    for t in [typ] + taxes:
        if t in SG_KIND:
            return SG_KIND[t]
    if "comedy" in typ:
        return "comedy", "Comedy show"
    return "other", typ.replace("_", " ").capitalize()


def from_seatgeek(now, endt):
    lat, lon = [x.strip() for x in LOCAL_LATLONG.split(",")]
    per_page, events = 100, []
    for page in range(1, 31):  # up to 3,000 events
        params = {"client_id": secret("SEATGEEK_CLIENT_ID"), "lat": lat, "lon": lon,
                  "range": "%dmi" % LOCAL_RADIUS_MILES, "datetime_utc.gte": now.strftime("%Y-%m-%dT%H:%M:%S"),
                  "datetime_utc.lte": endt.strftime("%Y-%m-%dT%H:%M:%S"), "sort": "datetime_utc.asc",
                  "per_page": per_page, "page": page}
        if secret("SEATGEEK_CLIENT_SECRET"):
            params["client_secret"] = secret("SEATGEEK_CLIENT_SECRET")
        data = fetch_json("%s/events?%s" % (SEATGEEK_BASE, urllib.parse.urlencode(params))) or {}
        batch = data.get("events") or []
        events += batch
        if not batch or page * per_page >= ((data.get("meta") or {}).get("total") or 0):
            break
        time.sleep(0.5)

    items = []
    for e in events:
        name = (e.get("title") or e.get("short_title") or "").strip()
        status = (e.get("status") or "").lower()
        if not name or JUNK.search(name) or status in ("cancelled", "canceled") or e.get("date_tbd"):
            continue
        group, kind = seatgeek_kind(e)
        try:
            local_day = D.fromisoformat((e.get("datetime_local") or "")[:10])
        except ValueError:
            continue
        timed = None
        if e.get("datetime_utc") and not e.get("time_tbd") and not e.get("datetime_tbd"):
            try:
                timed = dt.datetime.strptime(e["datetime_utc"][:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=UTC)
            except ValueError:
                timed = None
        venue = e.get("venue") or {}
        performers = e.get("performers") or []
        lead = next((p for p in performers if p.get("primary")), performers[0] if performers else {})
        if group == "music" and kind == "Concert":
            genres = lead.get("genres") or []
            g = next((x.get("name") for x in genres if x.get("primary")), genres[0].get("name") if genres else "")
            if g:
                kind = "%s concert" % g
        try:
            popularity = max([float(e.get("score") or 0)] + [0.8 * float(p.get("score") or 0) for p in performers])
        except (TypeError, ValueError):
            popularity = 0.0
        lowest = (e.get("stats") or {}).get("lowest_price")
        address = ", ".join(x for x in [venue.get("address") or "", venue.get("city") or ""] if x)
        items.append(show(name, local_day, timed, 10 * popularity + venue_bonus(venue.get("name", "")), group, kind,
                          venue.get("name", ""), address, [p.get("name") for p in performers if p.get("name")],
                          e.get("url", ""), "SeatGeek", status=status, act=lead.get("name") or name,
                          price_lo=lowest))
    return items


def same_show(a, b):
    if a["act"] and a["act"] == b["act"]:
        return True
    near = a["timed"] and b["timed"] and abs(a["timed"] - b["timed"]) <= SAME_SHOW
    return bool(near and a["venue_n"] and b["venue_n"] and (a["venue_n"] in b["venue_n"] or b["venue_n"] in a["venue_n"]))


def combine(a, b):
    """One entry for the same act on the same day: the earliest show, with the other times as 'Also at'."""
    later = dt.datetime.max.replace(tzinfo=UTC)
    first, second = sorted([a, b], key=lambda x: x["timed"] or later)
    out = dict(first)
    out["score"] = max(a["score"], b["score"])
    out["sources"] = first["sources"] + [s for s in second["sources"] if s not in first["sources"]]
    out["links"] = first["links"] + [l for l in second["links"] if l[0] not in [x[0] for x in first["links"]]]
    for field in ("address", "kind"):
        out[field] = first[field] or second[field]
    if len(second["lineup"]) > len(first["lineup"]):
        out["lineup"] = second["lineup"]
    ranged = [x for x in (first, second) if x["price_hi"]]
    if ranged:
        out["price_lo"], out["price_hi"] = ranged[0]["price_lo"], ranged[0]["price_hi"]
    else:
        out["price_lo"] = min([x["price_lo"] for x in (first, second) if x["price_lo"]] or [None])
    if second["status"] in ("postponed", "rescheduled"):
        out["status"] = second["status"]
    also = []
    for t in sorted(t for t in first["also"] + [second["timed"]] + second["also"] if t):
        if out["timed"] and abs(t - out["timed"]) <= SAME_SHOW or any(abs(t - x) <= SAME_SHOW for x in also):
            continue
        also.append(t)
    out["also"] = also
    return out


def build_local_events(today):
    now = dt.datetime.now(UTC).replace(microsecond=0)
    endt = now + dt.timedelta(days=LOCAL_DAYS_AHEAD)
    items, worked, problems = [], [], []
    for source, collect, needs in (("SeatGeek", from_seatgeek, "SEATGEEK_CLIENT_ID"),
                                   ("Ticketmaster", from_ticketmaster, "TICKETMASTER_API_KEY")):
        if not secret(needs):
            continue
        try:
            items += collect(now, endt)
            worked.append(source)
        except FetchError as e:
            problems.append("%s: %s" % (source, e))
    if not worked:
        raise FetchError("; ".join(problems) or "no source")
    for p in problems:
        print("local-events  problem with %s (used %s only)" % (p, " and ".join(worked)))

    by_day = {}
    for it in items:
        if it["group"] == "sports" and not INCLUDE_SPORTS_GAMES_IN_LOCAL_EVENTS:
            continue
        bucket = by_day.setdefault(it["day"], [])
        for i, other in enumerate(bucket):
            if same_show(other, it):
                bucket[i] = combine(other, it)
                break
        else:
            bucket.append(it)

    out = []
    for day, bucket in sorted(by_day.items()):
        for it in sorted(bucket, key=lambda x: -x["score"])[:TOP_EVENTS_PER_DAY]:
            out.append(local_entry(day, it))
    return out


def lineup_line(title, lineup):
    """Performers not already named in the title ('Also performing'), or the full lineup."""
    padded = " %s " % norm(title)
    acts, seen = [], set()
    for a in lineup:
        n = norm(a)
        if n and n != norm(title) and n not in seen:
            seen.add(n)
            acts.append(a)
    in_title = [a for a in acts if " %s " % norm(a) in padded]
    rest = [a for a in acts if a not in in_title]
    if not rest or (not in_title and len(rest) == 1):
        return ""  # nothing new, or just the one headliner
    return ("Also performing: " if in_title else "Lineup: ") + names(rest, 6)


def local_entry(day, it):
    lo, hi = it["price_lo"], it["price_hi"]
    if lo and hi:
        price = "$%d" % lo if hi == lo else "$%d\u2013$%d" % (lo, hi)
    else:
        price = "From $%d" % lo if lo else ""
    details = [
        it["kind"],
        lineup_line(it["name"], it["lineup"]),
        ("Price: " + price) if price else "",
        ("More showtimes: " + ", ".join(t.astimezone(PACIFIC).strftime("%I:%M %p").lstrip("0") for t in it["also"]))
        if it["also"] else "",
        ("Status: " + it["status"].capitalize()) if it["status"] in ("postponed", "rescheduled") else "",
    ]
    if len(it["links"]) == 1:
        tickets = ["Tickets: " + it["links"][0][1]]
    else:
        tickets = ["Tickets on %s: %s" % (source, link) for source, link in it["links"]]
    text = notes(details, tickets, "Source: " + " and ".join(it["sources"]))
    title = ICONS.get(it["group"], ICONS["other"]) + it["name"]
    place = ", ".join(x for x in [it["venue"], it["address"]] if x)
    if it["timed"]:
        end = it["timed"] + dt.timedelta(hours=SHOW_HOURS.get(it["group"], 3.0))
        return ev(it["timed"], title, text, end=end, location=place)
    return ev(day, title, text, location=place)


# --------------------------------------------------------------- calendar files

def ics_escape(text):
    return (text.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,")
            .replace("\r\n", "\\n").replace("\n", "\\n"))


def ics_fold(line):
    if len(line.encode("utf-8")) <= 75:
        return line
    pieces, current = [], ""
    for ch in line:
        limit = 75 if not pieces else 74
        if len((current + ch).encode("utf-8")) > limit:
            pieces.append(current)
            current = ch
        else:
            current += ch
    pieces.append(current)
    return "\r\n ".join(pieces)


def slug(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:60]


def build_ics(key, events, note=""):
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//chess-ics//More calendars//EN", "CALSCALE:GREGORIAN",
             "METHOD:PUBLISH", "X-WR-CALNAME:" + ics_escape(TITLES[key]),
             "REFRESH-INTERVAL;VALUE=DURATION:PT12H", "X-PUBLISHED-TTL:PT12H"]
    if note:
        lines.append("X-WR-CALDESC:" + ics_escape(note))
    for e in sorted(events, key=lambda e: (e["start"] if isinstance(e["start"], dt.datetime)
                                           else dt.datetime(e["start"].year, e["start"].month, e["start"].day, tzinfo=UTC),
                                           e["title"])):
        timed = isinstance(e["start"], dt.datetime)
        day = e["start"].astimezone(PACIFIC).date() if timed else e["start"]
        lines += ["BEGIN:VEVENT",
                  "UID:%s-%s-%s@chess-ics" % (key, slug(e["title"]), day.strftime("%Y%m%d")),
                  "DTSTAMP:20260101T000000Z"]
        if timed:
            lines += ["DTSTART:" + e["start"].astimezone(UTC).strftime("%Y%m%dT%H%M%SZ"),
                      "DTEND:" + e["end"].astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")]
        else:
            lines += ["DTSTART;VALUE=DATE:" + day.strftime("%Y%m%d"),
                      "DTEND;VALUE=DATE:" + (day + dt.timedelta(days=e["days"])).strftime("%Y%m%d")]
        lines += ["SUMMARY:" + ics_escape(e["title"]), "TRANSP:TRANSPARENT"]
        if e.get("location"):
            lines.append("LOCATION:" + ics_escape(e["location"]))
        if e.get("notes"):
            lines.append("DESCRIPTION:" + ics_escape(e["notes"]))
        lines.append("END:VEVENT")
    lines.append("END:VCALENDAR")
    return "\r\n".join(ics_fold(l) for l in lines) + "\r\n"


def write(key, events, note=""):
    with open(os.path.join(OUT_DIR, key + ".ics"), "w", encoding="utf-8", newline="") as f:
        f.write(build_ics(key, events, note))


NEEDS = {
    "movies": ["TMDB_API_KEY"], "tv": ["TMDB_API_KEY"],
    "games": ["TWITCH_CLIENT_ID", "TWITCH_CLIENT_SECRET"],
}
NEEDS_ONE_OF = {"local-events": ["SEATGEEK_CLIENT_ID", "TICKETMASTER_API_KEY"]}
BUILDERS = {"sports": build_sports, "elections": build_elections, "movies": build_movies,
            "tv": build_tv, "games": build_games, "local-events": build_local_events}


def keep_or_placeholder(key, note):
    """Keep yesterday's calendar; only on the very first run write an empty one so the link works."""
    if not os.path.exists(os.path.join(OUT_DIR, key + ".ics")):
        write(key, [], note)


def main():
    today = dt.datetime.now(PACIFIC).date()
    os.makedirs(OUT_DIR, exist_ok=True)
    for key, on in CALENDARS.items():
        if not on:
            continue
        missing = " and ".join(n for n in NEEDS.get(key, []) if not secret(n))
        one_of = NEEDS_ONE_OF.get(key, [])
        if one_of and not any(secret(n) for n in one_of):
            missing = " or ".join(one_of)
        if missing:
            print("%-13s waiting for the %s secret (left empty)" % (key, missing))
            path = os.path.join(OUT_DIR, key + ".ics")
            if not os.path.exists(path) or "BEGIN:VEVENT" not in open(path, encoding="utf-8").read():
                write(key, [], "Add the %s secret on GitHub to turn this calendar on." % missing)
            continue
        try:
            result = BUILDERS[key](today)
        except FetchError as e:
            print("%-13s problem: %s (kept the previous calendar)" % (key, e))
            keep_or_placeholder(key, "Couldn't reach the data source yet (%s). It will try again on the next run." % e)
            continue
        events, problems = result if isinstance(result, tuple) else (result, 0)
        if not events:
            print("%-13s found nothing this time (kept the previous calendar)" % key)
            keep_or_placeholder(key, "Nothing found yet. It will try again on the next run.")
            continue
        write(key, events)
        upcoming = [e for e in sorted(events, key=lambda e: str(e["start"]))
                    if (e["start"].astimezone(PACIFIC).date() if isinstance(e["start"], dt.datetime) else e["start"]) >= today][:3]
        print("%-13s %3d entries%s  next: %s" % (key, len(events), " (%d lookups failed)" % problems if problems else "",
                                                 "; ".join(e["title"] for e in upcoming)))


if __name__ == "__main__":
    main()
