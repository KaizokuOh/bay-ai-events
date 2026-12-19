"""PolyU and CityUHK seminar calendars. Require a matching dated, physical venue."""
from datetime import datetime
from functools import partial
from io import BytesIO
import logging
import re
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup
from pypdf import PdfReader

from academic import _date, _text, _times
from hk_sources import _relevant, _valid_venue

POLY = "https://www.polyu.edu.hk"
CITY = "https://www.cs.cityu.edu.hk"
DATA = "https://www.ds.cityu.edu.hk"
CALENDARS = {
    "polyu-comp": ("PolyU Computing", POLY + "/comp/news-and-events/research-seminars-and-conferences/",
                   r"/comp/-/media/department/comp/events/[\w/.-]+\.pdf"),
    "polyu-eee": ("PolyU Electrical & Electronic Engineering", POLY + "/eee/news-and-events/events/",
                  r"/eee/news-and-events/events/\d{4}/[\w%-]+/"),
    "polyu-ise": ("PolyU Industrial & Systems Engineering", POLY + "/ise/news-and-events/event-listing/",
                  r"/ise/news-and-events/event/\d{4}/\d{2}/[\w%-]+/"),
    "cityu-cs": ("CityUHK Computer Science", CITY + "/en/events/cs-seminars/recent-cs-colloquiums",
                 r"/download/Colloquiums/\d+\.pdf"),
    "cityu-ds": ("CityUHK Data Science", DATA + "/en/news-event/seminars/seminar-schedule",
                 r"/(?:en/)?news-event/seminars/\d{4}-[\w-]+/[\w%-]+/?"),
}


def _index(html, key):
    _, page, pattern = CALENDARS[key]
    doc = BeautifulSoup(html, "html.parser")
    poly = key.startswith("polyu-")
    cards = doc.select("main a.long-img-side-blk[href]" if poly else "main tr td a[href]")
    recognized = 0
    for a in cards:
        url = urljoin(page, a["href"])
        parts = urlsplit(url)
        if (parts.scheme != "https" or parts.netloc != urlsplit(page).netloc
                or not re.fullmatch(pattern, parts.path) or ".." in parts.path):
            continue
        title = _text(a.select_one(".long-img-side-blk__title") if poly else a)
        if poly:
            date_label = _text(a.select_one(".p-date, .long-img-side-blk__desc"))
        else:
            date_label = _text(a.find_parent("tr").find("td"))
        try:
            if key == "cityu-ds":
                # The slash-separated academic year spans two calendar years.
                heading = _text(a.find_previous("h3"))
                year_match = re.search(r"(20\d{2})/\d{2}", heading)
                if not year_match:
                    continue
                year = int(year_match[1])
                month, day = date_label.split(",")[0].split()
                if month[:3] in ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug"):
                    year += 1
                date_label = f"{day} {month} {year}"
            first = _date(date_label.replace(",", ""))
        except ValueError:
            continue
        recognized += 1
        if _relevant(title) or re.search(r"Gaussian splatting|world models?|video generation", title, re.I):
            yield first, title, url
    if not recognized:
        raise ValueError(f"Unrecognized {key} seminar index")


def _poster(data, key):
    # Official departments publish dated room assignments as first-page PDFs.
    if not isinstance(data, bytes) or not data.startswith(b"%PDF-") or len(data) > 4_000_000:
        raise ValueError("Expected a small seminar poster")
    page = PdfReader(BytesIO(data)).pages[0].extract_text(extraction_mode="layout")
    header = re.split(r"\babstract\b", page, flags=re.I)[0].strip()
    if key == "cityu-cs":
        header = header.removeprefix("COMPUTER SCIENCE COLLOQUIUM").strip()
    title = " ".join(re.split(r"\n\s*\n", header, maxsplit=1)[0].split())
    return title, header, page


