"""雲の予報を調べていない夜が続くときは 1 行にまとめる(本人の決定 2026-12-16)。通信しない。"""
import unittest

from test_concierge_stars import STARS, make

from concierge import fallback as F
from concierge import stars as ST
from concierge import verify as V


def night(ds, label, state="not_examined"):
    return {"date": ds, "label": label, "state": state}


class Runs(unittest.TestCase):
    def test_consecutive_nights_become_one_line(self):
        ns = [night("2026-12-29", "12月29日(火)の夜", "passed"), night("2026-12-30", "12月30日(水)の夜"), night("2026-12-31", "12月31日(木)の夜"),
              night("2027-01-01", "1月1日(金)の夜"), night("2027-01-02", "1月2日(土)の夜", "moon"), night("2027-01-03", "1月3日(日)の夜")]
        got = [ST.not_examined_text(r) for r in ST.not_examined_runs(ns)]
        self.assertEqual(got, ["12月30日〜1月1日の夜は、雲の予報をまだ調べていません。", "1月3日(日)の夜は、その夜の雲の予報は今回調べられていません。"])

    def test_answer_with_the_merged_line_passes_verify(self):
        d = make(self, "2026-12-12..2026-12-15", STARS)
        gaps = [g for g in d["gaps"] if g["kind"] == "star_not_examined"]
        self.assertEqual([g["text"] for g in gaps], ["12月12日〜12月15日の夜は、雲の予報をまだ調べていません。"])
        r = V.check(F.draft(d), d)
        self.assertTrue(r["ok"], r["errors"])
        self.assertEqual(r["final"].count("雲の予報をまだ調べていません"), 1)
        bad = V.check(F.draft(d).replace(gaps[0]["text"], "12月12日(土)の夜は、星のことは分かりません。"), d)
        self.assertIn("star_gap_missing", [e["code"] for e in bad["errors"]])


if __name__ == "__main__":
    unittest.main()
