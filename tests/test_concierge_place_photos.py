"""地図の写真のカード(2026-12-17 本人の決定。docs/answer-map.md「写真のカード」)。合成データ。通信しない。"""
import json
import re
import subprocess
import types
import unittest
from html import unescape

from test_concierge_map_html import Base, marks

from concierge import place_photos as PP
from concierge.common import config

URI = "data:image/jpeg;base64,/9j/AAAA"


def photo(n=1, **kw):
    return {"data_uri": URI + "A" * 4 * n, "author": "作者<b>", "license": "CC BY-SA 4.0", "page": "https://commons.wikimedia.org/wiki/File:A.jpg", "mark": None, **kw}


class Card(Base):
    def setUp(self):
        super().setUp()
        self.e = next(f for f in self.doc["nature"]["facts"] if f["id"] == self.ids[-1])
        self.key = self.e.get("place_id") or self.e["name"]

    def test_no_photo_gives_the_same_map(self):
        old, info = self.render()
        for ph in ({}, None, {"ikimonobiyori:other": [photo()]}):
            html, i2 = self.render(photos=ph)
            self.assertEqual(html, old)
            self.assertEqual(i2, info)
        for w in ("cards", "tabindex", "写真"):
            self.assertNotIn(w, old)

    def test_card_below_the_map(self):
        html, info = self.render(photos={self.key: [photo()]})
        self.assertEqual(info["photos"], [self.e["name"]])
        self.assertTrue(html.index("</svg>") < html.index('<div class="cards"') < html.index("<fieldset>"))
        self.assertIn("この地点の写真はまだありません。", html)
        self.assertIn("写真: 作者&lt;b&gt;(CC BY-SA 4.0)", html)
        self.assertIn('href="https://commons.wikimedia.org/wiki/File:A.jpg"', html)
        self.assertEqual(html.count(URI), 1)
        self.assertNotIn('id="info"', html)
        self.assertNotIn("未承認", html)

    def test_marks_point_to_the_card_and_big_ones_take_the_keyboard(self):
        html, _ = self.render(photos={self.key: [photo()]})
        ms = marks(html)
        self.assertEqual([unescape(m["n"]) for m in ms if m["card"] == "0"], [self.e["name"]])
        self.assertTrue(all(m["card"] in ("0", "-1") for m in ms))
        for tag in re.findall(r'<g class="mk"[^>]*>', html):
            self.assertEqual('tabindex="0"' in tag, 'data-tier="1"' in tag)
        self.assertIn("e.key==='Enter'", html)

    def test_word_is_not_repeated_for_each_day(self):
        html, _ = self.render(photos={self.key: [photo()]})
        m = next(m for m in marks(html) if m["card"] == "0")
        parts = unescape(m["w"]).split("・")
        self.assertEqual(len(parts), len(set(parts)))

    def test_several_photos_scroll_sideways(self):
        one, _ = self.render(photos={self.key: [photo()]})
        two, _ = self.render(photos={self.key: [photo(), photo(2)]})
        self.assertIn('<div class="shots" data-card="0" hidden>', one)
        self.assertIn('<div class="shots many" data-card="0" hidden>', two)
        self.assertIn("scroll-snap-type:x mandatory", two)

    def test_candidate_mark(self):
        html, _ = self.render(photos={self.key: [photo(mark="[仮] 未承認の写真")]})
        self.assertIn("[仮] 未承認の写真。写真: ", html)


class Fetch(Base):
    def run_with(self, stdout, code=0, **kw):
        seen = []

        def run(argv, cwd, timeout):
            seen.append(argv)
            return types.SimpleNamespace(returncode=code, stdout=stdout, stderr="")
        c = {**config(), "ikimonobiyori": {"path": str(self.root)}}
        return PP.fetch(self.doc, self.ids, c, run=run, **kw), seen

    def setUp(self):
        super().setUp()
        self.root = self.base / "ikimono"
        (self.root / "ikimonobiyori").mkdir(parents=True)

    def test_reads_the_answer_of_ikimonobiyori(self):
        doc = {"schema": PP.SCHEMA, "cards": [{"ref": "ikimonobiyori:a", "name": "甲", "photo": photo()}]}
        got, seen = self.run_with(json.dumps(doc))
        self.assertEqual(list(got), ["ikimonobiyori:a"])
        self.assertIn("place-photos", seen[0])
        self.assertNotIn("--include-candidate-photos", seen[0])
        self.assertIn("--include-candidate-photos", self.run_with(json.dumps(doc), candidates=True)[1][0])

    def test_old_version_or_broken_answer_means_no_photo(self):
        self.assertEqual(self.run_with("", code=2)[0], {})                    # この入口の無い版
        self.assertEqual(self.run_with("{")[0], {})
        self.assertEqual(self.run_with('{"schema": "x/1"}')[0], {})

        def slow(argv, cwd, timeout):
            raise subprocess.TimeoutExpired(argv, timeout)
        self.assertEqual(PP.fetch(self.doc, self.ids, {**config(), "ikimonobiyori": {"path": str(self.root)}}, run=slow), {})

    def test_bad_photos_are_dropped(self):
        for bad in (photo(data_uri="https://upload.wikimedia.org/x.jpg"), photo(data_uri='data:image/jpeg;base64,AA" onload="x'), photo(page="https://example.org/a"),
                    photo(author=""), photo(page="javascript:alert(1)")):
            self.assertEqual(PP.parse({"schema": PP.SCHEMA, "cards": [{"ref": "a", "name": "甲", "photo": bad}]}), {})

    def test_no_child_process_in_tests_and_only_nature_places(self):
        self.assertEqual(PP.fetch(self.doc, self.ids, config()), {})
        names = {f["name"] for f in self.doc["nature"]["facts"]}
        self.assertTrue({n for _r, n in PP.refs_of(self.doc, self.ids)} <= names)


del Base

if __name__ == "__main__":
    unittest.main()
