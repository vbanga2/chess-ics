#!/usr/bin/env python3
"""
Holiday & observance calendars for Clarity  ->  calendars/*.ics

Makes one calendar file per topic, so each one gets its own show/hide switch in Clarity:
  calendars/us-california.ics   US & California holidays and civic dates
  calendars/christian.ics       calendars/jewish.ics      calendars/islamic.ics
  calendars/hindu.ics           calendars/sikh.ics        calendars/buddhist.ics
  calendars/chinese.ics         calendars/persian.ics
  calendars/shopping.ics        Black Friday, Cyber Monday and other shopping dates
  calendars/marketing.ics       Galentine's Day, National Sticker Day and other marketing moments

Every date is calculated (including moon-based calendars), so nothing is downloaded
except the calculation libraries. The holidays Clarity already creates on its own are left out.
"""

import datetime as dt
import os
import re
import sys

import holidays
from convertdate import hebrew, persian
from dateutil.easter import EASTER_ORTHODOX, easter
from hijridate import Hijri
from lunardate import LunarDate

# ============================== SETTINGS ==============================
# Set a calendar to False to stop making it (or simply hide it in Clarity).
CALENDARS = {
    "us-california": True,
    "christian": True,
    "jewish": True,
    "islamic": True,
    "hindu": True,
    "sikh": True,
    "buddhist": True,
    "chinese": True,
    "persian": True,
    "shopping": True,
    "marketing": True,
}

# Leave out individual days by name, exactly as they appear in Clarity, for example:
# SKIP = ["National Hot Dog Day", "Boxing Day"]
SKIP = []

# Symbol shown before each day's name. Use "" for none.
PREFIX = {
    "us-california": "", "christian": "\u271d ", "jewish": "\u2721 ", "islamic": "\u262a ",
    "hindu": "\U0001f549 ", "sikh": "\u262c ", "buddhist": "\u2638 ", "chinese": "\U0001f3ee ",
    "persian": "\U0001f331 ", "shopping": "\U0001f6cd ", "marketing": "\U0001f4e3 ",
}

YEARS_BACK = 1    # include last year
YEARS_AHEAD = 3   # and the next three years
# ======================================================================

TITLES = {
    "us-california": "US & California Holidays", "christian": "Christian Observances",
    "jewish": "Jewish Holidays", "islamic": "Islamic Observances", "hindu": "Hindu Festivals",
    "sikh": "Sikh Observances", "buddhist": "Buddhist Observances", "chinese": "Chinese Festivals",
    "persian": "Persian Celebrations", "shopping": "Shopping & Commercial Dates",
    "marketing": "Marketing Moments",
}

# Clarity generates these itself; never repeat them here.
CLARITY_BUILT_IN = {
    "New Year's Day", "Martin Luther King Jr. Day", "Presidents' Day", "Memorial Day",
    "Independence Day", "Labor Day", "Columbus Day", "Veterans Day", "Thanksgiving",
    "Christmas", "Christmas Day", "Valentine's Day", "St. Patrick's Day", "Cinco de Mayo",
    "Mother's Day", "Father's Day", "Halloween", "Easter", "Easter Sunday",
}

HERE = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.join(HERE, "calendars")
D = dt.date
DAY = dt.timedelta(days=1)


# --------------------------------------------------------------- date helpers

def nth_weekday(year, month, weekday, n):
    """n-th weekday (Mon=0) of a month; n=-1 for the last one."""
    if n > 0:
        first = D(year, month, 1)
        return first + dt.timedelta(days=(weekday - first.weekday()) % 7 + 7 * (n - 1))
    last = D(year + (month == 12), month % 12 + 1, 1) - DAY
    return last - dt.timedelta(days=(last.weekday() - weekday) % 7)


def thanksgiving(year):
    return nth_weekday(year, 11, 3, 4)


def ev(start, name, note="", days=1):
    return {"start": start, "days": days, "name": name, "note": note}


# --------------------------------------------------------------- US & California

def tax_day(year):
    """Federal tax filing deadline: April 15, moved past weekends and DC Emancipation Day."""
    eman = D(year, 4, 16)
    if eman.weekday() == 5:
        eman -= DAY
    elif eman.weekday() == 6:
        eman += DAY
    d = D(year, 4, 15)
    while d.weekday() >= 5 or d == eman:
        d += DAY
    return d


