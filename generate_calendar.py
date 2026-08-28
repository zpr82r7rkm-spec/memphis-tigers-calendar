import requests
from bs4 import BeautifulSoup
from datetime import datetime, timedelta
from pathlib import Path
import re
import uuid

OUTPUT = Path("memphis-tigers.ics")

FOOTBALL_URL = "https://gotigersgo.com/sports/football/schedule"
BASKETBALL_URL = "https://gotigersgo.com/sports/mens-basketball/schedule"

def clean(text):
    return re.sub(r"\s+", " ", text or "").strip()

def fetch(url):
    headers = {"User-Agent": "Mozilla/5.0"}
    r = requests.get(url, headers=headers, timeout=30)
    r.raise_for_status()
    return BeautifulSoup(r.text, "html.parser")

def esc(text):
    return (
        str(text)
        .replace("\\", "\\\\")
        .replace(";", "\\;")
        .replace(",", "\\,")
        .replace("\n", "\\n")
    )

def make_uid():
    return f"{uuid.uuid4()}@memphis-tigers-calendar"

def add_event(events, date, time, summary, location, description):
    if not date:
        return

    if time:
        try:
            dt = datetime.strptime(
                f"{date} {time}", "%Y-%m-%d %H:%M"
            )
            end = dt + timedelta(hours=3)

            events.append(
                f"""BEGIN:VEVENT
UID:{make_uid()}
DTSTAMP:20260827T000000Z
DTSTART;TZID=America/Chicago:{dt.strftime("%Y%m%dT%H%M%S")}
DTEND;TZID=America/Chicago:{end.strftime("%Y%m%dT%H%M%S")}
SUMMARY:{esc(summary)}
LOCATION:{esc(location)}
DESCRIPTION:{esc(description)}
END:VEVENT"""
            )
        except ValueError:
            add_all_day(events, date, summary, location, description)
    else:
        add_all_day(events, date, summary, location, description)

def add_all_day(events, date, summary, location, description):
    dt = datetime.strptime(date, "%Y-%m-%d")
    next_day = dt + timedelta(days=1)

    events.append(
        f"""BEGIN:VEVENT
UID:{make_uid()}
DTSTAMP:20260827T000000Z
DTSTART;VALUE=DATE:{dt.strftime("%Y%m%d")}
DTEND;VALUE=DATE:{next_day.strftime("%Y%m%d")}
SUMMARY:{esc(summary)}
LOCATION:{esc(location)}
DESCRIPTION:{esc(description)}
END:VEVENT"""
    )

def parse_date(text, year):
    text = clean(text)

    patterns = [
        r"([A-Z][a-z]{2})\.?\s+(\d{1,2})",
        r"([A-Z][a-z]+)\s+(\d{1,2})"
    ]

    for pattern in patterns:
        m = re.search(pattern, text)
        if m:
            month = m.group(1)[:3]
            day = int(m.group(2))

            try:
                return datetime.strptime(
                    f"{month} {day} {year}", "%b %d %Y"
                ).strftime("%Y-%m-%d")
            except ValueError:
                pass

    return None

def parse_schedule(url, sport, year):
    soup = fetch(url)
    events = []

    # Memphis Athletics schedule pages use table rows in their
    # text/list presentation. We deliberately collect the visible
    # schedule information rather than relying on a third-party feed.
    rows = soup.find_all("tr")

    for row in rows:
        cells = [clean(x.get_text(" ", strip=True))
                 for x in row.find_all(["td", "th"])]

        if len(cells) < 2:
            continue

        joined = " | ".join(cells)

        if sport == "Football":
            if not any(x in joined.lower()
                       for x in ["memphis", "tigers", "opponent", "home", "away"]):
                continue

        date = parse_date(joined, year)

        if not date:
            continue

        # Try to identify an opponent from common schedule-row wording.
        opponent = None
        for cell in cells:
            if any(word in cell.lower()
                   for word in ["vs ", "at ", "mississippi", "arkansas",
                                "unlv", "boise", "ut martin", "charlotte",
                                "uab", "tulane", "east carolina", "army",
                                "navy", "temple", "iowa state", "vcu",
                                "vanderbilt", "louisville"]):
                opponent = cell
                break

        if not opponent:
            continue

        # Avoid accidentally treating the date itself as the opponent.
        if parse_date(opponent, year):
            continue

        time = None

        time_match = re.search(
            r"\b(\d{1,2}):(\d{2})\s*([AP]M)\b",
            joined,
            re.I
        )

        if time_match:
            h = int(time_match.group(1))
            minute = int(time_match.group(2))
            ampm = time_match.group(3).upper()

            if ampm == "PM" and h != 12:
                h += 12
            if ampm == "AM" and h == 12:
                h = 0

            time = f"{h:02d}:{minute:02d}"

        home = "vs" in joined.lower()

        summary = (
            f"Memphis {sport} — "
            f"{'vs.' if home else 'at'} {opponent}"
        )

        location = "University of Memphis"
        description = (
            f"University of Memphis Tigers {sport}. "
            f"Source: official Memphis Athletics schedule. "
            f"Schedule and broadcast information may change."
        )

        add_event(
            events,
            date,
            time,
            summary,
            location,
            description
        )

    return events

def build_calendar():
    events = []

    # Football 2026
    try:
        events += parse_schedule(
            FOOTBALL_URL,
            "Football",
            2026
        )
    except Exception as e:
        print("Football update error:", e)

    # Men's basketball 2026-27
    try:
        events += parse_schedule(
            BASKETBALL_URL,
            "Men's Basketball",
            2026
        )
    except Exception as e:
        print("Basketball update error:", e)

    # Remove duplicate UID-independent events by date/summary.
    unique = []
    seen = set()

    for event in events:
        key = (
            re.search(r"DTSTART[^:]*:(\d+)", event).group(1),
            re.search(r"SUMMARY:(.*)", event).group(1)
        )

        if key not in seen:
            seen.add(key)
            unique.append(event)

    calendar = """BEGIN:VCALENDAR
VERSION:2.0
PRODID:-//Memphis Tigers Sports Calendar//EN
CALSCALE:GREGORIAN
METHOD:PUBLISH
X-WR-CALNAME:Memphis Tigers Sports
X-WR-TIMEZONE:America/Chicago
"""

    calendar += "\n".join(unique)
    calendar += "\nEND:VCALENDAR\n"

    OUTPUT.write_text(calendar, encoding="utf-8")

    print(f"Created {OUTPUT} with {len(unique)} events.")

if __name__ == "__main__":
    build_calendar()
