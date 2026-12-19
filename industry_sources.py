"""Local AI calendars. Parse listings from fixed public pages, never follow user URLs."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from functools import partial
import json
import re
from unicodedata import normalize
from urllib.parse import urljoin

from bs4 import BeautifulSoup, SoupStrainer
from event_duplicates import registration_url

LOCAL = timezone(timedelta(hours=8))
AI_NOW = "https://aieventnow.com/city/"
LIANPU = "https://lianpu.com/topics/shenzhen-ai"
SZ = "https://szmeetups.com"
MEETUPS = SZ + "/meetups/tech-and-startups"
AI = re.compile(
    r"(?<![a-z])(?:ai|aiot|aigc|agi|llms?|chatgpt|agents?|deepseek|codex|genai|claude|"
    r"robot(?:ics|s)?|artificial intelligence|machine learning|deep learning|physical ai)(?![a-z])"
    r"|人工智[能慧]|机器学习|機器學習|深度学习|深度學習|具身智能|智能[体體]|大模型|机器人|機器人|机械臂", re.I)
SKIP = re.compile(
    r"线上(?:活动|参赛|直播|课程)|線上(?:活動|參賽|直播|課程)|线上初赛|已取消|已延期|"
    r"cancelled|canceled|postponed|online only|virtual only|直播间|招募计划|扶持计划|征集评选", re.I)
# Reviewed listings where the organizer has additional details or an English title.
NOTES = {
    "fbb4357428": ("Medical AI and Preventive Care Innovation Conference",
                   "An invitation-only meeting on preventive care, sleep medicine and AI-enabled wearables. Attendance requires approval.",
                   "https://www.huodongxing.com/event/2890935268300"),
    "e047997c34": ("FAIR plus × Demo Hub 13 · Robotics Roadshow",
                   "Five companies present robotics projects to investors. Registration closes December 23.",
                   "https://www.huodongxing.com/event/8892025492500"),
    "63b94fa6d6": ("AI for E-Commerce · From Store Setup to Product Listings", "", ""),
}


# Translations are keyed by the stable listing ID. The original stays searchable.
ENGLISH = {
    "7ec13aa26d": "AI Makers Meetup · AI Agents and Forward-Deployed Engineering",
    "9f1b2438cf": "Automating Customer Acquisition and Sales with AI",
    "bc731eb949": "Baguazhang and Physical AI · Workshop and Roundtable",
    "38d012adf7": "Applied AI · Practical Deployment Seminar",
    "d4df08606f": "Applied AI · Practical Deployment Seminar",
    "f860ff8a63": "Applied AI · Practical Deployment Seminar",
    "b62f5432ab": "Hetao AI Night School 49 · AI for Administration",
    "7aa01e1a9b": "WorkBuddy · Enterprise AI Bootcamp",
    "a7035cf8b4": "Christmas Eve AI Founders Meetup",
    "34c279e453": "Launching a Social Media Account with AI · Session 2",
    "a486c18fe6": "Building an AI Business Without Coding",
    "6a8c273396": "Industrial AI · Visit to EVOC",
    "014a3dacc1": "TikTok Short Videos · AI Workflow Automation Summit",
    "7abc750948": "AI Community Year-End Gathering",
    "3f5563340e": "WorkBuddy · AI for Office Work Bootcamp 5",
    "785e17c031": "APAC Youth AI Creative Futures 2027",
    "5b8fbd0cfe": "Recruitment and Interviewing with WorkBuddy AI",
    "f6db083ef1": "DeepSeek for Quality Management",
    "6b16183963": "AI × TikTok · Cross-Border Growth Workshop",
    "1b51732ef8": "AI Writing and Digital Records Management",
}


def _text(tag):
    return " ".join(tag.stripped_strings) if tag else ""


def _kind(name):
    for typ, expr in [
        ("Hackathon", "黑客松|駭客松|hackathon"),
        ("Expo", "展览|展会|展覽|博览|expo|exhibition"),
        ("Conference", "年会|大会|论坛|峰会|会议|conference|summit|forum"),
        ("Workshop", "实战|实操|課程|课程|培训|训练营|工作坊|研习|workshop|boot ?camp"),
        ("Talk", "讲座|分享会|讲堂|talk|seminar"),
    ]:
        if re.search(expr, name, re.I):
            return typ
    return "Meetup"


def _ical_date(key, value):
    """Dates in these public feeds are UTC timestamps or all-day dates."""
    if re.fullmatch(r"\d{8}", value):
        d = datetime.strptime(value, "%Y%m%d").date()
        if key == "DTEND":  # iCalendar dates use an exclusive end date.
            d -= timedelta(days=1)
        return d.isoformat()
    return datetime.strptime(value, "%Y%m%dT%H%M%SZ").replace(
        tzinfo=timezone.utc).astimezone(LOCAL).isoformat()


def _calendar(raw):
    content = re.sub(r"\r?\n[ \t]", "", raw)
    if not content.lstrip("\ufeff").startswith("BEGIN:VCALENDAR") or not content.strip().endswith("END:VCALENDAR"):
        raise ValueError("Expected a complete public iCalendar feed")
    for part in content.split("BEGIN:VEVENT")[1:]:
        block, end, _ = part.partition("END:VEVENT")
        if not end:
            raise ValueError("Incomplete calendar event")
        item = {}
        for line in block.splitlines():
            field, sep, val = line.partition(":")
            if sep:
                key = field.split(";")[0]
                item[key] = re.sub(r"\\([nN,;\\])", lambda m: " " if m[1].lower() == "n" else m[1], val).strip()
        yield item


def _tickets(html, landing):
    result = {}
    for card in BeautifulSoup(html, "html.parser").select("article.ticket"):
        link = card.find_parent("a", href=True)
        if not link:
            continue
        data = dict(host=_text(card.select_one(".ticket-org")))
        fee = _text(card.select_one(".ticket-fee"))
        if fee in ("免费", "免費"):
            data["fee"] = "Free"
        elif re.fullmatch(r"(?:HK\$|¥|￥)[\d.,–/\-]+", fee):
            data["fee"] = fee
        image = card.select_one("img.cover-fg[src]")
        page = urljoin(landing, link["href"])
        if image:
            cover = urljoin(landing, image["src"])
            if re.fullmatch(r"https://aieventnow\.com/covers/[a-f0-9]+\.(?:jpg|webp)", cover):
                data.update(cover=cover, coverSource=page)
        result[page] = data
    return result


def _booking(fetch, url):
    # Read only the validated AIEventNow page. Never request third-party
    # booking URLs. An ambiguous destination stays on the directory page.
    try:
        page = BeautifulSoup(fetch(url), "html.parser", parse_only=SoupStrainer("a"))
        links = {a["href"] for a in page.select("a[href]")
                 if re.fullmatch(r"https://www\.huodongxing\.com/event/[0-9]{8,18}", a["href"])}
        if len(links) == 1:
            return links.pop()
    except (OSError, ValueError):
        pass
    return url


def eventnow(fetch, today, *, city, slug, label):
    landing = AI_NOW + slug + "/"
    events = list(_calendar(fetch(landing + "events.ics")))
    try:
        extras = _tickets(fetch(landing), landing)
    except (OSError, ValueError):
        extras = {}  # Calendar times and venues remain usable without cover art.
    rows = []
    for e in events:
        link = e.get("URL", "")
        ident = re.fullmatch(r"https://aieventnow\.com/e/([a-f0-9]+)/", link)
        venue, name = e.get("LOCATION", ""), e.get("SUMMARY", "")
        desc = e.get("DESCRIPTION", "").replace(link, "").strip()
        if not ident or not name or not venue.startswith(label) or venue == label or e.get("STATUS") == "CANCELLED":
            continue
        if SKIP.search(name + " " + desc) or re.search("线上|線上|待定|未公布|直播|Zoom", venue, re.I):
            continue
        # The city calendars also carry general entrepreneurship pitches.
        if not AI.search(normalize("NFKC", name)) and not re.search(
                r"机器人|機器人|具身智能|大模型|机器学习|人工智能(?:应用|档案|研究)|深度学习", desc):
            continue
        try:
            start = _ical_date("DTSTART", e["DTSTART"])
            end = _ical_date("DTEND", e["DTEND"]) if e.get("DTEND") else None
        except (KeyError, ValueError):
            continue
        if start[:10] < today.isoformat() or (end and end < start):
            continue
        title, summary, target = NOTES.get(ident[1], (ENGLISH.get(ident[1], name), "", ""))
        rows.append(dict(city=city, title=title, titleZh=name, start=start, end=end,
                         venue=venue, type=_kind(name), agenda=desc, summary=summary,
                         url=target or registration_url("aen-" + ident[1]) or link, sourceUrl=link, ref="aen-" + ident[1],
                         **extras.get(link, {})))
    # Match cross-posts by their actual ticket link, even when one title
    # is translated. Limit both the request count and parallel connections.
    pending = [r for r in rows if r["url"] == r["sourceUrl"]]
    pending.sort(key=lambda r: r["start"])
    with ThreadPoolExecutor(max_workers=3) as pool:
        for row, task in [(r, pool.submit(_booking, fetch, r["url"])) for r in pending[:36]]:
            row["url"] = task.result()
    return rows


def lianpu(fetch, today):
    cards = BeautifulSoup(fetch(LIANPU), "html.parser").select("article")
    if not cards or not any(a.select_one("h3 a[href]") and a.select_one("time[datetime]") for a in cards):
        raise ValueError("Missing Lianpu listings")
    rows = []
    for card in cards:
        a = card.select_one("h3 a[href]")
        times = card.select("time[datetime]")
        if not a or not times or not re.fullmatch("/event/[a-zA-Z0-9_-]+", a["href"]):
            continue
        name = _text(a)
        venue = next((_text(p) for p in card.select("p") if _text(p).startswith("深圳 /")), "")
        if not name or not venue or SKIP.search(_text(card)) or re.search("线上|线上直播|Zoom", venue, re.I):
            continue
        try:
            dt = [datetime.fromisoformat(t["datetime"]) for t in times[:2]]
            if any(t.tzinfo is None for t in dt):
                continue
            dt = [t.astimezone(LOCAL) for t in dt]
        except ValueError:
            continue
        if dt[0].date() < today:
            continue
        if len(dt) == 2 and dt[0].strftime("%H:%M") == "00:00" and dt[1].strftime("%H:%M") == "23:59":
            dt = [t.date() for t in dt]
            if dt[0] == today:
                continue  # A placeholder time may mask a session that already ended.
        page = urljoin(LIANPU, a["href"])
        row = dict(city="sz", title=name, titleZh=name, type=_kind(name), url=page, sourceUrl=page,
                   start=dt[0].isoformat(), end=dt[1].isoformat() if len(dt) == 2 else None,
                   venue=venue.partition("/")[2].strip(), host=_text(card.select_one("a[href^='/org/']")),
                   agenda=_text(card.select_one("h3 + p")))
        img = card.select_one("img[src]")
        if img and re.fullmatch(r"https://assets\.qundaosys\.com/uploads/web-event-cover/[\w./-]+\.(?:webp|jpg|png)", img["src"]):
            row.update(cover=img["src"], coverSource=page)
        rows.append(row)
    return rows


def _schema(html):
    nodes = []
    for script in BeautifulSoup(html, "html.parser").select("script[type='application/ld+json']"):
        data = json.loads(script.string or "null")
        nodes.extend(data if isinstance(data, list) else [data])
    return [node for node in nodes if isinstance(node, dict)]


def szmeetups(fetch, today):
    items = [n["mainEntity"] for n in _schema(fetch(MEETUPS)) if n.get("@type") == "CollectionPage"
             and isinstance(n.get("mainEntity"), dict) and "itemListElement" in n["mainEntity"]]
    if not items:
        raise ValueError("Missing SZMeetups calendar")
    urls = [x["url"] for x in items[0]["itemListElement"] if AI.search(x.get("name", ""))
            and re.fullmatch(r"https://szmeetups\.com/events/[\w-]+", x.get("url", ""))]
    rows = []
    for url in dict.fromkeys(urls[:12]):
        for e in _schema(fetch(url)):
            if not e.get("@type", "").endswith("Event") or not e.get("startDate") or not e.get("name"):
                continue
            if not e.get("eventStatus", "").endswith("/EventScheduled") or not e.get("eventAttendanceMode", "").endswith("/OfflineEventAttendanceMode"):
                continue
            location = e.get("location", {})
            if location.get("address", {}).get("addressLocality") not in ("Shenzhen", "深圳") or not location.get("name"):
                continue
            rows.append(dict(city="sz", title=e["name"], type=_kind(e["name"]), url=url,
                             start=e["startDate"], end=e.get("endDate"), venue=location["name"],
                             host=e.get("organizer", {}).get("name"), agenda=e.get("description"),
                             languages=e.get("inLanguage")))
    return rows


SOURCES = {
    "aen-sz": ("AIEventNow · Shenzhen", AI_NOW + "shenzhen/", partial(eventnow, city="sz", slug="shenzhen", label="深圳")),
    "aen-hk": ("AIEventNow · Hong Kong", AI_NOW + "hongkong/", partial(eventnow, city="hk", slug="hongkong", label="香港")),
    "lianpu": ("Lianpu · Shenzhen AI", LIANPU, lianpu),
    "szmeetups": ("SZMeetups · Tech & Startups", MEETUPS, szmeetups),
}
