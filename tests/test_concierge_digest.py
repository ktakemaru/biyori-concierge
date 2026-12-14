"""開いた質問のダイジェスト(2026-12-04。docs/brief-fields.md「ダイジェスト」・docs/answer-checks.md「ダイジェストの答え」)。通信しない。
見本は test_concierge_nature の棚(shelf_hl)とイキモノビヨリの見本(plan-1130・tomorrow-1130)。"""
import helpers  # noqa: E402  出発地の前提(横浜)の固定
import copy
import json
import unittest
from unittest import mock

from test_concierge_nature import ALL, build

from concierge import brief as B
from concierge import fallback as F
from concierge import verify as V
from concierge.common import config

PLAN_Q = "今週末のおすすめプランは?"
BOTH = ["登山・ハイキング", "星空"]
FRESH = "2026-11-24T09:00:00+09:00"          # 見本の山の予報(11/23 16:53)が新しいうち
NL = "\n"


def codes(r):
    return {e["code"] for e in r["errors"]}


def section_rows(text, head):
    rows = text.split(NL)
    i = rows.index(head)
    out = []
    for r in rows[i + 1:]:
        if not r.strip():
            break
        out.append(r)
    return out


class Selection(unittest.TestCase):
    """どの質問にダイジェストが入るか・何を選ぶか。"""

    def test_open_question_has_digest(self):
        doc = build(self, PLAN_Q, ALL, "plan-1130", now=FRESH)
        dg = doc["digest"]
        c = config()["concierge"]["digest"]
        self.assertEqual((dg["best_max"], dg["combo_max"], dg["numbers_per_line"]), (c["best_max"], c["combo_max"], c["numbers_per_line"]))
        self.assertEqual(dg["heads"]["mountains"], "山のベスト")
        self.assertEqual(doc["lines"]["digest_more"]["text"], "気になるものがあれば、山や地点の名前で聞いてください。詳しくお答えします。")
        ys = {f["id"]: f for f in doc["facts"]}
        picked = [ys[i] for i in dg["mountains"]]
        self.assertTrue(all(f["selected_by"] == "top" and f["main_ok"] for f in picked))
        self.assertEqual(len({f["mountain_id"] for f in picked}), len(picked))             # 同じ山は 1 回
        days = [f["date"] for f in picked]
        self.assertEqual(days[:2], sorted(set(days))[:2])                                  # 日をまたいで 1 件ずつ(1 日目 → 2 日目 → …)
        for d in set(days):                                                                # その日の中では主役の枠の並び(点数を作らない)
            order = [f["id"] for f in doc["facts"] if f["date"] == d and f["selected_by"] == "top" and f["main_ok"]]
            mine = [f["id"] for f in picked if f["date"] == d]
            self.assertEqual(mine, [i for i in order if i in mine])
        ss = {f["id"]: f for f in doc["stars"]["facts"]}
        self.assertEqual(dg["star_order"], "clear_then_near")                              # 2026-12-07 第2部の既定(夜ごとの上位の外からも選ぶ)
        self.assertTrue(all(ss[i]["main_ok"] and not ss[i]["requires_lift_access"] for i in dg["stars"]))
        self.assertEqual(len({ss[i]["site_id"] for i in dg["stars"]}), len(dg["stars"]))
        plans = {p["id"]: p for p in doc["plans"]}
        for pid in dg["combos"]:
            kinds = {x["kind"] for x in plans[pid]["frames"]}
            self.assertLessEqual({"mountain", "stars"}, kinds)
        self.assertLessEqual(len(dg["combos"]), dg["combo_max"])
        self.assertTrue(set(dg["nature"]) <= {f["id"] for f in doc["nature"]["facts"]})
        md = B.render_md(doc)
        self.assertIn("## ダイジェスト", md)
        self.assertIn(B.DIGEST_FORM, md)

    def test_stale_heads_do_not_say_best(self):
        doc = build(self, PLAN_Q, ALL, "plan-1130")                                        # 見本の NOW では山の予報が古い
        self.assertNotIn("ベスト", "".join(doc["digest"]["heads"].values()))

    def test_other_questions_have_no_digest(self):
        for q, ints, kw in ((PLAN_Q, BOTH, {}), ("今週末、星を見たい", ["星空"], {}), ("今週末、登山に行くならどこ?", ["登山・ハイキング"], {}),
                            ("今週末、高尾山に登って紅葉も見たい", ["登山・ハイキング", "紅葉"], {"mountains": ["高尾山"]}),
                            ("今週末、高尾山はどう?", ALL, {"mountains": ["高尾山"]}), ("今週末、野鳥を見に行きたい", ["野鳥"], {})):
            with self.subTest(q=q, ints=ints):
                doc = build(self, q, ints, "plan-1130", **kw)
                self.assertNotIn("digest", doc)
                self.assertFalse([k for k in doc["lines"] if k.startswith("digest")])
                self.assertNotIn("ダイジェスト", B.render_md(doc))

    def test_other_questions_brief_unchanged(self):
        """ダイジェストの無い質問の資料は、ダイジェストを入れない作り方と 1 バイトも変わらない。"""
        for q, ints in ((PLAN_Q, BOTH), ("今週末、星を見たい", ["星空"])):
            with self.subTest(q=q):
                a = build(self, q, ints, "plan-1130")
                with mock.patch.object(B, "digest_wanted", return_value=False):
                    b = build(self, q, ints, "plan-1130")
                self.assertEqual(json.dumps(a, ensure_ascii=False, sort_keys=True), json.dumps(b, ensure_ascii=False, sort_keys=True))

    def test_digest_wanted_by_arguments_only(self):
        c = copy.deepcopy(config())
        full = ["autumn_leaves", "flowers", "birds"]
        self.assertTrue(B.digest_wanted(["mountain"], ["stars"], full, [], c))
        self.assertFalse(B.digest_wanted(["mountain"], ["stars"], full[:2], [], c))         # 生きものの語が足りない
        self.assertFalse(B.digest_wanted(["mountain"], [], full, [], c))                    # 星の語が無い
        self.assertFalse(B.digest_wanted([], ["stars"], full, [], c))                       # 山の語が無い
        self.assertFalse(B.digest_wanted(["mountain"], ["stars"], full, ["高尾山"], c))      # 名指しの山
        c["concierge"]["digest"]["enabled"] = False
        self.assertFalse(B.digest_wanted(["mountain"], ["stars"], full, [], c))
        c["concierge"]["digest"]["enabled"] = True
        c["concierge"]["digest"]["open_nature_keys"] = []                                  # 空にすると山と星の質問の全部(決めてほしいこと)
        self.assertTrue(B.digest_wanted(["mountain"], ["stars"], [], [], c))

    def test_no_combo_line(self):
        orig = B._digest
        with mock.patch.object(B, "_digest", side_effect=lambda *a: orig(*a) | {"combos": []}):
            doc = build(self, PLAN_Q, ALL, "plan-1130", now=FRESH)
        self.assertEqual(doc["lines"]["digest_no_combo"]["text"], "今回は、同じ日に山と星空がそろう組み合わせはありません。")
        for compact in (False, True):
            r = V.check(F.draft(doc, compact), doc)
            if not r["ok"] and not compact:
                self.assertEqual(codes(r), {"too_long"})                                    # 長すぎるときだけ、照合が短い形にする
                continue
            self.assertTrue(r["ok"], r["errors"])
            self.assertEqual(section_rows(r["final"], "合わせるなら")[0], doc["lines"]["digest_no_combo"]["text"])


