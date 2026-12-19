"""Official, publicly listed Hong Kong workshops and research seminars."""

import logging
import re
from datetime import date, datetime, timedelta, timezone
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup
import languages

HKSTP = "https://aiforall.hkstp.org/"
HKUST = "https://cse.hkust.edu.hk/pg/seminars/"
HKT = timezone(timedelta(hours=8))
AI = re.compile(
    r"\b(?:AI|AGI|GenAI|LLMs?|VLMs?|ML|NLP|GNNs?|AIGC|AIOps|machine learning|"
    r"artificial intelligence|deep learning|reinforcement learning|generative models?|"
    r"neural networks?|robot(?:ics|s)?|computer vision|diffusion models?|"
    r"language models?|foundation models?|multimodal|agentic|transformers?)\b",
    re.I,
)
SKIP = re.compile(
    r"\b(?:cancelled|canceled|postponed|online only|guangzhou|shenzhen)\b"
    r"|^(?:online|virtual|zoom|webinar|to be confirmed|tbc|tba)\b", re.I
)
DAY = re.compile(r"\b\d{1,2}\s+[a-z]{3,9}\s+\d{4}\b", re.I)
TIME = re.compile(
    r"(\d{1,2}:\d{2})\s*([ap]m)?\s*[-–—]\s*(\d{1,2}:\d{2})\s*([ap]m)?", re.I
)


def _text(tag):
    return " ".join(tag.stripped_strings) if tag else ""


def _date(text):
    match = DAY.search(text)
    if not match:
        raise ValueError("Missing event date")
    day, month, year = match.group().split()
    return datetime.strptime(f"{day} {month[:3]} {year}", "%d %b %Y").date()


def _times(day, text, last_day=None):
    """Accept either a 24-hour range or 2:00 - 4:00 PM on an HKSTP page."""
    match = TIME.search(text)
    if not match:
        raise ValueError("Missing event time")
    start, am, end, pm = match.groups()

    def stamp(d, clock, suffix):
        time = datetime.strptime(clock + suffix, "%I:%M%p" if suffix else "%H:%M")
        return datetime.combine(d, time.time(), HKT)

    finish = stamp(last_day or day, end, pm or am or "")
    begin = stamp(day, start, am or pm or "")
    if not am and pm and pm.upper() == "PM" and begin > finish:
        begin = stamp(day, start, "AM")
    if finish <= begin:
        raise ValueError("Inconsistent event times")
    return begin.isoformat(), finish.isoformat()


def _link(base, anchor):
    """Only follow links on the same event site."""
    if not anchor:
        return None
    url = urljoin(base, anchor.get("href", ""))
    parts = urlsplit(url)
    if parts.scheme == "https" and parts.netloc == urlsplit(base).netloc and url != base:
        return url
    return None


def _workshop_languages(detail, fetch):
    """HKSTP declares the workshop language in its registration form."""
    form = detail.find("a", href=re.compile(r"^https://hkstp\.wufoo\.com/forms/[a-zA-Z0-9]+/?$"))
    if form:
        try:
            page = BeautifulSoup(fetch(form["href"]), "html.parser")
            return languages.fields({"agenda": _text(page)[:800]}, "")
        except Exception as exc:
            logging.warning("HKSTP workshop language unavailable (%s)", type(exc).__name__)
    return {}


def hkstp(fetch, today):
    """The AI for All programme lists dates on its index and times on detail pages."""
    page = BeautifulSoup(fetch(HKSTP), "html.parser")
    upcoming = page.select_one("#upcoming")
    if not upcoming:
        raise ValueError("HKSTP event section missing")
    events = []
    failures = 0
    for card in upcoming.select("article"):
        title = _text(card.find("h3"))
        url = _link(HKSTP, card.select_one("a.cta[href]"))
        meta = card.select(".meta-row p")
        if not url or not title or len(meta) < 2 or SKIP.search(title):
            continue
        venue = _text(meta[1])
        if not venue or SKIP.search(venue):
            continue
        if venue == "Science Park":
            venue = "Hong Kong Science Park"
        try:
            day = _date(_text(meta[0]))
            last = date.fromisoformat(card["data-end"]) if card.get("data-end") else day
            if last < today:
                continue
            detail = BeautifulSoup(fetch(url), "html.parser")
            schedule = _text(detail.select_one(".tag-date .date"))
            if SKIP.search(_text(detail.find("h1"))):
                continue
            if _date(schedule) != day:
                raise ValueError("Event dates disagree")
            start, end = _times(day, schedule, last)
        except Exception as exc:  # A single broken workshop page should not drop its peers.
            logging.warning("Skipping HKSTP listing %s (%s)", url, exc)
            failures += 1
            continue
        events.append(dict(title=title, city="hk", venue=venue, start=start, end=end,
                           url=url, host="HKSTP", type="Workshop", **_workshop_languages(detail, fetch)))
    if failures and not events:
        raise ValueError("No HKSTP detail pages could be parsed")
    return events


def hkust(fetch, today):
    """The current semester's tables include venue, English title and HKT times."""
    page = BeautifulSoup(fetch(HKUST), "html.parser")
    if not page.find("table"):
        raise ValueError("HKUST seminar tables missing")
    events = []
    for row in page.select("table tr"):
        cells = row.find_all("td")
        if len(cells) < 3 or not AI.search(_text(cells[2])) or SKIP.search(_text(cells[2])):
            continue
        anchor = cells[2].select_one("a[href]")
        title, url, venue = _text(anchor), _link(HKUST, anchor), _text(cells[1])
        if not title or not url or not venue or SKIP.search(venue):
            continue
        schedule = _text(cells[0])
        try:
            day = _date(schedule)
            if day < today:
                continue
            start, end = _times(day, schedule)
        except ValueError as exc:
            logging.warning("Skipping HKUST listing %s (%s)", url, exc)
            continue
        venue = re.sub(r"^Rm\.?\s*(?=\d)", "Room ", venue, flags=re.I)
        events.append(dict(title=title, city="hk", venue=f"{venue}, HKUST", start=start,
                           end=end, url=url, host="HKUST CSE", type="Talk"))
    return events
