"""星空のベストの並び star_order(2026-12-07 第2部。docs/brief-fields.md「ダイジェスト」)。通信しない。
見本は test_concierge_nature の棚(shelf_hl)とイキモノビヨリの見本(plan-1130)。"""
import copy
import unittest
from unittest import mock

from test_concierge_nature import ALL, build

from concierge import brief as B
from concierge import fallback as F
from concierge import verify as V
from concierge.common import config

PLAN_Q = "今週末のおすすめプランは?"
FRESH = "2026-11-24T09:00:00+09:00"


def with_digest(**kw):
    c = copy.deepcopy(config())
    c["concierge"]["digest"].update(kw)
    return mock.patch.object(B, "config", return_value=c)


def hours(f):
    return int(next((v["value"] for v in f["values"] if v["key"] == "clear_hours"), 0) or 0)


class ClearThenNear(unittest.TestCase):
    def setUp(self):
        self.doc = build(self, PLAN_Q, ALL, "plan-1130", now=FRESH)
        self.dg = self.doc["digest"]
        self.S = {f["id"]: f for f in self.doc["stars"]["facts"]}

    def test_order_within_a_night_is_clear_then_near(self):
        self.assertEqual(self.dg["star_order"], "clear_then_near")
        picks = [self.S[i] for i in self.dg["stars"]]
        self.assertEqual(len(picks), self.dg["best_max"])
        for d in {f["date"] for f in picks}:
            mine = [f for f in picks if f["date"] == d]
            self.assertEqual(mine, sorted(mine, key=lambda f: (-hours(f), f["distance_km"])))
        nights = [f["date"] for f in picks]
        self.assertEqual(nights[:2], sorted(set(nights))[:2])                 # 夜をまたいで 1 件ずつ(今までどおり)

    def test_no_lift_and_no_two_within_dedup_km(self):
        picks = [self.S[i] for i in self.dg["stars"]]
        self.assertFalse(any(f["requires_lift_access"] for f in picks))
        km = config()["concierge"]["digest"]["star_clear_then_near"]["dedup_km"]
        for a in picks:
            for b in picks:
                if a is not b:
                    self.assertGreater(B.distance_km(a["lat"], a["lon"], b["lat"], b["lon"]), km)

    def test_added_sites_come_after_and_do_not_change_plans(self):
        added = [f for f in self.doc["stars"]["facts"] if f["selected_by"] == "digest"]
        self.assertTrue(added)                                                # 見本では夜ごとの上位の外から 1 件(城ヶ島)
        old = [f for f in self.doc["stars"]["facts"] if f["selected_by"] != "digest"]
        self.assertLess(max(int(f["id"][1:]) for f in old), min(int(f["id"][1:]) for f in added))
        with with_digest(star_order="night_rank"):
            before = build(self, PLAN_Q, ALL, "plan-1130", now=FRESH)
        self.assertEqual(before["plans"], self.doc["plans"])
        self.assertEqual([f["id"] for f in before["stars"]["facts"]], [f["id"] for f in old])
        self.assertEqual(self.doc["digest"]["combos"], before["digest"]["combos"])      # 合わせるなら の組は変えない

    def test_night_rank_keeps_the_old_choice(self):
        with with_digest(star_order="night_rank"):
            doc = build(self, PLAN_Q, ALL, "plan-1130", now=FRESH)
        S = {f["id"]: f for f in doc["stars"]["facts"]}
        self.assertEqual(doc["digest"]["star_order"], "night_rank")
        self.assertTrue(all(S[i]["selected_by"] == "top" for i in doc["digest"]["stars"]))
        self.assertFalse(any(f["selected_by"] == "digest" for f in doc["stars"]["facts"]))

    def test_fallback_and_a_star_with_distance_pass(self):
        fb = F.draft(self.doc)
        r = V.check(fb, self.doc)
        self.assertTrue(r["ok"], r["errors"])
        s = next(self.S[i] for i in self.dg["stars"] if self.S[i]["selected_by"] == "digest")
        self.assertIn(f"[{s['id']}]", fb)
        self.assertIn(s["distance_say"], fb)

    def test_named_question_has_no_digest_sites(self):
        doc = build(self, "今週末、鍋割山に登って星も見たい", ["登山・ハイキング", "星空"], "plan-1130", mountains=["鍋割山"], now=FRESH)
        self.assertFalse(any(f["selected_by"] == "digest" for f in (doc.get("stars") or {}).get("facts", [])))


if __name__ == "__main__":
    unittest.main()
