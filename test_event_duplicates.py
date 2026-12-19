import unittest
from event_duplicates import alias_signatures


def keys(title, start="2026-12-22T09:00:00+08:00", **kw):
    return set(alias_signatures({"city": "sz", "title": title, "start": start, **kw}))


class AliasTests(unittest.TestCase):
    def test_conference_and_tracks(self):
        main = keys("GAIC 2026: Global AI Conference")
        self.assertTrue(main & keys("GAIC 全球人工智能大会深圳峰会", "2026-12-22T08:30:00+08:00"))
        film = keys("GAIC 全球人工智能大会 · AI影视主题论坛（深圳站）")
        self.assertFalse(main & film)
        self.assertTrue(film & keys("GAIC 全球人工智能大会 · AI影视主题论坛"))
        self.assertFalse(film & keys("GAIC 全球人工智能大会 · AI教育主题论坛"))
        self.assertFalse(keys("GAIC 全球人工智能大会・AI 出海主题论坛") &
                         keys("GAIC 全球人工智能大会｜全球化出海论坛"))

    def test_same_name_other_day_city_or_slot(self):
        title = "IDEAFUSION 灵感碰头会 · AI 设计玩家局"
        base = keys("Inspiration", titleZh=title + " 深圳站")
        self.assertTrue(base & keys(title))
        self.assertFalse(base & keys(title, "2026-12-23T09:00:00+08:00"))
        self.assertFalse(base & keys(title, "2026-12-22T11:00:00+08:00"))
        self.assertFalse(base & keys(title, city="hk"))

    def test_registration_matches_despite_translation(self):
        self.assertIn("sz2026-12-22:www.huodongxing.com/event/9888855472000",
                      keys("GAIC 全球人工智能大会｜具身智能论坛", ref="aen-e462232248"))
        self.assertFalse(keys("KIRO Robot class", "2027-01-09T10:30:00+08:00") &
                         keys("KIRO Robot class", "2027-01-09T11:30:00+08:00"))
