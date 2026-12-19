"""Shenzhen research calendars. Index dates are the announced sessions, not post dates."""
from datetime import datetime
from urllib.parse import urljoin
import logging
import re

from bs4 import BeautifulSoup
from academic import AI, HKT

SAI = "https://sai.cuhk.edu.cn/en/taxonomy/term/66"
SDS = "https://sds.cuhk.edu.cn/en/taxonomy/term/298"
SLAI = "https://www.slai.edu.cn/zh-hans/taxonomy/term/184"
SUSTECH = "https://www.sustech.edu.cn/en/events.html"

EXTRA = re.compile(
    r"(?<![a-z])(?:AI|LLMs?|GPT)(?![a-z])|\b(?:robotic|physical intelligence|"
    r"embodied intelligence|multi[- ]?agent systems?|AI4Science|AI agents?|"
    r"world models?|large vision models?|natural language processing)\b|"
    r"人工智能|机器学习|深度学习|神经网络|语言模型|大模型|机器人|具身智能|强化学习|计算机视觉|智能体", re.I)
SKIP = re.compile(
    r"\b(?:cancelled|canceled|postponed|online only|virtual only|webinar|TBD|TBC|TBA)\b|"
    r"延期|取消|线上活动|待定", re.I)
VIRTUAL = re.compile(r"zoom|webex|online|livestream|virtual|腾讯会议|线上|直播|https?://", re.I)
ROBOT = re.compile(r"\b(?:robot\w*|physical intelligence|embodied intelligence|autonomous driving)\b|机器人|具身智能", re.I)
CHIPS = re.compile(r"\b(?:GPUs?|NPUs?|ASICs?|semiconductors?|chips?|data cent(?:er|re)s?)\b|芯片|数据中心", re.I)
DATE = r"(?:\d{4}-\d{2}-\d{2}\s*星期.|[A-Za-z]{3} \d{1,2}, \d{4}-[A-Za-z]+)"
RANGE = re.compile(rf"({DATE})\s+(\d{{1,2}}:\d{{2}})\s*[-–—]\s*(?:({DATE})\s+)?(\d{{1,2}}:\d{{2}})")
CAMPUS = re.compile(
    r"CUHK[-, ]+Shenzhen|Chinese University of Hong Kong, Shenzhen|Da[o ]+\s*Yuan|"
    r"Zhi\s*Xin|Teaching (?:Complex|Building|[A-Z] Building)|Conference II|"
    r"\b(?:Tx?[ABCDEF]|CxII|RB|TD|DY|ZX)\s*\d+|深圳|Shenzhen|SLAI|[AB]\d+.*教室", re.I)


def _text(tag):
    return ' '.join(tag.get_text(' ', strip=True).split()) if tag else ''


def _relevant(s):
    return AI.search(s.replace('-', ' ')) or EXTRA.search(s)


def _event(title, venue, start, end, url, host, zh='', detail=''):
    if not title or not venue or SKIP.search(title + ' ' + venue) or VIRTUAL.search(venue):
        return None
    label = title + ' ' + zh
    if not _relevant(label + ' ' + detail):
        return None
    kind = 'Talk'
    if re.search(r'Workshop|研讨会|工作坊', title, re.I):
        kind = 'Workshop'
    elif re.search(r'Conference|Forum|Symposium|论坛|大会', title, re.I):
        kind = 'Conference'
    topics = ['research']
    if ROBOT.search(label):
        topics.append('robotics')
    if CHIPS.search(label):
        topics.append('chips')
    return dict(title=title, titleZh=zh, city='sz', type=kind, url=url, host=host,
                venue=venue, start=start.isoformat(), end=end.isoformat() if end else None,
                topics=topics)


def _schedule(s):
    match = RANGE.fullmatch(s)
    if not match:
        raise ValueError('Unexpected calendar timestamp')
    d, t, d2, t2 = match.groups()

    def stamp(day, clock):
        fmt = '%Y-%m-%d' if day[0].isdigit() else '%b %d, %Y'
        day = day.split('星期')[0].strip() if day[0].isdigit() else day.partition('-')[0]
        return datetime.strptime(day + ' ' + clock, fmt + ' %H:%M').replace(tzinfo=HKT)

    start, end = stamp(d, t), stamp(d2 or d, t2)
    if end <= start:
        raise ValueError('Invalid time range')
    return start, end


def _seminar(body):
    # English and Chinese titles may be separate paragraphs or separated by a br tag.
    lines = list(body.stripped_strings)
    at = next((n for n, line in enumerate(lines) if line.strip(':： ') == 'Title'), None)
    if at is None:
        return '', ''
    names = []
    for line in lines[at+1:at+4]:
        if re.match('About|Speaker|Abstract|主讲|报告人', line, re.I):
            break
        names.append(line)
    en = next((s for s in names if not re.search(r'[\u4e00-\u9fff]', s)), '')
    zh = next((s for s in names if re.search(r'[\u4e00-\u9fff]', s)), '')
    return en or zh, zh


