"""Offline tests for estimates, source evidence and freshness."""
from datetime import datetime
import json
from unittest import TestCase
from unittest.mock import patch

from bs4 import BeautifulSoup

import languages
import luma_sources
import photos
import refresh


class AnnouncementTests(TestCase):
    title = "AI 时代怎么拿到结果 Coffee Chat（南十字 AI 俱乐部）"
    body = "本次现场交流活动将会讨论实际项目案例和大家遇到的问题，欢迎带上电脑参加实操。"

    def test_chinese_ticket_listing(self):
        item = dict(id="durefl", city_id="sz", title=self.title, summary=self.body,
                    title_en="How to Get Results in the AI Era: Coffee Chat",
                    summary_en="An English translation of the agenda.",
                    start="2026-12-20T14:00:00+08:00", format="线下", venue="深圳",
                    link="https://yatslist.com/e/durefl/",
                    url="https://www.huodongxing.com/event/1891570882200")
        now = datetime.fromisoformat("2026-12-19T10:00:00+08:00")
        with patch.object(refresh, "entries", return_value=[item]):
            row = refresh.normalize(refresh.yats("sz")[0], "yat-sz", now)
            self.assertEqual(row["languages"], ["cmn"])
            self.assertTrue(row["languageInferred"])
            self.assertNotIn("announcementBody", row)
            self.assertEqual(refresh.normalize(row, "yat-sz", now), row)
            item["url"] = "https://luma.com/another"
            self.assertNotIn("languages", refresh.normalize(refresh.yats("sz")[0], "yat-sz", now))

    def test_evidence_priority(self):
        basic = dict(city="sz", announcementTitle=self.title, announcementBody=self.body)
        for key, val in [("languages", ["en"]), ("agenda", "Language: English")]:
            self.assertEqual(languages.fields({**basic, key: val}, "demo"), {"languages": ["en"]})
        self.assertEqual(languages.infer(self.title, "", "sz"), {})
        self.assertEqual(languages.infer(self.title, self.body + "中英双语", "sz"), {})
        self.assertEqual(languages.infer(self.title, self.body + " Join us for an afternoon with speakers and guests.", "sz"), {})
        self.assertEqual(languages.infer("AI Workshop", "This is a hands-on workshop for beginners and people who want to learn how to build their own first AI app.", "hk"),
                         {"languages": ["en"], "languageInferred": True})

    def test_explicit_duplicate_overrides_guess(self):
        base = dict(start="2027-01-01", city="sz", title="Demo", url="https://luma.com/demo")
        estimate = dict(base, languages=["cmn"], languageInferred=True)
        declared = dict(base, languages=["en"])
        for rows in ([estimate, declared], [declared, estimate], [base, estimate, declared]):
            merged, = refresh.combine(rows)
            self.assertEqual(merged["languages"], ["en"])
            self.assertNotIn("languageInferred", merged)

    def test_only_matching_event_data(self):
        url = "https://luma.com/test"
        event = dict(id="demo", url=url, city="sz")
        data = {"@type": "Event", "url": url, "name": self.title, "description": self.body}
        doc = BeautifulSoup('<script type="application/ld+json">' + json.dumps(data) + '</script>', 'html.parser')
        unrelated = dict(event, url="https://luma.com/different")
        with patch.object(photos, "_page", return_value=doc):
            luma_sources.check_languages([event, unrelated])
        self.assertEqual(event["languages"], ["cmn"])
        self.assertTrue(event["languageInferred"])
        self.assertNotIn("languages", unrelated)
        with patch.object(photos, "_page", side_effect=TimeoutError):
            luma_sources.check_languages([unrelated])
        self.assertNotIn("languages", unrelated)

    def test_cantonese_and_mandarin(self):
        for text in ("Language of instruction: Cantonese", "語言：廣東話", "講座以粵語進行",
                     "Medium of instruction: Cantonese", "主講語言：粵語", "Language: Chinese (Cantonese)"):
            self.assertEqual(languages.fields({"agenda": text}, "demo"), {"languages": ["yue"]})
        for name in ("Build Apps (Cantonese)", "AI 【廣東話場】", "AI - Canto session"):
            self.assertEqual(languages.fields({"title": name}, "demo"), {"languages": ["yue"]})
        self.assertEqual(languages.codes("zh-yue"), ["yue"])
        self.assertEqual(languages.codes("zh-HK"), ["zh"])
        self.assertEqual(languages.fields({"agenda": "Language: Mandarin with live Cantonese interpretation"}, "demo"),
                         {"languages": ["cmn", "yue"], "languageNote": "yue-interpretation"})
        self.assertEqual(languages.fields({"agenda": "Language: Cantonese with English subtitles"}, "demo"),
                         {"languages": ["yue"]})
        self.assertEqual(languages.infer("香港人工智能講座", "歡迎大家參加這次工作坊，會場設有多位講者分享實際經驗。", "hk"), {})
        self.assertEqual(languages.infer("點樣揀最啱你嘅工具", "我哋會一齊睇吓點樣喺日常工作使用人工智能，唔使識寫程式。", "hk"),
                         {"languages": ["yue"], "languageInferred": True})
