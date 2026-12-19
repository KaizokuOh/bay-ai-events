"""AI events in the public HTML of Luma city, topic and community calendars."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from functools import partial
import json
import logging
import re

from bs4 import BeautifulSoup, SoupStrainer

from academic import AI, HKT

BASE = "https://luma.com/"
# Avoid blindly taking everything tagged AI or assuming the calendar's home
# city is the actual location. SIAH, for instance, runs events worldwide.
TECH = re.compile(
    r"(?<![a-z])(?:ai|agi|aigc|genai|ai4science|llms?|gpt|claude|openai|deepseek|"
    r"mcp servers?|agentic|vibe coding|multimodal|computer vision|robotics?|embodied intelligence|"
    r"machine learning|language models?|neural networks?|generative ai)(?![a-z])|"
    r"人工智[能慧]|生成式|智能体|智能體|模型训练|大模型|機器學習|机器学习|機器人|机器人|具身智能", re.I)
CHECK_DETAIL = re.compile(
    r"\b(?:CUHK|HKU|HKUST|PolyU|CityU|university|research|tech|n8n|build sprint|"
    r"developers?|hardware|hackathons?|coding|agents|engineering)\b|大学|大學|黑客松|科技", re.I)
SKIP = re.compile(r"\b(?:cancelled|canceled|postponed|online only|virtual only|webinar)\b|已取消|已延期|純線上|纯线上", re.I)
TYPES = (
    ("Hackathon", r"hackathon|黑客松|駭客松"),
    ("Workshop", r"workshop|hands.on|training|bootcamp|build sprint|masterclass|工作坊|培训|實戰班"),
    ("Conference", r"summit|forum|conference|congress|峰会|峰會|大会|大會|論壇|论坛"),
    ("Talk", r"\b(?:seminar|lecture|talk|colloquium)\b|讲座|講座"),
    ("Expo", r"\bexpo\b|exhibition|展览|展覽"),
)
COVER = re.compile(r"https://images\.lumacdn\.com/(?:event-covers|uploads)/[\w/-]+\.(?:png|jpe?g|webp|avif)", re.I)
# Where the headline alone does not explain the AI content, retain a short
# editorial description tied to this specific dated listing.
NOTES = {
    ("nlnnfh9q", "2027-01-04"): "Practice interviews with AI tools and get feedback on your answers and CV.",
    ("pvz2evdf", "2027-01-05"): "The CUHK MBA FinTech Club hosts a discussion about AI and digital asset markets in Hong Kong.",
    ("yar8z93s", "2027-01-11"): "Robotics and hardware founders meet suppliers, visit factories and build prototypes. The programme charges separately for participation.",
    ("r3rxh4hw", "2027-01-13"): "A live demonstration of AI tools for finding and following up with potential customers.",
}


def _clean(s):
    return " ".join(s.replace("\u200b", "").split()) if isinstance(s, str) else ""


def _scripts(html):
    return BeautifulSoup(html, "html.parser", parse_only=SoupStrainer("script"))


def _listing(html):
    tag = _scripts(html).find("script", id="__NEXT_DATA__")
    if not tag or not tag.string:
        raise ValueError("Luma calendar unavailable")
    props = json.loads(tag.string)["props"]["pageProps"]
    data = props.get("initialData", {}).get("data", {})
    if data.get("has_access") is False:
        raise ValueError("Not a public calendar")
    items = props.get("initialEvents", data.get("events", data.get("upcoming", {}).get("entries")))
    if not isinstance(items, list) or (items and not any(isinstance(i, dict) and i.get("event") for i in items)):
        raise ValueError("Unrecognized Luma listing")
    return items


def _city(addr):
    country = _clean(addr.get("country_code") or addr.get("country")).lower().replace(" ", "")
    if country in ("hk", "hongkong", "香港", "香港特別行政區"):
        return "hk"
    if country and country not in ("cn", "china", "中国", "中國"):
        return None
    city = _clean(addr.get("city") or addr.get("city_state")).split(",")[0].lower().replace(" ", "")
    if city in ("shenzhen", "shenzhenshi", "深圳", "深圳市"):
        return "sz"
    if city in ("hongkong", "香港", "香港特別行政區"):
        return "hk"


def _local(stamp):
    dt = datetime.fromisoformat(stamp)
    if not dt.tzinfo:
        raise ValueError("Ambiguous event time")
    return dt.astimezone(HKT)


def _event(row, today, sz_only=False):
    e = row["event"]
    title, slug = _clean(e.get("name")), _clean(e.get("url"))
    if not title or SKIP.search(title) or not re.fullmatch(r"[A-Za-z0-9_-]{2,100}", slug):
        return
    if (e.get("location_type") != "offline" or e.get("visibility") != "public"
            or row.get("status") not in (None, "approved", "published")
            or e.get("cancelled_at") or e.get("canceled_at") or SKIP.search(_clean(e.get("status")))):
        return
    addr = e.get("geo_address_info") or {}
    city = _city(addr)
    if not city or (sz_only and city != "sz"):
        return
    start = _local(e["start_at"])
    end = _local(e["end_at"]) if e.get("end_at") else None
    if (end or start).date() < today or (end and end <= start):
        return
    # Do not expose any address from a guests-only listing.
    venue = _clean(addr.get("address") or addr.get("short_address")) if e.get("geo_address_visibility") == "public" else ""
    if re.search(r"^(online|virtual|zoom|webinar|线上|線上)\b", venue, re.I):
        return
    item = dict(title=title, start=start.isoformat(timespec="seconds"),
                end=end.isoformat(timespec="seconds") if end else None,
                url=BASE + slug, city=city, venue=venue or "Address after registration",
                type=next((kind for kind, rx in TYPES if re.search(rx, title, re.I)), "Meetup"))
    host = _clean((row.get("calendar") or {}).get("name"))
    if not host or host == "Personal":
        host = ", ".join(_clean(h.get("name")) for h in (row.get("hosts") or [])[:2] if isinstance(h, dict))
    if host:
        item["host"] = host
    if COVER.fullmatch(_clean(e.get("cover_url"))):
        item.update(cover=_clean(e["cover_url"]), coverSource=item["url"])
    ticket = row.get("ticket_info") or {}
    price = ticket.get("price") or {}
    currency = _clean(price.get("currency")).upper()
    if ticket.get("is_free") is True and not ticket.get("require_approval"):
        item["fee"] = "Free"
    elif (currency in ("HKD", "CNY", "USD") and isinstance(price.get("cents"), int)
          and 0 < price["cents"] < 10**9 and not price.get("is_flexible")):
        item["fee"] = ("From " if ticket.get("max_price") else "") + f"{currency} {price['cents']/100:g}"
    if ticket.get("require_approval"):
        item["summary"] = "The organizer reviews registrations."
    note = NOTES.get((slug, start.date().isoformat()))
    if note:
        item["summary"] = (note + " " + item.get("summary", "")).strip()
        if slug == "yar8z93s":
            # A free application on Luma does not cover the programme fee.
            item["fee"] = "See options"
    return item


def _detail(html, url):
    """Use the organizer's programme for filtering. Do not copy it into the public summary."""
    for tag in _scripts(html).find_all("script", type="application/ld+json"):
        try:
            data = json.loads(tag.string or "")
        except ValueError:
            continue
        if not isinstance(data, dict) or data.get("@type") != "Event" or data.get("url") != url:
            continue
        if (str(data.get("eventStatus")).endswith(("EventCancelled", "EventPostponed"))
                or str(data.get("eventAttendanceMode")).endswith("OnlineEventAttendanceMode")):
            return None
        return _clean(data.get("description"))[:2500]
    return ""


