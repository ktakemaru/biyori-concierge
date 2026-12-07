"""答えの地図(2026-12-07。docs/answer-map.md)。通信しない。
見本は test_concierge_nature の棚(shelf_hl)とイキモノビヨリの見本(plan-1130)の開いた質問の資料。"""
import copy
import json
import unittest
import xml.dom.minidom as XML
from pathlib import Path

from helpers import tmpdir
from test_concierge_nature import ALL, build

from concierge import map as MP
from concierge.common import dump_json, write_text

PLAN_Q = "今週末のおすすめプランは?"
FRESH = "2026-11-24T09:00:00+09:00"


def marks(svg):
    d = XML.parseString(svg)
    return [g for g in d.getElementsByTagName("g") if g.getAttribute("class") == "mark"]


def xy(g):
    t = g.getAttribute("transform")
    x, y = t[t.index("(") + 1:t.index(")")].split(",")
    return float(x), float(y)


class Base(unittest.TestCase):
    def setUp(self):
        self.doc = build(self, PLAN_Q, ALL, "plan-1130", now=FRESH)
        dg = self.doc["digest"]
        self.ids = dg["mountains"] + dg["stars"] + dg["nature"]
        self.land = MP.load_land()


class Map(Base):
    def test_svg_is_xml_with_one_mark_per_place_inside_the_frame(self):
        svg, info = MP.render(self.doc, self.ids, self.land)
        ms = marks(svg)
        self.assertEqual(sum(len(g.getAttribute("data-ids").split(",")) for g in ms), len(self.ids))       # すすめた id が全部、どれかのマークに
        self.assertEqual(len(ms), len(info["marks"]))
        for g in ms:
            x, y = xy(g)
            self.assertTrue(MP.FX0 + MP.MARK_R <= x <= MP.FX1 - MP.MARK_R and MP.FY0 + MP.MARK_R <= y <= MP.FY1 - MP.MARK_R, (x, y))
        self.assertIn("海岸線: Natural Earth", svg)
        self.assertNotIn("paint-order", svg)
        self.assertNotIn("href", svg)                                         # 外のファイル・フォント・地図サービスを読み込まない
        self.assertNotIn("http://www.w3.org/1999/xlink", svg)

    def test_same_input_same_output(self):
        a, _ = MP.render(self.doc, self.ids, self.land)
        b, _ = MP.render(copy.deepcopy(self.doc), list(self.ids), MP.load_land())
        self.assertEqual(a, b)

    def test_only_recommended_places_and_unknown_ids_are_ignored(self):
        svg, info = MP.render(self.doc, self.ids[:2] + ["Y999", "S999"], self.land)
        self.assertEqual([x for m in info["marks"] for x in m["ids"]], self.ids[:2])
        self.assertEqual(len(marks(svg)), 2)

    def test_default_frame_is_the_sample_scale(self):
        _, info = MP.render(self.doc, self.ids, self.land)
        self.assertFalse(info["expanded"])
        self.assertEqual(info["scale"], 170.0)
        svg, _ = MP.render(self.doc, self.ids, self.land)
        self.assertIn('r="188.1"', svg)                                       # 100 km(1 km ≒ 1.88 px)
        self.assertIn('r="376.1"', svg)

    def test_frame_grows_to_fit_a_far_place(self):
        doc = copy.deepcopy(self.doc)
        y = next(f for f in doc["facts"] if f["id"] == self.ids[0])
        y["lat"], y["lon"] = 34.0, 136.3                                    # 作り物: 既定の枠の外(紀伊半島の南)
        svg, info = MP.render(doc, self.ids, self.land)
        self.assertTrue(info["expanded"])
        self.assertLess(info["scale"], 170.0)
        for g in marks(svg):
            x, y_ = xy(g)
            self.assertTrue(MP.FX0 <= x <= MP.FX1 and MP.FY0 <= y_ <= MP.FY1)

    def test_places_without_coordinates_are_listed_below(self):
        doc = copy.deepcopy(self.doc)
        e = next(f for f in doc["nature"]["facts"] if f["id"] == self.doc["digest"]["nature"][0])
        e["lat"] = e["lon"] = None
        svg, info = MP.render(doc, self.ids, self.land)
        self.assertEqual(info["none"], [e["name"]])
        self.assertIn(f"地図に出せない場所: {e['name']}", svg)
        self.assertIn('height="724"', svg)                                    # 1 行ぶん高く

    def test_old_brief_without_mountain_coordinates_does_not_stop(self):
        doc = copy.deepcopy(self.doc)
        for f in doc["facts"]:
            f.pop("lat", None)
            f.pop("lon", None)
        svg, info = MP.render(doc, self.ids, self.land)
        names = {f["name"] for f in doc["facts"] if f["id"] in self.ids}
        self.assertEqual(set(info["none"]), names)
        self.assertIn("地図に出せない場所", svg)

    def test_no_land_data_gives_a_plain_diagram(self):
        d = tmpdir(self)
        self.assertIsNone(MP.load_land(Path(d) / "none.json"))
        svg, info = MP.render(self.doc, self.ids, None)
        self.assertFalse(info["background"])
        self.assertIn("背景の地図はありません(模式図)", svg)
        self.assertNotIn("Natural Earth", svg)
        XML.parseString(svg)

    def test_same_place_on_two_days_is_one_mark(self):
        y1 = next(f for f in self.doc["facts"] if f["id"] == self.ids[0])
        other = next((f for f in self.doc["facts"] if f["mountain_id"] == y1["mountain_id"] and f["date"] != y1["date"]), None)
        self.assertIsNotNone(other)
        svg, info = MP.render(self.doc, [y1["id"], other["id"]], self.land)
        self.assertEqual(len(info["marks"]), 1)
        self.assertEqual(sorted(info["marks"][0]["ids"]), sorted([y1["id"], other["id"]]))
        self.assertTrue(info["marks"][0]["label"].endswith("(土・日)"))

    def test_close_marks_are_spread_and_combos_joined(self):
        svg, info = MP.render(self.doc, self.ids, self.land)
        pts = [(m["x"], m["y"]) for m in info["marks"]]
        for i in range(len(pts)):
            for j in range(i + 1, len(pts)):
                d = ((pts[i][0] - pts[j][0]) ** 2 + (pts[i][1] - pts[j][1]) ** 2) ** 0.5
                self.assertGreaterEqual(d, 24 - 0.5)
        self.assertEqual(len(MP.pairs(self.doc, self.ids)), 0)                # ダイジェストの案の山・星を ids に入れていないので線は無い
        p = next(p for p in self.doc["plans"] if p["id"] == self.doc["digest"]["combos"][0])
        fr = {x["kind"]: x["fact"] for x in p["frames"]}
        self.assertEqual(MP.pairs(self.doc, [fr["mountain"], fr["stars"]]), [(fr["mountain"], fr["stars"])])

    def test_nature_kinds(self):
        kinds = {f["id"]: MP._kind(f["id"], f) for f in self.doc["nature"]["facts"]}
        self.assertTrue(set(kinds.values()) <= {"autumn_leaves", "flowers", "birds"})
        self.assertEqual(MP._kind("E9", {"subject": "mushrooms"}), "flowers")


class Picks(Base):
    def test_last_answer_is_used_only_for_its_own_brief(self):
        d = tmpdir(self)
        write_text(Path(d) / "last_answer.json", dump_json({"brief": "b1", "at": "x", "text": "t", "picks": ["Y001"]}))
        self.assertEqual(MP.picks_for("b1", d), (["Y001"], None))
        ids, why = MP.picks_for("b2", d)
        self.assertIsNone(ids)
        self.assertIn("--ids", why)
        self.assertEqual(MP.picks_for("b2", d, "Y003, S001"), (["Y003", "S001"], None))
        write_text(Path(d) / "last_answer.json", dump_json({"brief": "b1", "at": "x", "text": "t"}))
        self.assertIsNone(MP.picks_for("b1", d)[0])

    def test_land_json_is_small_and_has_its_source(self):
        d = json.loads((MP.HERE / "land.json").read_text(encoding="utf-8"))
        self.assertLessEqual((MP.HERE / "land.json").stat().st_size, 30 * 1024)
        self.assertEqual(d["bbox"], [136.0, 32.8, 142.8, 38.2])
        self.assertIn("naturalearthdata.com", d["source"]["terms"])
        self.assertIn("Natural Earth", (MP.HERE / "README.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
