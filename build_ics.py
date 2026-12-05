#!/usr/bin/env python3
"""
Major Chess Events  ->  chess.ics

Builds a calendar of the chess events you picked below, using Lichess's free,
public broadcast data (the same events listed at lichess.org/broadcast/calendar).
GitHub runs this every day.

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

# Text added to the start of every event title. Use "" for none.
TITLE_PREFIX = "♟ "  # chess pawn symbol

CALENDAR_NAME = "Major Chess Events"
# ===================================================================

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

MONTHS_BACK = 12     # how far back to look for recent events
MONTHS_AHEAD = 15    # how far ahead to look (Lichess allows up to the end of next year)
TIERS = "best,high,normal"  # all official Lichess broadcasts; the name filter does the choosing

API = os.environ.get("LICHESS_API", "https://lichess.org/api")
HERE = os.path.dirname(os.path.abspath(__file__))
ICS_PATH = os.path.join(HERE, "chess.ics")
STATE_PATH = os.path.join(HERE, "events.json")
USER_AGENT = "chess-ics calendar feed (https://github.com/%s)" % os.environ.get(
    "GITHUB_REPOSITORY", "unknown"
)
UTC = dt.timezone.utc


class FetchError(Exception):
    pass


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
    blob = json.dumps([INCLUDE, INCLUDE_WOMENS_EVENTS, RULES, ALWAYS_SKIP], sort_keys=True)
    return hashlib.sha1(blob.encode()).hexdigest()[:12]


# --------------------------------------------------------------- download

def fetch(url, accept="application/json"):
    """Download a URL. Returns the text, or None if the page doesn't exist (404).
    Retries on temporary problems, and raises FetchError if it keeps failing."""
    last_problem = ""
    for attempt in range(1, 5):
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
        if attempt < 4:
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


def to_section(item):
    """Turn one Lichess broadcast into a 'section' record, or None if we don't want it."""
    tour = (item or {}).get("tour") if isinstance(item, dict) else None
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
    tz = UTC
    if info.get("timeZone") and ZoneInfo is not None:
        try:
            tz = ZoneInfo(info["timeZone"])
        except Exception:
            tz = UTC
    start = dt.datetime.fromtimestamp(dates[0] / 1000, tz).date()
    end = max(start, dt.datetime.fromtimestamp(dates[-1] / 1000, tz).date())

    details = []
    for label, key in (("Players", "players"), ("Format", "format"), ("Time control", "tc")):
        if info.get(key):
            details.append("%s: %s" % (label, info[key]))
    if info.get("website"):
        details.append("Official site: %s" % info["website"])
    if info.get("standings"):
        details.append("Standings: %s" % info["standings"])

    short = name[len(group):].lstrip(" |:-–") if name != group else ""
    return {
        "tour_id": str(tour["id"]),
        "group": group,
        "section": short,
        "tier": tour["tier"],
        "start": start,
        "end": end,
        "location": str(info.get("location") or ""),
        "url": str(tour.get("url") or ""),
        "details": details,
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


def combine(sections):
    """Merge the sections of one event (Masters + Challengers, Open + Women...) into one entry."""
    clusters = []
    for sec in sorted(sections, key=lambda s: (s["group"].lower(), s["start"])):
        last = clusters[-1] if clusters else None
        if (last and last["group"].lower() == sec["group"].lower()
                and sec["start"] <= last["end"] + dt.timedelta(days=30)):
            last["parts"].append(sec)
            last["end"] = max(last["end"], sec["end"])
        else:
            clusters.append({"group": sec["group"], "start": sec["start"], "end": sec["end"], "parts": [sec]})

    events, used_ids = [], set()
    for c in clusters:
        parts = sorted(c["parts"], key=lambda s: (-s["tier"], s["start"], s["section"]))
        main = parts[0]
        base = hashlib.sha1(("%s|%d" % (c["group"].lower(), c["start"].year)).encode()).hexdigest()[:16]
        ev_id, n = base, 2
        while ev_id in used_ids:
            ev_id, n = "%s-%d" % (base, n), n + 1
        used_ids.add(ev_id)

        lines = []
        names = [p["section"] for p in parts if p["section"]]
        if names:
            lines.append("Sections: " + ", ".join(names))
        lines += main["details"]
        for p in parts:
            if p["url"]:
                label = ("Watch %s live" % p["section"]) if p["section"] else "Watch live"
                lines.append("%s on Lichess: %s" % (label, p["url"]))
        events.append({
            "id": ev_id,
            "name": c["group"],
            "start": c["start"].isoformat(),
            "end": c["end"].isoformat(),
            "location": next((p["location"] for p in parts if p["location"]), ""),
            "url": main["url"],
            "description": "\n".join(lines),
        })
    return {e["id"]: e for e in events}


# --------------------------------------------------------------- history

def load_previous():
    try:
        with open(STATE_PATH, encoding="utf-8") as f:
            data = json.load(f)
        if data.get("filter") != settings_fingerprint():
            return {}  # event choices changed (or old format): start fresh
        return {ev["id"]: ev for ev in data.get("events", []) if "id" in ev}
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


def build_ics(events, now):
    stamp = now.strftime("%Y%m%dT%H%M%SZ")
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//chess-ics//Major Chess Events//EN",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        "X-WR-CALNAME:" + ics_escape(CALENDAR_NAME),
        "X-WR-CALDESC:" + ics_escape(
            "Major chess events from Lichess broadcasts. Updated daily. "
            "Last update: " + now.strftime("%Y-%m-%d %H:%M UTC")
        ),
        "REFRESH-INTERVAL;VALUE=DURATION:PT12H",
        "X-PUBLISHED-TTL:PT12H",
    ]
    for ev in events:
        start = dt.date.fromisoformat(ev["start"])
        end_exclusive = dt.date.fromisoformat(ev["end"]) + dt.timedelta(days=1)
        lines += [
            "BEGIN:VEVENT",
            "UID:chess-%s@chess-ics" % ev["id"],
            "DTSTAMP:" + stamp,
            "DTSTART;VALUE=DATE:" + start.strftime("%Y%m%d"),
            "DTEND;VALUE=DATE:" + end_exclusive.strftime("%Y%m%d"),
            "SUMMARY:" + ics_escape(TITLE_PREFIX + ev["name"]),
            "TRANSP:TRANSPARENT",  # don't show you as busy
        ]
        if ev.get("location"):
            lines.append("LOCATION:" + ics_escape(ev["location"]))
        if ev.get("description"):
            lines.append("DESCRIPTION:" + ics_escape(ev["description"]))
        if ev.get("url"):
            lines.append("URL:" + ev["url"])
        lines.append("END:VEVENT")
    lines.append("END:VCALENDAR")
    return "\r\n".join(ics_fold(l) for l in lines) + "\r\n"


