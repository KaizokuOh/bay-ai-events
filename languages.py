"""Separate explicit event languages from estimates based on announcements."""
import re

# Reviewed announcements where the source feed omits the language. The event ID
# incorporates the local date, so these decisions do not carry over to a new run.
REVIEWED = {
    "663daa00e04a16": (["yue"], ""),                   # https://luma.com/f5lgk9u4
    "f4fd75c69e5b6b": (["yue"], "en-support"),         # https://luma.com/tdk8v932
    "a48a4fefe5c454": (["en"], ""),                    # https://szmeetups.com/events/teach-each-other-ai-meetup
    "2210677d1713ba": (["en"], "en-talks"),            # https://www.ais.cn/attendees/notice/IVF6NE
    "a667d4ceca2e48": (["cmn", "en"], "en-interpretation"),  # https://luma.com/zpojtwy1
    "48899df12f7399": (["yue"], ""),                   # https://www.meetup.com/hong-kong-wordpress-meetup/events/317857438/
}

ALIASES = {
    "en": ("en", "eng", "english", "英语", "英語", "英文"),
    "zh": ("zh", "zho", "chinese", "中文", "汉语", "漢語"),
    "cmn": ("cmn", "mandarin", "putonghua", "普通话", "普通話", "国语", "國語"),
    "yue": ("yue", "cantonese", "canto", "粤语", "粵語", "广东话", "廣東話", "廣府話", "广府话", "白話", "白话"),
}
CODES = {name: code for code, labels in ALIASES.items() for name in labels}
# Free text needs an explicit language label or a statement about the session.
# In particular, "Chinese University", translated titles, and workshop subjects
# such as "English language models" convey nothing about the spoken language.
NAME = (r"(?:English|Mandarin|Cantonese|Canto|Putonghua|Chinese)(?![a-z]|\s+University)"
        r"|中英双语|中英雙語|中英文|英语|英語|英文|中文|汉语|漢語|普通话|普通話|国语|國語|粤语|粵語|广东话|廣東話|廣府話|广府话|白話|白话")
SEP = r"\s*(?:,|，|、|/|&|\+|\band\b|和|及|与|與)\s*"
DECLARATION = re.compile(
    rf"(?:\b(?:languages?(?: of (?:instruction|delivery|presentation))?|medium of instruction)\s*[:：]|\b(?:held|delivered|conducted|presented|taught|run) (?:mainly |primarily )?in\b|"
    rf"\b(?:event|workshop|talk|session|seminar|conference) (?:is|will be) in\b|"
    rf"(?:语[言种]|語[言種])\s*[:：])\s*((?:{NAME})(?:{SEP}(?:{NAME}))*)"
    rf"|(?:以|用)?((?:{NAME})(?:{SEP}(?:{NAME}))*)\s*(?:进行|進行|主讲|主講|授课|授課|讲授|講授|講解|讲解|場次|场次|專場|专场)",
    re.I,
)
SESSION_TAG = re.compile(
    rf"[（(【\[]\s*({NAME})\s*(?:session|場|场)?\s*[）)】\]]"
    rf"|\b(Cantonese|Canto|Mandarin|Putonghua|English)[ -](?:session|speaking event)\b"
    rf"|(?:全程|主要使用|主要採用|主要采用)\s*({NAME})", re.I)
VARIETY = re.compile(
    r"(?:Chinese|中文)\s*[(（]\s*(Mandarin|Putonghua|Cantonese|普通话|普通話|粤语|粵語|广东话|廣東話)\s*[)）]", re.I)
INTERPRETATION = re.compile(
    r"\b(?:with|provides?|offers?|includes?)\s+(?:live\s+|simultaneous\s+)*"
    r"(English|Chinese|Mandarin|Cantonese|Putonghua)\s+(?:simultaneous\s+)?interpretation\b|"
    r"(?:提供|配有)(英语|英語|英文|中文|普通话|普通話|粤语|粵語|广东话|廣東話)(?:同传|同傳|同声传译|即時傳譯|同步口譯)", re.I)


def codes(value):
    if isinstance(value, (list, tuple)):
        return [code for entry in value if isinstance(entry, str) for code in codes(entry)]
    if not isinstance(value, str):
        return []
    value = VARIETY.sub(r"\1", value)
    result = []
    for entry in re.split(SEP, value.strip().lower()):
        entry = re.sub(r"^zh[-_](yue|cmn)\b", r"\1", entry)
        key = re.sub(r"^(en|zh|yue|cmn)(?:[-_][a-z]{2,4})+$", r"\1", entry)
        if key in CODES:
            result.append(CODES[key])
        elif key in ("中英双语", "中英雙語", "中英文"):
            result.extend(["zh", "en"])
    return result