def _detail(fetch, key, url, title, venue):
    if key == 'cuhksds':
        return re.sub('^【[^】]+】', '', title), venue, '', ''
    page = BeautifulSoup(fetch(url), 'html.parser')
    body = page.select_one('article .field-body')
    if not body:
        raise ValueError('Missing event description')
    if SKIP.search(_text(page.select_one('.page-title'))):
        return '', '', '', ''
    if key == 'slai':
        if 'SLAI Seminar' in title:
            name, zh = _seminar(body)
            return name, venue, zh, ''
        # General workshops often state their subjects and campuses only in the body.
        desc = _text(body)
        if 'across the SLAI and CUHK-Shenzhen campuses' in desc:
            venue = 'SLAI and CUHK-Shenzhen campuses'
        return title, venue, '', desc[:1800]
    # SAI sometimes corrects a classroom in its detailed notice. Never copy Zoom credentials.
    for p in body.select('p'):
        line = _text(p)
        if m := re.match(r'^Venue\s*[:：]\s*(.+)', line, re.I):
            venue = m[1]
        if m := re.match(r'^(?:Topic|Title)\s*[:：]\s*(.+)', line, re.I):
            title = m[1]
    return title, venue, '', ''


def _university(fetch, today, key):
    host, base, _ = SOURCES[key]
    events, attempts, failures = [], 0, 0
    # Date order is descending. SAI can put a whole year of overseas conferences first.
    for page_no in range(8):
        url = base if not page_no else f'{base}?page={page_no}'
        soup = BeautifulSoup(fetch(url), 'html.parser')
        cards = soup.select('.item-body')
        if not cards:
            raise ValueError('Missing academic calendar')
        dates = []
        for card in cards:
            try:
                start, end = _schedule(_text(card.select_one('.time')))
            except ValueError:
                continue
            dates.append(end.date())
            a = card.select_one('.title a[href]')
            title, venue = _text(a), _text(card.select_one('.place'))
            if end.date() < today or not title or not re.fullmatch(r'/(?:en|zh-hans)/event/\d+', a['href']):
                continue
            if key == 'cuhksai' and 'academic' not in _text(card.select_one('.sign')).lower():
                continue
            if not CAMPUS.search(venue) or VIRTUAL.search(venue) or SKIP.search(title + ' ' + venue):
                continue
            detail_url = urljoin(base, a['href'])
            attempts += 1
            try:
                title, venue, zh, subjects = _detail(fetch, key, detail_url, title, venue)
            except (OSError, ValueError) as exc:
                logging.warning('Skipping %s (%s)', detail_url, type(exc).__name__)
                failures += 1
                continue
            if not CAMPUS.search(venue):
                continue
            if not re.search(r'Shenzhen|深圳|CUHK|SLAI', venue, re.I):
                venue += ', SLAI' if key == 'slai' else ', CUHK-Shenzhen'
            row = _event(title, venue, start, end, detail_url, host, zh, subjects)
            if row:
                events.append(row)
        if not dates:
            raise ValueError('Missing calendar dates')
        if max(dates) < today or not soup.select_one(f'a[href="?page={page_no+1}"]'):
            break
    if attempts and attempts == failures:
        raise ValueError('No readable university detail pages')
    return events


def sustech(fetch, today):
    # The English and Chinese archives share numeric event IDs but have different coverage.
    seen, events = set(), []
    for lang in ('en', 'zh'):
        base = SUSTECH.replace('/en/', f'/{lang}/')
        page = BeautifulSoup(fetch(base), 'html.parser')
        cards = page.select('.boor-list .boor')
        if not cards:
            raise ValueError('Missing SUSTech calendar')
        for card in cards:
            title = _text(card.select_one('.Boor-font'))
            venue = _text(card.select_one('.p3'))
            anchor = card.select_one('a[href]')
            link = anchor.get('href') if anchor else ''
            m = re.fullmatch(r'/(?:en|zh)/events/(\d+)\.html', link)
            if not m or m[1] in seen or not venue or not _relevant(title):
                continue
            if not re.search(r'college|hall|room|building|lecture|campus|SUSTech|Shenzhen|深圳|楼|厅|室|馆|南科大|[A-Z]\d{3,}', venue, re.I):
                continue
            if re.search(r'Guangzhou|Hong Kong|Beijing|上海|广州|北京|香港', venue, re.I):
                continue
            fmt = '%Y-%m-%d %H:%M' if lang == 'en' else '%Y年%m月%d日 %H:%M'
            try:
                start = datetime.strptime(_text(card.select_one('.p2')), fmt).replace(tzinfo=HKT)
            except ValueError:
                continue
            if start.date() < today:
                continue
            row = _event(title, venue + ', SUSTech', start, None, urljoin(base, link),
                         'SUSTech', title if lang == 'zh' else '')
            if row:
                events.append(row)
                seen.add(m[1])
    return events


SOURCES = {
    'cuhksai': ('CUHK-Shenzhen School of Artificial Intelligence', SAI,
                lambda fetch, today: _university(fetch, today, 'cuhksai')),
    'cuhksds': ('CUHK-Shenzhen School of Data Science', SDS,
                lambda fetch, today: _university(fetch, today, 'cuhksds')),
    'slai': ('Shenzhen Loop Area Institute', SLAI,
             lambda fetch, today: _university(fetch, today, 'slai')),
    'sustech': ('Southern University of Science and Technology', SUSTECH, sustech),
}
