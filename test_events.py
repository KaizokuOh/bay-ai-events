"""Offline tests for the daily update. Run with python -m unittest."""
from datetime import datetime, timedelta
import json
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

import academic
import photos
import refresh


NOW = datetime(2027, 1, 2, 9, tzinfo=academic.HKT)
EVENT = dict(title="AI meetup", city="sz", type="Meetup", start="2027-01-15",
             venue="Nanshan", url="https://luma.com/demo")


class ListingTests(unittest.TestCase):
    def test_calendar_retries_index_without_multiplying_detail_requests(self):
        def listing(read, day):
            return read('https://example.org/index'), read('https://example.org/talk')

        with patch.object(refresh, "fetch", return_value="data") as request:
            refresh.crawl(listing, NOW.date())
            self.assertEqual([call.kwargs["attempts"] for call in request.call_args_list], [2, 1])

        response = Mock()
        response.read.return_value = b"calendar"
        ok = Mock()
        ok.__enter__ = Mock(return_value=response)
        ok.__exit__ = Mock(return_value=False)
        with patch.object(refresh.time, "sleep"), patch.object(refresh, "urlopen", side_effect=[TimeoutError(), ok]) as request:
            self.assertEqual(refresh.fetch("https://example.org", attempts=2), "calendar")
            self.assertEqual(request.call_count, 2)
        refused = refresh.HTTPError("https://example.org", 403, "Forbidden", {}, None)
        with patch.object(refresh, "urlopen", side_effect=refused) as request:
            with self.assertRaises(refresh.HTTPError):
                refresh.fetch("https://example.org", attempts=2)
            self.assertEqual(request.call_count, 1)

    def test_explicit_event_languages_survive_cache(self):
        for fields, labels in [
            (dict(languages=["en-US", "zh-HK", "English"]), ["en", "zh"]),
            (dict(agenda="Language: English and Cantonese"), ["en", "yue"]),
            (dict(agenda="Language: Chinese (Cantonese) and English"), ["yue", "en"]),
            (dict(agenda="Language: Mandarin with live English interpretation"), ["cmn", "en"]),
            (dict(agenda="Language: English with Chinese interpretation"), ["en", "zh"]),
            (dict(agenda="Language: Chinese with English subtitles"), ["zh"]),
            (dict(agenda="本次活动以普通话和英语进行。"), ["cmn", "en"]),
            (dict(agenda="工作坊以粵語進行，附英語支援"), ["yue"]),
            (dict(agenda="The talks will be delivered in English."), ["en"]),
            (dict(agenda="活動語言：中英雙語"), ["zh", "en"]),
            (dict(agenda="Held in Chinese University of Hong Kong. English language models."), []),
            (dict(titleZh="英语和粤语字幕生成", languages=[123, "TBC", None]), []),
        ]:
            with self.subTest(fields=fields):
                row = refresh.normalize(dict(EVENT, **fields), "test", NOW)
                self.assertEqual(row.get("languages", []), labels)
                self.assertEqual(refresh.normalize(row, "test", NOW), row)

    def test_keep_languages_from_duplicate_source(self):
        original = dict(EVENT, languages=["cmn", "en"], languageNote="en-interpretation")
        merged, = refresh.combine([EVENT, original])
        self.assertEqual(merged["languages"], original["languages"])
        self.assertEqual(merged["languageNote"], original["languageNote"])

    def test_cantonese_with_english_support_keeps_its_qualifier(self):
        original = dict(EVENT, languages=["yue"], languageNote="en-support")
        row = refresh.normalize(original, "organizer", NOW)
        self.assertEqual(row["languages"], ["yue"])
        self.assertEqual(row["languageNote"], "en-support")
        self.assertEqual(refresh.normalize(row, "organizer", NOW), row)
        self.assertNotIn("languageNote", refresh.normalize(dict(original, languages=["en"]), "organizer", NOW))

    def test_forum_permalink_duplicates_keep_different_dates(self):
        for url, alt in [
            ('https://www.szaicx.com/xhhd/27967.html', 'https://szaicx.com/xhhd/27967.html'),
            ('https://events.waytoagi.com/events/e_bd3edfc0e4',
             'https://events.waytoagi.com/events/ai-video-e_bd3edfc0e4'),
        ]:
            with self.subTest(url=url):
                a = dict(EVENT, url=url)
                b = dict(EVENT, title='Different translation', url=alt, summary='Hands-on workshop')
                merged, = refresh.combine([a, b])
                self.assertEqual(merged['summary'], b['summary'])
                self.assertEqual(len(refresh.combine([a, dict(b, start='2027-01-16')])), 2)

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

    def test_reviewed_topics_preserve_event_metadata(self):
        title = "AMD AI DevDay Global Tour · Shenzhen (2026)"
        item = dict(id="cqz78z", city_id="sz", title=title, format="线下", venue="深圳",
                    start="2027-01-15", link="https://yatslist.com/e/cqz78z/", url="https://amdsz.bagevent.io/")
        with patch.object(refresh, "fetch", return_value=json.dumps({"events": [item]})):
            row, = refresh.yats("sz")
        self.assertEqual(row["title"], title)
        self.assertEqual(row["type"], refresh.classify(title))
        self.assertEqual(refresh.topics_for(row, "yat-sz"), ["embodied", "chips"])
        for ref, (name, kind, summary) in refresh.NOTES.items():
            self.assertNotIn(name, refresh.TOPIC_PATTERNS, ref)
            self.assertIn(kind, {k for k, _ in refresh.TYPES} | {"Performance"}, ref)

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


