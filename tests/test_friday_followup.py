"""金曜のフォローアップの変化点(concierge/followup.py。試作)。見本の棚(tests/fixtures/shelf)から作った資料 2 組で確かめる。通信しない。"""
import copy
import unittest

from concierge_helpers import base_with_shelf, build, edit_json, fact, make_hazard

from concierge import followup as U

SAT, SUN = "2026-10-17", "2026-10-18"
WED = "2026-10-15T08:00:00+09:00"


def _score(ids, day, value):
    """見本の棚の、山 ids・日 day の点数を value にする。"""
    def fn(shelf_dir):
        def f(d):
            for p in d["proposals"]:
                if p["id"] in [f"yamabiyori:explore:{day}:{m}" for m in ids]:
                    p["suitability"]["score"]["value"] = value
        edit_json(shelf_dir / "proposals" / "yamabiyori.json", f)
    return fn


def _both(*fns):
    def fn(shelf_dir):
        for f in fns:
            f(shelf_dir)
    return fn


class Followup(unittest.TestCase):
    def setUp(self):
        self.wed = build(base_with_shelf(self), now=WED)
        self.sat = [f for f in self.wed["facts"] if f["date"] == SAT]
        self.ids = [f["mountain_id"] for f in self.sat]
        self.picks = [f["id"] for f in self.sat[:2]]

    def friday(self, edit=None, **kw):
        return build(base_with_shelf(self, edit=edit), now=WED, **kw)

    def test_no_change(self):
        r = U.compare(self.wed, copy.deepcopy(self.wed), self.picks)
        self.assertIs(r["changed"], False)
        self.assertEqual([(i["verdict"], i["score_change"], i["hazard_changes"], i["reasons"], i["alternatives"]) for i in r["items"]],
                         [(U.GO, 0, [], [], [])] * 2)
        self.assertEqual((r["recommended"], r["day"]["swapped"]), ([], False))
        self.assertEqual(r["data_time"]["friday"], self.wed["shelf"]["data_time"])

    def test_day_is_swapped(self):
        """水曜は土曜だけ、金曜は日曜だけがすすめられる → 良い日が入れ替わり、同じ山の日曜へずらす。"""
        wed = self.friday(_score(self.ids, SUN, 50.0))
        fri = self.friday(_score(self.ids, SAT, 50.0))
        self.assertEqual((wed["day_compare"]["lead"], fri["day_compare"]["lead"]), (SAT, SUN))
        picks = [f["id"] for f in wed["facts"] if f["date"] == SAT][:2]
        named = self.friday(_score(self.ids, SAT, 50.0), mountains=[f["name"] for f in wed["facts"] if f["id"] in picks])
        r = U.compare(wed, fri, picks, friday_named=named)
        self.assertIs(r["changed"], True)
        self.assertTrue(r["day"]["swapped"])
        for i in r["items"]:
            self.assertEqual(i["reasons"], ["score_below_base", "good_day_swapped"])
            self.assertEqual((i["verdict"], i["shift_to"]["date"], i["shift_to"]["mountain_id"]), (U.SHIFT, SUN, i["wednesday"]["mountain_id"]))
            self.assertTrue(1 <= len(i["alternatives"]) <= 2)
        self.assertEqual({d["date"] for d in r["recommended"]}, {SAT, SUN})

    def test_outside_the_friday_brief_is_unknown(self):
        """名指しの資料を渡さないと、基準点未満に落ちた山の点数は分からない → 「行く」とも「見送る」とも言わない。"""
        fri = self.friday(_score(self.ids, SAT, 50.0))
        r = U.compare(self.wed, fri, self.picks)
        self.assertEqual([(i["verdict"], i["friday"], i["reasons"]) for i in r["items"]], [(None, None, ["not_in_friday"])] * 2)
        self.assertIsNone(r["changed"])

    def test_hazard_skips_when_no_other_day(self):
        """土曜に強風危険・日曜は基準点未満 → 見送る。代替案は同じ日の別の山。"""
        top = self.sat[0]["mountain_id"]
        fri = self.friday(_both(make_hazard(top, SAT), _score([top], SUN, 50.0)))
        i = U.compare(self.wed, fri, self.picks[:1])["items"][0]
        self.assertEqual((i["reasons"], i["verdict"], i["shift_to"]), (["hazard_hard"], U.SKIP, None))
        self.assertIn({"hazard": "強風", "wednesday": None, "friday": "危険"}, i["hazard_changes"])
        self.assertTrue(i["alternatives"])
        self.assertNotIn(top, [a["mountain_id"] for a in i["alternatives"]])

    def test_base_is_an_argument(self):
        self.assertEqual(U.compare(self.wed, self.wed, self.picks)["base"], self.sat[0]["threshold"])
        i = U.compare(self.wed, self.wed, self.picks[:1], base=self.sat[0]["score"] + 1)["items"][0]
        self.assertEqual((i["reasons"], i["verdict"]), (["score_below_base"], U.SKIP))

    def test_inputs_are_not_changed_and_days_must_overlap(self):
        a, b = copy.deepcopy(self.wed), copy.deepcopy(self.wed)
        U.compare(a, b, [*self.picks, "S001"])
        self.assertEqual((a, b), (self.wed, self.wed))
        self.assertEqual(U.compare(a, b, ["S001"])["not_judged"], ["S001"])
        for d in b["when"]["days"]:
            d["date"] = d["date"].replace("2026-10", "2026-11")
        with self.assertRaises(ValueError):
            U.compare(a, b, self.picks)


if __name__ == "__main__":
    unittest.main()