class Fallback(unittest.TestCase):
    """控えの文はダイジェストの形で、照合を通る(新しい予報・古い予報・短い形)。"""

    def test_fallback_passes(self):
        for name, now, kw in (("plan-1130", FRESH, {}), ("plan-1130", None, {}), ("tomorrow-1130", None, {"when": "明日"})):
            doc = build(self, PLAN_Q if name == "plan-1130" else "明日なにかおすすめある?", ALL, name, **({"now": now} if now else {}), **kw)
            dg = doc["digest"]
            for compact in (False, True):
                with self.subTest(name=name, now=now, compact=compact):
                    r = V.check(F.draft(doc, compact), doc)
                    if not compact and not r["ok"]:                                       # 長すぎるときは照合が短い形にする(verify.run_verify)
                        self.assertEqual(codes(r), {"too_long"})
                        continue
                    self.assertTrue(r["ok"], r["errors"])
                    rows = r["final"].split(NL)
                    heads = [rows.index(dg["heads"][k]) for k in ("mountains", "stars", "combos", "nature")]
                    self.assertEqual(heads, sorted(heads))
                    self.assertGreater(rows.index(doc["lines"]["digest_more"]["text"]), heads[-1])
                    for k in ("mountains", "stars", "nature"):
                        items = [x for x in section_rows(r["final"], dg["heads"][k]) if x.startswith("・")]
                        self.assertTrue(1 <= len(items) <= dg["best_max"], (k, items))
                    self.assertNotIn("見どころ", r["final"])


