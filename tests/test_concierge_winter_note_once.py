"""2026-12-18(長時間の作業 L5。仮): 登山の星の地点が 2 つ以上あっても、冬山・山小屋の注意は 1 回だけ書く。通信しない。
注意は同じ注意の地点のうち最初の地点の文(star_lifts)にだけ続け、その文の facts に同じ注意の地点の事実をすべて入れる。
どの地点を書いても、その文を写すことが求められる。見本の夜は 11 月なので、山小屋の注意は月の表だけを替えて通す。"""
import unittest
from unittest import mock

from test_concierge_star_access import Q_CLIMB
from test_concierge_stars import STARS, make, stars_edit

from concierge import fallback as F
from concierge import star_access as SA
from concierge import verify as V


def all_mountaineering(d):
    for x in d["site_index"]:
        x["access"] = "mountaineering"


class WinterNoteOnce(unittest.TestCase):
    def setUp(self):
        with mock.patch.object(SA, "HUT_MONTHS", (11,)):
            self.b = make(self, interest=STARS, q=Q_CLIMB, edit=stars_edit(all_mountaineering))
        self.L = self.b["lines"]["star_lifts"]
        self.mts = [f["id"] for f in self.b["stars"]["facts"] if f.get("access") == SA.MOUNTAINEERING]

    def test_note_once_in_the_lines_and_the_draft(self):
        self.assertGreaterEqual(len(self.mts), 2)
        texts = [x["text"] for x in self.L]
        self.assertEqual(sum(t.count(SA.WINTER_NOTE) for t in texts), 1)
        self.assertEqual(sum(t.count(SA.HUT_NOTE) for t in texts), 1)
        carrier = next(x for x in self.L if SA.WINTER_NOTE in x["text"])
        self.assertEqual(carrier["facts"], self.mts)
        for x in self.L:                                      # 地点ごとの「登山が必要」の文は今までどおり
            self.assertIn(SA.NOTE, x["text"])
        text = F.draft(self.b)
        self.assertEqual(text.count(SA.WINTER_NOTE), 1)
        r = V.check(text, self.b)
        self.assertTrue(r["ok"], r["errors"])

    def test_the_note_line_is_required_when_only_another_spot_is_written(self):
        carrier = next(x for x in self.L if SA.WINTER_NOTE in x["text"])
        other = next(x for x in self.L if x["fact"] != carrier["fact"])
        text = F.draft(self.b)
        self.assertIn(f"[{other['id']}]", text)
        bad = V.check("\n".join(ln for ln in text.split("\n") if f"[{carrier['id']}]" not in ln), self.b)
        self.assertFalse(bad["ok"])
        self.assertIn("line_missing", [e["code"] for e in bad["errors"]])



class PerNight(unittest.TestCase):
    """夜が 2 つあるときは、夜ごとに 1 回(ほかの夜だけを書いた答えに、書いていない夜の地点の文を求めない)。合成の事実。"""

    def fact(self, i, d):
        return {"id": f"S{i:03d}", "date": d, "label": f"{d}の夜", "name": f"地点{i}", "access": SA.MOUNTAINEERING,
                "winter_note": SA.WINTER_NOTE, "hut_note": SA.HUT_NOTE}

    def test_once_per_night(self):
        from concierge import stars as ST
        fs = [self.fact(1, "2026-12-19"), self.fact(2, "2026-12-19"), self.fact(3, "2026-12-20"), self.fact(4, "2026-12-20")]
        L = ST.mountaineering_lines(fs)
        carriers = [x for x in L if SA.WINTER_NOTE in x["text"]]
        self.assertEqual([x["facts"] for x in carriers], [["S001", "S002"], ["S003", "S004"]])
        self.assertEqual(sum(SA.HUT_NOTE in x["text"] for x in L), 2)
        self.assertTrue(all(SA.NOTE in x["text"] for x in L))

    def test_one_spot_a_night_is_unchanged(self):
        from concierge import stars as ST
        L = ST.mountaineering_lines([self.fact(1, "2026-12-19"), self.fact(2, "2026-12-20")])
        self.assertEqual([x["text"] for x in L], [f"{d}の夜の地点{i}は、{SA.NOTE}。{SA.WINTER_NOTE}。{SA.HUT_NOTE}。"
                                                  for i, d in ((1, "2026-12-19"), (2, "2026-12-20"))])
        self.assertFalse(any("facts" in x for x in L))


if __name__ == "__main__":
    unittest.main()
