"""日中の作業の報告への返事(2026-12-01 夕方。docs/day-20261201-report.md の「返事の反映」)。通信しない・子プロセスを呼ばない。
5 イ: 決まった文のうち、見送りのまとめと件数の文は「見送り・危険を聞かれた質問」と「すすめた山に危険信号があるとき」だけ。
      「山の難しさ・装備…判断できません」は難しさ・装備を聞かれた質問だけ。警戒以上の山が多い日(仮の値 config の
      concierge.brief.ask_only.many_hazard_ratio)は、見送りのまとめを書かない答えでも件数の文だけは書く。照合は変えない。
8 イ: 生きものの名所の名前の一覧 nature.known_names は、長い順 → 名前の順(実行ごとに並びと資料の id が変わらない)。"""
import copy
import unittest

from concierge_helpers import base_with_shelf, build, edit_json, make_hazard
from helpers import FIX

from concierge import brief as B
from concierge import fallback as F
from concierge import nature as NT
from concierge import verify as V
from concierge.common import brief_schema_errors, config

DAY = "2026-10-17"
SKIP_Q = "今週末は見送ったほうがいい山はある?"
SAFE_Q = "初級者向けでおすすめの山を教えて"
PLAIN_Q = "今週末、登山に行くならどこ?"


def _hazards(*mids, level="危険", calm="m001"):
    """作り物: 土曜の mids に危険信号を足し、すすめる山(土曜の谷川岳 m001。見本では低体温症注意)の危険信号を消す。"""
    def edit(d):
        for mid in mids:
            make_hazard(mid, DAY, level)(d)

        def f(x):
            for p in x["proposals"]:
                if p["id"] == f"yamabiyori:explore:{DAY}:{calm}":
                    p["constraints"] = [c for c in p.get("constraints") or [] if c.get("kind") != "hazard"]
        if calm:
            edit_json(d / "proposals" / "yamabiyori.json", f)
    return edit


class AskOnlyFlags(unittest.TestCase):
    def test_flags_from_the_question(self):
        for q, skip, safe in ((PLAIN_Q, False, False), (SKIP_Q, True, False), (SAFE_Q, False, True),
                              ("岩場や急坂が苦手です。外したおすすめはありますか?", False, True), ("明日、日帰りで行ける山は?", False, True)):
            with self.subTest(q):
                doc = build(base_with_shelf(self), question=q)
                self.assertEqual((doc["ask_only"]["skip_asked"], doc["ask_only"]["safety_asked"]), (skip, safe))
                self.assertEqual(brief_schema_errors(doc), [])
                md = B.render_md(doc)
                self.assertIn(f"見送り・危険 {'あり' if skip else 'なし'} / 山の難しさ・装備 {'あり' if safe else 'なし'}", md)

    def test_many_hazard_day(self):
        doc = build(base_with_shelf(self, edit=_hazards("m002", "m003")))        # 調べた 3 座のうち 2 座が危険 → 半分以上
        n = next(x for x in doc["hazard_counts"] if x["date"] == DAY)
        self.assertEqual((doc["ask_only"]["examined"], n["all"]["total"], n["many"]), (3, 2, True))
        self.assertIn("警戒以上の山が多い日(調べた座数の 50% 以上。仮の値)", B.render_md(doc))
        one = build(base_with_shelf(self, edit=_hazards("m002")))                 # 1 座だけ → 多くない
        self.assertFalse(next(x for x in one["hazard_counts"] if x["date"] == DAY)["many"])

    def test_threshold_is_in_config(self):
        self.assertEqual(config()["concierge"]["brief"]["ask_only"]["many_hazard_ratio"], 0.5)

    def test_rules_say_when(self):
        t = "\n".join(B.RULES)
        self.assertIn("見送り・危険を聞かれたときと、すすめた山に危険信号があるときだけ", t)
        self.assertIn("警戒以上の山が多い日", t)
        self.assertIn("末尾で繰り返さない", t)


