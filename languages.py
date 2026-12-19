"""Normalize event languages. Translated listing text and city are not evidence."""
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
    "yue": ("yue", "cantonese", "粤语", "粵語", "广东话", "廣東話"),
}
CODES = {name: code for code, labels in ALIASES.items() for name in labels}
# Free text needs an explicit language label or a statement about the session.
# In particular, "Chinese University", translated titles, and workshop subjects
# such as "English language models" convey nothing about the spoken language.
NAME = (r"(?:English|Mandarin|Cantonese|Putonghua|Chinese)(?![a-z]|\s+University)"
        r"|中英双语|中英雙語|中英文|英语|英語|英文|中文|汉语|漢語|普通话|普通話|国语|國語|粤语|粵語|广东话|廣東話")
SEP = r"\s*(?:,|，|、|/|&|\+|\band\b|和|及|与|與)\s*"
DECLARATION = re.compile(
    rf"(?:\blanguages?\s*[:：]|\b(?:held|delivered|conducted|presented) in\b|"
    rf"\b(?:event|workshop|talk|session|seminar|conference) (?:is|will be) in\b|"
    rf"语[言种]\s*[:：]|語[言種]\s*[:：])\s*((?:{NAME})(?:{SEP}(?:{NAME}))*)"
    rf"|(?:以|用)?((?:{NAME})(?:{SEP}(?:{NAME}))*)\s*(?:进行|進行|主讲|主講|授课|授課|讲授|講授)",
    re.I,
)
VARIETY = re.compile(
    r"(?:Chinese|中文)\s*[(（]\s*(Mandarin|Putonghua|Cantonese|普通话|普通話|粤语|粵語|广东话|廣東話)\s*[)）]", re.I)
INTERPRETATION = re.compile(
    r"\b(?:with|provides?|offers?|includes?)\s+(?:live\s+|simultaneous\s+)*"
    r"(English|Chinese)\s+(?:simultaneous\s+)?interpretation\b|(?:提供|配有)(英语|英語|英文|中文)(?:同传|同傳|同声传译|即時傳譯)", re.I)


def codes(value):
    if isinstance(value, (list, tuple)):
        return [code for entry in value if isinstance(entry, str) for code in codes(entry)]
    if not isinstance(value, str):
        return []
    value = VARIETY.sub(r"\1", value)
    result = []
    for entry in re.split(SEP, value.strip().lower()):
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
    if not found:
        for match in DECLARATION.finditer(content):
            found.extend(codes(match.group(1) or match.group(2)))
    if not found:
        return {}
    spoken = list(dict.fromkeys(found))
    if "zh" in spoken and ("cmn" in spoken or "yue" in spoken):
        spoken.remove("zh")
    details = {"languages": spoken}
    # A live interpreter makes the event accessible in the second language.
    # Subtitles, slides, or help from staff do not establish this.
    note = item.get("languageNote")
    if note in ("en-interpretation", "zh-interpretation") and "en" in spoken and len(spoken) > 1:
        details["languageNote"] = note
    elif match := INTERPRETATION.search(content):
        target = CODES[(match.group(1) or match.group(2)).lower()]
        if (target == "en" and "en" not in spoken) or (target == "zh" and spoken == ["en"]):
            spoken.append(target)
            details["languageNote"] = target + "-interpretation"
    return details
