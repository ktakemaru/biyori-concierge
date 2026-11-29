"""段階 4 のあとの直し(2026-11-30。指示書 biyori-stage4-followup)。通信しない・子プロセスを呼ばない。"""
import unittest

from concierge_helpers import NOW, base_with_shelf

from concierge import brief as B
from concierge.common import parse_now


def _f(mid, score, wind, km=10.0):
    return {"mountain_id": mid, "name": mid, "score": score, "hazard_level": None, "hazards": [], "distance_km": km,
            "values": [{"key": "ridge_wind_ms", "value": wind}], "say": []}


class ShownScoreTie(unittest.TestCase):
    """3-5(決定 9): 点数は小数 1 桁に丸めてから比べる(ヤマビヨリの shown_score と同じ round)。点数の値そのものは変えない。"""

    def test_tie_is_decided_at_one_decimal(self):
        a, b = _f("m001", 84.64, 6.0), _f("m002", 84.56, 2.0)          # どちらも 84.6 点 → 風の弱い m002 が先
        above = [a, b]
        B._set_ranks(above)
        self.assertEqual([f["mountain_id"] for f in above], ["m002", "m001"])
        self.assertEqual([(f["rank"], f["rank_ties"]) for f in above], [(1, 2), (1, 2)])
        self.assertIn("1位(同点 2 座)", a["say"])
        self.assertEqual((a["score"], b["score"]), (84.64, 84.56))

    def test_different_shown_scores_are_not_tied(self):
        a, b = _f("m001", 84.66, 6.0), _f("m002", 84.64, 2.0)          # 84.7 と 84.6
        above = [b, a]
        B._set_ranks(above)
        self.assertEqual([f["mountain_id"] for f in above], ["m001", "m002"])
        self.assertEqual([(f["rank"], f["rank_ties"]) for f in above], [(1, 1), (2, 1)])

    def test_same_round_as_yamabiyori(self):
        self.assertEqual(B.shown_score({"score": 84.65}), round(84.65, 1))


class NoStillUnavailable(unittest.TestCase):
    """3-7(決定 4 ウ): 生きもの・星を聞かれていない質問に「まだ使えません」を出さない。"""

    def test_mountain_only_and_mountain_star_questions(self):
        base = base_with_shelf(self)
        for interest in (None, ["登山・ハイキング"], ["星空"]):
            with self.subTest(interest=interest):
                doc = B.build(question="今週末どこ?", when="今週末", interest=interest, now=parse_now(NOW), base=base)
                texts = [g["text"] for g in doc["gaps"]]
                self.assertFalse([t for t in texts if "まだ使えません" in t], texts)
                self.assertFalse({"no_creatures", "no_stars_creatures"} & {g["kind"] for g in doc["gaps"]})


if __name__ == "__main__":
    unittest.main()
