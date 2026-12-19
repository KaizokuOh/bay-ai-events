"""Fetch public listings, validate and merge, then atomically replace events.json."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from hashlib import sha256
import json
import logging
from pathlib import Path
import re
import time
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from academic import AI, HKT, hkstp, hkust

ROOT = Path(__file__).resolve().parent
FILE = ROOT / "events.json"
YAT = "https://yatslist.com/events/city/"
SA = "https://shenzhenassistant.com/events.json"
GM = "https://gmasia.ai/feeds/events/hong-kong.json"
EXTRA = re.compile(r"(?<![a-z])(?:ai|agi|aigc|llms?|gpt|aizq|openai|aiops|ai4science|genai|aict|claude|copilot|deepseek|agents?)(?![a-z])|人工智[能慧]|机器学习|機器學習|具身智能|智能体|智能體|神经网络|神經網絡|大模型|生成式|机器人|機器人|embodied intelligence|vibe coding|generative engine optimization", re.I)
SKIP = re.compile(r"cancelled|canceled|postponed|已取消|已延期|online event|online only|virtual only|线上活动|線上活動|线上初赛|云南大理|^zoom\b", re.I)
TYPES = [
    ("Hackathon", r"hackathon|hacksprint|黑客松|駭客松"),
    ("Conference", r"conference|summit|congress|forum|峰会|峰會|大会|大會|论坛|論壇|研討會"),
    ("Workshop", r"workshop|boot\s?camp|training|hands.on|masterclass|course|training|workbench|learn to|实战|实操|實作|工作坊|训练营|培訓|培训|实训|研习"),
    ("Expo", r"expo\b|fair\b|exhibition|展览|博览|展會|博覽"),
    ("Talk", r"talk\b|lecture|seminar|webinar|分享|講座|讲座|报告"),
    ("Meetup", r"meetup|salon|coffee|co.creation|exchange|networking|party|沙龙|沙龍|交流|聚会|聚會"),
]
# English display copy for listings with long promotional titles or venue notes.
# Original names and venue strings remain searchable in Chinese.
NOTES = {
    "drmudu": ("Song of Life: An Interactive AI Concert", "Performance", "A live performance combining music with interactive AI at Tian’an Cloud Park."),
    "45w87n": ("AI Search & Brand Visibility", "Talk", "A closed-door discussion on how AI search engines select sources. Intended for brand and marketing teams."),
    "4xpjt7": ("WorkBuddy: AI Comic Creation Workshop", "Workshop", "Create a character and storyboard a scene with generative AI. Bring your laptop and set up your image and video tools in advance. Limited to 20 participants."),
    "cqz78z": ["robotics", "applied", "chips"],  # AMD GPU architecture and ROCm lab track
    "3mvk09": ("AIRS 2026: AI & Robotics Conference", "Conference", "Academic and industry speakers discuss artificial intelligence and robotics at CUHK-Shenzhen. Admission is subject to approval."),
    "cjb5qw": ("AI Hardware Co-creation Salon", "Meetup", "Experiment with AI hardware in small groups, try out example projects and show what you build."),
    "d5v0ih": ("Feishu FDE Community Meetup", "Meetup", "An afternoon on AI workflows, hands-on accounts and FDE certification. Admission is subject to review."),
    "bvglgj": ("Rethinking UX Design in the AI Era", "Workshop", "X Camp Shenzhen explores how AI changes the workflow of user experience designers."),
    "deqe0s": ("Hong Kong International AI Media Conference", "Conference", "A conference on AI dubbing, filmmaking and copyright. Check the organizer’s programme for session times."),
    "6htteh": ("AIGC Video Production Christmas Gala", "Meetup", "A Cantonese gathering for AI video creators in Tsim Sha Tsui."),
    "r0ptmf": ("China Robot Industry Conference", "Conference", "An industry conference on putting embodied intelligence to work in practical settings."),
    "dy9a5i": ("Sci-Tech China: AI & Robotics Roadshow", "Meetup", "Finalists pitch robotics and AI projects to industry mentors and investors."),
    "cg4mhl": ("GAIC 2026: Global AI Conference", "Conference", "Talks and panels cover AI agents, intelligent wearables and embodied AI. Some sessions have separate tickets."),
    "8rgnv4": ("Future Z: AI in Action", "Workshop", "Two days for early-stage AI teams. A separate application and interview may be required."),
    "7j9mf4": ("T-Spark Youth AI Hackathon", "Hackathon", "Youth teams build open-source AI agents during this multi-day hackathon."),
    "8axfh7": ("Teach Each Other AI: Learn to Code", "Meetup", "Bring a laptop and your current project. The group welcomes beginners and experienced developers."),
    "217u9r": ("Global NEXT 2027: AI & Hardware Summit", "Conference", "A two-day gathering for AI builders with product demonstrations and hands-on clinics."),
    "c8hbhk": ("AI Agent Industry Acceleration Forum", "Conference", "Developers share deployment practices, coding tools and approaches to multi-agent systems."),
}


def fetch(url):
    for attempt in range(3):
        try:
            req = Request(url, headers={"User-Agent": "Bayline/1.0 (local events directory; daily refresh)"})
            with urlopen(req, timeout=18) as r:
                raw = r.read(12_000_001)
                if len(raw) > 12_000_000:
                    raise ValueError("Unexpectedly large feed")
                return raw.decode("utf-8-sig")
        except OSError:
            if attempt == 2:
                raise
            time.sleep(2**attempt)


def text(s):
    return " ".join(str(s or "").split())


def link(s):
    try:
        if not isinstance(s, str) or re.search(r"[\x00-\x20\x7f]", s):
            return ""
        p = urlsplit(s)
        _ = p.port
        if p.scheme in ("https", "http") and p.hostname and p.username is None and not re.search(r"[\s\\]|xsec_token=|access_token=", s, re.I):
            return s
    except ValueError:
        pass
    return ""


def entries(url):
    items = json.loads(fetch(url))["events"]
    if not isinstance(items, list):
        raise ValueError("Unexpected listing format")
    return [i for i in items if isinstance(i, dict)]


def match(s):
    return AI.search(s) or EXTRA.search(s)


def classify(s):
    return next((name for name, pattern in TYPES if re.search(pattern, s, re.I)), "Meetup")


# Bump this when topic rules change so an outage cannot revive old labels.
TOPIC_VERSION = 2
TOPIC_PATTERNS = {
    "research": re.compile(
        r"\b(?:ai research|ml research|research seminar|research workshop|research papers?|"
        r"academic (?:talks?|workshop|and industry)|interpretability|machine learning theory|"
        r"artificial intelligence research|world models?|foundation models?|deep learning|"
        r"reinforcement learning|neural networks?|research symposium|generative model(?:l?ing|s)?|"
        r"llm training|model evaluation|learning theory|scientific machine learning|operations research|"
        r"artificial general intelligence|ai4science|computer vision research)\b|"
        r"学术|學術|科研|前沿研究|模型评测|模型評測|世界模型|强化学习|強化學習|深度学习|深度學習|神经网络|神經網絡|人工智[能慧]研究|机器学习理论|機器學習理論", re.I),
    "robotics": re.compile(
        r"\b(?:robot(?:s|ics|ic|icists?)?|embodied (?:ai|intelligence|agents?)|humanoids?|"
        r"autonomous driving|autonomous vehicles?|physical ai|robot arm|drones?)\b|"
        r"机器人|機器人|机械臂|機械臂|具身智能|具身智慧|自动驾驶|自動駕駛|无人机|無人機", re.I),
    "applied": re.compile(
        r"\b(?:applied ai|ai applications?|applications? of ai|hands[ -]on|hackathons?|on[ -]device ai|embedded machine learning|"
        r"deploy(?:ment|ing)|implementation|in practice|production deployment|operational ai|"
        r"healthcare|finance|marketing|manufacturing|supply chain|consumer products?|"
        r"wearables?|industry (?:applications?|sessions?)|startups?|business|coding|"
        r"ai agents?|automation|ai tools?|ai hardware|digital transformation|commercialization)\b|"
        r"应用|應用|实战|實戰|实践|實踐|落地|實作|创业|創業|电商|電商|产业化|產業化|商业化|商業化", re.I),
    # In a headline these terms indicate a primary theme. In prose they can
    # just be a tool, an exhibitor or a single pitch in a longer programme.
    "chips": re.compile(
        r"\b(?:microchips?|chip(?:set|let)?s?|semiconductors?|gpus?|npus?|tpus?|asics?|"
        r"ai accelerators?|microcontrollers?|integrated circuits?|silicon photonics|"
        r"data[ -]?cent(?:er|re)s?|server farms?|processor architecture)\b|"
        r"芯片|晶片|晶圆|晶圓|半导体|半導體|集成电路|積體電路|数据中心|數據中心|資料中心|"
        r"算力中心|智算中心|处理器架构|處理器架構", re.I),
}

# Descriptions need a specific technical topic or a dedicated session.
CHIP_PROGRAMME = re.compile(
    r"\b(?:chip(?:let)?|semiconductor|processor|asic|gpu|npu|tpu|accelerator|integrated circuit)[ -]"
    r"(?:design|architecture|fabrication|packaging|manufacturing|lithography|verification|programming|clusters?)\b|"
    r"\bdata[ -]?cent(?:er|re)(?:s? (?:cooling|power|infrastructure|operations|networking|construction|design|efficiency)|"
    r" liquid cooling)\b|"
    r"\b(?:track|workshop|session|tutorial|focus(?:es|ed)?) (?:on|dedicated to) (?:ai |the )?"
    r"(?:chips?|semiconductors?|data[ -]?cent(?:er|re)s?|gpus?|asics?)\b|"
    r"(?:芯片|晶片|半导体|半導體|处理器|處理器|GPU|NPU|ASIC)(?:设计|設計|架构|架構|制造|製造|封装|封裝|集群|叢集)|"
    r"(?:数据中心|數據中心|資料中心|智算中心)(?:液冷|散热|散熱|建设|建設|供电|供電|运维|運維)|"
    r"(?:聚焦|专场|專場|专题|專題)(?:AI|人工智能)?(?:芯片|晶片|半导体|半導體|数据中心|數據中心|資料中心)", re.I)

# For listings where the headline alone misses the programme's focus.
REVIEWED = {
    "cqz78z": ["robotics", "applied", "chips"],  # AMD GPU architecture and ROCm lab track
    "3mvk09": ["research", "robotics"],
    "29rr74": ["research"],
    "cg4mhl": ["robotics", "applied"],
    "99nmyy": ["research", "robotics"],
    "1whaq6": ["robotics", "applied"],
    "r0ptmf": ["robotics", "applied"],
    "7ei1xj": ["robotics", "applied"],
}


def topics_for(item, feed):
    if item.get("ref") in REVIEWED:
        return REVIEWED[item["ref"]]
    if item.get("topics") and isinstance(item["topics"], list):
        cached = [key for key in TOPIC_PATTERNS if key in item["topics"]]
        if cached:
            return cached
    names = " ".join(text(item.get(k)) for k in ("title", "titleZh"))
    description = " ".join(text(item.get(k)) for k in ("summary", "agenda")).strip()
    content = names + " " + description
    matched = {key for key, pattern in TOPIC_PATTERNS.items()
               if key != "chips" and pattern.search(content)}
    # Some feeds supply just a short subject list instead of prose.
    chip = TOPIC_PATTERNS["chips"]
    subjects = re.split(r"\s*(?:与|與|和|及|&|\band\b)\s*", description, flags=re.I)
    brief = len(description) <= 45 and len(subjects) <= 2 and not re.search(r"[,，。;；:：、.]", description)
    if chip.search(names) or CHIP_PROGRAMME.search(description) or (brief and any(chip.fullmatch(s) for s in subjects)):
        matched.add("chips")
    if feed == "hkust" or re.search(r"AI research|optimization, statistics|language production|大模型研究", names, re.I):
        matched.add("research")
    if feed == "hkstp":
        matched.add("applied")
    return [k for k in TOPIC_PATTERNS if k in matched] or ["applied"]


def price(s):
    if s in ("免费", "免費", "Free", "免费（审核入场）"):
        return "Free"
    if s.startswith(("免费", "免費")) and not re.search(r"订金|定金|押金|付费|¥|￥", s):
        return "Free"
    if s.startswith(("免费", "免費")):
        return "See options"
    m = re.match(r"(?:HK\$|¥|￥|US\$|\$)[0-9.,–—$¥￥\-HK]+", s)
    if m and "起" in s:
        return "From " + m[0]
    return m[0] if m else ""


def yats(city):
    rows = []
    items = entries(YAT + city + ".json")
    if not items:
        raise ValueError("Empty city feed")
    for a in items:
        title = text(a.get("title_en") or a.get("title"))
        zh = text(a.get("title_tw") if city == "hk" else a.get("title")) or text(a.get("title"))
        venue = text(a.get("venue_en") or a.get("venue"))
        raw = f"{title} {zh}"
        if a.get("city_id") != city or not a.get("start") or not match(raw):
            continue
        if "线下" not in (a.get("format") or "") or SKIP.search(raw + " " + venue + " " + text(a.get("venue"))):
            continue
        if not venue or not link(a.get("link")) or urlsplit(a["link"]).hostname != "yatslist.com":
            continue
        if a.get("id") in ("5cemtb", "4xygdx", "9bikya", "9fd6i0", "7ya42d"):  # Reviewed duplicates and unrelated listings
            continue
        key = text(a.get("id"))
        title, kind, desc = NOTES.get(key, (title, classify(raw), ""))
        start, end = a["start"], a.get("end")
        if "T00:00:" in start and (not end or "T23:59:" in end or "T00:00:" in end):
            start, end = start[:10], end[:10] if end else None
        if key == "drmudu":
            venue = "Xingyao Theatre, Tian’an Cloud Park"
        if key == "45w87n":
            venue = "Tianxia International Center, Tower A, Room 1809, Nanshan"
        if key == "4xpjt7":
            venue = "Address after registration"
        if key == "3mvk09":
            venue = "CUHK-Shenzhen, 2001 Longxiang Avenue"
        if key == "6htteh":
            venue = "Longbridge Café, Tsim Sha Tsui"
        if key == "deqe0s":
            venue = "Gateway Tower 5, Tsim Sha Tsui"
            end = "2026-12-20T17:30:00+08:00"
        rows.append(dict(title=title, titleZh=zh, venue=venue, venueZh=text(a.get("venue")), host=text(a.get("organizer_en") or a.get("organizer")),
                         start=start, end=end, type=kind, city=city, summary=desc, fee=price(text(a.get("fee"))), feeZh=text(a.get("fee")),
                         agenda=text(a.get("summary_en") or a.get("summary")), sourceUrl=a["link"], url=link(a.get("url")), ref=key))
    return rows


def assistant():
    rows = []
    for e in entries(SA):
        title, desc = text(e.get("title")), text(e.get("description"))
        if e.get("status") != "confirmed" or not match(title + " " + desc) or SKIP.search(title):
            continue
        start, end = e["start"], e.get("end")
        times = re.search(r"(\d\d:\d\d)[–-](\d\d:\d\d) Shenzhen time", desc)
        if times and (not end or end == start):
            start, end = [f"{start}T{t}:00+08:00" for t in times.groups()]
        kind = classify(title)
        if "camp" in title.lower():
            kind = "Workshop"
        if "EMC²" in title:
            kind = "Conference"
        if "ISLE" in title or "Future Factory" in title:
            continue
        if "SIAH AI Research" in title:
            desc = "Meet other researchers to discuss interpretability, model evaluation and open problems in AI. Café details are shared after approval."
        else:
            desc = ""
        rows.append(dict(title=title, city="sz", start=start, end=end, type=kind, venue=e.get("location"), summary=desc, agenda=e.get("description"),
                         sourceUrl="https://shenzhenassistant.com/events", url=e["url"]))
    return rows


def gm():
    rows = []
    for e in entries(GM):
        if e.get("is_virtual") or e.get("category") != "ai" or e.get("city") != "Hong Kong" or e.get("publication_status") != "published" or e.get("event_status") in ("cancelled", "postponed", "canceled"):
            continue
        start, end = e.get("start_at"), e.get("end_at")
        if not start or e.get("time_to_be_announced"):
            start, end = e.get("local_start_date"), None
        fee = "Free" if e.get("is_free") else (f"{e['currency']} {e['price']}" if e.get("price") else "")
        rows.append(dict(title=e["title"], venue=e.get("venue") or e.get("location"), start=start, end=end, host=e.get("organizer"),
                         city="hk", type=classify(e["title"]), sourceUrl=e.get("referral_url") or e["url"], url=e.get("registration_url"), fee=fee))
    return rows


def local(s):
    if not s:
        return ""
    dt = datetime.fromisoformat(s)
    if len(s) == 10:
        return dt.date().isoformat()
    if dt.tzinfo is None:
        raise ValueError("Missing time zone")
    return dt.astimezone(HKT).isoformat(timespec="seconds")


def normalize(item, feed, now):
    e = {k: text(v)[:450] for k, v in item.items() if v and k in (
        "title", "titleZh", "type", "venue", "venueZh", "host", "city", "summary", "fee", "feeZh", "ref")}
    if e.get("city") not in ("sz", "hk") or not e.get("title") or not e.get("type"):
        return
    for key in ("sourceUrl", "url"):
        u = link(item.get(key))
        if u:
            e[key] = u
    if not (e.get("url") or e.get("sourceUrl")):
        return
    start, end = local(item["start"]), local(item.get("end"))
    if not start or (end and end < start):
        return
    if (end or start)[:10] < now.date().isoformat() or (len(end) > 10 and end <= now.isoformat()):
        return
    if len(start) > 10 and not end and start <= now.isoformat():
        return
    e.update(start=start, end=end or None, feed=feed, topics=topics_for(item, feed))
    identity = (e.get("ref") or e.get("url") or e.get("sourceUrl")) + "|" + start[:10]
    e["id"] = sha256(identity.encode()).hexdigest()[:14]
    return e


def signatures(e):
    day = e["city"] + e["start"][:10]
    title = e["title"].lower()
    if e.get("url"):
        parts = urlsplit(e["url"])
        path = parts.path.strip("/")
        if path:
            yield day + parts.netloc.replace("lu.ma", "luma.com") + "/" + path
    yield day + re.sub(r"[\W_]", "", title)
    for phrase in ("gaic", "global next", "amazon a", "aizq", "master microsoft copilot", "unitree edu", "tencent fde foundation", "understudio", "future z", "fastmoss", "sigmastar"):
        if phrase in title:
            yield day + phrase


def combine(rows):
    seen, out = set(), []
    for e in sorted(rows, key=lambda x: x.get("ref") != "cg4mhl"):
        tokens = set(signatures(e))
        if not tokens & seen:
            out.append(e)
            seen.update(tokens)
    return sorted(out, key=lambda x: (x["start"], x["title"]))


def refresh(now, path=FILE, providers=None):
    today = now.date()
    sources = providers or {
        "hkust": lambda: hkust(fetch, today),
        "hkstp": lambda: hkstp(fetch, today),
        "yat-sz": lambda: yats("sz"),
        "yat-hk": lambda: yats("hk"),
        "assistant": assistant,
        "gm": gm,
    }
    old = json.loads(path.read_text()) if path.exists() else {}
    rows, status = [], {}
    with ThreadPoolExecutor(max_workers=6) as pool:
        tasks = {name: pool.submit(fn) for name, fn in sources.items()}
        for name, task in tasks.items():
            try:
                result = task.result()
                valid = []
                for item in result:
                    try:
                        e = normalize(item, name, now)
                    except (KeyError, ValueError, TypeError):
                        continue
                    if e:
                        valid.append(e)
                if name.startswith("yat-") and not valid:
                    raise ValueError("No usable future city listings")
                rows.extend(valid)
                status[name] = {"checked": now.isoformat(), "ok": True}
                print(f"{name} returned {len(valid)} current listings")
            except Exception as exc:
                logging.warning("%s unavailable (%s). Keeping its last confirmed listings.", name, type(exc).__name__)
                checked = old.get("sources", {}).get(name, {}).get("checked")
                status[name] = {"checked": checked, "ok": False}
                if checked and datetime.fromisoformat(checked) >= now - timedelta(days=7):
                    for olditem in old.get("events", []):
                        if olditem.get("feed") != name:
                            continue
                        if old.get("topicVersion") != TOPIC_VERSION:
                            olditem = dict(olditem, topics=None)
                        if cached := normalize(olditem, name, now):
                            rows.append(cached)
    if not any(s["ok"] for s in status.values()):
        raise RuntimeError("All feeds failed. Retaining the existing publication.")
    for seed in json.loads((ROOT / "curated.json").read_text()):
        if e := normalize(seed, "organizer", now):
            rows.append(e)
    final = combine(rows)
    if not final or not any(e["feed"] != "organizer" for e in final):
        raise RuntimeError("No usable feed results. Retaining the existing publication.")
    if providers is None:
        try:
            import photos
            photos.enrich(final, old.get("events", []))
            print(f"{sum(bool(e.get('cover')) for e in final)} matching event covers")
        except Exception as exc:
            logging.warning("Cover lookup unavailable (%s). Topic photos will be used.", type(exc).__name__)
    record = dict(updated=now.isoformat(), topicVersion=TOPIC_VERSION, sources=status, events=final)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
    tmp.replace(path)
    print(f"Published data for {len(final)} events")
    return record


if __name__ == "__main__":
    refresh(datetime.now(HKT).replace(microsecond=0))
