#!/usr/bin/env python3
"""
Major Chess Events  ->  chess.ics

Builds a calendar of the chess events you picked below, using Lichess's free,
public broadcast data (the same events listed at lichess.org/broadcast/calendar).
GitHub runs this every few hours.

For each event you get:
  - one all-day entry covering the whole event, with the current score/standings and Elos
  - one entry per playing day ("Game 9", "Round 5"...) at the time play starts

It writes two files to the top folder of the repository:
  chess.ics    the calendar your calendar app subscribes to
  events.json  a memory of events already seen, so past events stay on your calendar

Uses only Python's built-in tools, so there is nothing to install.
"""

import datetime as dt
import hashlib
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

try:
    from zoneinfo import ZoneInfo
except ImportError:  # very old Python
    ZoneInfo = None

# ===================== WHICH EVENTS TO INCLUDE =====================
# Change True to False to drop an event from your calendar.
# (On GitHub: open this file, click the pencil, edit, then Commit changes.)
INCLUDE = {
    "World Championship":         True,   # the classical title match
    "Candidates Tournament":      True,
    "FIDE World Cup":             True,
    "Grand Swiss":                True,
    "World Rapid & Blitz":        True,
    "World Team Rapid & Blitz":   True,
    "Tata Steel (Wijk aan Zee)":  True,
    "Norway Chess":               True,
    "Sinquefield Cup":            True,
    "Dortmund Chess Days":        True,
    "London Chess Classic":       True,
}

# True = also include women's events and sections
# (Women's World Championship, Women's Candidates, women's rapid & blitz, and so on).
INCLUDE_WOMENS_EVENTS = True

# Add the World Championship and Candidates as soon as FIDE announces their dates
# (months ahead), before Lichess sets up live coverage.
EARLY_ANNOUNCEMENTS = True

# One entry per playing day, e.g. "Game 9", at the time play starts.
SHOW_GAME_DAYS = True
# The all-day entry spanning a whole event only appears while its game schedule
# isn't known yet, so each day shows a single entry. True = always show it as well.
ALWAYS_SHOW_EVENT_BANNERS = False

# Your time zone, used for the "Score updated" time in the notes.
MY_TIME_ZONE = "America/Los_Angeles"

# Text added to the start of every event title. Use "" for none.
TITLE_PREFIX = "♟ "  # chess pawn symbol

CALENDAR_NAME = "Major Chess Events"
# ===================================================================

# What each event is, shown in its notes.
ABOUT = {
    "World Championship": "The World Championship match: the reigning World Champion plays the Candidates "
                          "winner for the classical world title.",
    "Candidates Tournament": "Eight top players play each other twice; the winner earns the right to challenge "
                             "the World Champion.",
    "FIDE World Cup": "Huge knockout tournament with 200+ players; the top finishers qualify for the Candidates.",
    "Grand Swiss": "Large open Swiss tournament of top players; the top finishers qualify for the Candidates.",
    "World Rapid & Blitz": "FIDE's world championships in faster chess (rapid: about 15 minutes per player, "
                           "blitz: about 3), held each December.",
    "World Team Rapid & Blitz": "FIDE's world championship for club teams in rapid and blitz chess.",
    "Tata Steel (Wijk aan Zee)": "Held in Wijk aan Zee, Netherlands since 1938 and often called the "
                                 "\"Wimbledon of chess\"; the first elite tournament of the year.",
    "Norway Chess": "Elite invitational in Stavanger, known for an armageddon playoff after every drawn game.",
    "Sinquefield Cup": "Elite tournament at the Saint Louis Chess Club and a highlight of the Grand Chess Tour.",
    "Dortmund Chess Days": "Long-running German elite tournament, held since 1973.",
    "London Chess Classic": "Annual chess festival in London, first held in 2009.",
}

# How each event above is recognised by its name on Lichess.
# (include pattern, extra words that rule it out). Not case sensitive.
RULES = {
    "World Championship":         (r"\bworld (chess )?championship", r"rapid|blitz|team"),
    "Candidates Tournament":      (r"\bcandidates\b", r"\bmasters?\b"),
    "FIDE World Cup":             (r"\bworld cup\b", r"rapid|blitz|bullet|team|cities"),
    "Grand Swiss":                (r"\bgrand swiss\b", None),
    "World Rapid & Blitz":        (r"\bworld (rapid|blitz)", r"\bteams?\b"),
    "World Team Rapid & Blitz":   (r"\bworld team (rapid|blitz)|\bworld (rapid|blitz)\b.*\bteams?\b", None),
    "Tata Steel (Wijk aan Zee)":  (r"\btata steel\b", r"india|kolkata|rapid|blitz"),
    "Norway Chess":               (r"\bnorway chess\b", r"norway chess open"),
    "Sinquefield Cup":            (r"\bsinquefield\b", None),
    "Dortmund Chess Days":        (r"\bdortmund\b|\bsparkassen\b", r"\bopen\b"),
    "London Chess Classic":       (r"\blondon chess classic\b", r"rapid|blitz|\bopen\b|weekend"),
}
# Words that rule out any event (age groups, amateur, variants, etc.).
ALWAYS_SKIP = (
    r"junior|youth|cadet|senior|amateur|school|kids|children|\bboys\b|\bu-?\d{1,2}\b|"
    r"under[- ]?\d|disab|\bdeaf\b|\bblind|correspondence|solving|composition|qualif|"
    r"freestyle|fischer|960|esports|\bonline\b"
)
WOMENS_WORDS = r"women|woman|\bladies\b|female|\bgirls?\b"