class Checks(unittest.TestCase):
    """ダイジェストの検査(docs/answer-checks.md「ダイジェストの答え」)。今ある検査はそのまま効く。"""

    def setUp(self):
        self.doc = build(self, PLAN_Q, ALL, "plan-1130", now=FRESH)
        self.dg = self.doc["digest"]
        self.text = F.draft(self.doc, True)
        r = V.check(self.text, self.doc)
        self.assertTrue(r["ok"], r["errors"])

    def check(self, text):
        return codes(V.check(text, self.doc))

    def test_missing_head(self):
        self.assertIn("digest_shape", self.check(self.text.replace(self.dg["heads"]["stars"] + NL, "", 1)))

    def test_order(self):
        rows = self.text.split(NL)
        a, b = rows.index(self.dg["heads"]["mountains"]), rows.index(self.dg["heads"]["stars"])
        rows[a], rows[b] = rows[b], rows[a]
        self.assertIn("digest_shape", self.check(NL.join(rows)))

    def test_more_line(self):
        more = self.doc["lines"]["digest_more"]
        self.assertIn("line_missing", self.check(self.text.replace(f"{more['text']}[{more['id']}]", "", 1)))
        rows = self.text.split(NL)
        rows.remove(f"{more['text']}[{more['id']}]")
        rows.insert(rows.index(self.dg["heads"]["mountains"]), f"{more['text']}[{more['id']}]")
        self.assertIn("digest_shape", self.check(NL.join(rows)))

    def test_not_top_and_outside(self):
        other = next(f for f in self.doc["facts"] if f["id"] not in self.dg["mountains"] and f["selected_by"] == "top" and f["main_ok"])
        line = "・" + other["label"] + "の" + other["name"] + f"は{other['score']}点です。[{other['id']}]"
        rows = self.text.split(NL)
        rows.insert(rows.index(self.dg["heads"]["mountains"]) + 1, line)
        self.assertIn("digest_not_top", self.check(NL.join(rows)))
        y = next(f for f in self.doc["facts"] if f["id"] == self.dg["mountains"][0])
        rows = self.text.split(NL)
        rows.insert(rows.index(self.doc["lines"]["digest_more"]["text"] + f"[{self.doc['lines']['digest_more']['id']}]") + 1, f"{y['name']}は{y['score']}点です。[{y['id']}]")
        self.assertIn("digest_outside", self.check(NL.join(rows)))

    def test_count(self):
        rows = self.text.split(NL)
        at = rows.index(self.dg["heads"]["stars"])
        extra = [f for f in self.doc["stars"]["facts"] if f["id"] not in self.dg["stars"] and f["selected_by"] == "top"]
        for f in extra[:self.dg["best_max"]]:
            rows.insert(at + 1, f"・{f['name']}は候補です。[{f['id']}]")
        got = self.check(NL.join(rows))
        self.assertIn("digest_count", got)
        self.assertIn("digest_not_top", got)

    def test_detail_numbers(self):
        y = next(f for f in self.doc["facts"] if f["id"] == self.dg["mountains"][0])
        rows = self.text.split(NL)
        i = next(n for n, r in enumerate(rows) if r.startswith("・") and f"[{y['id']}]" in r)
        rows[i] = rows[i] + "雨天割合は 1 %、2 mm、3 m/s です。"
        self.assertIn("digest_detail", self.check(NL.join(rows)))

    def test_detail_highlights(self):
        hl = next((f for f in V.Ctx(self.doc).ids.values() if f[0] == "H"), None)
        if hl is None:
            self.skipTest("見本に見どころが無い")
        rows = self.text.split(NL)
        rows.insert(rows.index(self.doc["lines"]["digest_more"]["text"] + f"[{self.doc['lines']['digest_more']['id']}]"), f"見どころがあります。[{hl[1]['id']}]")
        self.assertIn("digest_detail", self.check(NL.join(rows)))

    def test_existing_checks_still_apply(self):
        """すすめた山の危険信号の文を消せば、今までどおり止まる(ゆるめていない)。"""
        hz = [x for x in self.doc["lines"]["hazards"] if f"[{x['id']}]" in self.text]
        if not hz:
            self.skipTest("見本のベストに危険信号の山が無い")
        self.assertIn("hazard_line_missing", self.check(self.text.replace(f"{hz[0]['text']}[{hz[0]['id']}]", "", 1)))