def _load(fetch, today, *, paths, sz_only):
    candidates = {}
    successful = 0
    with ThreadPoolExecutor(max_workers=2) as pool:
        jobs = {path: pool.submit(fetch, BASE + path) for path in paths}
        for path, job in jobs.items():
            try:
                rows = _listing(job.result())
            except Exception as exc:
                logging.warning("Luma calendar %s unavailable (%s)", path, type(exc).__name__)
                continue
            successful += 1
            for row in rows:
                try:
                    item = _event(row, today, sz_only)
                except (KeyError, AttributeError, TypeError, ValueError, OverflowError):
                    continue
                if item:
                    candidates.setdefault(item["url"], (item, path))
        if not successful:
            raise ValueError("No public Luma calendars could be read")
        # Fetch a few ambiguous titles first. A university discussion may be
        # substantially about AI despite having no AI keyword in its title.
        priority = []
        for url, (item, path) in candidates.items():
            title = item["title"]
            if not (TECH.search(title) or AI.search(title)):
                if CHECK_DETAIL.search(title) or path.endswith("/ai"):
                    priority.append((0 if CHECK_DETAIL.search(title) else 1, url))
            elif CHECK_DETAIL.search(title):
                priority.append((2, url))
        for url, job in [(url, pool.submit(fetch, url)) for _, url in sorted(priority)[:5]]:
            try:
                agenda = _detail(job.result(), url)
            except Exception as exc:
                logging.warning("Luma details unavailable for %s (%s)", url, type(exc).__name__)
                continue
            if agenda is None:
                del candidates[url]
            elif agenda:
                candidates[url][0]["agenda"] = agenda
    result = []
    for item, _ in candidates.values():
        headline, agenda = item["title"], item.get("agenda", "")
        if TECH.search(headline) or AI.search(headline) or TECH.search(agenda) or TECH.search(item.get("summary", "")):
            result.append(item)
    return sorted(result, key=lambda item: item["start"])