class FallbackAskOnly(unittest.TestCase):
    def check(self, doc):
        r = V.check(F.draft(doc), doc)
        self.assertTrue(r["ok"], r["errors"])
        return r["final"]

    def test_plain_question_on_a_many_hazard_day(self):
        doc = build(base_with_shelf(self, edit=_hazards("m002", "m003")))
        final = self.check(doc)
        self.assertNotIn(doc["lines"]["skips"][0]["text"], final)                  # 見送りのまとめは書かない
        self.assertNotIn("今回は見送りとしています", final)
        self.assertIn("10月17日(土)は、危険信号が警戒以上の山は 2 座で、このうち危険は 2 座です。", final)      # 件数の文だけ
        self.assertNotIn("山の難しさ・必要な装備", final)
        self.assertNotIn(doc["lines"]["hazard_note"]["text"], final)              # 危険信号の文が無いので、注記も置かれない(verify)

    def test_plain_question_not_many(self):
        doc = build(base_with_shelf(self, edit=_hazards("m002")))               # 3 座のうち 1 座 → 多くない
        self.check(doc)
        self.assertEqual(F._many_counts(doc), [])                                  # 件数の文だけを足すことは無い

    def test_skip_question_keeps_the_summary(self):
        doc = build(base_with_shelf(self, edit=_hazards("m002", "m003")), question=SKIP_Q)
        final = self.check(doc)
        self.assertIn(doc["lines"]["skips"][0]["text"], final)
        self.assertIn(doc["lines"]["hazard_note"]["text"], final)

    def test_note_heads_the_tail_paragraph_without_gaps(self):
        """2026-12-01 夜の返事 5: 足りないものの文が 1 つも無い答えでは、注記は末尾の段落(座数・モデルの回・出典)の先頭。答えの途中に入れない。"""
        from concierge.verify import TAIL_NOTE_KEYS
        doc = build(base_with_shelf(self, edit=_hazards("m002", "m003")), question=SKIP_Q)
        L = doc["lines"]
        y = next(f for f in doc["facts"] if f["main_ok"])
        draft = "\n".join([f"あります。土曜の八ヶ岳(赤岳)と横岳は、見送るのがよさそうです。[{L['skips'][0]['facts'][0]}][{L['skips'][0]['facts'][1]}]",
                           F._ln(L["data_time"]), "", F._ln(L["skips"][0]), "",
                           f"行くなら、{y['label']}の{y['name']}が候補です。[{y['id']}]", "",
                           F._ln(L["coverage"]), F._ln(L["attribution"]), "", f"[おすすめ] {y['id']}"]) + "\n"
        r = V.check(draft, doc)
        self.assertTrue(r["ok"], r["errors"])
        rows = r["final"].split("\n")
        i = rows.index(L["hazard_note"]["text"])
        tail = [L[k]["text"] for k in TAIL_NOTE_KEYS if isinstance(L.get(k), dict)]
        self.assertLess(r["final"].index("行くなら"), r["final"].index(L["hazard_note"]["text"]))      # 「行くなら」の前に入れない
        self.assertEqual((rows[i - 1], rows[i + 1]), ("", ""))
        self.assertEqual([x for x in rows[i + 1:] if x.strip() and x not in tail], [])
        self.assertEqual(rows[i + 2], L["coverage"]["text"])

    def test_recommended_mountain_with_a_hazard_keeps_the_summary(self):
        doc = build(base_with_shelf(self, edit=_hazards("m002", "m003")))
        hz = {h["fact"] for h in doc["lines"]["hazards"]}
        self.assertTrue(F._skips_shown(doc, [next(iter(hz))]))
        self.assertFalse(F._skips_shown(doc, []))

    def test_safety_question_keeps_the_gap(self):
        doc = build(base_with_shelf(self), question=SAFE_Q)
        self.assertIn("山の難しさ・必要な装備", self.check(doc))
        self.assertNotIn("山の難しさ・必要な装備", self.check(build(base_with_shelf(self))))

    def test_old_brief_without_the_flags(self):
        doc = build(base_with_shelf(self, edit=_hazards("m002", "m003")))
        old = copy.deepcopy(doc)
        del old["ask_only"]
        final = self.check(old)                                                   # 前の形の資料は今までどおり全部出す
        self.assertIn(doc["lines"]["skips"][0]["text"], final)
        self.assertIn("山の難しさ・必要な装備", final)


class KnownNamesOrder(unittest.TestCase):
    def test_order_is_fixed(self):
        nat = NT.load_sample(FIX / "ikimono" / "briefs" / "plan.json", FIX / "ikimono" / "wildflower")
        doc = build(base_with_shelf(self), interest=["紅葉", "花", "野鳥"], nature=nat)
        names = doc["nature"]["known_names"]
        self.assertGreater(len(names), 3)
        self.assertEqual(names, sorted(set(names), key=lambda n: (-len(n), n)))


if __name__ == "__main__":
    unittest.main()
