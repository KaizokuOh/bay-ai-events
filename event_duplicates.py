"""High-confidence aliases for bilingual, cross-posted listings."""
import re
import unicodedata

# Equivalent registration pages confirmed in the AIEventNow listings. Use
# the same token as refresh.signatures does for a direct Huodongxing link.
_REGISTRATION = {
    "aen-245f99f727": "3889839677211", "aen-0c60c59250": "1891570882200",
    "aen-70a9b39390": "2889021302400", "aen-17dbbc4480": "5889714067900",
    "aen-d951f443df": "1887153721600", "aen-3bd0181c9a": "1890778041100",
    "aen-90f13f11e5": "7889730319111", "aen-bf646dc6e7": "1889717373200",
    "aen-3257ff8e91": "7891782186400", "aen-8e39303784": "9889554902500",
    "aen-b1a63fbf43": "7882085617000", "aen-952ea37921": "6883671671000",
    "aen-ceba7151c2": "6888865598700", "aen-e462232248": "9888855472000",
    "aen-915d924bbf": "6881238463100",
}

# These organizers use different subtitles on each ticketing platform.
# Require the same city, date and time. Avoid fuzzy matching parallel tracks.
_SERIES = ("游戏ai泛娱乐出海闭门会", "ai重写跨境法则", "tiktok短视频ai自动化工作流",
           "ai智能体引爆tiktok跨境电商")


def registration_url(ref):
    ticket = _REGISTRATION.get(ref)
    return "https://www.huodongxing.com/event/" + ticket if ticket else ""


def alias_signatures(event):
    day = event["city"] + event["start"][:10] + ":"
    booking = _REGISTRATION.get(event.get("ref"))
    if booking:
        yield day + "www.huodongxing.com/event/" + booking
    for title in (event["title"], event.get("titleZh")):
        if not title:
            continue
        key = re.sub(r"[\W_]", "", unicodedata.normalize("NFKC", title).casefold())
        # Only the umbrella conference can have different check-in times.
        # A subtitle such as "AI教育主题论坛" is a specific session.
        if re.fullmatch(r"gaic(?:20\d\d)?(?:全球人工智能大会|global(?:ai|artificialintelligence)conference)"
                        r"(?:深圳(?:站|峰会)?|shenzhen(?:stop)?)?", key):
            yield day + "main:gaic"
        if re.match(r"isle20\d\d(?:smartdisplay|internationalsmartdisplay|国际智慧显示)", key):
            yield day + "main:isle"
        if key.endswith("miis2026"):
            yield day + "main:miis2026"
        if len(event["start"]) < 16:
            continue
        slot = day + event["start"][11:16] + ":"
        # Compare both forms, with and without a trailing city label.
        plain = re.sub(r"(?:深圳站?|香港站?|shenzhen|hongkong)$", "", key)
        if len(plain) >= 10 and re.search(r"[\u4e00-\u9fff]", plain):
            yield slot + plain
        for series in _SERIES:
            if series in key:
                yield slot + series