def _source(name, *paths, sz_only=False):
    return name, BASE + paths[0], partial(_load, paths=paths, sz_only=sz_only)


SOURCES = {
    "luma-hk": _source("Luma · Hong Kong AI and tech", "discover/hongkong/ai",
                       "discover/hongkong/tech", "hongkong"),
    "luma-sz": _source("Luma · Shenzhen builders and robotics", "siah", "junfanzhu",
                       "aaif-shenzhen", "futurefactory.szx", "the_mu", sz_only=True),
    "luma-community": _source("Luma · AI communities and startups", "startupshk",
                              "tuesday-ai-meetup", "promptinprogress", "hashsocials"),
}


def check_languages(events):
    """Look at the organizer's own announcement, including cross-listed events."""
    import languages
    import photos

    def inspect(url):
        page = photos._page(url)
        for tag in page.select('script[type="application/ld+json"]'):
            record = json.loads(tag.string or "{}")
            if (isinstance(record, dict) and record.get("@type") == "Event"
                    and record.get("url") == url):
                return {"announcementTitle": _clean(record.get("name")),
                        "announcementBody": _clean(record.get("description"))[:16000],
                        "agenda": _clean(record.get("description"))[:16000],
                        "inLanguage": record.get("inLanguage")}

    candidates = {}
    for e in events:
        if e.get("languages") and not e.get("languageInferred"):
            continue
        url = photos._post(e.get("url"))
        if url and url.startswith(BASE):
            candidates.setdefault(url, []).append(e)
    with ThreadPoolExecutor(max_workers=4) as pool:
        jobs = {url: pool.submit(inspect, url) for url in sorted(candidates)[:40]}
        for url, job in jobs.items():
            try:
                item = job.result()
                if not item:
                    continue
                for e in candidates[url]:
                    result = languages.fields(dict(item, city=e["city"]), e["id"])
                    if result:
                        e.pop("languageInferred", None)
                        e.update(result)
            except Exception as exc:
                logging.info("Skipping optional language check for %s (%s)", url, type(exc).__name__)
