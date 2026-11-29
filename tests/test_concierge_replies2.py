"""返事の反映2(2026-11-29。報告書 docs/conversation-fixes-20261129-report.md の「返事の反映2」): 通信しない。
1. 見どころの時刻は、答えですすめた星の地点([おすすめ] の [S…])の晴れ間を合わせた幅の中だけ(verify が切りそろえ直して照らす)。
2. 2 つ以上の時間帯に出る対象は 1 件の事実に時間帯ごとの時刻を持つ(ホシビヨリの highlights に無い時間帯は作らない)。
3. 星の地点の名前は、2 回目から短い名前(「丹沢湖(山北町)」→「丹沢湖」)でよい。
4. 近くに星の地点が無い山の文は「星を見るのに向いた場所が見つかっていません」。
5. 山と星のモデルの回が同じなら、末尾の 1 行にまとめる。
見本の棚は tests/fixtures/shelf_hl/(山と星と見どころ)。作り物は作り物と書く。"""
import shutil
import unittest
from datetime import date

from concierge_helpers import build, edit_json
from helpers import FIX, tmpdir

from concierge import brief as B
from concierge import fallback as F
from concierge import stars as ST
from concierge import verify as V
from concierge.common import brief_schema_errors

HL_FIX = FIX / "shelf_hl"
STAR_Q = dict(interest=["星空"], q="土曜の夜に星を見たい。昼は何をするといい?")
BOTH = dict(interest=["登山・ハイキング", "星空"], q="28日のおすすめプランは?")


def codes(r):
    return {e["code"] for e in r["errors"]}


def doc_of(test, interest, q, edit=None, manifest=None):
    base = tmpdir(test, "biyori-crep2-")
    shutil.copytree(HL_FIX, base / "shelf")

    def man(m):
        m["agents"]["yamabiyori"].update(data_time="2026-11-27T04:53:19+09:00")      # 作り物(山の時点だけ)
        if manifest:
            manifest(m)
    edit_json(base / "shelf" / "manifest.json", man)
    if edit:
        for m in ("stars", "milkyway"):
            edit_json(base / "shelf" / "hoshibiyori" / f"{m}.json", edit)
    return build(base, question=q, when="2026-11-28", interest=interest, now="2026-11-27T10:00:00+09:00")


def clear_ends(ends):
    """作り物: 11/28 の夜の、条件を通った地点の晴れ間の終わりを変える(ends: site_id → 「HH:MM」)。"""
    def fn(d):
        for r in d["requested_nights"]:
            if r["night_date"] == "2026-11-28":
                for s in r["sites"]:
                    if s["site_id"] in ends and s["status"] == "passed" and s.get("clear_end"):
                        s["clear_end"] = s["clear_start"][:11] + f"{ends[s['site_id']]}:00+09:00"
    return fn


def hl(doc, name):
    return next((f for f in doc["stars"]["highlights"]["facts"] if f["name"] == name), None)


def with_line(draft, line):
    at = next(ln for ln in draft.split("\n") if "に見られる星や惑星の目安は" in ln)
    return draft.replace(at + "\n", f"{at}\n{line}\n", 1)


def picks_of(draft):
    return [x.strip() for x in draft.strip().split("\n")[-1].replace("[おすすめ]", "").split(",")]


