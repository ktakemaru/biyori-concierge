"""星の地点を、棚のホシビヨリの答えの一覧の順 list_rank(近場の枠つき)で選ぶ(2026-12-18 本人の決定 10 番)。通信しない。
見本の棚は tests/fixtures/shelf_hl/(list_rank の欄が無い形)。欄のある棚は、この見本に作り物の list_rank を足して作る。"""
import unittest

from test_concierge_highlights import BOTH, make, stars_edit

from concierge import stars as ST
from concierge.common import brief_schema_errors

NIGHT = "2026-11-28"


def add_list_rank(order):
    """その夜の、条件を通った主軸の地点に list_rank を付ける(order(地点の並び)→ 1 から。ほかは null)。"""
    def fn(d):
        for r in d["requested_nights"]:
            if r["night_date"] != NIGHT:
                continue
            main = [s for s in r["sites"] if s["status"] == "passed" and s["is_primary"]]
            for s in r["sites"]:
                s["list_rank"] = None
            for i, s in enumerate(order(main), 1):
                s["list_rank"] = i
    return stars_edit(fn, modes=("stars", "milkyway"))


def tops(doc):
    return [f for f in doc["stars"]["facts"] if f["selected_by"] == "top" and f["date"] == NIGHT]


class Key(unittest.TestCase):
    def test_list_rank_comes_before_rank_and_night_rank(self):
        f = lambda sid, lr, rank, nr, km: {"group": "primary", "rank": rank, "site_id": sid, "night_rank": nr,  # noqa: E731
                                           **({} if lr is None else {"list_rank": lr}), "km": km}
        xs = [f("a", None, 1, 1, 1.0), f("b", 2, None, 9, 9.0), f("c", 1, None, 20, 99.0), f("d", None, None, 2, 5.0)]
        self.assertEqual([x["site_id"] for x in sorted(xs, key=lambda x: ST.site_key(x, x["km"]))], ["c", "b", "a", "d"])

    def test_without_list_rank_the_key_keeps_the_old_order(self):
        f = lambda sid, rank, nr, km: {"group": "primary", "rank": rank, "site_id": sid, "night_rank": nr, "km": km}  # noqa: E731
        xs = [f("a", None, None, 1.0), f("b", None, 3, 9.0), f("c", 7, 1, 50.0), f("d", None, 2, 99.0), f("e", 2, 9, 80.0)]
        self.assertEqual([x["site_id"] for x in sorted(xs, key=lambda x: ST.site_key(x, x["km"]))], ["e", "c", "d", "b", "a"])


class Brief(unittest.TestCase):
    def test_the_shelf_list_order_is_used(self):
        # 作り物: その夜の順位の逆順を一覧の順にする(ホシビヨリの一覧の順が、コンシェルの今までの並びと違う形)
        doc = make(self, edit=add_list_rank(lambda main: sorted(main, key=lambda s: -s["night_rank"])))
        self.assertEqual(brief_schema_errors(doc), [])
        top = tops(doc)
        self.assertTrue(top)
        self.assertEqual([f["list_rank"] for f in top], sorted(f["list_rank"] for f in top))
        self.assertEqual([f["night_rank"] for f in top], sorted((f["night_rank"] for f in top), reverse=True))

    def test_a_shelf_without_the_field_gives_the_same_brief(self):
        old = make(self)
        self.assertTrue(all("list_rank" not in f for f in old["stars"]["facts"]))
        same = make(self, edit=add_list_rank(lambda main: sorted(main, key=lambda s: s["night_rank"])))
        drop = lambda doc: [{k: v for k, v in f.items() if k != "list_rank"} for f in doc["stars"]["facts"]]  # noqa: E731
        self.assertEqual(drop(old), drop(same))           # 一覧の順が今までの並びと同じなら、選ぶ地点も並びも同じ

    def test_stars_near_a_mountain_are_chosen_as_before(self):
        # 「合わせるなら」の山が起点の案で、山の近くから選ぶ星は今までの並びのまま(指示書 10 番: 今回は変えない)。
        # 同じ地点が夜ごとの上位にも入ると selected_by は top のままなので、案ごとの (山, 星の地点) で比べる
        def pairs(doc):
            facts = {f["id"]: f for f in doc["facts"]} | {f["id"]: f for f in doc["stars"]["facts"]}
            out = []
            for p in doc["plans"]:
                fr = {x["kind"]: x["fact"] for x in p["frames"]}
                if p["main"]["kind"] == "mountain":
                    out.append((p["date"], facts[fr["mountain"]]["mountain_id"], fr["stars"] and facts[fr["stars"]]["site_id"]))
            return out
        old = make(self, interest=BOTH)
        new = make(self, interest=BOTH, edit=add_list_rank(lambda main: sorted(main, key=lambda s: -s["night_rank"])))
        self.assertTrue(any(s for _d, _m, s in pairs(old)))
        self.assertEqual(pairs(old), pairs(new))


if __name__ == "__main__":
    unittest.main()