def us_california(year):
    return [
        ev(D(year, 3, 31), "Cesar Chavez Day", "California state holiday."),
        ev(tax_day(year), "Tax Day", "Federal income tax filing deadline."),
        ev(nth_weekday(year, 3, 6, 2), "Daylight Saving Time begins", "Clocks go forward one hour at 2 AM."),
        ev(D(year, 6, 14), "Flag Day"),
        ev(D(year, 6, 19), "Juneteenth", "Federal holiday."),
        ev(D(year, 9, 11), "Patriot Day"),
        ev(nth_weekday(year, 9, 4, 4), "Native American Day", "California observance."),
        ev(nth_weekday(year, 11, 6, 1), "Daylight Saving Time ends", "Clocks go back one hour at 2 AM."),
        ev(D(year, 12, 7), "Pearl Harbor Remembrance Day"),
    ]


# --------------------------------------------------------------- religious & cultural

def christian(year):
    e, o = easter(year), easter(year, EASTER_ORTHODOX)
    advent = D(year, 12, 25) - dt.timedelta(days=D(year, 12, 25).weekday() + 1 + 21)
    out = [
        ev(D(year, 1, 6), "Epiphany"),
        ev(D(year, 1, 7), "Orthodox Christmas"),
        ev(e - dt.timedelta(days=47), "Mardi Gras (Shrove Tuesday)"),
        ev(e - dt.timedelta(days=46), "Ash Wednesday", "Lent begins."),
        ev(e - dt.timedelta(days=7), "Palm Sunday"),
        ev(e - dt.timedelta(days=3), "Maundy Thursday"),
        ev(e - dt.timedelta(days=2), "Good Friday"),
        ev(e + dt.timedelta(days=39), "Ascension Day"),
        ev(e + dt.timedelta(days=49), "Pentecost"),
        ev(D(year, 11, 1), "All Saints' Day"),
        ev(advent, "First Sunday of Advent"),
        ev(D(year, 12, 24), "Christmas Eve"),
    ]
    if o != e:  # when both Easters fall on the same day, Clarity's Easter already covers it
        out.append(ev(o, "Orthodox Easter"))
    return out


JEWISH_NOTE = "Begins at sundown the evening before."


def jewish(year):
    out = []
    for hy in (year + 3760, year + 3761):
        adar = 13 if hebrew.leap(hy) else 12

        def g(month, day):
            return D(*hebrew.to_gregorian(hy, month, day))
        tisha = g(5, 9)
        if tisha.weekday() == 5:  # postponed when it falls on Shabbat
            tisha += DAY
        out += [
            ev(g(7, 1), "Rosh Hashanah", JEWISH_NOTE, days=2),
            ev(g(7, 10), "Yom Kippur", JEWISH_NOTE),
            ev(g(7, 15), "Sukkot", JEWISH_NOTE, days=7),
            ev(g(7, 22), "Shemini Atzeret", JEWISH_NOTE),
            ev(g(7, 23), "Simchat Torah", JEWISH_NOTE),
            ev(g(9, 25), "Hanukkah", "First candle is lit the evening before.", days=8),
            ev(g(11, 15), "Tu BiShvat", JEWISH_NOTE),
            ev(g(adar, 14), "Purim", JEWISH_NOTE),
            ev(g(1, 15), "Passover", JEWISH_NOTE + " The first Seder is that evening.", days=8),
            ev(g(3, 6), "Shavuot", JEWISH_NOTE, days=2),
            ev(tisha, "Tisha B'Av", JEWISH_NOTE),
        ]
    return out


ISLAMIC_NOTE = ("Begins at sundown the evening before. Based on the Umm al-Qura calendar; "
                "local moon sighting can move it by a day.")


def islamic(year):
    out = []
    first = int((year - 622) * 1.0307)
    for hy in range(first - 1, first + 3):
        def g(month, day):
            try:
                return Hijri(hy, month, day).to_gregorian()
            except (ValueError, OverflowError):
                return None
        for month, day, name in [
            (1, 1, "Islamic New Year"), (1, 10, "Ashura"), (3, 12, "Mawlid an-Nabi"),
            (7, 27, "Isra and Mi'raj"), (8, 15, "Shab-e-Barat"), (9, 1, "Ramadan begins"),
            (9, 27, "Laylat al-Qadr"), (10, 1, "Eid al-Fitr"), (12, 9, "Day of Arafah"),
            (12, 10, "Eid al-Adha"),
        ]:
            d = g(month, day)
            if d:
                note = ISLAMIC_NOTE
                if name == "Laylat al-Qadr":
                    note = "Commonly observed on the 27th night of Ramadan. " + ISLAMIC_NOTE
                out.append(ev(D(d.year, d.month, d.day), name, note))
    return out