DATA_VERSION = 3     # bump when events.json changes shape
MONTHS_BACK = 12     # how far back to look for recent events
MONTHS_AHEAD = 15    # how far ahead to look (Lichess allows up to the end of next year)
REFRESH_DAYS = 3     # keep refreshing an event's details until this many days after it ends
TIERS = "best,high,normal"  # all official Lichess broadcasts; the name filter does the choosing
STANDINGS_SHOWN = 8  # players listed per section (5 when an event has several sections)
GAME_HOURS = {"standard": 5.0, "rapid": 1.25, "blitz": 0.5}  # rough length of one round

API = os.environ.get("LICHESS_API", "https://lichess.org/api")
SITE = API[: -len("/api")] if API.endswith("/api") else API
HERE = os.path.dirname(os.path.abspath(__file__))
ICS_PATH = os.path.join(HERE, "chess.ics")
STATE_PATH = os.path.join(HERE, "events.json")
USER_AGENT = "chess-ics calendar feed (https://github.com/%s)" % os.environ.get(
    "GITHUB_REPOSITORY", "unknown"
)
UTC = dt.timezone.utc


class FetchError(Exception):
    pass


def zone(name):
    if name and ZoneInfo is not None:
        try:
            return ZoneInfo(name)
        except Exception:
            pass
    return UTC


def from_ms(ms, tz=UTC):
    return dt.datetime.fromtimestamp(ms / 1000, tz)


# --------------------------------------------------------------- filter

def wanted(name):
    """Return the label of the event this name belongs to, or None to skip it."""
    text = name.lower()
    if re.search(ALWAYS_SKIP, text):
        return None
    if not INCLUDE_WOMENS_EVENTS and re.search(WOMENS_WORDS, text):
        return None
    for label, on in INCLUDE.items():
        if not on or label not in RULES:
            continue
        pattern, skip = RULES[label]
        if re.search(pattern, text) and not (skip and re.search(skip, text)):
            return label
    return None


def settings_fingerprint():
    """Changes whenever the event choices change, so old history gets rebuilt."""
    blob = json.dumps([DATA_VERSION, INCLUDE, INCLUDE_WOMENS_EVENTS, RULES, ALWAYS_SKIP], sort_keys=True)
    return hashlib.sha1(blob.encode()).hexdigest()[:12]


# --------------------------------------------------------------- download

def fetch(url, accept="application/json", attempts=4):
    """Download a URL. Returns the text, or None if the page doesn't exist (404).
    Retries on temporary problems, and raises FetchError if it keeps failing."""
    last_problem = ""
    for attempt in range(1, attempts + 1):
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": accept})
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                return resp.read().decode("utf-8")
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            last_problem = "HTTP %s" % e.code
            if e.code == 429:  # Lichess asks clients to wait a full minute when rate limited
                wait = 65
            elif e.code >= 500:
                wait = 15 * attempt
            else:
                raise FetchError("%s for %s" % (last_problem, url))
        except (OSError, ValueError) as e:  # network trouble, timeouts, bad response
            last_problem = str(e)
            wait = 15 * attempt
        if attempts < 4:
            wait = min(wait, 5)  # quick extra sources: don't hold up the run
        if attempt < attempts:
            print("  temporary problem (%s), retrying in %ss..." % (last_problem, wait))
            time.sleep(wait)
    raise FetchError("gave up on %s (%s)" % (url, last_problem))


def month_list(today):
    """(year, month0) pairs from MONTHS_BACK months ago to MONTHS_AHEAD months ahead."""
    index = today.year * 12 + (today.month - 1)
    return [divmod(i, 12) for i in range(index - MONTHS_BACK, index + MONTHS_AHEAD + 1)]


def group_name(item, tour_name):
    """The overall event a section belongs to, e.g. 'Tata Steel Chess 2027 | Masters'
    belongs to 'Tata Steel Chess 2027'."""
    g = item.get("group") if isinstance(item, dict) else None
    if isinstance(g, dict):
        g = g.get("name")
    if isinstance(g, str) and g.strip() and tour_name.startswith(g.strip()):
        return g.strip()
    if " | " in tour_name:
        return tour_name.split(" | ")[0].strip()
    return tour_name


def guess_pace(info, name):
    tc = info.get("fideTC") or info.get("fideTc")
    if tc in GAME_HOURS:
        return tc
    text = (name + " " + str(info.get("tc") or "")).lower()
    if "blitz" in text:
        return "blitz"
    if "rapid" in text:
        return "rapid"
    return "standard"


