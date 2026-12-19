"""Offline fixtures for three public Luma listing shapes and event details."""
from datetime import date
import json
import unittest
from unittest.mock import Mock

from luma_sources import BASE, SOURCES, _event, _listing, _load


TODAY = date(2027, 1, 2)


def listing(**changes):
    event = dict(name="Machine learning workshop", url="demo", location_type="offline",
                 start_at="2027-01-01T17:00:00Z", end_at="2027-01-01T19:00:00Z",
                 visibility="public", geo_address_visibility="public",
                 geo_address_info=dict(country_code="HK", address="Science Park"),
                 cover_url="https://images.lumacdn.com/uploads/ab/demo.jpg")
    event.update(changes)
    return dict(event=event, ticket_info=dict(price=dict(cents=12000, currency="hkd")))


def page(**props):
    body = json.dumps({"props": {"pageProps": props}})
    return f'<script id="__NEXT_DATA__">{body}</script>'


class LumaTests(unittest.TestCase):
    def test_calendar_shapes(self):
        rows = [listing()]
        self.assertEqual(_listing(page(initialEvents=rows)), rows)
        self.assertEqual(_listing(page(initialData={"data": {"events": rows}})), rows)
        self.assertEqual(_listing(page(initialData={"data": {"upcoming": {"entries": rows}}})), rows)
        self.assertEqual(_listing(page(initialEvents=[])), [])
        with self.assertRaises(ValueError):
            _listing("<html>Unavailable</html>")

    def test_hong_kong_time_and_cover(self):
        item = _event(listing(), TODAY)
        self.assertEqual(item["start"], "2027-01-02T01:00:00+08:00")
        self.assertEqual(item["city"], "hk")
        self.assertEqual(item["fee"], "HKD 120")
        self.assertEqual(item["coverSource"], BASE + "demo")
        self.assertEqual(item["type"], "Workshop")
        self.assertIsNone(_event(listing(), TODAY, sz_only=True))

    def test_hidden_shenzhen_address_and_untrusted_image(self):
        row = listing(geo_address_info=dict(city="Shen Zhen Shi", country_code="CN", address="Private"),
                      geo_address_visibility="guests-only", cover_url="https://example.com/cover.jpg")
        item = _event(row, TODAY, sz_only=True)
        self.assertEqual(item["city"], "sz")
        self.assertEqual(item["venue"], "Address after registration")
        self.assertNotIn("cover", item)

    def test_free_application_is_not_free_admission(self):
        row = listing(name="Build Sprint", url="yar8z93s",
                      start_at="2027-01-11T06:00:00Z", end_at="2027-01-20T06:00:00Z",
                      geo_address_info=dict(city="Shenzhen", country_code="CN"))
        row["ticket_info"] = dict(is_free=True, require_approval=True)
        self.assertEqual(_event(row, TODAY)["fee"], "See options")

    def test_irrelevant_or_nonpublic_listings(self):
        for changes in (dict(location_type="online"), dict(visibility="private"),
                        dict(name="Postponed AI seminar"), dict(url="//example.org"),
                        dict(geo_address_info=dict(city="Guangzhou", country_code="CN")),
                        dict(geo_address_info=dict(city="Shenzhen", country_code="AU")),
                        dict(end_at="2027-01-01T18:00:00Z", start_at="2026-12-31T10:00:00Z")):
            with self.subTest(changes=changes):
                today = date(2027, 1, 3) if "end_at" in changes else TODAY
                self.assertIsNone(_event(listing(**changes), today))

    def test_community_programme_and_partial_failure(self):
        index = page(initialEvents=[listing(name="CUHK Digital Economy"), listing(name="Marathon", url="run")])
        detail = json.dumps({"@type": "Event", "url": BASE + "demo", "description": "AI and computing"})
        pages = {BASE + "good": index, BASE + "demo": f'<script type="application/ld+json">{detail}</script>'}
        fetch = Mock(side_effect=pages.__getitem__)
        with self.assertLogs(level="WARNING"):
            events = _load(fetch, TODAY, paths=("bad", "good", "good"), sz_only=False)
        self.assertEqual([e["url"] for e in events], [BASE + "demo"])
        self.assertEqual(events[0]["agenda"], "AI and computing")
        self.assertEqual(fetch.call_count, 4)

    def test_total_outage_raises_for_cache(self):
        with self.assertLogs(level="WARNING"), self.assertRaises(ValueError):
            SOURCES["luma-hk"][2](Mock(side_effect=TimeoutError), TODAY)