def _detail(data, key, expected_day, listed_title, url):
    if key in ("polyu-comp", "cityu-cs"):
        title, body, announcement = _poster(data, key)
    else:
        doc = BeautifulSoup(data, "html.parser")
        title = _text(doc.select_one("h1"))
        body = _text(doc.select_one("main"))
        announcement = body
    if not title or not body:
        raise ValueError("Missing seminar details")
    def slug(text):
        return re.sub(r"[^a-z0-9]", "", text.lower())

    if len(slug(title)) < 10 or slug(title) not in slug(listed_title):
        return
    date_tag = re.search(r"\bDate\s*:?\s*(\d{1,2} [a-z]{3,9},? \d{4})", " ".join(body.split()), re.I)
    clock = re.search(r"\bTime\s*:?\s*(\d{1,2}:\d{2}.*)", body, re.I)
    venue = re.search(r"\b(?:Venue|VENUE)\s*:?\s*(?:CS Seminar Room,\s*)?"
                      r"([A-Z]\d-\d{3}|[A-Z]{1,4}[ -]?\d{2,5}[A-Z]?)\b", body)
    if not venue or not _valid_venue(venue[1]) or re.search(
            r"\b(?:cancelled|canceled|postponed|online only|webinar|Shenzhen|Guangzhou)\b", venue[0] + " " + title, re.I):
        return
    if re.search(r"\b(?:cancelled|canceled|postponed|online only)\b", body, re.I):
        return
    if not date_tag or _date(date_tag[1].replace(",", "")) != expected_day or not clock:
        return
    start, end = _times(expected_day, clock[1].replace("12:00nn", "12:00pm"))
    host = CALENDARS[key][0]
    event = dict(title=" ".join(title.split()), url=url, start=start, end=end, city="hk",
                 type="Talk", venue=venue[1] + ", " + host.split()[0], host=host)
    # Use the original abstract for language estimates, separate from the
    # poster header used to verify time and room. Never publish the raw copy.
    abstract = re.split(r"\babstract\b", announcement, maxsplit=1, flags=re.I)
    if len(abstract) == 2:
        event.update(announcementTitle=title, announcementBody=abstract[1][:3200])
    language = re.search(r"\bLanguage\s*:?\s*(English|Mandarin|Cantonese|Putonghua)\b", body, re.I)
    if language:
        event["language"] = language[1]
    return event


def _collect(fetch, today, key):
    calendar = CALENDARS[key][1]
    jobs = {link: (day, name) for day, name, link in _index(fetch(calendar), key) if day >= today}
    result, failures = [], 0
    for url in list(jobs)[:12]:
        try:
            event = _detail(fetch(url), key, *jobs[url], url)
            if event:
                result.append(event)
        except Exception as exc:
            logging.warning("%s seminar detail unavailable (%s)", key, type(exc).__name__)
            failures += 1
    if failures and not result:
        raise ValueError("Could not retrieve seminar details")
    return result


SOURCES = {key: (label, url, partial(_collect, key=key)) for key, (label, url, _) in CALENDARS.items()}

LAW = "https://www.lawtech.hku.hk/event/"


def lawtech(fetch, today):
    """Only pair HKU's featured physical venues with the same talk's detail time."""
    doc = BeautifulSoup(fetch(LAW), "html.parser")
    if not doc.select_one(".event-banner"):
        raise ValueError("Missing HKU Law Tech calendar")
    rows = {}
    for card in doc.select(".event-banner a.swiper-slide[href]")[:10]:
        url = card["href"]
        title = _text(card.select_one("h5"))
        if not _relevant(title) or not re.fullmatch(re.escape(LAW) + r"[\w-]+/", url):
            continue
        date_tag = re.search(r"Date:\s*([A-Za-z]+ \d{1,2}, \d{4})", _text(card))
        venue_line = next((_text(p) for p in card.select("p") if "Venue:" in _text(p)), "")
        venue = venue_line.partition("Venue:")[2].strip()
        if not date_tag or "Hong Kong" not in venue or not _valid_venue(venue):
            continue
        day = datetime.strptime(date_tag[1], "%B %d, %Y").date()
        if day < today:
            continue
        detail = BeautifulSoup(fetch(url), "html.parser")
        if _text(detail.select_one("main h1")) != title:
            raise ValueError("HKU Law Tech talk mismatch")
        info = _text(detail.select_one("main")).split("More Events")[0]
        if date_tag[1] not in info or re.search(r"cancelled|postponed|online only", info, re.I):
            continue
        start, end = _times(day, info.split(date_tag[1], 1)[1][:45])
        rows[url] = dict(title=title, start=start, end=end, host="HKU Law Tech",
                         type="Talk", city="hk", venue=venue, url=url,
                         announcementTitle=title, announcementBody=info[:3200])
    return list(rows.values())


SOURCES["hku-lawtech"] = ("HKU Law Tech", LAW, lawtech)
