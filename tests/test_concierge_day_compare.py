"""日どうしの比べと雨を書く決まり(2026-12-07 第1部。docs/brief-fields.md「日どうしの比べ」・docs/answer-checks.md「日どうしの比べと雨」)。通信しない。
見本は test_concierge_nature の棚(shelf_hl)とイキモノビヨリの見本(plan-1130)。"""
import copy
import unittest
from datetime import date
from unittest import mock

from test_concierge_nature import ALL, build

from concierge import brief as B
from concierge import fallback as F
from concierge import verify as V
from concierge.common import config

PLAN_Q = "今週末のおすすめプランは?"
FRESH = "2026-11-24T09:00:00+09:00"
D1, D2 = date(2026, 12, 12), date(2026, 12, 13)


def _f(ds, rain, mid):
    v = {"key": "precip_wet_pct", "name": "雨天割合(活動時間)", "value": rain, "unit": "%", "say": [f"{B.num(rain)} %"]}
    r = B.round_to(rain, 1)
    if r != B.num(rain):
        v["say"].append(f"約{r} %")
    return {"date": ds, "selected_by": "top", "main_ok": True, "values": [v], "mountain_id": mid}


def _counts(*ds):
    return [{"date": d, "above": 3, "all": {"total": 0}} for d in ds]


class Verdicts(unittest.TestCase):
    def setUp(self):
        self.c = config()

    def run_(self, facts, by_day):
        return B._day_compare(facts, _counts("2026-12-12", "2026-12-13"), by_day, [D1, D2], self.c)

    def test_rain_gap_picks_the_drier_day(self):
        fs = [_f("2026-12-12", 26.1, "a"), _f("2026-12-12", 30.3, "b"), _f("2026-12-13", 0, "c"), _f("2026-12-13", 0.3, "d")]
        x = self.run_(fs, {"2026-12-12": fs[:2], "2026-12-13": fs[2:]})
        self.assertEqual((x["verdict"], x["lead"]), ("rain", "2026-12-13"))
        self.assertIn("12月13日(日)のほうが条件が良い見込みです", x["text"])
        self.assertIn("12月12日(土)が 約26 %〜約30 %", x["text"])          # 書いてよい表記の約の形を並べるだけ
        self.assertIn("12月13日(日)が 約0 %", x["text"])

    def test_small_gap_is_even(self):
        fs = [_f("2026-12-12", 10, "a"), _f("2026-12-13", 20, "b")]
        x = self.run_(fs, {"2026-12-12": fs[:1], "2026-12-13": fs[1:]})
        self.assertEqual((x["verdict"], x["lead"]), ("even", None))
        self.assertEqual(x["text"], "山の条件は、12月12日(土)と12月13日(日)で大きな差はありません。")

    def test_a_day_without_mountains_is_said_instead_of_even(self):
        """すすめられる山が 0 座の日があれば「大きな差はありません」と書かない(本人の決定 2026-12-16)。"""
        d3 = date(2026, 12, 14)
        fs = [_f("2026-12-12", 10, "a"), _f("2026-12-13", 20, "b")]
        x = B._day_compare(fs, _counts("2026-12-12", "2026-12-13"), {"2026-12-12": fs[:1], "2026-12-13": fs[1:], "2026-12-14": []}, [D1, D2, d3], self.c)
        self.assertEqual((x["verdict"], x["lead"]), ("even", None))
        self.assertEqual(x["text"], "12月14日(月)は、すすめられる山がありません。")

    def test_only_one_day_with_mountains(self):
        fs = [_f("2026-12-13", 50, "b")]
        x = self.run_(fs, {"2026-12-12": [], "2026-12-13": fs})
        self.assertEqual((x["verdict"], x["lead"]), ("only", "2026-12-13"))
        self.assertIn("12月12日(土)は、すすめられる山がありません", x["text"])

    def test_one_day_or_no_mountains_gives_nothing(self):
        fs = [_f("2026-12-12", 10, "a")]
        self.assertIsNone(B._day_compare(fs, _counts("2026-12-12"), {"2026-12-12": fs}, [D1], self.c))
        self.assertIsNone(self.run_([], {"2026-12-12": [], "2026-12-13": []}))