# ---------------------------------------------------------------- 1
class PickedSiteSpan(unittest.TestCase):
    """1: 資料の見どころの時刻は資料の全部の地点の幅のまま。答えでは、すすめた地点の晴れ間の幅で照らす。"""

    def test_brief_time_past_the_picked_sites_is_stopped_with_the_right_time_in_the_fix(self):
        doc = doc_of(self, **STAR_Q)
        good = F.draft(doc)
        self.assertTrue(V.check(good, doc)["ok"])
        ori = hl(doc, "オリオン座")
        self.assertEqual(ori["slots"][0]["say"][0], "20:18〜20:33")                       # 資料: 西伊豆スカイライン(20:33 まで)も入った幅
        picked = [i for i in picks_of(good) if i.startswith("S")]
        span = ST.clear_span([f for f in doc["stars"]["facts"] if f["id"] in picked], "2026-11-28")
        self.assertEqual(ST.clock(span[1], date(2026, 11, 28)), "20:32")                  # すすめた地点の晴れ間は 20:32 まで
        r = V.check(with_line(good, f"28日(土)の夜は、宵の20:18〜20:33にオリオン座が見られる目安です。[{ori['id']}]"), doc)
        self.assertIn("time_mismatch", codes(r))
        fix = next(e["fix"] for e in r["errors"] if e["code"] == "time_mismatch")
        self.assertIn("宵のオリオン座 20:18〜20:32", fix)
        self.assertTrue(V.check(with_line(good, f"28日(土)の夜は、宵の20:18〜20:32にオリオン座が見られる目安です。[{ori['id']}]"), doc)["ok"])

    def test_object_only_outside_the_picked_sites_is_stopped_and_the_fallback_leaves_it_out(self):
        plain = doc_of(self, **STAR_Q)
        picked = [i for i in picks_of(F.draft(plain)) if i.startswith("S")]
        ends = {f["site_id"]: "20:00" for f in plain["stars"]["facts"] if f["id"] in picked}       # 作り物: すすめる地点だけ 20:00 まで
        doc = doc_of(self, **STAR_Q, edit=clear_ends(ends))
        ori = hl(doc, "オリオン座")
        self.assertEqual(ori["slots"][0]["say"][0], "20:18〜20:33")                       # すすめない地点(20:33 まで)で資料には入る
        good = F.draft(doc)
        self.assertEqual([i for i in picks_of(good) if i.startswith("S")], picked)
        self.assertNotIn("オリオン座", good)                                              # 控えの文: すすめた地点の晴れ間の外なので書かない
        self.assertTrue(V.check(good, doc)["ok"])
        r = V.check(with_line(good, f"28日(土)の夜は、宵にオリオン座が見られる目安です。[{ori['id']}]"), doc)
        self.assertIn("highlight_outside_clear", codes(r))
        sat = hl(doc, "土星")
        self.assertIn("time_mismatch", codes(V.check(with_line(good, f"28日(土)の夜は、宵の18:03〜20:33に土星が見られる目安です。[{sat['id']}]"), doc)))
        self.assertTrue(V.check(with_line(good, f"28日(土)の夜は、宵の18:03〜20:00に土星が見られる目安です。[{sat['id']}]"), doc)["ok"])
        md = B.render_md(doc)
        self.assertIn(f"宵の [{ori['id']}] オリオン座は 書かない(晴れ間の外)", md)
        self.assertIn(f"宵の [{sat['id']}] 土星は 18:03〜20:00", md)

    def test_recut_keeps_the_brief_when_nothing_is_picked_and_does_not_change_the_brief(self):
        doc = doc_of(self, **STAR_Q)
        facts = doc["stars"]["highlights"]["facts"]
        self.assertEqual(ST.recut(facts, []), facts)                                       # その夜にすすめた地点が無い: 資料のまま
        self.assertEqual(ST.recut(facts, doc["stars"]["facts"]), facts)                    # 資料の全部の地点 = 資料と同じ時刻
        before = [dict(sl) for f in facts for sl in f["slots"]]
        X = V.Ctx(doc)
        s6 = next(f for f in doc["stars"]["facts"] if f["name"] == "丹沢湖(山北町)")
        X.star.narrow([s6["id"]], [])
        self.assertEqual(X.star.hl[hl(doc, "オリオン座")["id"]]["slots"][0]["say"][0], "20:18〜20:31")
        self.assertEqual(before, [dict(sl) for f in facts for sl in f["slots"]])            # 資料の dict は変えない(控えの文の照合で使う)

    def test_marked_sites_are_used_when_nothing_is_picked(self):
        doc = doc_of(self, **STAR_Q)
        s6 = next(f for f in doc["stars"]["facts"] if f["name"] == "丹沢湖(山北町)")
        X = V.Ctx(doc)
        X.star.narrow([], [s6["id"], "Y001"])
        self.assertEqual(X.star.hl[hl(doc, "土星")["id"]]["slots"][0]["say"][0], "18:03〜20:31")