INDIA_NOTE = "Date from India's official holiday list; some communities observe it a day earlier or later."
HINDU = {
    "Makar Sankranti": "Makar Sankranti", "Pongal": "Pongal",
    "Basant Panchami / Shri Panchami": "Vasant Panchami", "Maha Shivaratri": "Maha Shivaratri",
    "Holika Dahan": "Holika Dahan", "Holi": "Holi", "Ugadi": "Ugadi / Gudi Padwa",
    "Gudi Padwa": "Ugadi / Gudi Padwa", "Ram Navami": "Ram Navami", "Vishu": "Vishu",
    "Meshadi (Tamil New Year's Day)": "Puthandu (Tamil New Year)", "Rath Yatra": "Rath Yatra",
    "Raksha Bandhan": "Raksha Bandhan", "Janmashtami (Vaishnava)": "Krishna Janmashtami",
    "Janmashtami (Smarta)": "Krishna Janmashtami", "Ganesh Chaturthi / Vinayak Chaturthi": "Ganesh Chaturthi",
    "Onam": "Onam", "Dussehra (Mahashtami)": "Durga Ashtami", "Dussehra": "Dussehra (Vijayadashami)",
    "Karaka Chaturthi (Karwa Chouth)": "Karwa Chauth", "Naraka Chaturdashi": "Naraka Chaturdashi (Choti Diwali)",
    "Diwali": "Diwali", "Govardhan Puja": "Govardhan Puja", "Bhai Duj": "Bhai Dooj",
    "Pratihar Shashthi or Surya Shashthi (Chhath Puja)": "Chhath Puja",
}
SIKH = {
    "Guru Gobind Singh's Birthday": "Guru Gobind Singh Jayanti (Prakash Purab)",
    "Guru Ravi Das's Birthday": "Guru Ravidas Jayanti", "Vaisakhi": "Vaisakhi",
    "Guru Nanak's Birthday": "Guru Nanak Jayanti (Gurpurab)",
    "Guru Tegh Bahadur's Martyrdom Day": "Guru Tegh Bahadur Shaheedi Divas",
}
_india_cache = {}


def india(year):
    """{library name: [dates]} from India's official public + optional holiday lists."""
    if year not in _india_cache:
        found = {}
        try:
            import warnings
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                h = holidays.country_holidays("IN", years=year, categories=("public", "optional"),
                                              language="en_US")
            for d, names in h.items():
                for n in names.split("; "):
                    found.setdefault(n.strip(), []).append(d)
        except Exception as e:  # years beyond the library's tables
            print("  India holiday list not available for %d (%s)" % (year, e))
        _india_cache[year] = found
    return _india_cache[year]


def hindu(year):
    out, seen = [], set()
    data = india(year)
    for lib_name, name in HINDU.items():
        if lib_name.startswith("Janmashtami"):
            continue
        for d in data.get(lib_name, []):
            if (name, d) not in seen:
                seen.add((name, d))
                out.append(ev(d, name, INDIA_NOTE))
    # Krishna Janmashtami: the two traditions sometimes differ by a day; show one entry.
    smarta = data.get("Janmashtami (Smarta)", [])
    vaishnava = data.get("Janmashtami (Vaishnava)", [])
    for d in smarta or vaishnava:
        note = INDIA_NOTE
        other = [v for v in vaishnava if v != d]
        if smarta and other:
            note = "Vaishnava communities (such as ISKCON) observe it on %s. " % other[0].strftime("%B %d") + INDIA_NOTE
        out.append(ev(d, "Krishna Janmashtami", note))
    return out


def sikh(year):
    out = []
    data = india(year)
    for lib_name, name in SIKH.items():
        for d in data.get(lib_name, []):
            out.append(ev(d, name, INDIA_NOTE + " The Nanakshahi calendar used by some gurdwaras can differ."))
    for d in data.get("Diwali", []):
        out.append(ev(d, "Bandi Chhor Divas", "Observed on Diwali."))
    for d in data.get("Holi", []):
        out.append(ev(d + DAY, "Hola Mohalla", "Begins the day after Holi."))
    return out


def buddhist(year):
    out = []
    try:
        th = holidays.country_holidays("TH", years=year, language="en_US")
    except Exception:
        th = {}
    names = {"Makha Bucha": "Magha Puja (Sangha Day)", "Visakha Bucha": "Vesak (Buddha Day)",
             "Asarnha Bucha": "Asalha Puja (Dharma Day)"}
    for d, n in th.items():
        for part in n.split("; "):
            if part in names:
                out.append(ev(d, names[part], "Theravada date (Thailand's calendar); other countries can differ."))
    bday = LunarDate(year, 4, 8).to_solar_date()
    out.append(ev(bday, "Buddha's Birthday (East Asian)", "8th day of the 4th lunar month."))
    out.append(ev(D(year, 12, 8), "Bodhi Day"))
    return out


