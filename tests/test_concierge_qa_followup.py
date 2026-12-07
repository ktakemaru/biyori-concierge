"""試験問題の通しの返事の反映(2026-12-01。docs/night-20261201-report.md の決めてほしいこと)。通信しない・子プロセスを呼ばない。
7 イ 「低体温症の危険信号」を段階「危険」と読まない / 8 イ [L…] は決まった文そのものにだけ / 6 イ 視程と展望の足りないもの /
12 イ 星の何日先の文 / 5 ア・14 イ 手本と決まりの文。"""
import copy
import re
import unittest
from datetime import date

from concierge_helpers import base_with_shelf, build, fact, make_hazard
from test_concierge_nature import build as build_hl

from concierge import brief as B
from concierge import fallback as F
from concierge import named as NM
from concierge import verify as V
from helpers import ROOT


def _codes(draft, doc):
    return [e["code"] for e in V.check(draft, doc)["errors"]]


def _ln(x):
    return f"{x['text']}[{x['id']}]"


class KindSignalNotLevel(unittest.TestCase):
    """7 イ: 種類 + 「の危険信号」は段階「危険」と読まない。その種類があるかどうかで照らす。"""

    def setUp(self):
        self.base = base_with_shelf(self)
        self.doc = build(self.base)
        self.yatsu = fact(self.doc, "八ヶ岳", "2026-10-17")          # 見本: 低体温症注意(answer-voice.md 6 章の手本)
        self.tani = fact(self.doc, "谷川岳", "2026-10-18")           # 見本: 危険信号なし
        self.assertEqual([h["label"] for h in self.yatsu["hazards"]], ["低体温症"])
        self.assertEqual(self.tani["hazards"], [])

    def test_no_signal_on_calm_mountain_passes(self):
        self.assertNotIn("hazard_mismatch", _codes(f"日曜の谷川岳には、低体温症の危険信号は出ていません。[{self.tani['id']}]\n", self.doc))

    def test_no_signal_but_mountain_has_it_stops(self):
        self.assertIn("hazard_mismatch", _codes(f"土曜の八ヶ岳には、低体温症の危険信号は出ていません。[{self.yatsu['id']}]\n", self.doc))

    def test_signal_claimed_but_absent_stops(self):
        self.assertIn("hazard_mismatch", _codes(f"日曜の谷川岳には、低体温症の危険信号が出ています。[{self.tani['id']}]\n", self.doc))
        self.assertNotIn("hazard_mismatch", _codes(f"土曜の八ヶ岳には、低体温症の危険信号が出ています。[{self.yatsu['id']}]\n", self.doc))

    def test_kind_level_still_checked(self):
        self.assertIn("hazard_mismatch", _codes(f"土曜の八ヶ岳は、低体温症危険です。[{self.yatsu['id']}]\n", self.doc))
        self.assertIn("hazard_mismatch", _codes(f"土曜の八ヶ岳は、低体温症の危険があります。[{self.yatsu['id']}]\n", self.doc))
        self.assertNotIn("hazard_mismatch", _codes(f"土曜の八ヶ岳は、低体温症注意です。[{self.yatsu['id']}]\n", self.doc))

    def test_other_kind_on_wind_only_mountain(self):
        """強風だけの山: 「低体温症の危険信号は出ていません」は通す(低体温症は無い)。「強風の危険信号は出ていません」は止める。"""
        mid = self.tani["mountain_id"]
        base = base_with_shelf(self, edit=make_hazard(mid, "2026-10-18", level="注意", hazard="wind"))
        doc = build(base)
        y = fact(doc, "谷川岳", "2026-10-18")
        self.assertEqual([(h["label"], h["level"]) for h in y["hazards"]], [("強風", "注意")])
        self.assertNotIn("hazard_mismatch", _codes(f"日曜の谷川岳には、低体温症の危険信号は出ていません。[{y['id']}]\n", doc))
        self.assertIn("hazard_mismatch", _codes(f"日曜の谷川岳には、強風の危険信号は出ていません。[{y['id']}]\n", doc))