def to_section(item):
    """Turn one Lichess broadcast into a 'section' record, or None if we don't want it."""
    tour = item.get("tour") if isinstance(item, dict) else None
    if not isinstance(tour, dict):
        return None
    name = str(tour.get("name") or "").strip()
    dates = tour.get("dates") or []
    if not tour.get("id") or not name or not dates or not isinstance(tour.get("tier"), int):
        return None
    group = group_name(item, name)
    if not wanted(name) or not wanted(group):
        return None

    info = tour.get("info") or {}
    tz = zone(info.get("timeZone"))
    start = from_ms(dates[0], tz).date()
    end = max(start, from_ms(dates[-1], tz).date())

    details = []
    for label, key in (("Format", "format"), ("Time control", "tc")):
        if info.get(key):
            details.append("%s: %s" % (label, info[key]))
    if info.get("website"):
        details.append("Official site: %s" % info["website"])

    section = name[len(group):].lstrip(" |:-–") if name != group else ""
    return {
        "tour_id": str(tour["id"]),
        "group": group,
        "section": section,
        "women": bool(re.search(WOMENS_WORDS, section.lower())),
        "tier": tour["tier"],
        "start": start.isoformat(),
        "end": end.isoformat(),
        "tz": info.get("timeZone") or "UTC",
        "pace": guess_pace(info, name),
        "location": str(info.get("location") or ""),
        "url": str(tour.get("url") or ""),
        "details": details,
    }


def fetch_details(sec, now):
    """Get the round schedule and the player list (Elo, score) for one section."""
    text = fetch("%s/broadcast/%s" % (API, sec["tour_id"]))
    data = json.loads(text) if text else {}
    rounds = []
    for r in data.get("rounds") or []:
        if isinstance(r, dict) and isinstance(r.get("startsAt"), int) and r.get("name"):
            rounds.append({"name": str(r["name"]).strip(), "starts_at": r["startsAt"], "url": str(r.get("url") or "")})
    rounds.sort(key=lambda r: r["starts_at"])
    time.sleep(7)  # Lichess allows about 10 of these lookups a minute without an account

    text = fetch("%s/broadcast/%s/players" % (SITE, sec["tour_id"]))
    raw = json.loads(text) if text else []
    players = []
    for p in raw if isinstance(raw, list) else []:
        if isinstance(p, dict) and p.get("name"):
            players.append({
                "name": str(p["name"]).strip(),
                "title": str(p.get("title") or ""),
                "rating": p.get("rating") if isinstance(p.get("rating"), int) else None,
                "score": p.get("score") if isinstance(p.get("score"), (int, float)) else None,
                "played": p.get("played") if isinstance(p.get("played"), int) else 0,
                "rank": p.get("rank") if isinstance(p.get("rank"), int) else None,
            })
    any_played = any(p["played"] for p in players)
    if any_played:
        players.sort(key=lambda p: (p["rank"] or 9999, -(p["score"] or 0), -(p["rating"] or 0)))
    else:
        players.sort(key=lambda p: -(p["rating"] or 0))
    return {
        "rounds": rounds,
        "players": players[:12],
        "player_count": len(players),
        "any_played": any_played,
        "as_of": now.isoformat(),
        "checked_at": now.isoformat(),
    }


def collect_from_lichess(today):
    """Ask Lichess for broadcasts. Returns (sections_by_tour_id, raw_count, requests_ok, requests_failed)."""
    sections, raw, ok, failed = {}, 0, 0, 0

    def add(item):
        nonlocal raw
        if isinstance(item, dict) and isinstance(item.get("tour"), dict):
            raw += 1
        sec = to_section(item)
        if sec:
            sections[sec["tour_id"]] = sec

    # Source 1: every official broadcast that is scheduled or running right now
    # (documented, stable Lichess API).
    print("Checking current and upcoming broadcasts...")
    try:
        text = fetch(API + "/broadcast?nb=100", accept="application/x-ndjson")
        ok += 1
        for line in (text or "").splitlines():
            if line.strip():
                add(json.loads(line))
    except (FetchError, ValueError) as e:
        failed += 1
        print("  problem: %s" % e)

    # Source 2: the month-by-month broadcast calendar (adds recent past events too).
    print("Checking the broadcast calendar month by month...")
    for year, month0 in month_list(today):
        url = "%s/broadcast/calendar/%d/%d?tiers=%s" % (API, year, month0 + 1, TIERS)
        try:
            text = fetch(url)
            ok += 1
            for item in json.loads(text) if text else []:
                add(item)
        except (FetchError, ValueError, TypeError) as e:
            failed += 1
            print("  problem with %d-%02d: %s" % (year, month0 + 1, e))
        time.sleep(1)  # be polite to Lichess

    return sections, raw, ok, failed


# --------------------------------------------------------------- notes text
# Notes layout (same rules in every calendar):
#   1. the most useful fact first (here: the score), 2. short details, 3. background,
#   4. links, each on its own labelled line, 5. source.  One blank line between sections.
#   Never repeat the title, date, time or place (the calendar already shows them),
#   and never show the same link twice.

def notes(*sections):
    """Join sections (a string or a list of lines) with one blank line between them."""
    out = []
    for sec in sections:
        lines = [sec] if isinstance(sec, str) else list(sec or [])
        text = "\n".join(l.rstrip() for l in lines if l is not None).strip("\n")
        if text.strip():
            out.append(text)
    return re.sub(r"\n{3,}", "\n\n", "\n\n".join(out))


