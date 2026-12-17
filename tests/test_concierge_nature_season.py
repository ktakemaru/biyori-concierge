"""例年の時期の外の種の名所を、外さずに下げる(2026-12-16 の指示書 第6部。仮置き)。作り物の資料だけ。通信しない。"""
import sys
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from concierge import brief as B  # noqa: E402
from concierge import nature as NT  # noqa: E402
from concierge.common import config  # noqa: E402

DAYS = [date(2026, 12, 19), date(2026, 12, 20)]
ORG = {"name": "東京", "lat": 35.68, "lon": 139.76}


def cand(name, km, season=None, species="梅", **kw):
    return {"subject": "flowers", "rank": None, "name": name, "basis": "species", "theme": species, "season": season,
            "distance_km": km, "distance_text": f"直線で約{km}km", "prefecture": "試験県", "city": "試験市", **kw}


def pool(cands, facts=()):
    ib = {"id": "t", "now": "2026-12-16T09:00:00+09:00", "origin": "東京", "dates": {"periods": [[d.isoformat() for d in DAYS]]},
          "candidates": cands, "facts": list(facts)}
    nd, _gaps = NT.select({"brief": ib}, ["flowers"], DAYS, ORG, config(), B)
    return nd


class Lowering(unittest.TestCase):
    def test_out_of_season_goes_last_but_stays(self):
        nd = pool([cand("時期の外(作り物)", 3, "2月上旬〜3月上旬"), cand("時期の中(作り物)", 50, "12月上旬〜1月下旬"), cand("読めない(作り物)", 60, "冬"),
                   cand("現況あり(作り物)", 70, "2月〜3月", current_state="咲き始め", current_date="2026-12-14")])
        self.assertEqual([f["name"] for f in nd["pool"]], ["時期の中(作り物)", "読めない(作り物)", "現況あり(作り物)", "時期の外(作り物)"])
        self.assertEqual([NT.lowered(f) for f in nd["pool"]], [False, False, False, True])

    def test_second_season_in_the_facts_counts(self):
        f = {"id": "F001", "kind": "typical", "place": "二季(作り物)", "content": "二季(作り物)(試験県): 冬桜の例年の時期 11月中旬〜12月下旬(見られる種: 冬桜)"}
        g = {"id": "F002", "kind": "typical", "place": "二季(作り物)", "content": "二季(作り物)(試験県): 梅の例年の時期 1月上旬〜2月下旬"}
        p = pool([cand("二季(作り物)", 3, "4月上旬〜4月中旬", "冬桜")], [f, g])["pool"][0]
        self.assertEqual((p["season"], p["in_season"]), ("4月上旬〜4月中旬・11月中旬〜12月下旬", True))

    def test_peak_in_parentheses_is_not_the_season(self):
        p = pool([cand("白鳥の沼(作り物)", 3, "3月上旬頃まで(数が多いのは1月下旬〜2月上旬)", "ハクチョウ")])["pool"][0]
        self.assertIsNone(p["in_season"])
        self.assertFalse(NT.lowered(p))

    def test_words_for_the_season(self):
        p = pool([cand("時期の外(作り物)", 3, "例年2月上旬〜3月上旬")])["pool"][0]
        self.assertIn("例年は2月上旬〜3月上旬", p["say"])

    def test_near_place_prefers_the_one_in_season(self):
        pt = {"coord_precision": "point"}
        nd = pool([cand("時期の外(作り物)", 3, "2月上旬〜3月上旬", lat=35.700, lon=139.70, **pt), cand("時期の中(作り物)", 50, "12月上旬〜1月下旬", lat=35.705, lon=139.72, **pt)])
        self.assertEqual(NT.for_star(nd, {"lat": 35.70, "lon": 139.70}, B, config())[0]["name"], "時期の中(作り物)")

    def test_past_leaves_lowered_by_ikimono_stay_low(self):
        """イキモノビヨリが時期を過ぎた紅葉として下げた候補(out_of_season)を、rank で並べ直しても先頭に戻さない。外さない(2026-12-17 の I3)。"""
        def leaf(name, rank, date_, **kw):
            return {"subject": "autumn_leaves", "rank": rank, "name": name, "basis": "current", "distance_km": 10, "distance_text": "直線で約10km",
                    "prefecture": "試験県", "city": "試験市", "current_state": "色づき始め", "current_date": date_, **kw}
        cands = [leaf("先週の紅葉(作り物)", 2, "2026-12-14"), leaf("古い紅葉(作り物)", 1, "2026-10-31", out_of_season=True)]
        ib = {"id": "t", "now": "2026-12-16T09:00:00+09:00", "origin": "東京", "dates": {"periods": [[d.isoformat() for d in DAYS]]}, "candidates": cands, "facts": []}
        nd, _gaps = NT.select({"brief": ib}, ["autumn_leaves"], DAYS, ORG, config(), B)
        self.assertEqual([f["name"] for f in nd["pool"]], ["先週の紅葉(作り物)", "古い紅葉(作り物)"])
        nd["facts"] = list(nd["pool"])
        self.assertNotIn(NT.SEASON_RULE, NT.rules_for(nd))      # 「例年は○月」の決まりは、種の名所だけ

    def test_rule_only_when_a_lowered_place_is_used(self):
        nd = pool([cand("時期の外(作り物)", 3, "2月上旬〜3月上旬")])
        self.assertNotIn(NT.SEASON_RULE, NT.rules_for(nd))
        nd["facts"] = list(nd["pool"])
        self.assertIn(NT.SEASON_RULE, NT.rules_for(nd))


if __name__ == "__main__":
    unittest.main()