# ---------------------------------------------------------------- 2
class SlotsPerObject(unittest.TestCase):
    """2: 時間帯ごとの見どころは、ホシビヨリの highlights の時間帯のまま(1 件の事実に時間帯ごとの時刻。無い時間帯は作らない)。"""

    def hl_out(self, evening_orion):
        def m(name, a, b, oid):
            return {"id": oid, "name": name, "kind": "星座", "start": a, "end": b, "peak_time": None, "peak_alt": None, "coordinates_unverified": False}
        ev = [{"type": "target", "name": "カシオペヤ座", "members": [m("カシオペヤ座", "2026-11-30T18:03:00+09:00", "2026-11-30T22:00:00+09:00", "cas")]}]
        if evening_orion:
            ev.append({"type": "target", "name": "オリオン座", "members": [m("オリオン座", "2026-11-30T20:18:00+09:00", "2026-11-30T22:00:00+09:00", "ori")]})
        mid = [{"type": "target", "name": "オリオン座", "members": [m("オリオン座", "2026-11-30T22:00:00+09:00", "2026-12-01T02:00:00+09:00", "ori")]}]
        return {"by_night": {"2026-11-30": {"slots": [{"key": "evening", "label": "宵", "items": ev}, {"key": "midnight", "label": "夜半", "items": mid}],
                                            "not_visible": []}}}

    def test_object_in_two_slots_is_one_fact_with_both_times(self):
        window = ("2026-11-30T18:01:00+09:00", "2026-11-30T22:46:00+09:00")
        facts = ST.highlight_facts(self.hl_out(True), date(2026, 11, 30), window)[0]
        ori = next(f for f in facts if f["name"] == "オリオン座")
        self.assertEqual([(sl["label"], sl["say"][0]) for sl in ori["slots"]], [("宵", "20:18〜22:00"), ("夜半", "22:00〜22:46")])
        self.assertEqual(len([f for f in facts if f["name"] == "オリオン座"]), 1)

    def test_slot_missing_in_the_output_is_not_made(self):
        """11/30 の棚: ホシビヨリの宵の見どころ(4 件まで)にオリオン座が無い。コンシェルは宵の時刻を作らない(夜半だけ)。"""
        facts = ST.highlight_facts(self.hl_out(False), date(2026, 11, 30), ("2026-11-30T18:01:00+09:00", "2026-11-30T22:46:00+09:00"))[0]
        ori = next(f for f in facts if f["name"] == "オリオン座")
        self.assertEqual([(sl["label"], sl["say"][0]) for sl in ori["slots"]], [("夜半", "22:00〜22:46")])


# ---------------------------------------------------------------- 3
class ShortSiteNames(unittest.TestCase):
    """3: 星の地点の名前は、市町村つきの名前が出たあとなら、短い名前でよい(その地点として照らす)。"""

    def setUp(self):
        self.doc = doc_of(self, **STAR_Q)
        self.good = F.draft(self.doc)
        self.s6 = next(f for f in self.doc["stars"]["facts"] if f["name"] == "丹沢湖(山北町)")
        self.row = next(ln for ln in self.good.split("\n") if "丹沢湖(山北町)(" in ln)      # 控えの文で、丹沢湖が最初に出る行(夜の枠)

    def test_short_names_rule(self):
        sn = ST.short_names(self.doc)
        self.assertEqual(sn.get(self.s6["site_id"]), "丹沢湖")
        fuji = next(f for f in self.doc["stars"]["facts"] if f["name"].startswith("富士山五合目"))
        self.assertNotIn(fuji["site_id"], sn)                                              # 山の名前(富士山)と重なる地点は短くしない
        fake = {"stars": {"index": [{"id": "a", "label": "星の丘(甲市)", "name": "星の丘"}, {"id": "b", "label": "星の丘(乙町)", "name": "星の丘"},
                                    {"id": "c", "label": "湖(丙村)", "name": "湖"}, {"id": "d", "label": "展望台(丁町)", "name": "展望台"},
                                    {"id": "e", "label": "白樺湖", "name": "白樺湖"}, {"id": "f", "label": "白樺高原(茅野市)", "name": "白樺高原"}]},
                "mountain_index": [{"id": "m1", "name": "蓼科山"}]}
        self.assertEqual(ST.short_names(fake), {"f": "白樺高原"})                          # 同じ名前・短すぎ・ふつうの語・市町村の無い地点は除く

    def test_second_mention_may_be_short_and_is_checked_as_the_site(self):
        i = self.s6["id"]
        add = f"28日(土)の夜の丹沢湖の晴れ間は2.5 時間の見込みです。[{i}]"
        self.assertTrue(V.check(self.good.replace(self.row, self.row + add, 1), self.doc)["ok"])
        r = V.check(self.good.replace(self.row, self.row + add.replace(f"[{i}]", ""), 1), self.doc)
        self.assertIn("site_unmarked", codes(r))                                           # 短い名前でも、地点の印が要る
        r = V.check(self.good.replace(self.row, add + self.row, 1).replace("丹沢湖(山北町)(", "丹沢湖(", 1), self.doc)
        self.assertIn("site_label", codes(r))                                              # 1 回目は市町村つき

    def test_fallback_site_namer(self):
        nm = F.SiteNamer(self.doc)
        fuji = next(f for f in self.doc["stars"]["facts"] if f["name"].startswith("富士山五合目"))
        self.assertEqual([nm(self.s6), nm(self.s6), nm(fuji), nm(fuji)], ["丹沢湖(山北町)", "丹沢湖", fuji["name"], fuji["name"]])