def split_links(lines):
    """Separate 'Label: https://...' lines from the rest."""
    links = [l for l in lines if "http://" in l or "https://" in l]
    return [l for l in lines if l not in links], links


def points(x):
    if x is None:
        return "0"
    whole = int(x)
    if abs(x - whole - 0.5) < 1e-9:
        return ("%d" % whole if whole else "") + "½"
    return "%d" % x if x == whole else "%g" % x


def player_name(p, with_title=True):
    name = p["name"]
    if with_title and p.get("title"):
        name = "%s %s" % (p["title"], name)
    return name


def elo(p):
    return " (%s)" % p["rating"] if p.get("rating") else ""


def section_standings(sec, limit):
    players = sec.get("players") or []
    if not players:
        return []
    lines = []
    if sec.get("player_count") == 2 and len(players) == 2:
        a, b = players
        if sec.get("any_played"):
            games = max(a["played"], b["played"])
            lines.append("Score after %d game%s" % (games, "" if games == 1 else "s"))
            lines.append("%s%s %s – %s %s%s" % (
                player_name(a), elo(a), points(a["score"]), points(b["score"]), player_name(b), elo(b)))
        else:
            lines.append("Match: %s%s vs %s%s" % (player_name(a), elo(a), player_name(b), elo(b)))
        return lines
    if sec.get("any_played"):
        lines.append("Standings (points / games played)")
        for i, p in enumerate(players[:limit], 1):
            lines.append("%d. %s%s: %s/%d" % (p["rank"] or i, player_name(p), elo(p), points(p["score"]), p["played"]))
    else:
        lines.append("Top players (Elo)")
        for p in players[:limit]:
            lines.append("\u2022 %s%s" % (player_name(p), elo(p)))
    extra = (sec.get("player_count") or len(players)) - min(limit, len(players))
    if extra > 0:
        lines.append("…and %d more" % extra)
    return lines


def standings_block(parts):
    """Score/standings text for an event (all its sections)."""
    with_players = [p for p in parts if p.get("players")]
    if len(with_players) > 4:  # big multi-part events: just the two most recent parts
        recent = sorted(with_players, key=lambda p: p["start"], reverse=True)[:2]
        with_players = [p for p in with_players if p in recent]
    multi = len(with_players) > 1
    limit = 5 if multi else STANDINGS_SHOWN
    lines = []
    for p in with_players:
        block = section_standings(p, limit)
        if not block:
            continue
        if multi and p["section"]:
            block[0] = "%s – %s" % (p["section"], block[0])
        if lines:
            lines.append("")
        lines += block
    if lines and any(p.get("any_played") for p in with_players):
        newest = max(p.get("as_of") or "" for p in with_players)
        try:
            stamp = dt.datetime.fromisoformat(newest).astimezone(zone(MY_TIME_ZONE))
            lines.append("Updated %s %d, %s" % (
                stamp.strftime("%b"), stamp.day, stamp.strftime("%I:%M %p %Z").lstrip("0")))
        except ValueError:
            pass
    return lines


def round_label(names):
    if len(names) == 1:
        return names[0]
    matches = [re.fullmatch(r"(round|game)\s+(\d+)", n.strip(), re.I) for n in names]
    if all(matches) and len({m.group(1).lower() for m in matches}) == 1:
        nums = sorted(int(m.group(2)) for m in matches)
        word = matches[0].group(1).capitalize() + "s"
        if nums == list(range(nums[0], nums[0] + len(nums))):
            return "%s %d–%d" % (word, nums[0], nums[-1])
        return "%s %s" % (word, ", ".join(str(n) for n in nums))
    if len(names) <= 3:
        return ", ".join(names)
    return "%s – %s" % (names[0], names[-1])


# --------------------------------------------------------------- build entries

def event_id(group, start_year):
    return hashlib.sha1(("%s|%d" % (group.lower(), start_year)).encode()).hexdigest()[:16]


