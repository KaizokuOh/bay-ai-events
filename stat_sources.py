"""Official SUSTech Statistics and Data Science seminar and colloquium lists."""
from datetime import datetime
from functools import partial
import re
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from academic import AI, HKT

ROOT = "https://stat-ds.sustech.edu.cn/"
TECH = re.compile(
    r"\b(?:SGD|stochastic gradient(?: descent)?|statistical learning|online learning|"
    r"kernel methods?|graph learning|representation learning|federated learning|"
    r"bandits?|deep generative|NLP|generative AI)\b|"
    r"深度学习|机器学习|神经网络|强化学习|随机梯度|统计学习|人工智能|大模型|语言模型", re.I)
SKIP = re.compile(
    r"\b(?:cancelled|canceled|postponed|TBD|TBC|TBA|online|webinar|zoom|virtual|webex)\b|"
    r"延期|取消|待定|线上|腾讯会议|直播|https?://", re.I)
TIME = re.compile(r"(\d{4}-\d\d-\d\d)\s+(\d{1,2}:\d\d)\s*[-–—]\s*(\d{1,2}:\d\d)")


def _text(el):
    return " ".join(el.stripped_strings) if el else ""


def lectures(fetch, today, *, series):
    page = ROOT + "portal/list/" + series
    cards = BeautifulSoup(fetch(page), "html.parser").select(".directionsListRow")
    rows, valid = [], 0
    for card in cards:
        link = card.select_one(".re-title a[href]")
        title = _text(link)
        if not title or not re.fullmatch(rf"/portal/page/{series}/id/\d+", link["href"]):
            continue
        when = TIME.fullmatch(_text(card.select_one(".icon-time")))
        if not when:
            continue
        try:
            start, end = [datetime.strptime(when[1] + " " + hour, "%Y-%m-%d %H:%M").replace(tzinfo=HKT)
                          for hour in when.groups()[1:]]
        except ValueError:
            continue
        valid += 1
        if start.date() < today or end <= start or not (AI.search(title) or TECH.search(title)):
            continue
        room = _text(card.select_one(".icon-address"))
        if SKIP.search(title + " " + room) or not re.search(
                r"\b(?:room|building|auditorium|hall|SUSTech)\b|南方科技大学|商学院|报告厅|会议室|教室", room, re.I):
            continue
        rows.append(dict(title=title, start=start.isoformat(), end=end.isoformat(),
                         city="sz", type="Talk", host="SUSTech Department of Statistics and Data Science",
                         venue=f"{room}, SUSTech, Nanshan", url=urljoin(ROOT, link["href"]),
                         **({"topics": ["ml"]} if TECH.search(title) and not AI.search(title) else {})))
    if not valid:
        raise ValueError("SUSTech statistics lecture list missing or unreadable")
    return rows


SOURCES = {
    "sustech-stat": ("SUSTech Statistics · Invited talks", ROOT + "portal/list/seminar",
                     partial(lectures, series="seminar")),
    "sustech-colloquium": ("SUSTech Statistics · Colloquia", ROOT + "portal/list/ssScience",
                           partial(lectures, series="ssScience")),
}
