"""AI events listed by Hong Kong universities. Use public date and venue fields only."""
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime
from html import unescape
import json
import logging
import re
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup

from academic import AI, HKT, SKIP, _date, _text, _times

HKUST = "https://calendar.hkust.edu.hk"
CUHK = "https://www.cse.cuhk.edu.hk"
HKU = "https://www.cs.hku.hk"
INDEXES = ("/organizers/seng", "/events/recent?category=1166", "/events/new")
RELATED = re.compile(
    r"\b(?:multi-agent|vision.language|PINNs?|ChatGPT|generative modeling|robotic|"
    r"3D scene understanding|AI4Science|graph learning|representation learning|"
    r"natural language processing|large language models?|multi-modal|embodied intelligence)\b", re.I)
EXCLUDE = re.compile(
    r"\b(?:cancelled|canceled|postponed|webinar|online only|call for|submission deadline|"
    r"qualifying examination|applications? open|registration deadline)\b", re.I)


def _relevant(title):
    return bool((AI.search(title) or RELATED.search(title)) and not EXCLUDE.search(title))


def _valid_venue(venue):
    return bool(venue.strip(' ,') and not SKIP.search(venue) and not re.search(
        r"^(?:HKUST|CUHK|HKU|TBD|Hong Kong|N/A)$|HKUST\(GZ\)|Nansha|^https?:|"
        r"^(?:via |on )?(?:Microsoft Teams|Zoom|Teams|Webex|online)|Guangdong|"
        r"Shanghai|Beijing|Macau|Macao|Guangzhou|Shenzhen|深圳|广州|廣州", venue.strip(" ,"), re.I))


def _page_url(base, href, prefix):
    url = urlsplit(urljoin(base, href or ""))
    if (url.scheme == "https" and url.netloc == urlsplit(base).netloc
            and re.fullmatch(prefix + r"[\w%-]+/?", url.path)):
        return base + url.path


def _event(title, venue, start, end, url, host, kind="Talk"):
    topics = ["research"]
    if re.search(r"robot|embodied|autonomous", title, re.I):
        topics.append("robotics")
    if re.search(r"\b(?:chips?|semiconductor|GPUs?|NPUs?|AI accelerator architecture|data cent(?:er|re)s?)\b", title, re.I):
        topics.append("chips")
    if kind == "Workshop" or re.search(r"applications?|healthcare|medicine|pathology|deployment|business|finance|supply chain", title, re.I):
        topics.append("applied")
    return dict(title=title, city="hk", venue=venue, start=start, end=end, url=url,
                host=host, type=kind, topics=topics)


def _ust_detail(html, url, today):
    soup = BeautifulSoup(html, "html.parser")
    title = _text(soup.select_one("h1"))
    dates = soup.select(".field--name-field-event-dates time[datetime]")
    if not dates or not title:
        raise ValueError("Unrecognized HKUST detail page")
    # Drupal emits a UTC noon placeholder for the *date*. Read the separate clock.
    first, last = [date.fromisoformat(el['datetime'][:10]) for el in (dates[0], dates[-1])]
    venue = _text(soup.select_one(".field--name-field-venue")).strip(" ,")
    if last < today or not _relevant(title) or not _valid_venue(venue):
        return
    clock = _text(soup.select_one(".field--name-field-time"))
    start, end = _times(first, clock, last) if clock else (first.isoformat(), last.isoformat())
    if not re.search(r"HKUST|Hong Kong", venue, re.I):
        venue += ", HKUST"
    category = _text(soup.select_one(".field--name-field-category"))
    kind = "Workshop" if "Workshop" in category else "Conference" if "Conference" in category else "Talk"
    defense = "Thesis Defense" in category or re.search(r"^(?:PhD|MPhil)\b", title, re.I)
    title = re.sub(r"^(?:PhD|MPhil) in [^-]+? - |^.{1,110}\bseminar\]?\s+-\s+", "", title, flags=re.I)
    if defense:
        title = "Thesis defense · " + title
    event = _event(title, venue, start, end, url, "HKUST", kind)
    spoken = soup.select(".field--name-field-event-language .field__item")
    if spoken:
        event["languages"] = [_text(el) for el in spoken]
    if defense:
        event["summary"] = "University thesis defense. Check with the department about visitor access before travelling."
    image = soup.select_one(".field--name-field-event-image img[src]")
    if image:
        src = urljoin(HKUST, image["src"])
        if src.startswith(HKUST + "/sites/") and "default" not in src:
            event.update(cover=src, coverSource=url)
    return event


