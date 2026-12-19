"""Public bilingual Greater Bay Area calendar and WaytoAGI community listings."""
from datetime import date, datetime
import json
import re
from urllib.parse import quote

from academic import HKT
from directory_sources import relevant
from industry_sources import _calendar, _ical_date, _kind

WQAI = "https://wqai.ltd/calendar/"
WAY = "https://events.waytoagi.com"
CITIES = {"深圳": "sz", "深圳市": "sz", "香港": "hk", "中国香港": "hk",
          "Shenzhen": "sz", "Hong Kong": "hk"}
SKIP = re.compile(
    r"线上|線上|直播|待定|待公布|待确认|另行通知|以.{0,8}通知为准|具体场|已取消|已延期|报名截止|"
    r"\b(?:online|virtual|webinar|zoom|cancelled|postponed|TBD|TBA)\b", re.I)

# Cross-posts already covered by more specific organizer or registration pages.
# These titles differ across directories. Restrict exclusions to their exact IDs.
DUPLICATES = {
    "robot-industry-congress-2026", "ai-creative-culture-week-2026",
    "fgvcon-2027", "saais-2027-hk", "gba-bigdata-ai-2027-sz",
    "e_af20beb6fc",  # ATOX, covered by the APAC Youth AI Creative Futures listing
}

# Both calendars give the venue in the source language. Short English copy
# for reviewed listings, only used while still present in the live source.
TRANSLATIONS = {
    "aiia-annual-2026": ("Greater Bay Area AI Industry Exchange & Shenzhen AI Association Annual Meeting",
                         "Yanzihu International Convention & Exhibition Center, Pingshan"),
    "ahric-sz-2026": ("Asian Humanoid Robot Industry Conference & Exhibition",
                      "Shenzhen Convention & Exhibition Center, Futian"),
    "e_bd3edfc0e4": ("WaytoAGI Video Battle · AI Video Creation Workshop",
                     "5F, Yidu Tower, Qianhai · National Cultural Trade Base"),
}


def _listing(key, city, title, venue):
    if (not city or not title or not venue or venue in CITIES or key in DUPLICATES
            or SKIP.search(title + " " + venue) or not relevant(title)):
        return
    if re.search(r"广州|廣州|东莞|東莞|佛山|珠海|澳门|澳門|北京|上海|Singapore|Guangzhou|Macau", venue, re.I):
        return
    if city == "sz" and re.search(r"香港|Hong Kong", venue, re.I) and "深圳" not in venue:
        return
    if city == "hk" and re.search(r"深圳|Shenzhen", venue, re.I):
        return
    eng, place = TRANSLATIONS.get(key, (title, venue))
    return dict(city=city, title=eng, titleZh=title, venue=place, venueZh=venue,
                type=_kind(title), ref="forum-" + key)


def wqai(fetch, today):
    # The calendar publishes city in LOCATION, organizer and specific venue in
    # DESCRIPTION. Remove nested reminders, which have their own DESCRIPTION.
    raw = fetch(WQAI + "feed/events.ics")
    raw = re.sub(r"BEGIN:VALARM.*?END:VALARM", "", raw, flags=re.S)
    records = list(_calendar(raw))
    if not any(e.get("UID", "").endswith("@wqai.ltd") for e in records):
        raise ValueError("Missing GBA AI Calendar entries")
    rows = {}
    for entry in records:
        uid = re.fullmatch(r"([a-z0-9-]+)@wqai\.ltd", entry.get("UID", ""))
        if not uid or entry.get("STATUS", "CONFIRMED") != "CONFIRMED":
            continue
        key = uid[1]
        try:
            start, end = (_ical_date(field, entry[field]) for field in ("DTSTART", "DTEND"))
        except (KeyError, ValueError):
            continue
        # A date-only listing today may be an already-finished event, or a
        # reminder for the last day of a longer event. Don't present a new start.
        if start[:10] < today.isoformat() or end < start or start == today.isoformat():
            continue
        host, sep, place = entry.get("DESCRIPTION", "").split("详情：")[0].partition(" · ")
        if not sep:
            continue
        row = _listing(key, CITIES.get(entry.get("LOCATION")), entry.get("SUMMARY"), place.strip())
        if not row:
            continue
        page = WQAI + "event/" + key + ".html"
        target = entry.get("URL", "")
        if not re.fullmatch(r"https://[a-zA-Z0-9.-]+/[^\s\\]*", target):
            target = page
        row.update(start=start, end=end, host=host.strip(), url=target)
        if target != page:
            row["sourceUrl"] = page
        if key == "ahric-sz-2026":
            row["type"] = "Expo"
        if key == "aiia-annual-2026":
            row["type"] = "Conference"
            row["url"] = "https://www.szaicx.com/xhhd/27967.html"
        rows[key] = row
    return list(rows.values())


def waytoagi(fetch, today):
    data = json.loads(fetch(WAY + "/api/events"))
    if not isinstance(data, dict) or data.get("ok") is not True or not isinstance(data.get("items"), list):
        raise ValueError("Missing published WaytoAGI events")
    result = {}
    for e in data["items"]:
        if (not isinstance(e, dict) or e.get("eventMode") != "offline"
                or e.get("timeStatus") not in ("upcoming", "ongoing")):
            continue
        key = e.get("id")
        title, venue = e.get("title"), e.get("venue")
        if not all(isinstance(x, str) for x in (key, title, venue)) or not re.fullmatch(r"e_[a-z0-9]+", key):
            continue
        if not isinstance(e.get("city"), str):
            continue
        row = _listing(key, CITIES.get(e["city"]), title.strip(), venue.strip())
        if not row:
            continue
        try:
            first = date.fromisoformat(e["date"])
            last = date.fromisoformat(e["endDate"]) if e.get("endDate") else first
            if first < today or last < first:
                continue
            start, end = first.isoformat(), last.isoformat()
            clock = re.fullmatch(r"(\d{1,2}:\d\d)\s*[-–—]\s*(\d{1,2}:\d\d)", e.get("time") or "")
            if clock:
                start, end = (datetime.combine(day, datetime.strptime(t, "%H:%M").time(), HKT).isoformat()
                              for day, t in zip((first, last), clock.groups()))
                if end <= start:
                    continue
            elif first == today or e.get("time"):
                continue
        except (KeyError, TypeError, ValueError):
            continue
        # The public API supplies the stable ID. The public share URL
        # redirects to the current canonical slug if a title has changed.
        page = WAY + "/events/" + key
        if key == "e_bd3edfc0e4":
            page = WAY + "/events/" + quote("ai-切磋大会-video-battle-模型竞技场-深圳-" + key)
        kind = {"workshop": "Workshop", "conference": "Conference", "hackathon": "Hackathon",
                "meetup": "Meetup"}.get(e.get("eventKind"), row["type"])
        row.update(start=start, end=end, type=kind, host=e.get("organizerName"), url=page)
        if key == "e_bd3edfc0e4":
            row.update(type="Workshop", summary="Bring a laptop or phone to create a short film with code or a video model. Teams and individual creators are welcome.")
        result[key] = row
    return list(result.values())


SOURCES = {
    "wqai": ("GBA AI Calendar", WQAI, wqai),
    "waytoagi": ("WaytoAGI Events", WAY + "/events", waytoagi),
}
