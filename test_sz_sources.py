"""Offline regression tests from the public calendar markup."""
import unittest
from datetime import date

from sz_sources import SOURCES, SAI, SDS, SLAI, SUSTECH


def card(href, title, time, venue):
    return f"""<div class="item-body"><div class="sign">Academic events</div>
    <div class="title"><a href="{href}">{title}</a></div><div class="time">{time}</div>
    <div class="place"><p>{venue}</p></div></div>"""


def detail(body):
    return f'<article><div class="field-body">{body}</div></article>'


class ShenzhenResearch(unittest.TestCase):
    def test_sai_pagination_foreign_and_zoom(self):
        when = 'Dec 17, 2026-Thursday 09:00 - 12:05'
        pages = {
            SAI: card('/en/event/351', 'AI and Robotics', 'May 24, 2027-Monday 08:00 - May 28, 2027-Friday 18:00', 'COEX, Seoul, South Korea')
                 + '<a href="?page=1">Next</a>',
            SAI+'?page=1': card('/en/event/422', 'AI Workshop | AI and Optimization', when, 'Room 503, Daoyuan Building')
                           + card('/en/event/20', 'AI Talk', when, 'Online via Zoom')
                           + card('//external.example/event/5', 'AI talk', when, 'Daoyuan Building'),
            'https://sai.cuhk.edu.cn/en/event/422': detail('<p><strong>Venue:</strong> Room 501, Daoyuan Building</p><p>Zoom Link: private</p>'),
        }
        event, = SOURCES['cuhksai'][2](pages.__getitem__, date(2026, 12, 17))
        self.assertEqual(event['type'], 'Workshop')
        self.assertEqual(event['start'], '2026-12-17T09:00:00+08:00')
        self.assertIn('Room 501', event['venue'])
        self.assertNotIn('private', str(event))

    def test_sds_date_and_topics(self):
        event = card('/en/event/2432', '【SDS Colloquium Series】The Rise of Multiagent Systems',
                     'Jul 13, 2026-Monday 11:00 - 12:00', 'Room 103, Dao Yuan Building')
        pages = {SDS: event + event.replace('Multiagent Systems', 'Poll Methods')}
        handler = SOURCES['cuhksds'][2]
        row, = handler(pages.__getitem__, date(2026, 7, 13))
        self.assertEqual(row['title'], 'The Rise of Multiagent Systems')
        self.assertEqual(handler(pages.__getitem__, date(2026, 7, 14)), [])

    def test_slai_seminar_and_multiday_workshop(self):
        pages = {
            SLAI: card('/zh-hans/event/556', 'International Workshop on Mathematical Issues in Information Sciences',
                       '2026-12-18 星期五 08:00 - 2026-12-20 星期日 14:00', 'Shenzhen, Guangdong, China')
                  + card('/zh-hans/event/718', '预告丨SLAI Seminar第六十二期', '2026-12-09 星期三 10:00 - 12:00', 'B411阶梯教室'),
            'https://www.slai.edu.cn/zh-hans/event/556': detail('<p>Applications in artificial intelligence across the SLAI and CUHK-Shenzhen campuses.</p>'),
            'https://www.slai.edu.cn/zh-hans/event/718': detail('<p>Title</p><p>强化学习<br/>Physical Intelligence and Reinforcement Learning</p><p>About the Speaker</p>'),
        }
        handler = SOURCES['slai'][2]
        first, second = handler(pages.__getitem__, date(2026, 12, 8))
        self.assertEqual(first['end'], '2026-12-20T14:00:00+08:00')
        self.assertEqual(second['topics'], ['embodied', 'ml'])
        self.assertEqual(second['titleZh'], '强化学习')
        self.assertEqual(handler(pages.__getitem__, date(2026, 12, 19)), [first])

    def test_sustech_bilingual_and_venue(self):
        en = """<div class="boor-list"><div class="boor"><a href="/en/events/10191.html">
              <div class="Boor-font">Deep-Learning-based microseismic source characterization</div>
              <div class="p2">2026-07-30 15:00</div><div class="p3">Room E3152，College of Science</div>
              </a></div></div>"""
        zh = en.replace('/en/', '/zh/').replace('2026-07-30', '2026年07月30日')
        pages = {SUSTECH: en, SUSTECH.replace('/en/', '/zh/'): zh + zh.replace('10191','11111').replace('Room E3152','Online')}
        event, = SOURCES['sustech'][2](pages.__getitem__, date(2026, 7, 30))
        self.assertEqual(event['start'], '2026-07-30T15:00:00+08:00')
        self.assertIsNone(event['end'])

    def test_unreadable_index_raises(self):
        for _, _, handler in SOURCES.values():
            with self.assertRaises(ValueError):
                handler(lambda url: '<html>Service unavailable</html>', date(2026, 12, 19))


if __name__ == '__main__':
    unittest.main()