def fields(item, event_id):
    """Return only recognized codes and reviewed qualifiers, never raw page text."""
    if event_id in REVIEWED:
        spoken, note = REVIEWED[event_id]
        return dict(languages=spoken, **({"languageNote": note} if note else {}))
    found = []
    for key in ("languages", "language", "inLanguage"):
        found.extend(codes(item.get(key)))
    content = " ".join(v for v in (item.get("agenda"), item.get("summary")) if isinstance(v, str))
    content = VARIETY.sub(r"\1", content.replace("\u200b", ""))
    if not found or found == ["zh"]:
        for match in DECLARATION.finditer(content):
            found.extend(codes(match.group(1) or match.group(2)))
        if not found or found == ["zh"]:
            title = item.get("announcementTitle") or item.get("title") or ""
            for match in SESSION_TAG.finditer(title):
                found.extend(codes(next(g for g in match.groups() if g)))
    if not found:
        return infer(item.get("announcementTitle"), item.get("announcementBody"), item.get("city"))
    spoken = list(dict.fromkeys(found))
    if "zh" in spoken and ("cmn" in spoken or "yue" in spoken):
        spoken.remove("zh")
    details = {"languages": spoken}
    if item.get("languageInferred") is True:
        details["languageInferred"] = True
    # A live interpreter makes the event accessible in the second language.
    # Subtitles, slides, or help from staff do not establish this.
    note = item.get("languageNote")
    if note == "en-support" and spoken == ["yue"]:
        details["languageNote"] = note
    elif note in {code + "-interpretation" for code in spoken} and len(spoken) > 1:
        details["languageNote"] = note
    elif match := INTERPRETATION.search(content):
        target = CODES[(match.group(1) or match.group(2)).lower()]
        if target not in spoken and not (target == "zh" and set(spoken) & {"cmn", "yue"}):
            spoken.append(target)
            details["languageNote"] = target + "-interpretation"
    return details


# Only use announcement text supplied by the adapter. Never concatenate site
# translations, navigation, venue details or our own English summaries here.
# These colloquial forms are stronger evidence together than the script or
# location. A single particle, brand or example phrase is not sufficient.
CANTO = re.compile(r"唔|冇|嘅|喺|佢|我哋|你哋|乜嘢|咩|咁|啱|邊個|點樣|點睇|而家|搞掂|睇|咗|嚟|畀|攞|搵|嗰|㗎|啲|揀|一齊")
HAN = re.compile(r"[\u3400-\u9fff]")
NON_PROSE = re.compile(r"https?://\S+|\S+@\S+\.\S+|\b[A-Z]{2,8}\b")
EN_WORD = re.compile(r"[a-zA-Z]{2,}")
EN_GRAMMAR = re.compile(r"\b(?:a|an|and|are|for|in|is|of|our|the|to|with|will|you|your)\b", re.I)
MIXED = re.compile(r"\bbilingual\b|中英|双语|雙語|同声传译|即時傳譯|\binterpretation\b|"
                   r"\blanguage\s*[:：]|(?:语言|語言)\s*[:：]|(?:英语|英文|英語)(?:场|場|专场|專場|交流|分享)", re.I)


def infer(title, body, city):
    """Estimate one likely language only when a substantial advert agrees."""
    if not title or not body:
        return {}
    text = NON_PROSE.sub(" ", title + " " + body)
    if MIXED.search(text) or re.search(r"[\u3040-\u30ff\uac00-\ud7af]", text):
        return {}
    han = len(HAN.findall(text))
    words = EN_WORD.findall(text)
    if not han and len(words) >= 18 and len(set(EN_GRAMMAR.findall(text.lower()))) >= 3:
        code = "en"
    elif (len(HAN.findall(title)) >= 4 and len(HAN.findall(body)) >= 18
          and len(words) <= max(3, han // 10) and len(EN_GRAMMAR.findall(text)) <= max(1, han // 180)
          and not re.search(r"\b(?:Cantonese|English|Mandarin)\b|粵語|粤语|廣東話|广东话", text, re.I)):
        if len(set(CANTO.findall(text))) >= 3:
            code = "yue"
        elif city == "sz" and not CANTO.search(text):
            code = "cmn"
        else:
            return {}
    else:
        return {}
    return {"languages": [code], "languageInferred": True}