def build_entries(sections):
    """Turn sections into calendar entries: one banner per event + one entry per playing day."""
    clusters = []
    for sec in sorted(sections, key=lambda s: (s["group"].lower(), s["start"])):
        last = clusters[-1] if clusters else None
        sec_start = dt.date.fromisoformat(sec["start"])
        if (last and last["group"].lower() == sec["group"].lower()
                and sec_start <= dt.date.fromisoformat(last["end"]) + dt.timedelta(days=30)):
            last["parts"].append(sec)
            last["end"] = max(last["end"], sec["end"])
        else:
            clusters.append({"group": sec["group"], "start": sec["start"], "end": sec["end"], "parts": [sec]})

    entries, used = [], set()
    for c in clusters:
        parts = sorted(c["parts"], key=lambda s: (s["women"], -s["tier"], s["start"], s["section"]))
        main = parts[0]
        multi = len(parts) > 1
        base = event_id(c["group"], dt.date.fromisoformat(c["start"]).year)
        ev_id, n = base, 2
        while ev_id in used:
            ev_id, n = "%s-%d" % (base, n), n + 1
        used.add(ev_id)
        location = next((p["location"] for p in parts if p["location"]), "")
        standings = standings_block(parts)

        about = ABOUT.get(wanted(c["group"]) or "", "")
        if True:  # the all-day entry for the whole event
            names = [p["section"] for p in parts if p["section"]]
            facts, site = split_links(main["details"] or [])
            facts = (["Sections: " + ", ".join(names)] if names else []) + facts
            watch = []
            for p in parts:
                if p["url"]:
                    watch.append("%s: %s" % ("Watch the %s live" % p["section"] if p["section"] else "Watch live", p["url"]))
            banner = {
                "uid": "chess-%s@chess-ics" % ev_id,
                "all_day": True,
                "start": c["start"],
                "end": c["end"],
                "title": c["group"],
                "location": location,
                "description": notes(about, facts, standings, watch + site),
            }

        # Collect every round, by local calendar day of the event.
        by_day = {}
        for rank, p in enumerate(parts if SHOW_GAME_DAYS else []):
            tz = zone(p.get("tz"))
            for r in p.get("rounds") or []:
                day = from_ms(r["starts_at"], tz).date()
                by_day.setdefault(day, {}).setdefault(rank, []).append(r)
        for day in sorted(by_day):
            ranks = sorted(by_day[day])
            p = parts[ranks[0]]  # the most important section playing that day
            rounds = sorted(by_day[day][ranks[0]], key=lambda r: r["starts_at"])
            label = round_label([r["name"] for r in rounds])
            if multi and p["section"]:
                label = "%s, %s" % (p["section"], label)
            start = from_ms(rounds[0]["starts_at"])
            end = from_ms(rounds[-1]["starts_at"]) + dt.timedelta(hours=GAME_HOURS.get(p["pace"], 4))
            watch = []
            for r in rounds[:3]:
                if r["url"]:
                    say = "Watch live" if len(rounds) == 1 else "Watch %s live" % r["name"]
                    watch.append("%s: %s" % (say, r["url"]))
            if not watch and main["url"]:
                watch.append("Watch live: " + main["url"])
            also = []
            for other in ranks[1:]:
                q = parts[other]
                names = [r["name"] for r in sorted(by_day[day][other], key=lambda r: r["starts_at"])]
                also.append("%s %s" % (q["section"] or q["group"], round_label(names)))
            entries.append({
                "uid": "chess-%s-%s@chess-ics" % (ev_id, day.strftime("%Y%m%d")),
                "all_day": False,
                "start": start,
                "end": end,
                "title": "%s: %s" % (c["group"], label),
                "location": location,
                "description": notes(standings, ["Also today: " + "; ".join(also)] if also else [], about, watch),
            })
        # One entry per day: the spanning entry only while there's no game schedule yet.
        if ALWAYS_SHOW_EVENT_BANNERS or not by_day:
            entries.append(banner)
    info = [{"label": wanted(c["group"]), "name": c["group"], "start": c["start"], "end": c["end"]} for c in clusters]
    return entries, info


# --------------------------------------------------------------- early announcements
# FIDE announces World Championship and Candidates dates months ahead in its news posts.
# We read FIDE's news feed (fide.com is a WordPress site with a standard JSON feed) and,
# as a backup, the Wikipedia article for the event, and pull out the announced dates.

FIDE_NEWS = os.environ.get("FIDE_NEWS", "https://www.fide.com/wp-json/wp/v2/posts")
WIKI_SUMMARY = os.environ.get("WIKI_SUMMARY", "https://en.wikipedia.org/api/rest_v1/page/summary")
ANNOUNCE_REFRESH_HOURS = 20

ANNOUNCED = {
    "World Championship": {
        "key": "wcc", "search": "World Championship Match {year}",
        "wiki": "World Chess Championship {year}", "title": "World Chess Championship {year}",
        "me": r"championship|match|title",
        "other": r"candidates",
    },
    "Candidates Tournament": {
        "key": "candidates", "search": "Candidates {year}",
        "wiki": "Candidates Tournament {year}", "title": "FIDE Candidates Tournament {year}",
        "me": r"candidates",
        "other": r"championship match|title match|world (chess )?championship (match )?20\d\d",
    },
}

_MON = (r"\b(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|"
        r"sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\b\.?")
_D = r"(?<!\d)(\d{1,2})(?:st|nd|rd|th)?(?!\d)"
_Y = r"(?:,?\s*(\d{4}))?"
_SEP = r"\s*,?\s*(?:-|–|—|to|until|till|through|and)\s*"
DATE_RANGES = [
    ("DMDM", re.compile(_D + r"\s+" + _MON + _Y + _SEP + _D + r"\s+" + _MON + _Y, re.I)),
    ("MDMD", re.compile(_MON + r"\s+" + _D + _Y + _SEP + _MON + r"\s+" + _D + _Y, re.I)),
    ("DDM", re.compile(_D + _SEP + _D + r"\s+" + _MON + _Y, re.I)),
    ("MDD", re.compile(_MON + r"\s+" + _D + _SEP + _D + _Y, re.I)),
]
_MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}
_PLACE = re.compile(r"\bin ((?:the )?[A-Z][\w'’.-]*(?:[ -][A-Z][\w'’.-]*)*"
                    r"(?:, (?:the )?[A-Z][\w'’.-]*(?:[ -][A-Z][\w'’.-]*)*){0,2})")
