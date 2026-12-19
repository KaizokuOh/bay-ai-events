"""Offline checks for directory results and independently sourced announcements."""
from datetime import datetime
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from academic import HKT
import directory_sources as directory
import refresh

NOW = datetime(2026, 12, 19, 9, tzinfo=HKT)


class DirectoryTests(unittest.TestCase):
    def test_physical_events_only_and_one_detail_per_unique_link(self):
        event = dict(name="Machine Learning Workshop", startDate="2027-01-09",
                     url="https://www.eventbrite.hk/e/machine-learning-1388",
                     eventAttendanceMode="https://schema.org/OfflineEventAttendanceMode",
                     location={"name": "Hong Kong Science Park", "address": {"addressCountry": "HK"}})
        candidates = [event, dict(event, name="Coffee chat"), dict(event, location={"name":"Town Hall"}),
                      dict(event, eventStatus="https://schema.org/EventCancelled"),
                      dict(event, eventAttendanceMode="https://schema.org/OnlineEventAttendanceMode")]
        for row in candidates[1:]:
            self.assertIsNone(directory._hk_record(row, NOW.date()))
        requests = []

        def fetch(url):
            requests.append(url)
            data = {"@type":"ItemList", "itemListElement":[{"item": row} for row in candidates]}
            if url == event["url"]:
                data = {"@type":"Event", "startDate":"2027-01-09T02:00:00Z", "endDate":"2027-01-09T04:00:00Z"}
            return '<script type="application/ld+json">' + json.dumps(data) + '</script>'

        row, = directory.eventbrite(fetch, NOW.date())
        self.assertEqual(requests.count(event["url"]), 1)
        self.assertEqual(refresh.local(row["start"]), "2027-01-09T10:00:00+08:00")

    def test_astri_filters_by_topic_and_venue(self):
        card = ('<a class="event_card" data-date-from="2027-01-03" href="/events/ai">'
                '<h2>AI Conference</h2><div class="press_release_listing_btn_text">Venue: HKUST</div></a>')
        html = card + card.replace("HKUST", "Zoom") + card.replace("AI Conference", "Book Club")
        row, = directory.astri(lambda _:html, NOW.date())
        self.assertEqual(row["venue"], "HKUST")

    def test_distinguishes_agenda_from_incidental_word_repeated_in_translation(self):
        item = dict(title="Community gathering", city_id="hk", format="线下", start="2027-01-08",
                    venue="Wan Chai", link="https://yatslist.com/e/demo", id="demo",
                    summary_en="Our careers in the AI era", summary="AI时代职场", summary_tw="AI時代職場")
        with patch.object(refresh, "entries", return_value=[item,dict(item, summary_tw="機器學習工作坊")]):
            row, = refresh.yats("hk")
        self.assertIn("機器學習",row["agenda"])
        self.assertTrue(refresh.agenda_match("A workshop on AI search visibility."))

    def test_translated_listing_merges_cover_without_losing_identity(self):
        row = dict(title="AI agents", titleZh="智能体·深圳", start="2027-01-10", city="sz", ref="origin")
        same = dict(title="智能体 深圳", start=row["start"], city="sz", cover="https://img.evbuc.com/photo",
                    coverSource="https://example.com/agents")
        combined, = refresh.combine([row, same])
        self.assertEqual(combined["ref"], "origin")
        self.assertEqual(combined["cover"], same["cover"])

    def test_optional_file_fails_independently(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/"web_events.json"
            path.write_text("[")
            with self.assertLogs(level="WARNING"):
                self.assertEqual(list(refresh.web_announcements(NOW, path)), [])
            event = dict(title="Medical AI", start="2027-03-01", type="Conference", venue="HKUST",
                         city="hk",url="https://example.org/hk",topics=["research","applied"])
            path.write_text(json.dumps([event, None, dict(event,url="javascript:bad"), dict(event,start="2026-01-01"),
                                        dict(event,title="Online only")]))
            row, = refresh.web_announcements(NOW, path)
            self.assertEqual(row["topics"], ["research","applied"])