class LineMarkOnlyOnFixedText(unittest.TestCase):
    """8 イ: [L…] の印は、その決まった文をそのまま写した所にだけ。"""

    def setUp(self):
        self.doc = build(base_with_shelf(self))
        self.L = self.doc["lines"]

    def test_own_sentence_with_line_mark_stops(self):
        d = _ln(self.L["data_time"]) + "\n先の予報なので目安です。[" + self.L["data_time"]["id"] + "]\n"
        self.assertIn("line_mark_misused", _codes(d, self.doc))

    def test_copied_line_passes(self):
        d = _ln(self.L["data_time"]) + "\n" + _ln(self.L["coverage"]) + "\n"
        self.assertNotIn("line_mark_misused", _codes(d, self.doc))

    def test_stale_whole_day_form_kept(self):
        """古い予報の「丸1日以上前の予報なので…[L1]」は、前からの形として通す(test_concierge_stale)。ほかの自分の文に [L1] は止める。"""
        doc = build(base_with_shelf(self), now="2026-10-16T08:00:00+09:00")
        self.assertTrue(doc["shelf"]["stale"])
        m = f"[{doc['lines']['data_time']['id']}]"
        self.assertNotIn("line_mark_misused", _codes(_ln(doc["lines"]["data_time"]) + chr(10) + f"丸1日以上前の予報なので、目安として読んでください。{m}" + chr(10), doc))
        self.assertIn("line_mark_misused", _codes(_ln(doc["lines"]["data_time"]) + chr(10) + f"先の予報なので目安です。{m}" + chr(10), doc))

    def test_unknown_line_mark_on_fixed_text_stops(self):
        """資料に無い [L…] を決まった文に付けても止める(前は、決まった文だけの文の印を読んでいなかった。手本の [L24] で見つかった)。"""
        d = self.L["coverage"]["text"] + "[L99]\n"
        self.assertIn("line_mark_misused", _codes(d, self.doc))

    def test_mark_on_next_line_head_passes(self):
        """行の頭の印は前の文のもの(今までの読み方)。決まった文の次の行の頭に印を書いても通す。"""
        d = self.L["coverage"]["text"] + "\n[" + self.L["coverage"]["id"] + "]\n"
        self.assertNotIn("line_mark_misused", _codes(d, self.doc))

    def test_fallback_still_passes(self):
        for compact in (False, True):
            r = V.check(F.draft(self.doc, compact=compact), self.doc)
            self.assertTrue(r["ok"], r["errors"])


class VisibilityGap(unittest.TestCase):
    """6 イ: 視程と展望の違いの足りないもの。最後の番号で入る。控えの文には入れない。"""

    def setUp(self):
        self.doc = build(base_with_shelf(self))

    def test_last_gap(self):
        g = self.doc["gaps"][-1]
        self.assertEqual(g["kind"], "visibility_not_view")
        self.assertEqual(g["text"], B.VISIBILITY_GAP)
        self.assertEqual(g["id"], f"G{len(self.doc['gaps'])}")
        self.assertEqual(sum(1 for x in self.doc["gaps"] if x["kind"] == "visibility_not_view"), 1)

    def test_copied_gap_passes_unmarked_view_word_stops(self):
        g = self.doc["gaps"][-1]
        self.assertNotIn("weather_unmarked", _codes(_ln(g) + "\n", self.doc))
        self.assertIn("weather_unmarked", _codes("視程は空気の見通しの予報で、展望とは違います。\n", self.doc))

    def test_not_in_fallback(self):
        for compact in (False, True):
            self.assertNotIn(B.VISIBILITY_GAP, F.draft(self.doc, compact=compact))

    def test_no_gap_without_mountain_facts(self):
        doc = build(base_with_shelf(self, shelf=False))
        self.assertNotIn("visibility_not_view", [g["kind"] for g in doc["gaps"]])


class StarLeadTime(unittest.TestCase):
    """12 イ: 星の何日先の文。"""

    def test_star_far_counts_from_star_day_and_skips_mountain_days(self):
        star = {"data_time": "2026-11-30T10:38:00+09:00", "facts": [{"date": "2026-12-05"}, {"date": "2026-12-12"}, {"date": "2026-12-02"}]}
        c = {"concierge": {"stars": {"lead_time_after_days": 3}}}
        self.assertEqual(B._star_far(star, [], c), [("2026-12-05", 5), ("2026-12-12", 12)])
        self.assertEqual(B._star_far(star, ["2026-12-05"], c), [("2026-12-12", 12)])
        self.assertEqual(B._star_far(star, [], {"concierge": {"stars": {}}}), [])

    def _doc(self):
        doc = build_hl(self, "土曜の夜に星を見たい。昼は何をするといい?", ["星空"], nature=None)
        doc = copy.deepcopy(doc)
        s = doc["stars"]["facts"][0]
        n = max(int(x["id"][1:]) for x in V.Ctx(doc).lines) + 1
        doc["lines"]["star_lead_time"] = {"id": f"L{n}", "text": f"{s['label']}は 9 日先の予報です。", "dates": [s["date"]]}
        return doc, s

    def test_required_when_night_written(self):
        doc, s = self._doc()
        lt = doc["lines"]["star_lead_time"]
        d = f"{s['label']}に、{s['name']}で晴れ間の見込みです。[{s['id']}]\n"
        errs = V.check(d, doc)["errors"]
        self.assertIn(f"[{lt['id']}]", " ".join(e["fix"] for e in errs if e["code"] == "line_missing"))
        errs = V.check(d + "\n" + _ln(lt) + "\n", doc)["errors"]
        self.assertNotIn(f"[{lt['id']}]", " ".join(e["fix"] for e in errs if e["code"] == "line_missing"))

    def test_outside_plans(self):
        doc, s = self._doc()
        lt = doc["lines"]["star_lead_time"]
        d = f"1. {s['label']}に、{s['name']}で晴れ間の見込みです。[{s['id']}]\n{_ln(lt)}\n"
        self.assertIn("line_in_plan", _codes(d, doc))

    def test_brief_with_far_star_night_has_line_and_schema(self):
        """見本の棚で、境目を 0 日にすると、山の何日先の文に入らない夜だけが入る。"""
        from unittest import mock
        from concierge.common import config
        c = copy.deepcopy(config())
        c["concierge"]["stars"]["lead_time_after_days"] = 0
        with mock.patch.object(B, "config", return_value=c):
            doc = build_hl(self, "土曜の夜に星を見たい。昼は何をするといい?", ["星空"], nature=None)
        far = re.findall(r"(\d+月\d+日)\(.\)は \d+ 日先", (doc["lines"]["lead_time"] or {}).get("text", ""))
        sl = doc["lines"].get("star_lead_time")
        nights = sorted({f["date"] for f in doc["stars"]["facts"]})
        mt = {f"{int(d[5:7])}月{int(d[8:])}日" for d in nights}
        if set(far) >= mt:
            self.assertIsNone(sl)                                    # 全部の夜が山の何日先の文に入っている
        else:
            self.assertTrue(sl and sl["dates"])
            self.assertTrue(all(f"{int(d[5:7])}月{int(d[8:])}日" not in far for d in sl["dates"]))


