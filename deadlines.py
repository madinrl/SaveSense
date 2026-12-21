"""Find date mentions that are explicitly connected to a deadline."""
from __future__ import annotations

import re
import sqlite3
from datetime import date
from functools import lru_cache
from hashlib import sha256

from savesense.core.types import Payload

MONTH_NAMES = "january february march april may june july august september october november december".split()
MONTHS = {name: num for num, name in enumerate(MONTH_NAMES, 1)}
MONTHS.update({name[:3]: num for name, num in list(MONTHS.items())})
MONTHS["sept"] = 9
MONTH = r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
DAY = r"(?:0?[1-9]|[12]\d|3[01])"
YEAR = r"(?:19|20|21)\d{2}"
MARKER = re.compile(
    r"\b(?:deadlines?|due(?!\s+to\b)(?:\s+(?:date|by|on))?|last\s+date|no\s+later\s+than|"
    r"(?:submit|apply|register|respond|pay|renew|complete|file|return)(?:\s+[\w-]+){0,3}?\s+(?:by|before)|"
    r"(?:(?:applications?|registration|enrollment|submissions?)\s+closes?|closes?\s+(?:on|by)|expires?(?:\s+(?:on|by))?))\b",
    re.IGNORECASE,
)
DATES = re.compile(
    rf"(?<![\w/:-])(?:"
    rf"(?P<iso_year>{YEAR})-(?P<iso_month>\d{{2}})-(?P<iso_day>\d{{2}})|"
    rf"(?P<month_first>{MONTH})\.?\s+(?P<day_first>{DAY})(?:st|nd|rd|th)?(?:(?:\s*,\s*|\s+)(?P<year_first>{YEAR}))?|"
    rf"(?P<day_second>{DAY})(?:st|nd|rd|th)?\s+(?:of\s+)?(?P<month_second>{MONTH})\.?(?:(?:\s*,\s*|\s+)(?P<year_second>{YEAR}))?|"
    rf"(?P<numeric_a>\d{{1,2}})/(?P<numeric_b>\d{{1,2}})(?:/(?P<numeric_year>{YEAR}))?|"
    r"(?P<relative>today|tomorrow|(?:this|next)\s+(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday))"
    r")(?:(?![\w/:-])|(?=[Tt]\d{2}:))",
    re.IGNORECASE,
)
CLOCK = re.compile(
    r"(?<![\d:])(?P<hour>\d{1,2})(?:\s*:\s*(?P<minute>[0-5]\d)(?::[0-5]\d)?)?"
    r"\s*(?P<meridiem>a\.?m\.?|p\.?m\.?)?(?:(?![\w:])|(?=Z\b))"
    r"(?:\s*(?P<zone>Z|UTC|GMT|[+-](?:0\d|1[0-4]):?[0-5]\d|[A-Z]{2,5}\b))?",
    re.IGNORECASE,
)
CLAUSE = re.compile(r"\n\s*\n|(?<=[!?])\s+|(?<=\.)\s+(?=[A-Z])")


def date_parts(mention):
    if mention["relative"]:
        return 0, 0, 0
    if mention["iso_year"]:
        year, month, day = (int(mention[name]) for name in ("iso_year", "iso_month", "iso_day"))
    elif mention["month_first"] or mention["month_second"]:
        month = MONTHS[(mention["month_first"] or mention["month_second"]).lower()]
        day = int(mention["day_first"] or mention["day_second"])
        year = int(mention["year_first"] or mention["year_second"] or 0)
    else:
        first, second = int(mention["numeric_a"]), int(mention["numeric_b"])
        year = int(mention["numeric_year"] or 0)
        if 1 <= first <= 12 and 1 <= second <= 12 and first != second:
            return 0, 0, 0
        month, day = (second, first) if first > 12 else (first, second)
    try:
        date(year or 2000, month, day)
    except ValueError:
        return None
    return year, month, day


def clock_parts(mention):
    hour = int(mention["hour"])
    minute = int(mention["minute"] or 0)
    meridiem = (mention["meridiem"] or "").lower()
    if meridiem:
        if not 1 <= hour <= 12:
            return None
        hour = hour % 12 + (12 if meridiem.startswith("p") else 0)
    elif hour > 23 or not mention["minute"]:
        return None
    zone = mention["zone"] or ""
    # Case-insensitive matching helps with UTC but ordinary words are not zones.
    if zone.upper() not in {"Z", "UTC", "GMT"} and not zone.startswith(("+", "-")) and not zone.isupper():
        zone = ""
    if zone.startswith(("+", "-")) and len(zone) == 5:
        zone = zone[:3] + ":" + zone[3:]
    return f"{hour:02d}:{minute:02d}", zone


def nearby_clock(text, mention):
    tail = text[mention.end():mention.end() + 54]
    lead = text[max(0, mention.start() - 48):mention.start()]
    prefix = re.match(r"\s*(?:,|\bat\b|\bby\b|[Tt](?=\d))?\s*", tail, re.IGNORECASE)
    after = CLOCK.match(tail, prefix.end())
    if after:
        result = clock_parts(after)
        if result:
            return result, mention.start(), mention.end() + after.end()
    before = None
    for candidate in CLOCK.finditer(lead):
        if re.fullmatch(r"\s*(?:(?:on|,)\s*)?", lead[candidate.end():], re.IGNORECASE):
            before = candidate
    if before:
        result = clock_parts(before)
        if result:
            return result, max(0, mention.start() - 48) + before.start(), mention.end()
    return ("", ""), mention.start(), mention.end()


@lru_cache(maxsize=128)
def extract(text):
    found = []
    for clause in CLAUSE.split(text):
        markers = list(MARKER.finditer(clause))
        if not markers:
            continue
        mentions = list(DATES.finditer(clause))
        for marker in markers:
            # Prefer the date following the deadline label. Also handle "18 Dec — deadline".
            after = [m for m in mentions if marker.end() <= m.start() <= marker.end() + 96]
            before = [m for m in mentions if 0 <= marker.start() - m.end() <= 32]
            if after:
                mention = after[0]
            elif before:
                mention = before[-1]
            else:
                continue
            parts = date_parts(mention)
            if not parts:
                continue
            (time, zone), time_start, time_end = nearby_clock(clause, mention)
            start = max(0, min(marker.start(), mention.start(), time_start) - 52)
            end = min(len(clause), max(marker.end(), time_end) + 42)
            found.append((parts, time, zone, mention.group().strip(), clause[start:end].strip()))
    return tuple(found)


def suggestions(item: sqlite3.Row, pages: list[Payload]) -> list[Payload]:
    sources = [(None, item["title"]), (None, item["note"])]
    sources.extend((page["number"], page["text"]) for page in pages)
    unique = {}
    for page, text in sources:
        for parts, time, zone, date_label, quote in extract(text):
            year, month, day = parts
            key = (parts, time, zone, date_label.casefold() if not month else "")
            date_key = repr((item["id"], key))
            if key in unique:
                continue
            unique[key] = {
                "id": sha256(date_key.encode("utf-8")).hexdigest()[:32],
                "item_id": item["id"], "title": item["title"], "kind": item["kind"],
                "page": page if item["kind"] == "pdf" else None, "quote": quote,
                "year": year, "month": month, "day": day, "time": time,
                "zone": zone, "date_label": date_label,
            }
            if len(unique) == 8:
                return list(unique.values())
    return list(unique.values())
