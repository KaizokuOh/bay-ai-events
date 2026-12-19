"""Reduced public calendar and community payloads for offline regression tests."""
from datetime import date
import json
import unittest

import forum_sources as forums

TODAY = date(2026, 12, 19)
ROBOT = """BEGIN:VEVENT
UID:ahric-sz-2026@wqai.ltd
DTSTART;VALUE=DATE:20261226
DTEND;VALUE=DATE:20261229
SUMMARY:亚洲人形机器人产业发展大会暨展览会
LOCATION:深圳
DESCRIPTION:中国机电一体化技术应用协会智能机器人分会 · 深圳会展中心
 （福田区）\\n详情：http://ahridc.com/
BEGIN:VALARM
DESCRIPTION:活动开始提醒
END:VALARM
END:VEVENT
"""
VIDEO = dict(id="e_bd3edfc0e4", title="AI 切磋大会｜VIDEO BATTLE 模型竞技场 · 深圳",
             city="深圳", venue="深圳市前海颐都大厦5楼国家对外文化贸易基地（出海中心）",
             date="2026-12-27", time="13:30 - 18:00", eventMode="offline",
             organizerName="WaytoAGI 活动", eventKind="other", timeStatus="upcoming")


class ForumTests(unittest.TestCase):
    def test_ics_uses_the_event_not_reminder_and_exclusive_end(self):
        def read(url):
            self.assertEqual(url, forums.WQAI + "feed/events.ics")
            return "BEGIN:VCALENDAR\r\n" + ROBOT * 2 + "END:VCALENDAR"
        event, = forums.wqai(read, TODAY)
        self.assertEqual(event["venueZh"], "深圳会展中心（福田区）")
        self.assertEqual(event["start"], "2026-12-26")
        self.assertEqual(event["end"], "2026-12-28")
        self.assertEqual(event["type"], "Expo")
        self.assertEqual(event["url"], forums.WQAI + "event/ahric-sz-2026.html")
        self.assertNotIn("languages", event)

    def test_unusable_calendars_raise_for_cached_fallback(self):
        for source, value in ((forums.wqai, "BEGIN:VCALENDAR\nEND:VCALENDAR"),
                              (forums.waytoagi, '{"ok":false,"items":[]}')):
            with self.assertRaises(ValueError):
                source(lambda _: value, TODAY)

    def test_ics_filters_nonphysical_cancelled_unrelated_or_old(self):
        for old, new in [("深圳会展中心", "线上直播"), ("深圳会展中心", "广州会展中心"),
                         ("LOCATION:深圳", "LOCATION:佛山"), ("20261226", "20261218"),
                         ("SUMMARY:", "STATUS:CANCELLED\nSUMMARY:"), ("机器人", "自行车")]:
            with self.subTest(new=new):
                text = "BEGIN:VCALENDAR\n" + ROBOT.replace(old, new) + "END:VCALENDAR"
                self.assertEqual(forums.wqai(lambda _:text, TODAY), [])

    def test_waytoagi_physical_location_and_local_times(self):
        items = [VIDEO, VIDEO, None]
        for overrides in [dict(eventMode="online"), dict(eventMode="hybrid"),
                          dict(venue="深圳"), dict(city="北京"), dict(venue="香港展览中心"),
                          dict(timeStatus="ended"), dict(date="2026-12-01"),
                          dict(title="桌游聚会"), dict(time="17:00 – 12:00"), dict(id="../x")]:
            items.append(dict(VIDEO | overrides, id=overrides.get("id", f"e_{len(items)}")))
        def read(url):
            self.assertEqual(url, forums.WAY + "/api/events")
            return json.dumps({"ok":True,"items":items})
        row, = forums.waytoagi(read, TODAY)
        self.assertEqual(row["start"], "2026-12-27T13:30:00+08:00")
        self.assertEqual(row["end"], "2026-12-27T18:00:00+08:00")
        self.assertEqual(row["host"], "WaytoAGI 活动")
        self.assertIn("-e_bd3edfc0e4", row["url"])
        self.assertEqual(row["city"], "sz")

    def test_waytoagi_hong_kong_two_days(self):
        event = dict(VIDEO, city="香港", id="e_test", title="AI Hackathon",
                     venue="香港科学园", endDate="2026-12-28", time=None)
        item, = forums.waytoagi(lambda _:json.dumps(dict(ok=True,items=[event])), TODAY)
        self.assertEqual((item["city"], item["end"]), ("hk","2026-12-28"))
