"""地図の ★・山の無い日の理由・生きものだけの質問のマーク(本人の決定 2026-12-16)。通信しない。"""
import unittest

import helpers  # noqa: F401  (通信禁止)

from test_concierge_map_html import marks
from test_concierge_nature import ALL, base_hl, build, sample

from concierge import map_html as MH
from concierge import nature as NT

DAYS = [("2026-12-19:day", "土曜"), ("2026-12-20:day", "日曜")]


def place(kind, slots, tier=1, **kw):
    return {"kind": kind, "st": dict.fromkeys(slots, tier), **kw}


class Star(unittest.TestCase):
    def test_undated_creature_place_gives_no_star(self):
        both = [k for k, _ in DAYS]
        self.assertEqual(MH._starred(DAYS, [place("flowers", both)]), [])
        self.assertEqual(MH._starred(DAYS, [place("flowers", both, current=True)]), both)
        self.assertEqual(MH._starred(DAYS, [place("flowers", both), place("mountain", both[:1])]), both[:1])
        self.assertEqual(MH._starred(DAYS, [place("mountain", both, tier=3)]), [])

    def test_old_current_gives_no_star(self):
        """その日から見て 8 日以上前の現況だけの日には付けない(本人の決定 2026-12-17)。山・星のおすすめがある日は今までどおり。"""
        both = [k for k, _ in DAYS]                                       # 12/19・12/20
        old = place("flowers", both, current=True, current_date="2026-12-12")      # 19 日は 7 日前、20 日は 8 日前
        self.assertEqual(MH._starred(DAYS, [old]), both[:1])
        self.assertEqual(MH._starred(DAYS, [old, place("mountain", both[1:])]), both)
        self.assertEqual(MH._starred(DAYS, [old, place("birds", both, current=True, current_date="2026-12-18")]), both)

    def test_latest_current(self):
        self.assertEqual(NT.latest_current({"current_state": "見頃", "current_date": "2026-12-10", "bird_records": [{"date": "2026-12-12"}],
                                            "flower_names": [{"date": "2026-12-11"}]}), "2026-12-12")
        self.assertIsNone(NT.latest_current({"current_state": "状態不明", "current_date": "2026-12-10"}))

    def test_has_current(self):
        self.assertTrue(NT.has_current({"current_state": "見頃", "current_date": "2026-12-10"}))
        self.assertTrue(NT.has_current({"bird_records": [{}]}))
        self.assertFalse(NT.has_current({"current_state": "状態不明", "current_date": "2026-12-10"}))
        self.assertFalse(NT.has_current({"current_state": None, "season": "1月〜2月"}))


class NoMountainReason(unittest.TestCase):
    """おすすめの山が無い日の理由(資料にある値から 1 つ)。"""

    def brief(self, **kw):
        return {"when": {"days": [{"date": "2026-12-19", "label": "12月19日(土)"}, {"date": "2026-12-20", "label": "12月20日(日)"}]},
                "facts": [], "gaps": [], "hazard_counts": [], **kw}

    def fact(self, ds="2026-12-19", ok=False, ng=("hazard_hard",), hz=(("強風", "警戒"),)):
        return {"date": ds, "main_ok": ok, "main_ng": [] if ok else list(ng), "hazards": [{"label": a, "level": b} for a, b in hz]}

    def test_hazard(self):
        b = self.brief(facts=[self.fact(), self.fact(hz=(("雷", "注意"), ("強風", "危険")))],
                       hazard_counts=[{"date": "2026-12-19", "above": 12, "all": {"total": 12}}])
        self.assertEqual(MH._no_mountain_reason(b, "2026-12-19"), "70点以上の山はありますが、危険信号(強風など)があるためすすめていません。")

    def test_other_reasons_and_unknown(self):
        b = self.brief(gaps=[{"kind": "no_mountain_above", "say": ["12月19日(土)", "70点"]}, {"kind": "day_not_in_forecast", "say": ["12月20日(日)"]}])
        self.assertEqual(MH._no_mountain_reason(b, "2026-12-19"), "70点以上の山がありません。")
        self.assertEqual(MH._no_mountain_reason(b, "2026-12-20"), "山の予報が、この日にはまだありません。")
        self.assertEqual(MH._no_mountain_reason(self.brief(), "2026-12-19"), "")
        self.assertEqual(MH._no_mountain_reason(self.brief(facts=[self.fact(ok=True)]), "2026-12-19"), "")

    def test_day_with_only_creatures_also_gets_the_reason(self):
        b = self.brief(gaps=[{"kind": "no_mountain_above", "say": ["12月19日(土)"]}])
        got = MH._empty_lines(DAYS[:1], [place("flowers", ["2026-12-19:day"])], {"rn": {}}, {"mountain", "nature"}, b)
        self.assertEqual(got, {"2026-12-19:day": "この日はすすめられる山がありません。70点以上の山がありません。"})
        self.assertEqual(MH._empty_lines(DAYS[:1], [place("flowers", ["2026-12-19:day"])], {"rn": {}}, {"nature"}, b), {})


class CreaturesOnly(unittest.TestCase):
    """生きものだけを聞いた質問の地図に、山と星のマークを置かない。開いた質問は今までどおり。"""

    def kinds(self, interest, q):
        base = base_hl(self)
        doc = build(self, q, interest, base=base, nature=sample("plan"))
        e = doc["nature"]["facts"][0]
        html, _ = MH.render_html(doc, [e["id"]], shelf_dir=base / "shelf", cards=[])
        return {m["kind"] for m in marks(html)}, html

    def test_marks(self):
        kinds, html = self.kinds(["紅葉"], "今週末、紅葉を見に行きたい")
        self.assertTrue(kinds)
        self.assertFalse(kinds & {"mountain", "stars"})
        self.assertNotIn("ヤマビヨリ", html)
        kinds, html = self.kinds(ALL, "今週末のおすすめは?")
        self.assertIn("mountain", kinds)
        self.assertIn("ヤマビヨリ", html)


if __name__ == "__main__":
    unittest.main()