ZODIAC = ["Rat", "Ox", "Tiger", "Rabbit", "Dragon", "Snake", "Horse", "Goat", "Monkey", "Rooster", "Dog", "Pig"]


def chinese(year):
    def lunar(m, d):
        return LunarDate(year, m, d).to_solar_date()
    new_year = lunar(1, 1)
    out = [
        ev(new_year - DAY, "Chinese New Year's Eve"),
        ev(new_year, "Lunar New Year (Year of the %s)" % ZODIAC[(year - 4) % 12]),
        ev(lunar(1, 15), "Lantern Festival"),
        ev(lunar(5, 5), "Dragon Boat Festival"),
        ev(lunar(7, 7), "Qixi Festival"),
        ev(lunar(7, 15), "Ghost Festival"),
        ev(lunar(8, 15), "Mid-Autumn Festival"),
        ev(lunar(9, 9), "Double Ninth Festival"),
    ]
    try:
        cn = holidays.country_holidays("CN", years=year, language="en_US")
        qingming = [d for d, n in cn.items() if n == "Tomb-Sweeping Day"]
    except Exception:
        qingming = []
    if qingming:
        out.append(ev(qingming[0], "Qingming Festival (Tomb-Sweeping Day)"))
    return out


def nowruz(year):
    try:
        ir = holidays.country_holidays("IR", years=year, language="en_US")
        for d, n in sorted(ir.items()):
            if "Nowruz" in [p.strip() for p in n.split(";")]:
                return d
    except Exception:
        pass
    return D(*persian.to_gregorian(year - 621, 1, 1))


def persian_days(year):
    nr = nowruz(year)
    last_wed = nr - DAY
    while last_wed.weekday() != 2:
        last_wed -= DAY
    return [
        ev(last_wed - DAY, "Chaharshanbe Suri", "Fire festival, celebrated this evening."),
        ev(nr, "Nowruz (Persian New Year)"),
        ev(nr + dt.timedelta(days=12), "Sizdah Bedar", "13th day of the new year, spent outdoors."),
        ev(D(*persian.to_gregorian(year - 621, 9, 30)), "Shab-e Yalda", "Longest night of the year, celebrated this evening."),
    ]


# --------------------------------------------------------------- commercial & marketing

def shopping(year):
    tg = thanksgiving(year)
    christmas = D(year, 12, 25)
    april_last_sat = nth_weekday(year, 4, 5, -1)
    may_first_sun = nth_weekday(year, 5, 6, 1)
    return [
        ev(D(year, 3, 30), "National Doctors' Day"),
        ev(april_last_sat - dt.timedelta(days=3), "Administrative Professionals Day"),
        ev(may_first_sun + dt.timedelta(days=2), "Teacher Appreciation Day", "During Teacher Appreciation Week."),
        ev(D(year, 5, 6), "National Nurses Day"),
        ev(D(year, 8, 1), "Back-to-school shopping season", "Most schools start in mid to late August."),
        ev(nth_weekday(year, 9, 0, 1) + dt.timedelta(days=6), "Grandparents Day"),
        ev(D(year, 10, 16), "Boss's Day"),
        ev(D(year, 11, 11), "Singles' Day"),
        ev(tg + DAY, "Black Friday"),
        ev(tg + 2 * DAY, "Small Business Saturday"),
        ev(tg + 4 * DAY, "Cyber Monday"),
        ev(tg + 5 * DAY, "Giving Tuesday"),
        ev(nth_weekday(year, 12, 0, 2), "Green Monday"),
        ev(christmas - dt.timedelta(days=(christmas.weekday() - 5) % 7 or 7), "Super Saturday",
           "Last Saturday before Christmas."),
        ev(D(year, 12, 26), "Boxing Day"),
        ev(D(year, 12, 31), "New Year's Eve"),
    ]


