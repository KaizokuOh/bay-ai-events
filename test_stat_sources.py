from datetime import date
import unittest

from stat_sources import SOURCES


def card(title="SGD with Dependent Data", room="Room 209, Business School Building",
         when="2026-12-23 11:00-12:00", series="seminar"):
    return f"""<div class="directionsListRow">
        <p class="re-title"><a href="/portal/page/{series}/id/337">{title}</a></p>
        <p class="icon icon-time">{when}</p>
        <p class="icon icon-address">{room}</p></div>"""


class StatisticsTests(unittest.TestCase):
    def test_talk_location_time_and_relevance(self):
        html = (card() + card("Survey design") + card(room="Zoom Room 105") + card("AI (postponed)")
                + card(when="2026-12-19 11:00-12:00") + card(when="2026-12-24 15:00-14:00")
                + card().replace("/portal/page/seminar/id/337", "//out.example/page"))
        run = SOURCES["sustech-stat"][2]
        row, = run(lambda _: html, date(2026, 12, 20))
        self.assertEqual(row["start"], "2026-12-23T11:00:00+08:00")
        self.assertEqual(row["end"], "2026-12-23T12:00:00+08:00")
        self.assertEqual(row["topics"], ["ml"])
        self.assertIn("Room 209", row["venue"])
        self.assertEqual(run(lambda _: html, date(2026, 12, 25)), [])

    def test_colloquium_and_bad_pages(self):
        run = SOURCES["sustech-colloquium"][2]
        day = date(2026, 12, 19)
        row, = run(lambda _: card("Reinforcement Learning", series="ssScience"), day)
        self.assertEqual(row["url"], "https://stat-ds.sustech.edu.cn/portal/page/ssScience/id/337")
        with self.assertRaises(ValueError):
            run(lambda _: "Unavailable", day)
