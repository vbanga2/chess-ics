#!/usr/bin/env python3
"""
Major Chess Events  ->  chess.ics

Builds a calendar of the biggest chess tournaments from Lichess's free, public
broadcast data (the same events listed at lichess.org/broadcast/calendar).
GitHub runs this every day. Nothing here needs editing.

It writes two files to the top folder of the repository:
  chess.ics    the calendar your calendar app subscribes to
  events.json  a memory of events already seen, so past events stay on your calendar

Uses only Python's built-in tools, so there is nothing to install.
"""

import datetime as dt
import json
import os
import sys
import time
import urllib.error
import urllib.request

try:
    from zoneinfo import ZoneInfo
except ImportError:  # very old Python
    ZoneInfo = None

# ---------------- Optional settings ----------------
# 5 = only the very biggest events (Lichess's "best" tier).
# 4 = also include strong opens, national championships and similar.
MIN_TIER = 5

# Text added to the start of every event title. Use "" for none.
TITLE_PREFIX = "♟ "  # chess pawn symbol

CALENDAR_NAME = "Major Chess Events"
# ---------------------------------------------------

MONTHS_BACK = 12     # how far back to look for recent events
MONTHS_AHEAD = 15    # how far ahead to look (Lichess allows up to the end of next year)

API = os.environ.get("LICHESS_API", "https://lichess.org/api")
HERE = os.path.dirname(os.path.abspath(__file__))
ICS_PATH = os.path.join(HERE, "chess.ics")
STATE_PATH = os.path.join(HERE, "events.json")
USER_AGENT = "chess-ics calendar feed (https://github.com/%s)" % os.environ.get(
    "GITHUB_REPOSITORY", "unknown"
)
TIER_KEYS = {5: "best", 4: "best,high"}.get(MIN_TIER, "best,high,normal")
UTC = dt.timezone.utc


class FetchError(Exception):
    pass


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
    """(year, month) pairs from MONTHS_BACK months ago to MONTHS_AHEAD months ahead."""
    index = today.year * 12 + (today.month - 1)
    return [divmod(i, 12) for i in range(index - MONTHS_BACK, index + MONTHS_AHEAD + 1)]


def tour_to_event(tour):
    """Turn a Lichess tournament record into our simple event record (or None to skip it)."""
    if not isinstance(tour, dict):
        return None
    tier = tour.get("tier")
    if not isinstance(tier, int) or tier < MIN_TIER:
        return None
    dates = tour.get("dates") or []
    if not tour.get("id") or not tour.get("name") or not dates:
        return None

    info = tour.get("info") or {}
    tz = UTC
    if info.get("timeZone") and ZoneInfo is not None:
        try:
            tz = ZoneInfo(info["timeZone"])
        except Exception:
            tz = UTC
    start = dt.datetime.fromtimestamp(dates[0] / 1000, tz).date()
    end = dt.datetime.fromtimestamp(dates[-1] / 1000, tz).date()
    if end < start:
        end = start

    details = []
    for label, key in (("Players", "players"), ("Format", "format"), ("Time control", "tc")):
        if info.get(key):
            details.append("%s: %s" % (label, info[key]))
    if tour.get("url"):
        details.append("Watch live on Lichess: %s" % tour["url"])
    if info.get("website"):
        details.append("Official site: %s" % info["website"])
    if info.get("standings"):
        details.append("Standings: %s" % info["standings"])

    return {
        "id": str(tour["id"]),
        "name": str(tour["name"]).strip(),
        "start": start.isoformat(),
        "end": end.isoformat(),
        "location": str(info.get("location") or ""),
        "url": str(tour.get("url") or ""),
        "description": "\n".join(details),
    }


def collect_from_lichess(today):
    """Ask Lichess for top-tier events. Returns (events_by_id, requests_ok, requests_failed)."""
    events, ok, failed = {}, 0, 0

    def add(tour):
        ev = tour_to_event(tour)
        if ev:
            events[ev["id"]] = ev

    # Source 1: every official broadcast that is scheduled or running right now
    # (documented, stable Lichess API, sorted with the biggest events first).
    print("Checking current and upcoming broadcasts...")
    try:
        text = fetch(API + "/broadcast?nb=100", accept="application/x-ndjson")
        ok += 1
        for line in (text or "").splitlines():
            line = line.strip()
            if line:
                add(json.loads(line).get("tour"))
    except (FetchError, ValueError) as e:
        failed += 1
        print("  problem: %s" % e)

    # Source 2: the month-by-month broadcast calendar (adds recent past events too).
    print("Checking the broadcast calendar month by month...")
    for year, month0 in month_list(today):
        url = "%s/broadcast/calendar/%d/%d?tiers=%s" % (API, year, month0 + 1, TIER_KEYS)
        try:
            text = fetch(url)
            ok += 1
            if text:
                for item in json.loads(text):
                    add((item or {}).get("tour"))
        except (FetchError, ValueError) as e:
            failed += 1
            print("  problem with %d-%02d: %s" % (year, month0 + 1, e))
        time.sleep(1)  # be polite to Lichess

    return events, ok, failed


def load_previous():
    try:
        with open(STATE_PATH, encoding="utf-8") as f:
            data = json.load(f)
        return {ev["id"]: ev for ev in data.get("events", []) if "id" in ev}
    except (OSError, ValueError, KeyError, TypeError):
        return {}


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
            "Top-tier chess tournaments from Lichess broadcasts. Updated daily. "
            "Last update: " + now.strftime("%Y-%m-%d %H:%M UTC")
        ),
        "REFRESH-INTERVAL;VALUE=DURATION:PT12H",
        "X-PUBLISHED-TTL:PT12H",
    ]
    for ev in sorted(events, key=lambda e: (e["start"], e["name"])):
        start = dt.date.fromisoformat(ev["start"])
        end_exclusive = dt.date.fromisoformat(ev["end"]) + dt.timedelta(days=1)
        lines += [
            "BEGIN:VEVENT",
            "UID:lichess-%s@chess-ics" % ev["id"],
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


def main():
    now = dt.datetime.now(UTC).replace(microsecond=0)
    today = now.date()

    fetched, ok, failed = collect_from_lichess(today)
    print("Found %d top-tier events (%d requests worked, %d failed)." % (len(fetched), ok, failed))

    # Safety check: never replace a working calendar with an empty or broken one.
    if ok == 0 or not fetched:
        print(
            "ERROR: Couldn't get any events from Lichess, so the calendar was left unchanged.\n"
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
        json.dump({"events": events}, f, ensure_ascii=False, indent=1)
        f.write("\n")
    with open(ICS_PATH, "w", encoding="utf-8", newline="") as f:
        f.write(build_ics(events, now))

    upcoming = [e for e in events if e["end"] >= today.isoformat()]
    print("Wrote chess.ics with %d events (%d current or upcoming):" % (len(events), len(upcoming)))
    for e in upcoming[:25]:
        print("  %s to %s  %s" % (e["start"], e["end"], e["name"]))


if __name__ == "__main__":
    main()
