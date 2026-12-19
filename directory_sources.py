"""Bilingual catalogue searches and public local event calendars."""
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime
import json
import re
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup, SoupStrainer
from academic import AI, HKT, _text

ASTRI = "https://www.astri.org/en/news/events"
EVENTBRITE = "https://www.eventbrite.hk/d/hong-kong-sar--hong-kong/"
SEARCHES = ("artificial-intelligence", "machine-learning", "ai-workshop", "robotics", "generative-ai", "deep-learning")
OTHER = re.compile(r"\b(?:ChatGPT|GPT-?\d|LLMs?|Agentic AI|AIGC|robotic|GenAI|AI4Science|NVIDIA CUDA)\b|"
                   r"人工智[能慧]|[机機]器人|機器學習|机器学习|生成式|大模型|智能[体體]|深度學習|深度学习", re.I)
EXCLUDE = re.compile(r"\b(?:online only|moved to online|online event|zoom|virtual only|webinar|cancelled|postponed|call for papers|"
                     r"submission deadline|application deadline|Guangzhou|Macau|Singapore)\b|已取消|已延期|线上活动|線上活動", re.I)


def relevant(title):
    return (AI.search(title) or OTHER.search(title)) and not EXCLUDE.search(title)


def astri(fetch, today):
    page = BeautifulSoup(fetch(ASTRI), 'html.parser')
    cards = page.select('a.event_card[data-date-from][href]')
    if not cards:
        raise ValueError("Missing ASTRI calendar")
    rows = []
    for card in cards:
        title = _text(card.find("h2")).rstrip(" >")
        venue = _text(card.select_one(".press_release_listing_btn_text")).removeprefix("Venue:").strip()
        url = urljoin(ASTRI,card["href"])
        try:
            start = date.fromisoformat(card['data-date-from'])
            end = date.fromisoformat(card.get('data-date-to') or card['data-date-from'])
        except ValueError:
            continue
        if start < today or not relevant(title) or not url.startswith("https://"):
            continue
        if (EXCLUDE.search(venue) or not re.search(
                r'Hong Kong|Kowloon|Cyberport|HKUST|HKCEC|HKPC|Science Park|HKU|CUHK|PolyU|Saint Francis University|香港', venue, re.I)):
            continue
        rows.append(dict(title=title, venue=venue, start=start.isoformat(), end=end.isoformat(), city="hk",
                         url=url, sourceUrl=ASTRI, type="Conference" if "Conference" in title else "Talk"))
    return rows


def _structured(html):
    soup = BeautifulSoup(html, "html.parser", parse_only=SoupStrainer('script',type='application/ld+json'))
    for tag in soup.find_all('script'):
        try:
            raw = json.loads(tag.string or '')
        except ValueError:
            continue
        for obj in raw if isinstance(raw,list) else [raw]:
            if isinstance(obj,dict):
                yield obj


def _hk_record(item, today):
    title = str(item.get("name") or "").strip()
    url = item.get("url") or ""
    start = str(item.get("startDate") or "")
    if (not relevant(title) or not re.fullmatch(r"https://www\.eventbrite\.(?:hk|com)/e/[\w%-]+-([0-9]+)/?", url)
            or not start or start[:10]<today.isoformat() or not str(item.get('eventAttendanceMode')).endswith('/OfflineEventAttendanceMode')
            or str(item.get("eventStatus","")).endswith(("Cancelled","Postponed"))):
        return
    location = item.get('location') or {}
    if not isinstance(location,dict):
        return
    address = location.get('address') or {}
    place = location.get("name") or ""
    if not isinstance(address, dict) or address.get('addressCountry') not in ('HK','Hong Kong'):
        return
    if not place or EXCLUDE.search(place) or re.search(r'^online\b|^virtual\b|^TBC$|^TBA$|Shenzhen',place,re.I):
        return
    if place.lower() in ('hong kong','香港') and address.get('streetAddress'):
        place = address["streetAddress"]
    if place.lower() in ('hong kong','香港'):
        return
    kind = next((k for k in ("Workshop","Conference","Hackathon","Expo") if k.lower() in title.lower()),'Meetup')
    row = dict(title=title,venue=place,city="hk",type=kind,url=url,agenda=item.get('description'),
               start=start,end=item.get('endDate'))
    cover = item.get('image')
    if isinstance(cover,str) and cover.startswith('https://img.evbuc.com/'):
        row.update(cover=cover,coverSource=url)
    return row


def eventbrite(fetch, today):
    results, usable = {}, 0
    with ThreadPoolExecutor(max_workers=2) as pool:
        searches = [pool.submit(fetch, EVENTBRITE+q+'/') for q in SEARCHES]
        for response in searches:
            try:
                for listing in _structured(response.result()):
                    if listing.get('@type') != 'ItemList':
                        continue
                    usable += 1
                    for slot in listing.get("itemListElement",[]):
                        item=slot.get("item",{}) if isinstance(slot,dict) else {}
                        if isinstance(item,dict) and (row:=_hk_record(item,today)):
                            results[row['url']]=row
            except (OSError, ValueError, TypeError):
                continue
        if not usable:
            raise ValueError('Eventbrite result pages unavailable')
        # The listing index often has date-only stamps. Use the organiser's
        # detail page for exact clocks when it confirms the same local day.
        for url, task in [(url, pool.submit(fetch,url)) for url in list(results)[:14]]:
            row=results[url]
            try:
                for obj in _structured(task.result()):
                    if not str(obj.get('@type')).endswith('Event'):
                        continue
                    if str(obj.get("eventStatus","")).endswith(("Cancelled","Postponed","Rescheduled")):
                        results.pop(url,None)
                        break
                    if not obj.get("startDate") or not obj.get("endDate"):
                        continue
                    start, end = (datetime.fromisoformat(obj[key]) for key in ("startDate","endDate"))
                    if start.tzinfo and end.tzinfo and start.astimezone(HKT).date().isoformat()==row['start'][:10] and start<end:
                        row.update(start=start.isoformat(),end=end.isoformat())
            except (OSError, TypeError, ValueError):
                continue
    return list(results.values())


SOURCES = {
    "astri": ("Hong Kong ASTRI", ASTRI, astri),
    "eventbrite-hk": ("Eventbrite · Hong Kong", EVENTBRITE + SEARCHES[0] + '/', eventbrite),
}
