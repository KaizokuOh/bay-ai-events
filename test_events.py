"""Offline tests for the daily update. Run with python -m unittest."""
from datetime import datetime, timedelta
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

import academic
import refresh


NOW = datetime(2027, 1, 2, 9, tzinfo=academic.HKT)
EVENT = dict(title="AI meetup", city="sz", type="Meetup", start="2027-01-15",
             venue="Nanshan", url="https://luma.com/demo")


class ListingTests(unittest.TestCase):
    def test_utc_crosses_local_midnight(self):
        self.assertEqual(refresh.local("2027-01-01T17:15:00Z"), "2027-01-02T01:15:00+08:00")
        with self.assertRaises(ValueError):
            refresh.local("2027-01-01T17:15:00")

    def test_expiry_and_inclusive_date_only_end(self):
        def event(start, end=None):
            return refresh.normalize(dict(EVENT, start=start, end=end), "test", NOW)

        self.assertIsNone(event("2027-01-01"))
        self.assertIsNone(event("2027-01-02T00:00:00Z", "2027-01-02T01:00:00Z"))
        self.assertIsNotNone(event("2027-01-02T00:00:00Z", "2027-01-02T01:01:00Z"))
        self.assertEqual(event("2027-01-01", "2027-01-02")["end"], "2027-01-02")

    def test_unsafe_registration_links(self):
        for url in ("javascript:alert(1)", "//example.com", "https://user@example.com",
                    "https://:secret@example.com", "https://example.org:BAD/path",
                    "https://example.org\x00xyz", None, 123,
                    "https://example.com/?access_token=secret", "https://bad host/"):
            with self.subTest(url=url):
                self.assertIsNone(refresh.normalize(dict(EVENT, url=url), "test", NOW))
        record = refresh.normalize(dict(EVENT, url="data:text/html,bad",
                                        sourceUrl="https://example.org/details"), "test", NOW)
        self.assertNotIn("url", record)
        self.assertEqual(record["sourceUrl"], "https://example.org/details")

    def test_aliases_merge_but_repeat_dates_survive(self):
        alias = dict(EVENT, title="AI group", url="https://lu.ma/demo/?ref=invite")
        repeat = dict(EVENT, start="2027-01-16")
        self.assertEqual(refresh.combine([repeat, EVENT, alias]), [EVENT, repeat])

    def test_yat_keeps_local_in_person_ai_only(self):
        item = dict(id="test", city_id="sz", title="机器学习工作坊", format="线下",
                    venue="深圳", start="2027-01-15T00:00:00+08:00", fee="免费",
                    link="https://yatslist.com/e/test/", url=EVENT["url"])
        candidates = [item, dict(item, city_id="hk"), dict(item, format="线上"),
                      dict(item, title="Sailing"), dict(item, title="AI meetup cancelled")]
        with patch.object(refresh, "fetch", return_value=json.dumps({"events": candidates})):
            listing, = refresh.yats("sz")
        self.assertEqual((listing["type"], listing["start"], listing["fee"]),
                         ("Workshop", "2027-01-15", "Free"))
        self.assertEqual(listing["sourceUrl"], item["link"])


class PublicationTests(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.object(refresh, "ROOT", root))
        (root / "curated.json").write_text("[]")
        self.path = root / "events.json"
        self.failed = Mock(side_effect=TimeoutError)
        refresh.refresh(NOW, self.path, {"sz": lambda: [EVENT, dict(EVENT, start="2027-01-02")]})

    def test_partial_outage_preserves_only_recent_unexpired_listings(self):
        feeds = {"sz": self.failed, "hk": lambda: [dict(EVENT, city="hk", url="https://example.org/hk")]}
        for days, cities in [(1, ["hk", "sz"]), (8, ["hk"])]:
            with self.subTest(days=days), self.assertLogs(level="WARNING"):
                refresh.refresh(NOW + timedelta(days=days), self.path, feeds)
                saved = json.loads(self.path.read_text())
                self.assertEqual(sorted(e["city"] for e in saved["events"]), cities)
                self.assertEqual(saved["sources"]["sz"], {"checked": NOW.isoformat(), "ok": False})

    def test_total_outage_preserves_last_publication(self):
        old = self.path.read_bytes()
        with self.assertLogs(level="WARNING"), self.assertRaises(RuntimeError):
            refresh.refresh(NOW + timedelta(days=1), self.path, {"sz": self.failed})
        self.assertEqual(self.path.read_bytes(), old)


class AcademicTests(unittest.TestCase):
    def test_hkust_filters_by_topic_and_venue(self):
        row = ('<tr><td>5 January 2027 15:00–16:00</td><td>{}</td>'
               '<td><a href="talk.html">{}</a></td></tr>')
        html = ("<table>" + row.format("Rm. 201", "Machine learning")
                + row.format("Zoom", "Generative AI") + row.format("Rm. 202", "Geometry") + "</table>")
        talk, = academic.hkust(lambda _: html, NOW.date())
        self.assertEqual(talk["venue"], "Room 201, HKUST")
        self.assertEqual(talk["start"], "2027-01-05T15:00:00+08:00")

    def test_hkstp_uses_detail_time_and_only_fetches_same_site(self):
        card = ('<article><h3>AI workshop</h3><div class="meta-row">'
                '<p>9 Jan 2027</p><p>Science Park</p></div><a class="cta" href="{}"></a></article>')
        index = '<section id="upcoming">' + card.format("/ai") + card.format("https://example.org/") + "</section>"
        detail = '<div class="tag-date"><span class="date">9 Jan 2027 11:00 - 1:00 PM</span></div>'
        pages = {academic.HKSTP: index, academic.HKSTP + "ai": detail}
        fetch = Mock(side_effect=pages.__getitem__)
        workshop, = academic.hkstp(fetch, NOW.date())
        self.assertEqual(fetch.call_count, 2)
        self.assertEqual(workshop["start"], "2027-01-09T11:00:00+08:00")
        self.assertEqual(workshop["end"], "2027-01-09T13:00:00+08:00")


if __name__ == "__main__":
    unittest.main()
