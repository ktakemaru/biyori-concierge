"""生きものの写し落とし(2026-12-07 夜の自動運転 第4部): 名所の中の場所 part(温室など)と、古い記録を弱める言い方 phrase。通信しない。
見本は test_concierge_nature の棚とイキモノビヨリの見本(plan: 県立相模原公園のサザンカは「シャラノキゲート付近」、三溪園の見込みに phrase)。"""
import unittest

from test_concierge_nature import ALL, build

from concierge import fallback as F
from concierge import brief as B
from concierge import verify as V

PART = "シャラノキゲート付近"


def codes(r):
    return {e["code"] for e in r["errors"]}


class Copied(unittest.TestCase):
    def setUp(self):
        self.doc = build(self, "今週末のおすすめプランは?", ALL, "plan")
        self.E = {f["name"]: f for f in self.doc["nature"]["facts"]}

    def test_part_is_copied_into_flower_names_evidence_and_say(self):
        f = self.E["県立相模原公園"]
        self.assertEqual(f["flower_names"][0]["part"], PART)
        self.assertIn(PART, [e.get("part") for e in f["evidence"]])
        self.assertIn(PART, f["say"])

    def test_phrase_is_copied_with_the_outlook(self):
        f = self.E["三溪園"]
        self.assertEqual((f["outlook"], f["phrase"]), ("見頃中の見込み", "見頃が続いている可能性があります"))
        self.assertIn(f["phrase"], f["say"])
        self.assertIsNone(self.E["東京港野鳥公園"]["phrase"])       # 見込みの無い名所(野鳥)には入れない

    def test_fallback_writes_the_part_and_the_phrase(self):
        self.assertIn(f"{PART}のサザンカ", F._nature_sentence(self.E["県立相模原公園"]))
        e = dict(self.E["三溪園"], flower_names=[], certainty="outlook", current_date=None)
        self.assertIn("(見頃が続いている可能性があります)", F._nature_sentence(e))

    def test_brief_md_shows_them(self):
        md = B.render_md(self.doc)
        self.assertIn(f"場所: {PART}", md)
        self.assertIn("見頃が続いている可能性があります", md)


class Checked(unittest.TestCase):
    def setUp(self):
        self.doc = build(self, "今週末のおすすめプランは?", ALL, "plan")
        self.good = F.draft(self.doc)
        self.assertTrue(V.check(self.good, self.doc)["ok"], V.check(self.good, self.doc)["errors"])
        self.E = {f["name"]: f for f in self.doc["nature"]["facts"]}

    def with_line(self, line):
        rows = self.good.split("\n")
        k = max(i for i, r in enumerate(rows) if "[E" in r)
        return "\n".join(rows[:k + 1] + [line] + rows[k + 1:])

    def test_flower_without_its_part_stops(self):
        e = self.E["県立相模原公園"]
        bad = self.with_line(f"県立相模原公園では、11月27日時点で、サザンカが開花中でした。[{e['id']}]")
        self.assertIn("nature_part_missing", codes(V.check(bad, self.doc)))
        ok = self.with_line(f"県立相模原公園では、11月27日時点で、{PART}のサザンカが開花中でした。[{e['id']}]")
        self.assertNotIn("nature_part_missing", codes(V.check(ok, self.doc)))

    def test_part_with_a_lodging_like_word_is_not_a_lodging_name(self):
        e = self.E["県立相模原公園"]                               # 実際の資料の「サカタのタネグリーンハウス トロピカルガーデン」と同じ形
        part = "試験のグリーンハウス"
        for ev in e["evidence"]:
            if ev.get("part"):
                ev["part"] = part
        e["flower_names"][0]["part"] = part
        self.good = self.good.replace(PART, part)                  # 控えの文の場所も同じ名前に
        r = V.check(self.with_line(f"県立相模原公園では、11月27日時点で、{part}のサザンカが開花中でした。[{e['id']}]"), self.doc)
        self.assertNotIn("lodging_name", codes(r))
        self.assertNotIn("nature_part_missing", codes(r))

    def test_outlook_without_the_phrase_stops(self):
        e = self.E["三溪園"]
        bad = self.with_line(f"三溪園の紅葉は見頃中の見込みです。[{e['id']}]")
        self.assertIn("nature_phrase_missing", codes(V.check(bad, self.doc)))
        ok = self.with_line(f"三溪園の紅葉は見頃中の見込みです(見頃が続いている可能性があります)。[{e['id']}]")
        self.assertNotIn("nature_phrase_missing", codes(V.check(ok, self.doc)))


if __name__ == "__main__":
    unittest.main()
