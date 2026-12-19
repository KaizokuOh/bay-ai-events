"""Small offline fixtures covering the three public Hong Kong calendars."""
import unittest
from datetime import date

import hk_sources as hk

TODAY = date(2026, 12, 19)
UST_INDEX = """
<div class="event-listing"><div class="views-row">
<h2><a href="/events/ai-talk?organizer_landing=14424">AI for Pathology</a></h2>
<h2><a href="//example.org/events/offsite">AI offsite</a></h2>
<h2><a href="/events/other">Concert</a></h2>
</div></div>
"""
UST_DETAIL = """
<h1>PhD in Computer Science - AI for Pathology</h1>
<div class="field--name-field-event-dates"><time datetime="2026-12-21T12:00:00Z"></time></div>
<div class="field--name-field-venue">Room 2128A, HKUST</div>
<div class="field--name-field-time">2:00pm - 5:00pm</div>
<div class="field--name-field-category">Thesis Defense</div>
<div class="field--name-field-event-language"><div class="field__item">English</div></div>
"""
CU_INDEX = """
<script type="application/ld+json">
{"@type":"Event","name":"AI systems","startDate":"2026-12-19",
"location":{"name":"SHB 1037"},"eventStatus":"https://schema.org/EventScheduled",
"url":"https://www.cse.cuhk.edu.hk/upcoming-events/ai-systems/"}
</script>
<div><div class="mec-tooltip-event-title">AI systems</div>
<div class="mec-tooltip-event-time">10:00 am - 11:00 am</div></div>
"""
HKU_INDEX = """
<div class="eventon_list_event" data-time="1796092200-1796095800">
<div class="evo_event_schema"><a href="/events/pathology/"></a></div>
<span class="evcal_event_title">AI in pathology</span>
<p class="evo_location_name">CB308</p></div>
"""


class HKCalendars(unittest.TestCase):
    def test_ust_detail_times_and_origins(self):
        pages = {hk.HKUST + path: UST_INDEX for path in hk.INDEXES}
        pages[hk.HKUST + "/events/ai-talk"] = UST_DETAIL
        event, = hk.hkust_calendar(pages.__getitem__, TODAY)
        self.assertEqual(event["start"], "2026-12-21T14:00:00+08:00")
        self.assertEqual(event["end"], "2026-12-21T17:00:00+08:00")
        self.assertIn("Thesis defense", event["title"])
        self.assertEqual(event["languages"], ["English"])
        self.assertEqual(event["topics"], ["research", "applied"])
        self.assertEqual(event["url"], hk.HKUST + "/events/ai-talk")

    def test_ust_excludes_remote_and_old(self):
        for venue in ["Zoom", "Room 10, Guangzhou", "TBC", " , HKUST"]:
            self.assertIsNone(hk._ust_detail(UST_DETAIL.replace("Room 2128A, HKUST", venue), "", TODAY))
        self.assertIsNone(hk._ust_detail(UST_DETAIL, "", date(2026, 12, 22)))

    def test_cuhk_today_and_cancelled(self):
        event, = hk.cuhk_cse(lambda _: CU_INDEX, TODAY)
        self.assertEqual(event["start"], "2026-12-19T10:00:00+08:00")
        self.assertEqual(hk.cuhk_cse(lambda _: CU_INDEX.replace("EventScheduled", "EventCancelled"), TODAY), [])

    def test_hku_timezone_duplicates_and_expiry(self):
        event, = hk.hku_cs(lambda _: HKU_INDEX * 2, date(2026, 12, 1))
        self.assertEqual(event["start"], "2026-12-01T10:30:00+08:00")
        self.assertEqual(hk.hku_cs(lambda _: HKU_INDEX, TODAY), [])

    def test_unrecognized_html(self):
        for _, _, handler in hk.SOURCES.values():
            with self.assertRaises(ValueError):
                handler(lambda _: "<html>maintenance</html>", TODAY)


if __name__ == "__main__":
    unittest.main()