# --------------------------------------------------------------- main

def main():
    now = dt.datetime.now(UTC).replace(microsecond=0)
    today = now.date()

    sections, raw, ok, failed = collect_from_lichess(today)
    fetched = combine(sections.values())
    print("Lichess listed %d broadcasts; %d match your events (%d requests worked, %d failed)."
          % (raw, len(fetched), ok, failed))

    # Safety check: never replace a working calendar with an empty or broken one.
    if ok == 0 or raw == 0 or not fetched:
        print(
            "ERROR: Couldn't get your events from Lichess, so the calendar was left unchanged.\n"
            "If this happens once, ignore it. If it happens every day for a week, "
            "Lichess may have changed something.",
            file=sys.stderr,
        )
        sys.exit(1)

    # Keep events we saw before but didn't see today:
    #  - past events always stay (so your calendar keeps its history)
    #  - future ones stay only if some request failed today (otherwise they were cancelled or moved)
    merged = dict(fetched)
    for ev_id, ev in load_previous().items():
        if ev_id in merged:
            continue
        try:
            is_past = dt.date.fromisoformat(ev["end"]) < today
        except (KeyError, ValueError, TypeError):
            continue
        if is_past or failed:
            merged[ev_id] = ev

    events = sorted(merged.values(), key=lambda e: (e["start"], e["name"]))
    with open(STATE_PATH, "w", encoding="utf-8") as f:
        json.dump({"filter": settings_fingerprint(), "events": events}, f, ensure_ascii=False, indent=1)
        f.write("\n")
    with open(ICS_PATH, "w", encoding="utf-8", newline="") as f:
        f.write(build_ics(events, now))

    print("Wrote chess.ics with %d events:" % len(events))
    for e in events:
        flag = "   " if e["end"] < today.isoformat() else " * "
        print("%s%s to %s  %s" % (flag, e["start"], e["end"], e["name"]))
    print("(* = current or upcoming)")


if __name__ == "__main__":
    main()
