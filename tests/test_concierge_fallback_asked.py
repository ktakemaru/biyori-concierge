"""控えの文: 種類を名指しした質問の名所と、名指しの場所に今年の記録が無いとき(2026-12-17。本人の決定 D13)。作り物の資料だけ。通信しない。"""
import unittest

from test_concierge_species_limit import FACTS, PARK, SPOTS, Base, ikimono

from concierge import brief as B
from concierge import fallback as F
from concierge import verify as V


class Species(Base):
    def test_places_of_the_species_are_in_the_text(self):
        doc = self.build(ikimono([*SPOTS, PARK], FACTS))
        r = V.check(F.draft(doc), doc)
        self.assertTrue(r["ok"], r["errors"])
        for f in doc["nature"]["facts"]:
            self.assertIn(f["name"], r["final"])
        self.assertIn("う園(作り物)(直線で約50km)のロウバイは、例年は12月上旬〜2月下旬です。", r["final"])
        self.assertIn(doc["lines"]["nature_more"]["text"], r["final"])

    def test_this_years_state_of_the_species_comes_first(self):
        cur = {"id": "F009", "kind": "current", "place": PARK["name"], "content": f"{PARK['name']}: ロウバイ: 開花中", "observed": "2026-12-01",
               "source": "試験県", "source_class": "official"}
        doc = self.build(ikimono([*SPOTS, PARK], [*FACTS, cur]))
        r = V.check(F.draft(doc), doc)
        self.assertTrue(r["ok"], r["errors"])
        self.assertIn("12月1日時点で、ロウバイが開花中でした。", r["final"])


def bird(name, rank, lat, lon, **kw):
    return {"subject": "birds", "rank": rank, "name": name, "basis": "current", "distance_km": 9, "distance_text": "直線で約9km", "prefecture": "試験県",
            "city": "試験市", "lat": lat, "lon": lon, **kw}


ASKED = bird("鳥の浜(作り物)", 2, 35.6, 139.9)
SEEN = {"id": "F001", "kind": "current", "place": "水辺園(作り物)", "content": "水辺園(作り物): レンジャーが36種を確認(カルガモ・オオバン)(12/2時点、試験園)", "observed": "2026-12-02",
        "source": "試験園", "source_class": "official"}


class NoRecord(Base):
    def doc(self, lat=35.6, this_year=False, facts=(SEEN,)):
        ib = ikimono([bird("水辺園(作り物)", 1, lat, 139.8), ASKED], facts,
                     asked_place=[{"name": ASKED["name"], "word": "鳥の浜", "candidates": [{"name": ASKED["name"], "facts": []}], "this_year": this_year}])
        return self.build(ib, ["野鳥"])

    def test_says_so_first_and_then_the_place_nearby(self):
        doc = self.doc()
        r = V.check(F.draft(doc), doc)
        self.assertTrue(r["ok"], r["errors"])
        a, b, c = (r["final"].index(x) for x in ("鳥の浜(作り物)の今年の記録を確認できていません。", "近くでは、次の名所があります。", "水辺園(作り物)(直線"))
        self.assertTrue(a < b < c)
        self.assertIn("名所の文より先に写す", B.render_md(doc))

    def test_far_place_is_not_nearby(self):
        doc = self.doc(lat=36.6)
        r = V.check(F.draft(doc), doc)
        self.assertTrue(r["ok"], r["errors"])
        self.assertNotIn("近くでは", r["final"])
        self.assertIn("ほかの場所では、次の名所があります。", r["final"])

    def test_no_line_when_there_is_a_record(self):
        mine = dict(SEEN, id="F002", place=ASKED["name"], content=f"{ASKED['name']}: 12種を確認(コガモ・オオバン)(12/2時点、試験園)")
        for doc in (self.doc(this_year=True), self.doc(facts=(SEEN, mine))):
            self.assertNotIn("nature_no_record", doc["lines"])
            self.assertNotIn("no_record", doc["nature"])


if __name__ == "__main__":
    unittest.main()