def hkust_calendar(fetch, today):
    """Combine upcoming engineering events, thesis presentations, and new listings."""
    links, failures = {}, 0
    def collect(path):
        soup = BeautifulSoup(fetch(HKUST + path), "html.parser")
        rows = soup.select(".event-listing .views-row h2 a[href]")
        if not rows and not soup.select_one(".event-listing"):
            raise ValueError("HKUST calendar layout missing")
        for anchor in rows:
            if not _relevant(_text(anchor)):
                continue
            url = _page_url(HKUST, anchor["href"], "/events/")
            if url:
                links[url] = None
        return bool(soup.select_one('.pager a[href="?page=1"]'))
    for path in INDEXES:
        try:
            if collect(path) and path == "/events/new":
                collect(path + "?page=1")
        except (OSError, ValueError) as exc:
            logging.warning("HKUST %s unavailable: %s", path, exc)
            failures += 1
    if failures == len(INDEXES):
        raise ValueError("No usable HKUST indexes")
    events, errors = [], 0
    with ThreadPoolExecutor(max_workers=3) as pool:
        for url, task in [(url, pool.submit(fetch, url)) for url in links]:
            try:
                if event := _ust_detail(task.result(), url, today):
                    events.append(event)
            except (OSError, ValueError) as exc:
                logging.warning("Skipping %s: %s", url, exc)
                errors += 1
    if errors and not events:
        raise ValueError("No usable HKUST event details")
    return events


def cuhk_cse(fetch, today):
    """The department publishes dates in JSON-LD and times in adjacent calendar cards."""
    soup = BeautifulSoup(fetch(CUHK + "/all-events/"), "html.parser")
    result, parsed = {}, 0
    for script in soup.select('script[type="application/ld+json"]'):
        try:
            obj = json.loads(script.string or "")
        except ValueError:
            continue
        if not isinstance(obj, dict) or obj.get("@type") != "Event":
            continue
        first = date.fromisoformat(obj["startDate"][:10])
        last = date.fromisoformat((obj.get("endDate") or obj["startDate"])[:10])
        parsed += 1
        if last < today or not obj.get("eventStatus", "EventScheduled").endswith("EventScheduled"):
            continue
        title = unescape(obj["name"]).strip()
        venue = unescape(obj["location"]["name"]).strip()
        url = _page_url(CUHK, obj.get("url"), "/upcoming-events/")
        if not url or not _relevant(title) or not _valid_venue(venue) or "OnlineEvent" in obj.get("eventAttendanceMode", ""):
            continue
        card = script.find_next_sibling()
        if not card or _text(card.select_one(".mec-tooltip-event-title")) != title:
            raise ValueError("CUHK calendar title mismatch")
        clock = _text(card.select_one(".mec-tooltip-event-time"))
        start, end = _times(first, clock, last) if clock else (first.isoformat(), last.isoformat())
        result[url, start] = _event(title, venue if "CUHK" in venue else venue + ", CUHK", start, end, url, "CUHK CSE")
    if not parsed and (not soup.select_one(".mec-wrap") or soup.select_one(".mec-tooltip-event-title")):
        raise ValueError("CUHK CSE calendar unavailable")
    return list(result.values())


def hku_cs(fetch, today):
    """EventON repeats events in two views and provides Unix timestamps for each."""
    soup = BeautifulSoup(fetch(HKU + "/events/"), "html.parser")
    result = {}
    rows = soup.select(".eventon_list_event[data-time]")
    if not rows and not soup.select_one(".ajde_evcal_calendar .no_events"):
        raise ValueError("HKU CS calendar unavailable")
    for row in rows:
        if any(s in row.get("class", []) for s in ("cancelled", "canceled", "postponed")):
            continue
        start, end = [datetime.fromtimestamp(int(ts), HKT) for ts in row["data-time"].split("-")]
        if end.date() < today or end <= start:
            continue
        title = _text(row.select_one(".evcal_event_title"))
        venue = _text(row.select_one(".evo_location_name"))
        anchor = row.select_one(".evo_event_schema a[href]")
        url = _page_url(HKU, anchor["href"], "/events/") if anchor else None
        if not url or not _relevant(title) or not _valid_venue(venue):
            continue
        if not re.search("HKU|University of Hong Kong", venue, re.I):
            venue += ", HKU"
        kind = "Workshop" if "Workshop" in _text(row.select_one(".evo_event_tags")) else "Talk"
        result[url, start] = _event(title, venue, start.isoformat(), end.isoformat(), url, "HKU Computer Science", kind)
    return list(result.values())


SOURCES = {
    "hkust-calendar": ("HKUST University Event Calendar", HKUST + "/events/new", hkust_calendar),
    "cuhk-cse": ("CUHK Computer Science & Engineering", CUHK + "/all-events/", cuhk_cse),
    "hku-cs": ("HKU Computer Science", HKU + "/events/", hku_cs),
}
