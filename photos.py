"""Optional, remote event covers. Only request known public event pages.

The directory stores links, never a copy of the image. Missing or blocked
artwork is normal and must not prevent an event from being published.
"""
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPException
import json
import re
from urllib.parse import parse_qs, urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from bs4 import BeautifulSoup


# Keep the platform's own cover selector and media host together. Avoid arbitrary
# page images such as host logos, avatars, maps, and suggested events.
POSTS = {
    "www.huodongxing.com": (r"/event/\d+/?", 'meta[property="og:image"]', "wimg.huodongxing.com"),
    "party.hudongba.com": (r"/party/[a-z0-9]+\.html", 'img[src*="pc-detail-post"]', "img-user-resource-uc.hudongba.cn"),
    "aiforall.hkstp.org": (r"/[\w-]+\.html", ".detail-banner img", "aiforall.hkstp.org"),
    "a.wearesellers.com": (r"/course/it/\d+", ".course-cover img", "oss-twzg-activity.oss-cn-shenzhen.aliyuncs.com"),
    "p.eda.cn": (r"/e-\d+", ".activity-cover img", "file1.huaqiu.com"),
    "luma.com": (r"/[\w-]+", 'img[alt^="Cover Image for "]', "images.lumacdn.com"),
    "szmeetups.com": (r"/events/[\w-]+/?", 'img[class*="heroImg"]', "szmeetups.com"),
    "img.yatslist.com": (r"/poster/[\w.-]+", "", "img.yatslist.com"),
}
for domain in ("www.eventbrite.com", "www.eventbrite.hk"):
    POSTS[domain] = (r"/e/[\w%-]+/?", 'meta[property="og:image"]', "img.evbuc.com")


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def _post(url):
    if not isinstance(url, str) or not re.fullmatch(r"https://[a-z0-9.-]+/[a-zA-Z0-9%_./-]+", url):
        return None
    host, path = urlsplit(url).netloc, urlsplit(url).path
    if re.fullmatch(r"h5-party-[a-z0-9]+\.hudongba\.com", host):
        host = "party.hudongba.com"
    if host == "lu.ma":
        host = "luma.com"
    if host in POSTS and re.fullmatch(POSTS[host][0], path):
        return "https://" + host + path


def _media(url, host):
    if not isinstance(url, str) or len(url) > 1600 or not url.startswith("https://" + POSTS[host][2] + "/"):
        return None
    if re.search(r"[\x00-\x20\x7f\\]|placeholder|default[-_./]|avatar|favicon|/icons?/|/avatars?/|"
                 r"(?:token|secret|signature|credential|api_key)=|\.svg\b", url, re.I):
        return None
    if host == "luma.com" and not re.search(r"/(uploads|event-covers)/", url):
        return None
    if host == "szmeetups.com" and not urlsplit(url).path.startswith("/r2/"):
        return None
    return url


def _page(url):
    request = Request(url, headers={"User-Agent": "Bayline/1.0 (event cover discovery)", "Accept": "text/html"})
    with build_opener(_NoRedirect).open(request, timeout=6) as response:
        if response.headers.get_content_type() == "text/html":
            return BeautifulSoup(response.read(1_000_000).decode("utf-8", "replace"), "html.parser")
    raise ValueError("Expected an HTML listing")


def _find(post):
    host = urlsplit(post).netloc
    selector = POSTS[host][1]
    if not selector:
        return _media(post, host)
    page = _page(post)
    tag = page.select_one(selector)
    if not tag:
        return None
    url = urljoin(post, tag.get("content") or tag.get("src") or "")
    if urlsplit(url).path == "/_next/image":
        original = parse_qs(urlsplit(url).query).get("url", [""])[0]
        url = urljoin(post, original)
    if host == "www.huodongxing.com" and "/" + post.rstrip("/").split("/")[-1] + "/" not in url:
        return None
    return _media(url, host)


def _luma_index(page):
    """Match the calendar's cover to its exact event slug, never by keyword."""
    tag = page.select_one("script#__NEXT_DATA__")
    if not tag or not tag.string:
        return {}
    found = {}
    stack = [json.loads(tag.string)]
    while stack:
        value = stack.pop()
        if isinstance(value, list):
            stack.extend(value)
        elif isinstance(value, dict):
            if value.get("start_at") and value.get("cover_url") and value.get("url"):
                key = _post("https://luma.com/" + str(value["url"]))
                image = _media(value["cover_url"], "luma.com")
                if key and image:
                    found[key] = image
            stack.extend(value.values())
    return found


def enrich(events, old_events):
    """Set cover and coverSource on matching rows, reusing exact post matches."""
    # Reviewed event-specific Open Graph covers for these three posts.
    known = {
        "https://www.huodongxing.com/event/2889840343500": "https://wimg.huodongxing.com/logo/202612/2889840343500/996179451511012_v2.jpg@!wmlogo",
        "https://www.huodongxing.com/event/4891706696300": "https://wimg.huodongxing.com/logo/202612/4891706696300/666192408685255_v2.jpg@!wmlogo",
        "https://www.huodongxing.com/event/3892025381400": "https://wimg.huodongxing.com/logo/202612/3892025381400/206194641634440_v2.jpg@!wmlogo",
    }
    for item in old_events:
        post = _post(item.get("coverSource"))
        if post and (image := _media(item.get("cover"), urlsplit(post).netloc)):
            known[post] = image
    posts = {}
    for item in events:
        if item.get("cover"):
            continue
        post = _post(item.get("url"))
        if post:
            posts.setdefault(post, []).append(item)

    errors = (OSError, ValueError, HTTPException, RecursionError)
    if any(url.startswith("https://luma.com/") and url not in known for url in posts):
        for index in ("https://luma.com/discover/hongkong/ai", "https://luma.com/siah"):
            try:
                known.update(_luma_index(_page(index)))
            except errors:
                continue

    pending = [post for post in posts if post not in known][:100]
    with ThreadPoolExecutor(max_workers=5) as pool:
        tasks = {post: pool.submit(_find, post) for post in pending}
        for post, job in tasks.items():
            try:
                if image := job.result():
                    known[post] = image
            except errors:
                continue
    for post, rows in posts.items():
        if post in known:
            for row in rows:
                row.update(cover=known[post], coverSource=row["url"])
