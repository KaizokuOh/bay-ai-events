from datetime import date
from unittest import TestCase
import json

import industry_sources as industry

TODAY = date(2026, 12, 19)


class LocalCalendars(TestCase):
    def test_direct_registration_requires_a_unique_known_destination(self):
        url = "https://aieventnow.com/e/ab1234e456/"
        ticket = "https://www.huodongxing.com/event/123456789"
        anchor = '<a href="' + ticket + '">Sign up</a>'
        self.assertEqual(industry._booking(lambda _: anchor * 2, url), ticket)
        self.assertEqual(industry._booking(lambda _: anchor + anchor.replace("123", "321"), url), url)
        self.assertEqual(industry._booking(lambda _: anchor.replace(".com", ".com.example"), url), url)

    def test_ical_unfolding_timezone_and_cover(self):
        cal = """BEGIN:VCALENDAR
BEGIN:VEVENT
SUMMARY:AI and Robo
 tics Fair
DTSTART:20261218T164500Z
DTEND:20261218T174500Z
LOCATION:深圳·福田区
URL:https://aieventnow.com/e/ab1234e456/
END:VEVENT
END:VCALENDAR"""
        listing = """<a href="../../e/ab1234e456/"><article class="ticket">
            <img class="cover-fg" src="../../covers/1234abcd.jpg">
            <span class="ticket-org">Test</span><span class="ticket-fee">免费</span>
            </article></a>"""
        fn = industry.SOURCES["aen-sz"][2]
        row, = fn(lambda url: cal if url.endswith(".ics") else listing, TODAY)
        self.assertEqual(row["start"], "2026-12-19T00:45:00+08:00")
        self.assertEqual(row["title"], "AI and Robotics Fair")
        self.assertEqual(row["cover"], "https://aieventnow.com/covers/1234abcd.jpg")
        self.assertEqual(row["fee"], "Free")

    def test_ical_all_day_and_city_restrictions(self):
        event = """BEGIN:VEVENT
SUMMARY:Robotics Expo
DTSTART;VALUE=DATE:20270102
DTEND;VALUE=DATE:20270105
LOCATION:香港科學園
URL:https://aieventnow.com/e/abcdef0123/
END:VEVENT
"""
        calendar = ("BEGIN:VCALENDAR\n" + event + event.replace("香港", "深圳")
                    + event.replace("Robotics", "Music") + event.replace("香港科學園", "香港·线上")
                    + event.replace("aieventnow.com/", "example.org/")
                    + event.replace("SUMMARY:", "STATUS:CANCELLED\nSUMMARY:")
                    + "END:VCALENDAR")
        fn = industry.SOURCES["aen-hk"][2]
        row, = fn(lambda url: calendar if url.endswith(".ics") else "", TODAY)
        self.assertEqual((row["city"], row["start"], row["end"]), ("hk", "2027-01-02", "2027-01-04"))

    def test_lianpu_skips_online_and_old_and_external(self):
        html = """<article><h3><a href="/event/test-event">AI Workshop</a></h3>
                  <p>演示</p><time datetime="2027-01-01T16:30:00Z"></time>
                  <p>深圳 / 南山</p></article>"""
        page = html + html.replace("演示", "线上参赛") + html.replace("2027", "2025")
        page += html.replace("/event/", "https://example.org/event/")
        item, = industry.lianpu(lambda url: page, TODAY)
        self.assertEqual(item["start"], "2027-01-02T00:30:00+08:00")
        self.assertEqual(item["venue"], "南山")

    def test_szmeetups_only_follows_local_ai_links(self):
        url = "https://szmeetups.com/events/demo"
        listing = {"@type": "CollectionPage", "mainEntity": {"itemListElement": [
            {"name": "AI Workshop", "url": url},
            {"name": "AI Workshop", "url": "https://example.org/events/demo"},
            {"name": "Lunch", "url": url + "2"}]}}
        event = {"@type": "SocialEvent", "name": "AI Workshop", "inLanguage": ["en", "zh"], "startDate": "2027-01-09",
                 "eventStatus": "https://schema.org/EventScheduled",
                 "eventAttendanceMode": "https://schema.org/OfflineEventAttendanceMode",
                 "location": {"name": "Test", "address": {"addressLocality": "Shenzhen"}}}
        def fetch(page):
            return '<script type="application/ld+json">' + json.dumps({industry.MEETUPS: listing, url: event}[page]) + '</script>'
        item, = industry.szmeetups(fetch, TODAY)
        self.assertEqual(item["title"], "AI Workshop")
        self.assertEqual(item["languages"], ["en", "zh"])
        event["eventStatus"] = "https://schema.org/EventCancelled"
        self.assertEqual(industry.szmeetups(fetch, TODAY), [])

    def test_reject_noncalendar_response(self):
        for key, (_, _, feed) in industry.SOURCES.items():
            with self.subTest(key=key), self.assertRaises(ValueError):
                feed(lambda url: "<html>Unavailable</html>", TODAY)