class InBrief(unittest.TestCase):
    def test_digest_brief_has_the_line_last_and_the_rule(self):
        doc = build(self, PLAN_Q, ALL, "plan-1130", now=FRESH)
        x = doc["day_compare"]
        self.assertEqual(x["verdict"], "even")
        self.assertEqual(doc["lines"]["day_compare"]["text"], x["text"])
        winter = {x["id"] for x in doc["lines"].get("winter") or []}            # 冬の通行止めの文(2026-12-07 夜 第1部)は、さらにあとに番号を振る
        n = max(int(v["id"][1:]) for v in V.Ctx(doc).lines if v["id"] not in winter)
        self.assertEqual(doc["lines"]["day_compare"]["id"], f"L{n}")          # 前からある文の番号を変えない(いちばんあと)
        self.assertEqual(doc["limits"]["wet_mention_pct"], 20)
        self.assertIn("日どうしの比べ", B.render_md(doc))

    def test_rain_verdict_puts_the_lead_day_first_in_the_digest(self):
        c = copy.deepcopy(config())
        c["concierge"]["brief"]["day_compare"]["rain_gap_points"] = 1
        with mock.patch.object(B, "config", return_value=c):
            doc = build(self, PLAN_Q, ALL, "plan-1130", now=FRESH)
        self.assertEqual((doc["day_compare"]["verdict"], doc["day_compare"]["lead"]), ("rain", "2026-11-29"))
        first = next(f for f in doc["facts"] if f["id"] == doc["digest"]["mountains"][0])
        self.assertEqual(first["date"], "2026-11-29")

    def test_named_question_has_no_day_compare(self):
        doc = build(self, "今週末、高尾山はどう?", ["登山・ハイキング"], "plan-1130", mountains=["高尾山"])
        self.assertNotIn("day_compare", doc)
        self.assertNotIn("day_compare", doc["lines"])


class Checks(unittest.TestCase):
    def setUp(self):
        self.doc = build(self, PLAN_Q, ALL, "plan-1130", now=FRESH)
        self.fb = F.draft(self.doc)

    def test_fallback_passes(self):
        r = V.check(self.fb, self.doc)
        self.assertTrue(r["ok"], r["errors"])
        self.assertIn(self.doc["lines"]["day_compare"]["text"], r["final"])

    def test_digest_without_the_line_stops(self):
        dl = self.doc["lines"]["day_compare"]
        bad = self.fb.replace(f"{dl['text']}[{dl['id']}]\n", "")
        self.assertIn("line_missing", {e["code"] for e in V.check(bad, self.doc)["errors"]})

    def test_digest_line_in_the_wrong_place_stops(self):
        dl = self.doc["lines"]["day_compare"]
        rows = self.fb.split("\n")
        i = rows.index(f"{dl['text']}[{dl['id']}]")
        rows.insert(i + 3, rows.pop(i))
        self.assertIn("day_compare_place", {e["code"] for e in V.check("\n".join(rows), self.doc)["errors"]})

    def test_wet_line_without_rain_stops_and_lines_without_figures_do_not(self):
        rows_all = self.fb.split("\n")
        wet = next(f for f in self.doc["facts"] if B.wet_must(f, 20)
                   and any(f"[{f['id']}]" in r and B._wet_value(f)["say"][0] in r and "[C" not in r for r in rows_all))      # 理由の文 [C…] を足した行は山の印だけの行でない(2026-12-07 第4部)
        v = B._wet_value(wet)
        rows = [r for r in rows_all if f"[{wet['id']}]" in r and v["say"][0] in r]
        self.assertTrue(rows)
        bad = self.fb.replace(f"雨天割合(活動時間)は{v['say'][0]}、", "")
        errs = [e for e in V.check(bad, self.doc)["errors"] if e["code"] == "wet_missing"]
        self.assertTrue(errs)
        self.assertTrue(all(v["say"][0] in e["fix"] for e in errs))
        self.assertFalse([e for e in V.check(self.fb, self.doc)["errors"] if e["code"] == "wet_missing"])


if __name__ == "__main__":
    unittest.main()