class TopicAndCoverTests(unittest.TestCase):
    def test_multiple_topics_in_either_language(self):
        event = dict(EVENT, title="AI Research Seminar on Robotics", agenda="GPU clusters in data centres")
        self.assertEqual(refresh.normalize(event, "test", NOW)["topics"], ["embodied", "ml", "chips"])
        event = dict(EVENT, title="具身智能和人工智能研究", agenda="应用与芯片")
        record = refresh.normalize(event, "test", NOW)
        self.assertEqual(record["topics"], ["embodied", "ml", "chips"])
        self.assertNotIn("agenda", record)
        self.assertEqual(refresh.normalize(record, "test", NOW)["topics"], record["topics"])

    def test_bilingual_fields_and_exclusive_others(self):
        for name, expected in [
            ("LLM-powered AI agents", ["llms", "agents"]),
            ("Build your own AI assistant", ["agents"]),
            ("短视频AI自动化工作流线下课", ["agents"]),
            ("大语言模型与智能体", ["llms", "agents"]),
            ("機器視覺與具身智能", ["vision", "embodied"]),
            ("AI4Science: virtual cells and drug discovery", ["science"]),
            ("AI 制药与科学智能", ["science"]),
            ("Reinforcement learning for robotics", ["embodied", "ml"]),
            ("AI-powered medical imaging and computational pathology", ["vision", "science"]),
            ("基于深度学习的芯片设计", ["ml", "chips"]),
            ("AI networking and careers", ["other"]),
            ("AI strategy", ["other"]),
        ]:
            self.assertEqual(refresh.topics_for({"title": name}, "test"), expected, name)
        self.assertEqual(refresh.topics_for({"title": "Vision", "topics": ["other","vision"]}, "test"), ["vision"])
        self.assertEqual(refresh.topics_for({"title": "NLP", "topics": ["applied"]}, "test"), ["llms"])

    def test_chips_requires_a_primary_topic_or_specific_programme(self):
        for title, agenda in [
            ("EMC² — Embedded Systems, Mobile Communication and Computing",
             "Topics include embedded systems, sensors, communications and robotics."),
            ("Robotics Roadshow", "Six pitches include robots, medical-chip systems and a PCB model."),
            ("AI Hackathon", "Bring a laptop with a GPU for on-device AI."),
            ("Cloud infrastructure and AI compute", "Computing power, high-performance computing and AI infrastructure."),
            ("嵌入式系统与移动通信", "移动设备、算力、人工智能应用和机器人"),
        ]:
            with self.subTest(title=title):
                self.assertNotIn("chips", refresh.topics_for(dict(title=title, agenda=agenda), "assistant"))
        for title, agenda in [
            ("Semiconductor Asia AI Summit", ""),
            ("Data Centre Liquid Cooling Expo", ""),
            ("AI 硬件论坛", "芯片设计与机器人应用"),
            ("AI hardware forum", "A workshop on GPU architecture and programming."),
            ("AI infrastructure", "A dedicated track on data centers."),
            ("AI 算力与數據中心", ""),
        ]:
            with self.subTest(title=title):
                self.assertIn("chips", refresh.topics_for(dict(title=title, agenda=agenda), "test"))

    def test_event_format_does_not_add_an_application_tag(self):
        self.assertEqual(refresh.topics_for({"title": "AI Research Workshop"}, "test"), ["ml"])
        self.assertEqual(refresh.topics_for({"title": "AI Research Workshop on Robotics",
                                             "agenda": "Hands-on deployment for manufacturing."}, "test"),
                         ["embodied", "ml"])

    def test_covers_match_post_and_media_host(self):
        for post in ["http://luma.com/demo", "https://luma.com.evil.example/demo",
                     "https://luma.com/demo?token=private", "https://example.com/demo"]:
            self.assertIsNone(photos._post(post))
        for url in ["https://images.lumacdn.com/avatar.jpg", "https://example.com/uploads/abc.jpg",
                    "https://images.lumacdn.com/uploads/demo.jpg?signature=private"]:
            self.assertIsNone(photos._media(url, "luma.com"))
        cached = dict(coverSource=EVENT["url"], cover="https://images.lumacdn.com/uploads/demo.jpg")
        rows = [EVENT.copy(), dict(EVENT, url="https://p.eda.cn/e-123")]
        with patch.object(photos, "_page", side_effect=TimeoutError) as fetch:
            photos.enrich(rows, [cached])
        fetch.assert_called_once_with(rows[1]["url"])
        self.assertEqual(rows[0]["cover"], cached["cover"])
        self.assertNotIn("cover", rows[1])

    @unittest.skipUnless(shutil.which("node"), "Node.js required to exercise pagination")
    def test_pagination_and_home(self):
        script = """
        const assert = require('node:assert/strict');
        const elements = new Map();
        const document = {
            documentElement: {},
            addEventListener(name, handler){ this[name] = handler; },
            getElementById(id){
                if(!elements.has(id)) elements.set(id, {
                    classList:{toggle(){}}, addEventListener: this.addEventListener
                });
                return elements.get(id);
            }
        };
        const events = Array.from({length:61}, (_, i) => ({
            id:i.toString(16), title:'Event '+i, city:i===60?'hk':'sz',
            start:'2099-01-01', type:'Talk', topics:['ml']
        }));
        const snapshot = {events, updated:'2026-12-19T09:00:00+08:00', sources:{}};
        const source = require('node:fs').readFileSync('app.js','utf8');
        require('node:vm').runInNewContext(source, {
            document, window:{BAYLINE_SNAPSHOT:snapshot,scrollTo(){}}, URL, setInterval(){}
        });
        const click = (dataset,id) => document.click({
            target:{closest:()=>({dataset,id})}, preventDefault(){}
        });
        const check = (n,more) => {
            assert.equal(elements.get('cards').innerHTML.split('<article').length-1,n);
            assert.equal(elements.get('more').innerHTML.includes('data-more'),more);
        };
        check(30,true);
        click({more:''}); check(60,true);
        click({more:''}); check(61,false);
        click({city:'sz'}); check(30,true);
        click({more:''}); check(60,false);
        click({page:'discover'},'home'); check(30,true);
        """
        subprocess.run(["node", "-e", script], cwd=Path(__file__).parent, check=True)

    @unittest.skipUnless(shutil.which("node"), "Node.js required to exercise browser filters")
    def test_browser_filters_start_dates_and_topics(self):
        # Run the real client code with a fixed clock and no network or browser.
        script = """
        const assert = require('node:assert/strict');
        const source = require('node:fs').readFileSync('app.js', 'utf8');
        const checks = `
            Date.now = () => Date.parse('2026-12-18T16:01:00Z');
            assert.equal(dateKey(), '2026-12-19');
            const post={cover:'https://example.org/cover.jpg',coverSource:'https://example.org/event'};
            assert.match(art(post,0), /eventCover/);
            assert.equal(photoCredit(post,0), '');
            failedImages.add(post.cover);
            assert.match(photoCredit(post,0), /Unsplash/);
            assert.equal(relativeDay('2026-12-19'), 'Today');
            assert.equal(relativeDay('2026-12-20'), 'Tomorrow');
            assert.equal(relativeDay('2026-12-21'), '');
            assert.match(listHeading('2026-12-20'), /Tomorrow.*Dec 20/);
            assert.match(listHeading('2027-01-02'), /2027/);
            const summit = {start:'2026-12-18',end:'2026-12-19'};
            const course = {start:'2026-12-11',end:'2027-01-10'};
            const sat = {start:'2026-12-19T13:00:00+08:00',end:'2026-12-20',topics:['ml','embodied']};
            for(const key of ['all','today','tomorrow','weekend','week','month','today','all']) {
                state.date=key;
                assert.equal(filtersApply(summit),false,key);
                assert.equal(filtersApply(course),false,key);
                assert.equal(filtersApply(sat),key!=='tomorrow',key);
            }
            assert.equal(matchesCalendar('2026-12-11','2027-01',''), false);
            assert.equal(matchesCalendar('2026-12-18','2026-12','2026-12-19'), false);
            assert.equal(matchesWindow('2026-12-19','weekend','2026-12-20'),false);
            assert.equal(matchesWindow('2026-12-20','weekend','2026-12-20'),true);
            assert.equal(matchesWindow('2026-12-25','week'),true);
            assert.equal(matchesWindow('2026-12-26','week'),false);
            assert.equal(matchesWindow('2027-01-17','month'),true);
            assert.equal(matchesWindow('2027-01-18','month'),false);
            for(const key of ['embodied','ml','chips','other','llms','science','vision','agents']){
                state.topics=[key];
                assert.equal(filtersApply(sat),sat.topics.includes(key));
            }
            state.topics=['chips','ml'];
            assert.equal(filtersApply(sat),true);
            const bilingual={...sat,languages:['en','yue']};
            for(const key of ['en','yue']){
                state.language=key;
                assert.equal(filtersApply(bilingual),true);
                assert.equal(filtersApply(sat),false);
                assert.equal(filtersApply({...sat,languages:['cmn']}),false);
                assert.equal(filtersApply({...sat,languages:['en']}),key==='en');
                assert.equal(filtersApply({...bilingual,topics:['other']}),false);
                zh=!zh;
                assert.equal(filtersApply(bilingual),true);
                assert.equal(languageText(bilingual),zh?'英语和粤语':'English & Cantonese');
            }
            state.language='cmn';
            assert.equal(filtersApply(bilingual),false);
            assert.equal(filtersApply({...sat,languages:['cmn']}),true);
            assert.equal(filtersApply({...sat,languages:['zh']}),false);
            assert.equal(languageText({...sat,languages:['yue'],languageInferred:true}),'Likely Cantonese');
            assert.equal(languageText({...sat,languages:['cmn'],languageInferred:true}),'Likely Mandarin');
            assert.equal(languageText({...sat,languages:['en','yue'],languageNote:'yue-interpretation'}),'English with Cantonese interpretation');
            state.language='unknown';
            assert.equal(filtersApply(bilingual),false);
            assert.equal(filtersApply(sat),true);
            assert.equal(base().language,'all');
            assert.equal(base().format,'all');
            Object.assign(state,base(),{format:'Workshop',date:'weekend',language:'yue'});
            assert.equal(filtersApply({...bilingual,type:'Workshop'}),true);
            assert.equal(filtersApply({...bilingual,type:'Meetup'}),false);
            assert.equal(filtersApply({...sat,type:'Workshop'}),false);
            assert.equal(filtersApply({...bilingual,type:'Workshop',start:'2026-12-22',end:'2026-12-23'}),false);
            zh=true;
            assert.equal(filtersApply({...bilingual,type:'Workshop'}),true);
            assert.equal(typeName(state.format),'工作坊');
        `;
        const stub = {addEventListener(){},getElementById(){return this;}};
        require('node:vm').runInNewContext(source + checks, {
            assert, URL, document:stub, window:{}, setInterval(){}, fetch:()=>new Promise(()=>{})
        });
        """
        subprocess.run(["node", "-e", script], cwd=Path(__file__).parent, check=True)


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

    def test_outage_does_not_restore_obsolete_chip_tags(self):
        record = json.loads(self.path.read_text())
        record.pop("topicVersion")
        for item in record["events"]:
            item.update(title="Embedded Systems and Mobile Computing", topics=["chips"])
        self.path.write_text(json.dumps(record))
        with self.assertLogs(level="WARNING"):
            refresh.refresh(NOW, self.path, {"sz": self.failed, "hk": lambda: [dict(EVENT, city="hk")]})
        cached = json.loads(self.path.read_text())
        self.assertEqual(cached["topicVersion"], refresh.TOPIC_VERSION)
        self.assertTrue(all("chips" not in e["topics"] for e in cached["events"]))

    def test_total_outage_preserves_last_publication(self):
        old = self.path.read_bytes()
        with self.assertLogs(level="WARNING"), self.assertRaises(RuntimeError):
            refresh.refresh(NOW + timedelta(days=1), self.path, {"sz": self.failed})
        self.assertEqual(self.path.read_bytes(), old)


class AcademicTests(unittest.TestCase):
    def test_workshop_registration_form_language_is_optional(self):
        form = "https://hkstp.wufoo.com/forms/test123/"
        detail = academic.BeautifulSoup(f'<a href="{form}">Register</a>', "html.parser")
        reader = Mock(return_value="<strong>Language</strong> : English")
        self.assertEqual(academic._workshop_languages(detail, reader), {"languages": ["en"]})
        reader.assert_called_once_with(form)
        with self.assertLogs(level="WARNING"):
            self.assertEqual(academic._workshop_languages(detail, Mock(side_effect=TimeoutError)), {})
        detail.a["href"] = "https://hkstp.wufoo.com.example.com/forms/test123/"
        self.assertEqual(academic._workshop_languages(detail, reader), {})
        reader.assert_called_once_with(form)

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