# ---------------------------------------------------------------- 4
class NoSiteNearWording(unittest.TestCase):
    """4: 近くに星の地点が無い山の足りないものの文。言い換えの「見つかっていない」も、状態と違えば止める。"""

    def test_gap_text_and_paraphrase_is_checked(self):
        doc = doc_of(self, **BOTH)
        gs = [g for g in doc["gaps"] if g["kind"] == "star_none_near"]
        self.assertTrue(gs)
        for g in gs:
            self.assertTrue(g["text"].endswith("から直線 20km 以内に、星を見るのに向いた場所が見つかっていません。"), g["text"])
            self.assertNotIn("条件を通った星の地点", g["text"])
        self.assertIn("星を見るのに向いた場所が見つかっていません", B.render_md(doc))
        good = F.draft(doc)
        r = V.check(good, doc)
        if codes(r) == {"too_long"}:
            good = F.draft(doc, compact=True)
        self.assertTrue(V.check(good, doc)["ok"])
        t = next(x for x in doc["stars"]["counts"] if x["state"] == "passed")
        bad = good.replace("\n\n", f"\n{t['label']}は、星を見るのに向いた場所が見つかっていません。[{t['id']}]\n\n", 1)
        self.assertIn("star_state", codes(V.check(bad, doc)))


# ---------------------------------------------------------------- 5
def same_runs(m):
    m["agents"]["hoshibiyori"]["model_runs"] = m["agents"]["yamabiyori"]["model_runs"]      # 作り物: 星のモデルの回を山と同じに


class MergedRuns(unittest.TestCase):
    """5: 山と星のモデルの回が同じなら、末尾は「山と星の予報のもとにしたモデルの回は、…」の 1 行。違えば今までどおり 2 行。"""

    def test_same_runs_make_one_line(self):
        doc = doc_of(self, **STAR_Q, manifest=same_runs)
        L = doc["lines"]
        self.assertEqual(L["data_runs"]["text"], "山と星の予報のもとにしたモデルの回は、気象庁 MSM は 11月23日(月) 12時の回、ECMWF は 11月23日(月) 3時の回です。")
        self.assertIsNone(L["star_data_time"])
        self.assertEqual(brief_schema_errors(doc), [])
        r = V.check(F.draft(doc), doc)
        self.assertTrue(r["ok"], r["errors"])
        self.assertEqual(r["final"].count("モデルの回は"), 1)
        rows = r["final"].split("\n")
        k = rows.index(L["coverage"]["text"])
        self.assertEqual(rows[k + 1], L["data_runs"]["text"])                               # 末尾(調べた座数のすぐあと)
        self.assertFalse(any(" 星の予報のもとにした" in ln for ln in B.render_md(doc).split("\n")))      # 星だけのモデルの回の文は資料に無い

    def test_different_runs_keep_two_lines(self):
        doc = doc_of(self, **STAR_Q)
        L = doc["lines"]
        self.assertTrue(L["data_runs"]["text"].startswith("山の予報のもとにした"))
        self.assertEqual(L["star_data_time"]["text"], "星の予報のもとにしたモデルの回は、記録にありません。")


if __name__ == "__main__":
    unittest.main()