class Degraded(unittest.TestCase):
    """欠けのある資料でも、控えの文はダイジェストの形で照合を通る(長すぎるときは短い形)。"""

    def _passes(self, doc):
        r = V.check(F.draft(doc), doc)
        if not r["ok"]:
            self.assertEqual(codes(r), {"too_long"})
            r = V.check(F.draft(doc, True), doc)
        self.assertTrue(r["ok"], r["errors"])
        self.assertIn(doc["lines"]["digest_more"]["text"], r["final"])
        return r["final"]

    def test_cases(self):
        from concierge_helpers import base_with_shelf
        cases = (("生きもの無し", dict(name=None, nature=None, now=FRESH)),
                 ("明日", dict(name="tomorrow-1130", when="明日", now="2026-11-27T09:00:00+09:00")),
                 ("来週末", dict(name="plan-1130", when="来週末", now=FRESH)))
        for label, kw in cases:
            with self.subTest(label):
                name = kw.pop("name")
                doc = build(self, PLAN_Q, ALL, name, **kw)
                self.assertIn("digest", doc)
                self._passes(doc)
        for label, when in (("星の部分が無い棚", "今週末"), ("山の予報の範囲の外", "来週末")):
            with self.subTest(label):
                doc = build(self, PLAN_Q, ALL, "plan-1130", base=base_with_shelf(self), now="2026-10-15T08:00:00+09:00", when=when)
                self.assertNotIn("stars", doc)
                self.assertEqual(doc["digest"]["stars"], [])
                text = self._passes(doc)
                self.assertNotIn(doc["digest"]["heads"]["stars"], text.split(NL))
                if when == "来週末":
                    self.assertEqual(doc["digest"]["mountains"], [])


