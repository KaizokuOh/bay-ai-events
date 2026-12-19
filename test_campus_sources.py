"""Offline fixtures for official PolyU and CityUHK seminar cards and posters."""
from datetime import date
import unittest
from unittest.mock import Mock, patch

import campus_sources as campus

DAY = date(2026, 12, 19)
TITLE = "From Video Generation Towards Consistent and Interactive World Models"
POLY = f"""<main><a class="long-img-side-blk" href="/comp/-/media/department/comp/events/seminar/dec.pdf?rev=123">
<p class="long-img-side-blk__title">Research Seminar - {TITLE} (Prof. Wong)</p>
<p class="long-img-side-blk__desc">21 Dec, 2026</p></a></main>"""
POSTER = f"""{TITLE}

Prof. Wong
Department of Data Science           Date : 21 Dec 2026 (Mon)
Monash University                    Time : 11:00 - 12:00
Australia                             Venue : PQ303
Abstract
Unrelated previous event. Venue: DE100"""
DATA = """<main><h3>Semester B - 2026/27</h3><table><tr>
<td>Jan 8, Fri</td><td>9:30 AM</td><td><a href="/news-event/seminars/2627-semb/learning">
Learning to Optimize Neural Networks</a></td></tr></table></main>"""
DETAIL = """<main><h1>Learning to Optimize Neural Networks</h1>
Date: 8 Jan 2027 (Friday) Time: 9:30am – 10:00am Venue: AE-040 Poster: Click here</main>"""


class CampusTests(unittest.TestCase):
    def test_original_abstract_supports_estimate_and_is_not_republished(self):
        from datetime import datetime
        import refresh
        abstract = " We will show how to generate a video of a scene and explain how our method improves its consistency."
        with patch.object(campus, "PdfReader") as reader:
            reader.return_value.pages = [Mock(extract_text=Mock(return_value=POSTER + abstract))]
            row, = campus.SOURCES["polyu-comp"][2](Mock(side_effect=[POLY, b"%PDF-1.5"]), DAY)
        card = refresh.normalize(row, "polyu-comp", datetime(2026, 12, 19, tzinfo=refresh.HKT))
        self.assertTrue(card["languageInferred"])
        self.assertEqual(card["languages"], ["en"])
        self.assertNotIn("announcementBody", card)
        self.assertNotIn("announcementTitle", card)

    def test_official_poster(self):
        fetch = Mock(side_effect=[POLY, b"%PDF-1.5"])
        with patch.object(campus, "PdfReader") as reader:
            reader.return_value.pages = [Mock(extract_text=Mock(return_value=POSTER))]
            row, = campus.SOURCES["polyu-comp"][2](fetch, DAY)
        self.assertEqual((row["city"], row["venue"], row["title"]), ("hk", "PQ303, PolyU", TITLE))
        self.assertEqual(row["start"], "2026-12-21T11:00:00+08:00")
        self.assertEqual(row["end"], "2026-12-21T12:00:00+08:00")
        self.assertTrue(row["url"].startswith(campus.POLY + "/comp/"))

    def test_cityu_poster_room_and_clock(self):
        title = "Machine learning in urban mobility"
        text = f"""COMPUTER SCIENCE COLLOQUIUM

{title}

SPEAKER Prof. X DATE 11 Dec, 2026 (Fri)
                TIME 2:30 PM - 3:30 PM
                VENUE Y5-203, 5/F, Yellow Zone
ABSTRACT"""
        with patch.object(campus, "PdfReader") as reader:
            reader.return_value.pages = [Mock(extract_text=Mock(return_value=text))]
            row = campus._detail(b"%PDF-1.5", "cityu-cs", date(2026, 12, 11), title, "demo")
        self.assertEqual(row["venue"], "Y5-203, CityUHK")
        self.assertEqual(row["start"], "2026-12-11T14:30:00+08:00")

    def test_older_calendar_and_external_host(self):
        fetch = Mock(return_value=POLY)
        self.assertEqual(campus.SOURCES["polyu-comp"][2](fetch, date(2026, 12, 22)), [])
        fetch.assert_called_once()
        bad = POLY.replace('href="/comp/', 'href="https://example.org/comp/')
        with self.assertRaises(ValueError):
            list(campus._index(bad, "polyu-comp"))

    def test_html_dates_cross_academic_year(self):
        row, = campus.SOURCES["cityu-ds"][2](Mock(side_effect=[DATA, DETAIL]), DAY)
        self.assertEqual(row["venue"], "AE-040, CityUHK")
        self.assertEqual(row["start"], "2027-01-08T09:30:00+08:00")

    def test_reject_mismatch_or_online(self):
        for old, new in [("AE-040", "Link"), ("AE-040", "Zoom"), ("8 Jan", "9 Jan"),
                         ("Learning to Optimize", "Cancelled"), ("Neural Networks", "Machine Learning")]:
            with self.subTest(new=new):
                fetch = Mock(side_effect=[DATA, DETAIL.replace(old, new)])
                self.assertEqual(campus.SOURCES["cityu-ds"][2](fetch, DAY), [])

    def test_lawtech_date_venue_and_detail_alignment(self):
        card = f"""<div class="event-banner"><a class="swiper-slide" href="{campus.LAW}ai/">
          <h5>Regulating AI Systems</h5><p>Date: December 21, 2026 (Monday)<br>
          Venue: Room 824, The University of Hong Kong</p></a></div>"""
        detail = "<main><h1>Regulating AI Systems</h1> December 21, 2026 4:30 pm - 5:30 pm</main>"
        row, = campus.lawtech(Mock(side_effect=[card, detail]), DAY)
        self.assertEqual(row["venue"], "Room 824, The University of Hong Kong")
        self.assertEqual(row["start"], "2026-12-21T16:30:00+08:00")
        self.assertEqual(campus.lawtech(Mock(return_value=card.replace("Room 824", "Zoom")), DAY), [])