_NOT_PLACE = re.compile(r"championship|cycle|tournament|match|candidates|chess|history|round|game|"
                        r"^(?:the )?(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)", re.I)


def plain_text(html_text):
    import html
    text = re.sub(r"<[^>]+>", " ", html_text or "")
    return re.sub(r"\s+", " ", html.unescape(text)).strip()


def _month(name):
    return _MONTHS.get(name[:3].lower())


def find_date_ranges(text, event_year):
    """All plausible (start, end, position) date ranges in a piece of text, in reading order."""
    found = []
    for kind, rx in DATE_RANGES:
        for m in rx.finditer(text):
            g = m.groups()
            if kind == "DMDM":
                d1, m1, y1, d2, m2, y2 = g
            elif kind == "MDMD":
                m1, d1, y1, m2, d2, y2 = g
            elif kind == "DDM":
                d1, d2, m1, y2 = g
                m2, y1 = m1, None
            else:  # MDD
                m1, d1, d2, y2 = g
                m2, y1 = m1, None
            mo1, mo2 = _month(m1), _month(m2)
            if not mo1 or not mo2:
                continue
            if y2 and not y1:
                y1 = int(y2) - (1 if mo1 > mo2 else 0)
            elif y1 and not y2:
                y2 = int(y1) + (1 if mo2 < mo1 else 0)
            elif not y1 and not y2:
                y1 = event_year
                y2 = y1 + (1 if mo2 < mo1 else 0)
            try:
                start = dt.date(int(y1), mo1, int(d1))
                end = dt.date(int(y2), mo2, int(d2))
            except ValueError:
                continue
            if 3 <= (end - start).days <= 45 and abs(start.year - event_year) <= 1:
                found.append((m.start(), -(m.end() - m.start()), start, end))
    found.sort()
    return [(s, e, pos) for pos, _, s, e in found]


def find_place(sentence):
    for m in _PLACE.finditer(sentence):
        place = m.group(1).rstrip(".")
        if not _NOT_PLACE.search(place):
            return place
    return ""


def dates_for(label, text, event_year):
    """Pick the announced date range for this event out of an article's text."""
    spec = ANNOUNCED[label]
    sentences = re.split(r"(?<=[.!?])\s+", text)
    fallback = None
    for s in sentences:
        low = s.lower()
        if re.search(spec["other"], low):
            continue  # this sentence is about the other event
        ranges = find_date_ranges(s, event_year)
        if not ranges:
            continue
        hit = (ranges[0][0], ranges[0][1], find_place(s))
        if re.search(spec["me"], low):
            return hit
        if fallback is None:
            fallback = hit
    return fallback


def announcement_from_fide(label, year):
    spec = ANNOUNCED[label]
    url = "%s?%s" % (FIDE_NEWS, urllib.parse.urlencode({
        "search": spec["search"].format(year=year), "per_page": 20, "orderby": "date",
        "order": "desc", "_fields": "date,link,title,content"}))
    text = fetch(url, attempts=2)
    posts = json.loads(text) if text else []
    for post in posts if isinstance(posts, list) else []:
        try:
            title = plain_text(post["title"]["rendered"])
            body = plain_text(post["content"]["rendered"])
        except (KeyError, TypeError):
            continue
        if str(year) not in title or wanted(title) != label or re.search(WOMENS_WORDS, title.lower()):
            continue
        hit = dates_for(label, body, year)
        if hit:
            return {"start": hit[0], "end": hit[1], "location": hit[2],
                    "source": "FIDE", "source_url": str(post.get("link") or "")}
    return None


def announcement_from_wikipedia(label, year):
    spec = ANNOUNCED[label]
    page = spec["wiki"].format(year=year)
    text = fetch("%s/%s" % (WIKI_SUMMARY, urllib.parse.quote(page.replace(" ", "_"))), attempts=2)
    data = json.loads(text) if text else {}
    if not isinstance(data, dict) or data.get("type") != "standard":
        return None
    if str(data.get("title", "")).replace("_", " ").lower() != page.lower():
        return None  # redirected to a different article
    hit = dates_for(label, plain_text(data.get("extract") or ""), year)
    if not hit:
        return None
    link = ((data.get("content_urls") or {}).get("desktop") or {}).get("page") or \
        "https://en.wikipedia.org/wiki/" + page.replace(" ", "_")
    return {"start": hit[0], "end": hit[1], "location": hit[2], "source": "Wikipedia", "source_url": link}