class NotLoosened(unittest.TestCase):
    """ダイジェストで照らす所を分けたが、今ある検査はゆるめていない。"""

    def setUp(self):
        self.doc = build(self, PLAN_Q, ALL, "plan-1130", now=FRESH)
        self.text = F.draft(self.doc, True)

    def test_flow_order_inside_combos(self):
        rows = self.text.split(NL)
        i = next(n for n, r in enumerate(rows) if r.startswith("1. 朝〜日中"))
        j = next(n for n, r in enumerate(rows) if n > i and r.startswith("夜(星)"))
        head = rows[i][:3]
        rows[i], rows[j] = head + rows[j], rows[i][3:]
        self.assertIn("flow_order", codes(V.check(NL.join(rows), self.doc)))

    def test_window_end_line_still_required_in_best(self):
        """星空のベストの地点の、晴れ間が終わる理由の決まった文は、今までどおり要る。"""
        dg = self.doc["digest"]
        rows = self.text.split(NL)
        sec = rows.index(dg["heads"]["stars"])
        k = next(n for n in range(sec + 1, len(rows)) if not rows[n].startswith("・") and rows[n].endswith("]") and "[L" in rows[n])
        del rows[k]
        self.assertIn("line_missing", codes(V.check(NL.join(rows), self.doc)))

    def test_flow_order_within_one_line_in_best(self):
        """1 行の中で星を山より先に書く文は、ベストの段でも今までどおり止まる。"""
        dg = self.doc["digest"]
        rows = self.text.split(NL)
        i = next(n for n, r in enumerate(rows) if r.startswith("・") and f"[{dg['mountains'][1]}]" in r)      # 1 件目の行は結論の行とみなされる(今までの決まり)
        j = next(n for n, r in enumerate(rows) if r.startswith("・") and f"[{dg['stars'][0]}]" in r)
        rows[i] = rows[j] + rows[i][1:]
        self.assertIn("flow_order", codes(V.check(NL.join(rows), self.doc)))

    def test_rank_note_sentence_may_name_the_rank_one_mountain(self):
        """点数が 1 位の山との違いの文は、1 位の山の印も要る(rank_reason_missing の決まり)。その印はダイジェストの一覧の外でも止めない。"""
        doc = copy.deepcopy(self.doc)
        dg = doc["digest"]
        note = next((x for x in doc["rank_notes"] if x["fact"] in dg["mountains"]), None)
        if note is None:
            self.skipTest("見本のダイジェストに、点数が 1 位の山との違いのある山が無い")
        other = next(f["id"] for f in doc["facts"] if f["id"] not in dg["mountains"] and f["date"] == note["date"])
        note["among"] = [other]                                                            # 作り物: 1 位の山をダイジェストの外の山にする
        rows = self.text.split(NL)
        rows.insert(rows.index(dg["heads"]["mountains"]) + 1, f"{note['say'][0]}のですが、先に挙げます。[{note['id']}][{note['fact']}][{other}]")
        got = codes(V.check(NL.join(rows), doc))
        self.assertNotIn("digest_not_top", got)
        self.assertNotIn("digest_outside", got)


class Docs(unittest.TestCase):
    def test_voice_example_passes(self):
        from helpers import ROOT
        text = (ROOT / "docs" / "answer-voice.md").read_text(encoding="utf-8")
        ex = text.split("### ダイジェストの手本", 1)[1].split("```", 2)[1].strip("\n") + "\n"
        doc = build(self, PLAN_Q, ALL, "plan-1130", now=FRESH)
        r = V.check(ex, doc)
        self.assertTrue(r["ok"], r["errors"])


class MaxChars(unittest.TestCase):
    """ダイジェストの答えだけ字数の上限が concierge.digest.max_chars(2,400 字。利用者の決定 2。2026-12-07 夜 第3部)。"""

    def test_digest_brief_has_its_own_limit(self):
        doc = build(self, PLAN_Q, ALL, "plan-1130", now=FRESH)
        self.assertIn("digest", doc)
        self.assertEqual(doc["limits"]["max_chars"], config()["concierge"]["digest"]["max_chars"])
        self.assertEqual(doc["limits"]["max_chars"], 2400)

    def test_other_briefs_keep_answer_max_chars(self):
        doc = build(self, "今週末、星を見たい", ["星空"], "plan-1130")
        self.assertNotIn("digest", doc)
        self.assertEqual(doc["limits"]["max_chars"], config()["answer"]["max_chars"])

def setUpModule():
    # このファイルの例は出発地が横浜だったころに作った(距離・近い順・「横浜から」の文)。前提の横浜を固定する(helpers.pin_origin_yokohama。2026-12-14)
    helpers.pin_origin_yokohama()


def tearDownModule():
    helpers.unpin_origin()



if __name__ == "__main__":
    unittest.main()
