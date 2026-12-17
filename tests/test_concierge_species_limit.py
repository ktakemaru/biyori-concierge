"""花・生きものの種類を名指しした質問の、名所の数の上限(2026-12-17。本人の決定)。作り物の資料だけ。通信しない。"""
import copy
import shutil
import unittest

from concierge_helpers import base_with_shelf
from helpers import FIX

from concierge import brief as B
from concierge import fallback as F
from concierge import verify as V
from concierge.common import brief_schema_errors, config, parse_now

NOW = "2026-12-03T12:00:00+09:00"              # 今週末は 12/5(土)・12/6(日)


def spot(name, km, season, **kw):
    """種の名所(イキモノビヨリの basis: species)。"""
    return {"subject": "flowers", "rank": None, "name": name, "basis": "species", "theme": "ロウバイ", "season": season, "distance_km": km,
            "distance_text": f"直線で約{km}km", "prefecture": "試験県", "city": "試験市", **kw}


def typical(i, name, season, sp="ロウバイ"):
    return {"id": f"F{i:03d}", "kind": "typical", "place": name, "content": f"{name}(試験県): {sp}の例年の時期 {season}(見られる種: {sp})", "source": "試験県",
            "source_class": "official"}


SPOTS = [spot("遠い園(作り物)", 95, "1月上旬〜3月下旬"), spot("い園(作り物)", 40, "1月中旬〜2月下旬"), spot("あ園(作り物)", 30, "1月〜2月"),
         spot("え園(作り物)", 60, "1月中旬〜2月上旬"), spot("う園(作り物)", 50, "12月上旬〜2月下旬"), spot("お園(作り物)", 70, "1月下旬〜2月下旬")]
PARK = {"subject": "flowers", "rank": 1, "name": "花の公園(作り物)", "basis": "current", "theme": None, "season": None, "distance_km": 33,
        "distance_text": "直線で約33km", "prefecture": "試験県", "city": "試験市", "current_state": "状態不明", "current_date": "2026-12-01"}
FACTS = [typical(1, PARK["name"], "12月下旬〜2月中旬")]


def ikimono(cands, facts=(), **kw):
    return {"schema": "ikimonobiyori-guide-brief/1", "id": "t", "now": NOW, "origin": "東京", "dates": {"periods": [["2026-12-05", "2026-12-06"]]},
            "route": "plan", "candidates": copy.deepcopy(list(cands)), "facts": list(facts), **kw}


class Base(unittest.TestCase):
    def setUp(self):
        self.base = base_with_shelf(self, shelf=False)
        shutil.copytree(FIX / "shelf_hl", self.base / "shelf")

    def build(self, ib, interest=("花",)):
        nat = {"brief": ib, "problem": None, "wildflower": lambda site, month: None, "source": "sample"}
        doc = B.build(question="ロウバイを見に行きたい", when="今週末", interest=list(interest), now=parse_now(NOW), base=self.base, nature=nat)
        self.assertEqual(brief_schema_errors(doc), [])
        return doc

    def names(self, doc):
        return [f["name"].replace("(作り物)", "") for f in doc["nature"]["facts"]]