def collect_announcements(today, now, previous):
    """Returns {key: announcement}. Reuses saved results if checked recently or if sources fail."""
    if not EARLY_ANNOUNCEMENTS:
        return {}
    labels = [l for l in ANNOUNCED if INCLUDE.get(l)]
    if previous.get("_checked_at") and checked_recently({"checked_at": previous["_checked_at"]}, now,
                                                       ANNOUNCE_REFRESH_HOURS):
        return {k: v for k, v in previous.items() if k != "_checked_at" and v.get("label") in labels}

    print("Checking FIDE for announced World Championship / Candidates dates...")
    result = {"_checked_at": now.isoformat()}
    broken = set()  # a source that fails once is skipped for the rest of this run
    for label in labels:
        for year in range(today.year, today.year + 3):
            key = "%s-%d" % (ANNOUNCED[label]["key"], year)
            found = None
            for source in (announcement_from_fide, announcement_from_wikipedia):
                if source in broken:
                    continue
                try:
                    found = source(label, year)
                except (FetchError, ValueError, TypeError) as e:
                    broken.add(source)
                    name = "FIDE news feed" if source is announcement_from_fide else "Wikipedia"
                    reason = re.sub(r"(gave up on |for )https?://\S+\s*", "", str(e)).strip(" ()")
                    print("  %s unavailable this run (%s)" % (name, reason or "no response"))
                time.sleep(1)
                if found:
                    break
            if found:
                found.update({"label": label, "year": year,
                              "title": ANNOUNCED[label]["title"].format(year=year),
                              "start": found["start"].isoformat(), "end": found["end"].isoformat()})
                result[key] = found
            elif key in previous:
                result[key] = previous[key]  # keep what we found before
    return result


def announcement_entries(announcements, clusters):
    """Calendar entries for announced events that Lichess doesn't cover yet."""
    entries = []
    for key, a in sorted(announcements.items()):
        if key.startswith("_"):
            continue
        start, end = dt.date.fromisoformat(a["start"]), dt.date.fromisoformat(a["end"])
        covered = any(
            c["label"] == a["label"]
            and start <= dt.date.fromisoformat(c["end"]) + dt.timedelta(days=10)
            and end >= dt.date.fromisoformat(c["start"]) - dt.timedelta(days=10)
            for c in clusters)
        if covered:
            continue  # Lichess has it now, with the full schedule and scores
        about = ABOUT.get(a["label"], "")
        status = ("Dates announced by FIDE%s. The game-by-game schedule, live score and ratings appear here "
                  "automatically a few days before the start." % ("" if a["source"] == "FIDE" else " (found on Wikipedia)"))
        link = ["Announcement: " + a["source_url"]] if a.get("source_url") else []
        entries.append({
            "uid": "chess-announced-%s@chess-ics" % key,
            "all_day": True,
            "start": a["start"],
            "end": a["end"],
            "title": "%s (announced)" % a["title"],
            "location": a.get("location") or "",
            "description": notes(status, about, link),
        })
    return entries


# --------------------------------------------------------------- history

def load_previous_announcements():
    try:
        with open(STATE_PATH, encoding="utf-8") as f:
            data = json.load(f)
        ann = data.get("announcements") or {}
        return ann if isinstance(ann, dict) else {}
    except (OSError, ValueError, TypeError, AttributeError):
        return {}


def load_previous():
    try:
        with open(STATE_PATH, encoding="utf-8") as f:
            data = json.load(f)
        if data.get("filter") != settings_fingerprint():
            return {}  # event choices changed (or old format): start fresh
        return {s["tour_id"]: s for s in data.get("sections", []) if "tour_id" in s}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return {}


# --------------------------------------------------------------- calendar file

def ics_escape(text):
    return (
        text.replace("\\", "\\\\")
        .replace(";", "\\;")
        .replace(",", "\\,")
        .replace("\r\n", "\\n")
        .replace("\n", "\\n")
    )


def ics_fold(line):
    """Calendar files must wrap lines longer than 75 bytes."""
    if len(line.encode("utf-8")) <= 75:
        return line
    pieces, current = [], ""
    for ch in line:
        limit = 75 if not pieces else 74  # continuation lines start with a space
        if len((current + ch).encode("utf-8")) > limit:
            pieces.append(current)
            current = ch
        else:
            current += ch
    pieces.append(current)
    return "\r\n ".join(pieces)


def build_ics(entries, today):
    stamp = today.strftime("%Y%m%dT000000Z")
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//chess-ics//Major Chess Events//EN",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        "X-WR-CALNAME:" + ics_escape(CALENDAR_NAME),
        "X-WR-CALDESC:" + ics_escape(
            "Major chess events from Lichess broadcasts. Updated every few hours. "
            "Last checked: " + today.isoformat()
        ),
        "REFRESH-INTERVAL;VALUE=DURATION:PT3H",
        "X-PUBLISHED-TTL:PT3H",
    ]

    def sort_key(e):
        s = e["start"]
        return (s if isinstance(s, str) else s.date().isoformat(), 0 if e["all_day"] else 1, e["title"])

    for e in sorted(entries, key=sort_key):
        lines += ["BEGIN:VEVENT", "UID:" + e["uid"], "DTSTAMP:" + stamp]
        if e["all_day"]:
            end_exclusive = dt.date.fromisoformat(e["end"]) + dt.timedelta(days=1)
            lines += [
                "DTSTART;VALUE=DATE:" + dt.date.fromisoformat(e["start"]).strftime("%Y%m%d"),
                "DTEND;VALUE=DATE:" + end_exclusive.strftime("%Y%m%d"),
            ]
        else:
            lines += [
                "DTSTART:" + e["start"].astimezone(UTC).strftime("%Y%m%dT%H%M%SZ"),
                "DTEND:" + e["end"].astimezone(UTC).strftime("%Y%m%dT%H%M%SZ"),
            ]
        lines += ["SUMMARY:" + ics_escape(TITLE_PREFIX + e["title"]), "TRANSP:TRANSPARENT"]
        if e.get("location"):
            lines.append("LOCATION:" + ics_escape(e["location"]))
        if e.get("description"):
            lines.append("DESCRIPTION:" + ics_escape(e["description"]))
        lines.append("END:VEVENT")
    lines.append("END:VCALENDAR")
    return "\r\n".join(ics_fold(l) for l in lines) + "\r\n"


