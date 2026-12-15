"""生きものの候補を地図の小さいマークにする(nature.map_pool。本人の決定 2026-12-15)。通信しない。"""
import helpers  # noqa: F401  出発地の前提(横浜)の固定
import unittest
from datetime import date

from test_concierge_map_html import marks
from test_concierge_nature import ALL, base_hl, build, sample

from concierge import brief as B
from concierge import map_html as MH
from concierge import nature as NT

DEC = [date(2026, 12, 19), date(2026, 12, 20)]


def cand(name, **kw):
    return {"name": name, "subject": "flowers", "rank": None, "distance_km": 20, "distance_text": "直線で約20km", "lat": 35.5, "lon": 139.5,
            "place_id": f"x:{name}", "basis": "species", "season": None, "current_state": None, "current_date": None, **kw}


def with_species(nat, *cands):
    nat["brief"]["candidates"] = list(nat["brief"]["candidates"]) + list(cands)
    return nat


class Season(unittest.TestCase):
    def test_spans(self):
        self.assertFalse(NT.in_season("1月中旬〜3月下旬", DEC))
        self.assertTrue(NT.in_season("12月中旬〜2月下旬", DEC))
        self.assertTrue(NT.in_season("11〜2月", DEC))
        self.assertTrue(NT.in_season("10月下旬〜12月下旬・4月上旬〜4月中旬", DEC))
        self.assertFalse(NT.in_season("梅は1月上旬から咲き始め2月下旬〜3月下旬頃まで", DEC))
        self.assertFalse(NT.in_season("2月", DEC))
        self.assertTrue(NT.in_season("12月中旬ごろ", DEC))
        self.assertFalse(NT.in_season("10月下旬〜12月中旬", [date(2026, 12, 21)]))

    def test_unreadable_is_none(self):
        for t in (None, "", "冬", "花は2月", "13月〜14月"):
            self.assertIsNone(NT.in_season(t, DEC), t)


class Pool(unittest.TestCase):
    def setUp(self):
        self.base = base_hl(self)
        nat = with_species(sample("plan"),
                           cand("試験の時期の中の園", season="11月上旬〜12月上旬", lat=34.95, lon=140.8),
                           cand("試験の時期の外の梅林", season="2月上旬〜3月上旬", lat=34.9, lon=140.8),
                           cand("試験の時期の外だが今年の現況のある園", season="2月上旬〜3月上旬", lat=34.85, lon=140.8, current_state="咲き始め", current_date="2026-11-27"),
                           cand("試験の時期が読めない園", season="冬"),
                           cand("試験の座標の無い園", season="11月上旬〜12月上旬", lat=None, lon=None))
        self.doc = build(self, "今週末のおすすめは?", ALL, base=self.base, nature=nat)
        self.n = self.doc["nature"]
        self.names = [x["name"] for x in self.n["map_pool"]]

    def test_candidates_are_kept_and_out_of_season_species_are_not(self):
        self.assertIn("試験の時期の中の園", self.names)
        self.assertIn("試験の時期の外だが今年の現況のある園", self.names)
        for x in ("試験の時期の外の梅林", "試験の時期が読めない園", "試験の座標の無い園"):
            self.assertNotIn(x, self.names)
        n = self.n["counts"]["map_pool"]
        self.assertEqual((n["shown"], n["out_of_season"], n["season_unknown"]), (len(self.names), 1, 1))
        self.assertGreaterEqual(n["no_coords"] + self.n["counts"]["excluded"].get("no_coords_for_origin", 0), 1)     # 出発地が違うときは、距離を測れない時点で外れる

    def test_rows_are_short_and_facts_are_unchanged(self):
        line = {x["name"]: x.get("line") for x in self.n["map_pool"]}
        self.assertEqual(line["試験の時期の中の園"], "例年の時期は11月上旬〜12月上旬")
        self.assertEqual(line["試験の時期の外だが今年の現況のある園"], "咲き始め(11/27時点)")
        self.assertFalse({f["name"] for f in self.n["facts"]} & set(self.names))       # 答えに使う事実とは重ならない
        for f in self.n["facts"]:
            self.assertFalse({"basis", "season", "in_season"} & set(f), f["name"])     # 種の名所でない事実の形は今までどおり
        self.assertNotIn("試験の時期の中の園", B.render_md(self.doc))                     # 書き手が読む資料の文には出さない

    def test_marks_are_small(self):
        e = self.n["facts"][0]
        html, info = MH.render_html(self.doc, [e["id"]], shelf_dir=self.base / "shelf", cards=[])
        tier = {m["name"]: m["tier"] for m in info["marks"]}
        self.assertEqual(tier[e["name"]], 1)
        self.assertEqual(tier["試験の時期の中の園"], 3)
        self.assertNotIn("試験の時期の外の梅林", html)
        m = next(x for x in marks(html) if x["n"].startswith("試験の時期の中の園"))
        self.assertEqual(m["tier"], "3")
        self.assertIn("生きものの候補を全部", html)
        self.assertNotIn("座標の無い園", html)

    def test_off_season_fact_near_a_star_is_not_marked_unless_picked(self):
        s = self.doc["stars"]["facts"][0]
        nat = with_species(sample("plan"), cand("試験の星の地点の隣の梅林", season="2月上旬〜3月上旬", lat=s["lat"], lon=s["lon"]))
        doc = build(self, "今週末のおすすめは?", ALL, base=self.base, nature=nat)
        hit = [f for f in doc["nature"]["facts"] if f["name"] == "試験の星の地点の隣の梅林"]
        html, info = MH.render_html(doc, [], shelf_dir=self.base / "shelf", cards=[])
        self.assertNotIn("試験の星の地点の隣の梅林", [m["name"] for m in info["marks"]])
        for f in hit:
            self.assertEqual((f["basis"], f["in_season"]), ("species", False))
            _, info = MH.render_html(doc, [f["id"]], shelf_dir=self.base / "shelf", cards=[])
            self.assertIn(f["name"], [m["name"] for m in info["marks"] if m["tier"] == 1])


if __name__ == "__main__":
    unittest.main()