class Limit(Base):
    def test_species_question_has_six(self):
        """並びは今のまま: 今年の現況のある名所 → 例年の時期の中 → 時期の外(近い順)。7 件のうち 6 件。"""
        doc = self.build(ikimono([*SPOTS, PARK], FACTS))
        self.assertEqual(self.names(doc), ["花の公園", "う園", "あ園", "い園", "え園", "お園"])
        self.assertEqual(doc["nature"]["asked_species"], ["ロウバイ"])
        self.assertEqual(doc["limits"]["nature_top_species_question"], 6)
        self.assertEqual(doc["limits"]["nature_top_per_day"], 3)
        self.assertEqual(doc["nature"]["facts"][0]["species_season"], "12月下旬〜2月中旬")
        self.assertIn("ロウバイの例年の時期: 12月下旬〜2月中旬(上の今年の現況・見込みは、ほかの花・鳥のものかもしれない。", B.render_md(doc))

    def test_other_questions_are_as_before(self):
        """種の名所の印が無い質問(「花のおすすめ」)は 3 件のまま。花の名前のある候補だけが案になる。"""
        parks = [dict(PARK, name=f"公園{i}(作り物)", rank=i, current_state="見頃", current_date="2026-12-01") for i in range(1, 8)]
        facts = [{"id": f"F{i:03d}", "kind": "current", "place": f"公園{i}(作り物)", "content": f"公園{i}(作り物): サザンカは見頃", "observed": "2026-12-01",
                  "source": "試験県", "source_class": "official"} for i in range(1, 8)]
        doc = self.build(ikimono(parks, facts))
        self.assertEqual(self.names(doc), ["公園1", "公園2", "公園3"])
        self.assertNotIn("asked_species", doc["nature"])
        self.assertNotIn("nature_top_species_question", doc["limits"])

    def test_place_records_are_not_the_mark(self):
        """場所を名指しした質問の、その場所の記録から入った候補(season の項目が無い)は、種の質問の印に数えない。"""
        rows = [{k: v for k, v in s.items() if k != "season"} for s in SPOTS]
        self.assertNotIn("asked_species", self.build(ikimono(rows))["nature"])
        self.assertEqual(self.build(ikimono(rows, route="species_dated"))["nature"]["asked_species"], ["ロウバイ"])

    def test_state_of_other_flowers_is_not_the_species(self):
        """公園のほかの花の「見頃」を、聞かれた種の状態として書くと止まる。例年の時期は書ける。"""
        park = dict(PARK, current_state="見頃", current_date="2026-12-01")
        cur = {"id": "F009", "kind": "current", "place": PARK["name"], "content": f"{PARK['name']}: 秋のお花が見頃を迎えています", "observed": "2026-12-01",
               "source": "試験県", "source_class": "official"}
        for facts, hit in (([*FACTS, cur], True), ([*FACTS, dict(cur, content=f"{PARK['name']}: ロウバイが見頃を迎えています")], False)):
            doc = self.build(ikimono([*SPOTS, park], facts))
            na = doc["lines"]["nature_attribution"]
            for text, bad in (("12月1日時点で、花の公園(作り物)のロウバイは見頃でした。[E001]", hit), ("花の公園(作り物)のロウバイは、例年は12月下旬〜2月中旬が見頃です。[E001]", False)):
                with self.subTest(text, hit=hit):
                    r = V.check(f"{text}\n\n{na['text']}[{na['id']}]\n\n[おすすめ] なし", doc)
                    self.assertEqual("nature_species_state" in {e["code"] for e in r["errors"]}, bad, r["errors"])

    def test_value_is_in_config(self):
        c = config()["concierge"]["nature"]
        self.assertEqual((c["top_per_day"], c["top_species_question"]), (3, 6))


class More(Base):
    """上限で載せられなかった名所の 1 行(決まった文 nature_more)。"""

    def doc(self, n_more=0):
        extra = [spot(f"か{i}園(作り物)", 100 + i, "2月上旬〜2月下旬") for i in range(n_more)]
        return self.build(ikimono([*SPOTS, PARK, *extra], FACTS))

    def check(self, doc, row):
        """見本の答えに、1 行を足して照らす。"""
        e = doc["nature"]["facts"][1]
        na = doc["lines"]["nature_attribution"]
        text = "\n".join([f"{e['name']}は、例年は{e['season']}です。[{e['id']}]", "", row, "", f"{na['text']}[{na['id']}]", "", "[おすすめ] なし"])
        return V.check(text, doc)

    def test_line(self):
        doc = self.doc()
        self.assertEqual(doc["nature"]["more"], {"places": [{"name": "遠い園(作り物)", "season": "1月上旬〜3月下旬"}], "rest": 0})
        L = doc["lines"]["nature_more"]
        self.assertEqual(L["text"], "ほかに、遠い園(作り物)(例年1月上旬〜3月下旬)もあります。")
        self.assertIn(f"[{L['id']}](載せられなかった名所", B.render_md(doc))
        r = self.check(doc, f"{L['text']}[{L['id']}]")
        self.assertTrue(r["ok"], r["errors"])
        self.assertIn(L["text"], r["final"].split("\n"))
        self.assertTrue(V.check(F.draft(doc), doc)["ok"])                              # 写すかどうかは自由(控えの文には無い)

    def test_same_place_is_not_another(self):
        doc = self.build(ikimono([*SPOTS, PARK, spot("あ園", 120, "1月〜2月")], FACTS))
        self.assertEqual([x["name"] for x in doc["nature"]["more"]["places"]], ["遠い園(作り物)"])

    def test_three_names_and_the_rest(self):
        self.assertEqual(self.doc(4)["lines"]["nature_more"]["text"],
                         "ほかに、遠い園(作り物)(例年1月上旬〜3月下旬)・か0園(作り物)(例年2月上旬〜2月下旬)・か1園(作り物)(例年2月上旬〜2月下旬)、ほか 2 か所もあります。")

    def test_only_what_the_brief_has(self):
        doc = self.doc()
        L = doc["lines"]["nature_more"]
        for row, code in ((L["text"].replace("1月上旬", "12月上旬") + f"[{L['id']}]", "line_altered"),
                          (L["text"].replace("1月上旬", "12月上旬"), "nature_more_altered"),
                          ("ほかに、架空の庭(例年1月〜2月)もあります。", "nature_more_altered")):
            with self.subTest(row):
                self.assertIn(code, {e["code"] for e in self.check(doc, row)["errors"]})

    def test_no_line_when_nothing_is_dropped(self):
        for ib in (ikimono(SPOTS[:5], FACTS), ikimono([PARK], FACTS)):
            doc = self.build(ib)
            self.assertNotIn("nature_more", doc["lines"])
            self.assertNotIn("more", doc["nature"])


if __name__ == "__main__":
    unittest.main()