def marketing(year):
    out = [
        ev(D(year, 1, 13), "National Sticker Day"),
        ev(D(year, 2, 2), "Groundhog Day"),
        ev(D(year, 2, 9), "National Pizza Day"),
        ev(D(year, 2, 13), "Galentine's Day"),
        ev(D(year, 2, 22), "National Margarita Day"),
        ev(D(year, 3, 8), "International Women's Day"),
        ev(D(year, 3, 14), "Pi Day"),
        ev(D(year, 3, 23), "National Puppy Day"),
        ev(D(year, 4, 1), "April Fools' Day"),
        ev(D(year, 4, 10), "National Siblings Day"),
        ev(D(year, 4, 22), "Earth Day"),
        ev(D(year, 5, 4), "Star Wars Day"),
        ev(D(year, 5, 28), "National Burger Day"),
        ev(nth_weekday(year, 6, 4, 1), "National Donut Day"),
        ev(D(year, 6, 8), "National Best Friends Day"),
        ev(D(year, 6, 21), "National Selfie Day"),
        ev(D(year, 7, 17), "World Emoji Day"),
        ev(nth_weekday(year, 7, 2, 3), "National Hot Dog Day"),
        ev(nth_weekday(year, 7, 6, 3), "National Ice Cream Day"),
        ev(D(year, 7, 24), "International Self-Care Day"),
        ev(D(year, 7, 31), "National Avocado Day"),
        ev(nth_weekday(year, 8, 6, 1), "Friendship Day"),
        ev(D(year, 8, 26), "National Dog Day"),
        ev(D(year, 9, 19), "Talk Like a Pirate Day"),
        ev(D(year, 9, 29), "National Coffee Day"),
        ev(D(year, 10, 4), "National Taco Day"),
        ev(D(year, 10, 29), "National Cat Day"),
        ev(D(year, 11, 1), "Día de los Muertos", days=2),
        ev(D(year, 11, 13), "World Kindness Day"),
        ev(D(year, 12, 4), "National Cookie Day"),
    ]
    if year % 4 == 0 and (year % 100 != 0 or year % 400 == 0):
        out.append(ev(D(year, 2, 29), "Leap Day"))
    return out


BUILDERS = {
    "us-california": us_california, "christian": christian, "jewish": jewish, "islamic": islamic,
    "hindu": hindu, "sikh": sikh, "buddhist": buddhist, "chinese": chinese,
    "persian": persian_days, "shopping": shopping, "marketing": marketing,
}


# --------------------------------------------------------------- calendar file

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
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def build_ics(key, events):
    lines = [
        "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//chess-ics//Observances//EN",
        "CALSCALE:GREGORIAN", "METHOD:PUBLISH",
        "X-WR-CALNAME:" + ics_escape(TITLES[key]),
        "REFRESH-INTERVAL;VALUE=DURATION:P1D", "X-PUBLISHED-TTL:P1D",
    ]
    for e in events:
        lines += [
            "BEGIN:VEVENT",
            "UID:%s-%s-%s@chess-ics" % (key, slug(e["name"]), e["start"].strftime("%Y%m%d")),
            "DTSTAMP:20260101T000000Z",
            "DTSTART;VALUE=DATE:" + e["start"].strftime("%Y%m%d"),
            "DTEND;VALUE=DATE:" + (e["start"] + dt.timedelta(days=e["days"])).strftime("%Y%m%d"),
            "SUMMARY:" + ics_escape(PREFIX.get(key, "") + e["name"]),
            "TRANSP:TRANSPARENT",
        ]
        if e["note"]:
            lines.append("DESCRIPTION:" + ics_escape(e["note"]))
        lines.append("END:VEVENT")
    lines.append("END:VCALENDAR")
    return "\r\n".join(ics_fold(l) for l in lines) + "\r\n"


def make(key, today):
    first, last = D(today.year - YEARS_BACK, 1, 1), D(today.year + YEARS_AHEAD, 12, 31)
    skip = {s.lower() for s in SKIP} | {s.lower() for s in CLARITY_BUILT_IN}
    found = {}
    for year in range(first.year - 1, last.year + 2):
        try:
            events = BUILDERS[key](year)
        except Exception as e:
            print("  %s %d: skipped (%s)" % (key, year, e))
            continue
        for e in events:
            if first <= e["start"] <= last and e["name"].lower() not in skip:
                found[(e["name"], e["start"])] = e
    return sorted(found.values(), key=lambda e: (e["start"], e["name"]))


def main():
    today = dt.date.today()
    os.makedirs(OUT_DIR, exist_ok=True)
    problems = 0
    for key, on in CALENDARS.items():
        if not on or key not in BUILDERS:
            continue
        events = make(key, today)
        if not events:
            print("WARNING: %s came out empty, left unchanged" % key, file=sys.stderr)
            problems += 1
            continue
        path = os.path.join(OUT_DIR, key + ".ics")
        with open(path, "w", encoding="utf-8", newline="") as f:
            f.write(build_ics(key, events))
        upcoming = [e for e in events if e["start"] >= today][:3]
        print("%-14s %3d days  next: %s" % (key, len(events), ", ".join(
            "%s %s" % (e["start"].strftime("%b %d"), e["name"]) for e in upcoming)))
    if problems:
        sys.exit(1)


if __name__ == "__main__":
    main()