# --------------------------------------------------------------- main

DETAIL_KEYS = ("rounds", "players", "player_count", "any_played", "as_of", "checked_at")


def checked_recently(old, now, hours):
    try:
        return now - dt.datetime.fromisoformat(old["checked_at"]) < dt.timedelta(hours=hours)
    except (KeyError, TypeError, ValueError):
        return False


def main():
    now = dt.datetime.now(UTC).replace(microsecond=0)
    today = now.date()

    stubs, raw, ok, failed = collect_from_lichess(today)
    print("Lichess listed %d broadcasts; %d sections match your events (%d requests worked, %d failed)."
          % (raw, len(stubs), ok, failed))

    # Safety check: never replace a working calendar with an empty or broken one.
    if ok == 0 or raw == 0 or not stubs:
        print(
            "ERROR: Couldn't get your events from Lichess, so the calendar was left unchanged.\n"
            "If this happens once, ignore it. If it happens every day for a week, "
            "Lichess may have changed something.",
            file=sys.stderr,
        )
        sys.exit(1)

    previous = load_previous()
    refresh_from = (today - dt.timedelta(days=REFRESH_DAYS)).isoformat()
    far_future = (today + dt.timedelta(days=21)).isoformat()
    sections, detail_problems = {}, 0
    print("Getting schedules, scores and Elos...")
    for tid, sec in stubs.items():
        old = previous.get(tid) or {}
        finished = sec["end"] < refresh_from
        distant = sec["start"] > far_future and checked_recently(old, now, 20)
        if "rounds" in old and (finished or distant):
            # finished long ago, or still weeks away and checked today: reuse saved details
            sec.update({k: old.get(k) for k in DETAIL_KEYS})
        else:
            try:
                details = fetch_details(sec, now)
                same = all(old.get(k) == details[k] for k in ("rounds", "players", "player_count"))
                if same and old.get("as_of"):
                    details["as_of"] = old["as_of"]  # nothing changed: keep the old "updated" time
                sec.update(details)
            except (FetchError, ValueError, TypeError) as e:
                detail_problems += 1
                print("  problem getting details for %s: %s" % (sec["group"], e))
                sec.update({k: old.get(k) for k in DETAIL_KEYS if k in old})
            time.sleep(1)
        sections[tid] = sec

    # Keep sections we saw before but didn't see today:
    #  - past ones always stay (so your calendar keeps its history)
    #  - future ones stay only if some request failed today (otherwise they were cancelled or moved)
    for tid, old in previous.items():
        if tid in sections:
            continue
        if old.get("end", "") < today.isoformat() or failed:
            sections[tid] = old

    entries, clusters = build_entries(list(sections.values()))
    n_events = len(clusters)
    announcements = collect_announcements(today, now, load_previous_announcements())
    early = announcement_entries(announcements, clusters)
    entries += early
    ordered = sorted(sections.values(), key=lambda s: (s["start"], s["group"], s["section"]))
    with open(STATE_PATH, "w", encoding="utf-8") as f:
        json.dump({"filter": settings_fingerprint(), "sections": ordered, "announcements": announcements},
                  f, ensure_ascii=False, indent=1)
        f.write("\n")
    with open(ICS_PATH, "w", encoding="utf-8", newline="") as f:
        f.write(build_ics(entries, today))

    print("Wrote chess.ics: %d events, %d calendar entries%s." % (
        n_events, len(entries), (", %d detail problems" % detail_problems) if detail_problems else ""))
    for c in sorted(clusters, key=lambda c: c["start"]):
        flag = "   " if c["end"] < today.isoformat() else " * "
        print("%s%s to %s  %s" % (flag, c["start"], c["end"], c["name"]))
    print("(* = current or upcoming)")
    if early:
        print("Announced dates, waiting for live coverage on Lichess:")
        for e in sorted(early, key=lambda e: e["start"]):
            print("   %s to %s  %s" % (e["start"], e["end"], e["title"]))
    upcoming_games = sorted((e for e in entries if not e["all_day"] and e["end"] >= now), key=lambda e: e["start"])
    if upcoming_games:
        print("Next playing days:")
        for e in upcoming_games[:10]:
            print("  %s  %s" % (e["start"].astimezone(zone(MY_TIME_ZONE)).strftime("%a %b %d %I:%M %p %Z"), e["title"]))


if __name__ == "__main__":
    main()