class StarLeadKeepsOtherIds(unittest.TestCase):
    """12 イ: 星の何日先の文は、前からある決まった文(生きものの出典の文も)の番号を変えない(いちばんあとに番号を振る)。"""

    def test_nature_attribution_id_unchanged(self):
        from unittest import mock
        from test_concierge_nature import ALL
        plain = build_hl(self, "今週末のおすすめプランは?", ALL, "plan-1130")
        with mock.patch.object(B, "_star_far", return_value=[("2026-11-29", 6)]):      # 作り物: 見本の夜は山の何日先の文に入るので、星の何日先の文を出させる
            doc = build_hl(self, "今週末のおすすめプランは?", ALL, "plan-1130")
        sl = doc["lines"]["star_lead_time"]
        self.assertEqual((sl["text"], sl["dates"]), ("11月29日(日)の夜は 6 日先の予報です。", ["2026-11-29"]))
        old = {k: v["id"] for k, v in plain["lines"].items() if isinstance(v, dict) and "id" in v}
        new = {k: v["id"] for k, v in doc["lines"].items() if isinstance(v, dict) and "id" in v and k != "star_lead_time"}
        self.assertEqual(old, new)
        winter = {x["id"] for x in doc["lines"].get("winter") or []}            # 冬の通行止めの文(2026-12-07 夜 第1部)は、さらにあとに番号を振る
        self.assertEqual(int(sl["id"][1:]), max(int(x["id"][1:]) for x in V.Ctx(doc).lines if x["id"] not in winter))


class RuleTexts(unittest.TestCase):
    """5 ア・14 イ・10 イ: 決まり・手本の文。"""

    def test_named_exception_with_date(self):
        t = "\n".join(NM.RULES) + NM.FIX["named_other"]
        self.assertIn("「なお、12月5日(土)は○○には危険信号が出ていません。」", t)
        for p in ("AGENTS.md", "docs/answer-voice.md"):
            self.assertIn("12月5日(土)は", (ROOT / p).read_text(encoding="utf-8"), p)

    def test_tail_paragraph_in_examples(self):
        """手本の下書き: 足りないもの・調べた座数・モデルの回・出典の文の間に空行を入れない。"""
        t = (ROOT / "docs" / "answer-voice.md").read_text(encoding="utf-8").replace("\r\n", "\n")
        tail = re.compile(r"^(山の難しさ|どの星や惑星|山は、ヤマビヨリ|山の予報のもとにした|星の予報のもとにした|星は、星空|新しい予報にするには|気象データ:|星の気象データ:|花・紅葉・野鳥の情報は)")
        n = 0
        for block in t.split("```")[1::2]:
            rows = block.split("\n")
            idx = [i for i, r in enumerate(rows) if tail.match(r)]
            if len(idx) < 2:
                continue
            n += 1
            gaps = [i for i in range(1, len(rows) - 1) if not rows[i].strip() and tail.match(rows[i - 1]) and tail.match(rows[i + 1])]
            self.assertEqual(gaps, [], block[:80])      # 末尾の文どうしの間に空行が無い(古い予報の手本の上の座数・モードの行は別の所)
        self.assertGreaterEqual(n, 8)
        self.assertIn("答えの末尾の 1 つの段落にまとめる", (ROOT / "AGENTS.md").read_text(encoding="utf-8"))
        self.assertIn("答えの末尾の 1 つの段落にまとめる", " ".join(B.RULES))

    def test_tie_day_guidance(self):
        self.assertIn("点数では差がつかない日の書き方", (ROOT / "docs" / "answer-voice.md").read_text(encoding="utf-8"))
        self.assertIn("点数では差がつかないことを言ってから", " ".join(B.RULES))


if __name__ == "__main__":
    unittest.main()
