"""段階 4: 生きもの(イキモノビヨリの資料)を足した資料・案・照合・控えの文。通信しない・子プロセスを呼ばない。
見本: 棚 tests/fixtures/shelf_hl/(山 11/23・星 11/27 の実物を減らしたもの)、イキモノビヨリの資料 tests/fixtures/ikimono/briefs/
(データ置き場の写しを指し、通信を禁じて --now 2026-11-28T09:00 で作ったもの)、花暦 tests/fixtures/ikimono/wildflower/。"""
import helpers  # noqa: E402  出発地の前提(横浜)の固定
import copy
import json
import re
import shutil
import unittest
from pathlib import Path
from unittest import mock

from concierge_helpers import base_with_shelf
from concierge_helpers import plan_form
from helpers import FIX, tmpdir

from concierge import brief as B
from concierge import fallback as F
from concierge import nature as NT
from concierge import stop_hook as SH
from concierge import verify as V
from concierge.common import brief_schema_errors, config, parse_now

HL = FIX / "shelf_hl"
IK = FIX / "ikimono"
NOW = "2026-11-28T09:00:00+09:00"
ALL = ["登山・ハイキング", "星空", "紅葉", "花", "野鳥"]      # することを決めていない質問(AGENTS.md §2)


def base_hl(test):
    base = base_with_shelf(test, shelf=False)
    shutil.copytree(HL, base / "shelf")
    return base


def sample(name):
    return NT.load_sample(IK / "briefs" / f"{name}.json", IK / "wildflower")


def build(test, question, interest, name=None, nature="sample", base=None, **kw):
    base = base or base_hl(test)
    nat = sample(name) if nature == "sample" else nature
    kw.setdefault("when", "今週末")
    doc = B.build(question=question, interest=interest, now=parse_now(kw.pop("now", NOW)), base=base, nature=nat, **kw)
    test.assertEqual(brief_schema_errors(doc), [])
    return doc


def fact_of(doc, name, day):
    return next(f for f in doc["facts"] if f["name"].startswith(name) and f["date"] == day)


class Flowers(unittest.TestCase):
    """受け入れ条件 1: 花暦のある山には、その月の花。準備中(preparing)・その月の記録が無い(no_data)山には何も添えない。"""

    def test_oyama_gets_the_flowers_of_the_month(self):
        doc = build(self, "今週末、大山の紅葉は?", ["紅葉"], "oyama", mountains=["大山(伊勢原)"])
        y = fact_of(doc, "大山", "2026-11-28")
        w = [x for x in doc["nature"]["flowers"] if x["fact"] == y["id"]]
        self.assertEqual(len(w), 1)
        self.assertEqual((w[0]["month"], w[0]["area"]), (11, "丹沢"))
        self.assertIn("リンドウ", [x["name"] for x in w[0]["flowers"]])
        plan = next(p for p in doc["plans"] if p["main"]["fact"] == y["id"])
        self.assertIn({"kind": "flowers", "fact": w[0]["id"]}, plan["adds"])
        self.assertIn(f"[{w[0]['id']}] 大山(伊勢原)", B.render_md(doc))

    def test_preparing_and_no_data_get_nothing(self):
        doc = build(self, "今週末のおすすめプランは?", ALL, "plan")
        with_flowers = {w["mountain_id"] for w in doc["nature"]["flowers"]}
        self.assertEqual(with_flowers, {"m026", "m027"})                                # 丹沢の 2 座(11 月は ok)
        tops = {f["mountain_id"] for f in doc["facts"] if f["selected_by"] == "top"}
        self.assertIn("m029", tops)                                                     # 高尾山: 花暦はあるが 11 月は no_data
        self.assertIn("m057", tops)                                                     # 筑波山: preparing
        self.assertEqual(json.loads((IK / "wildflower" / "m029-11.json").read_text(encoding="utf-8"))["status"], "no_data")
        self.assertEqual(json.loads((IK / "wildflower" / "m057-11.json").read_text(encoding="utf-8"))["status"], "preparing")

    def test_takao_in_may_and_tanigawa(self):
        nat = sample("takao")
        facts = [{"kind": "mountain_day", "selected_by": "top", "date": "2026-05-16", "mountain_id": "m029", "name": "高尾山", "id": "Y001"},
                 {"kind": "mountain_day", "selected_by": "top", "date": "2026-07-18", "mountain_id": "m001", "name": "谷川岳", "id": "Y002"},
                 {"kind": "mountain_day", "selected_by": "top", "date": "2026-12-05", "mountain_id": "m029", "name": "高尾山", "id": "Y003"}]
        w = NT.flowers_for({}, nat, facts, config())
        self.assertEqual([(x["fact"], x["month"]) for x in w], [("Y001", 5)])           # 5 月は ok、谷川岳 7 月は preparing、12 月は no_data
        self.assertEqual(len(w[0]["flowers"]), config()["concierge"]["nature"]["flowers_max"])


class Plans(unittest.TestCase):
    """受け入れ条件 2・4: 何も言わない質問の案(山・星・生きもの)。同じ入力なら同じ資料。"""

    def test_plan_question_has_all_three_kinds(self):
        plan_form(self)                 # 一日の流れの案の形を見る(ダイジェストを入れない。2026-12-04)
        doc = build(self, "今週末のおすすめプランは?", ALL, "plan")
        kinds = {p["main"]["kind"] for p in doc["plans"]}
        self.assertEqual(kinds, {"mountain", "stars", "nature"})
        frames = [x for p in doc["plans"] for x in p["frames"]]
        self.assertEqual([x["slot"] for x in doc["plans"][0]["frames"]], ["day_mountain", "day_nature", "night_stars"])
        self.assertTrue(any(x["slot"] == "day_nature" and x["fact"] for x in frames))
        both = [p for p in doc["plans"] if p["main"]["kind"] == "mountain" and {a["kind"] for a in p["adds"]} >= {"stars", "nature"}]
        self.assertTrue(both)                                                            # 山 → 生きもの → 星 の一日の流れ
        r = V.check(F.draft(doc), doc)
        self.assertTrue(r["ok"], r["errors"])
        body = r["final"]
        self.assertIn("花・紅葉・野鳥では、次の名所があります。", body)
        n = len(F.nature_lines(doc))
        self.assertLessEqual(n, 3)
        self.assertGreaterEqual(n, 1)
        subjects = {doc["nature"]["facts"][int(p["main"]["fact"][1:]) - 1]["subject"] for p in doc["plans"] if p["main"]["kind"] == "nature"}
        self.assertEqual(subjects, {"autumn_leaves", "flowers", "birds"})               # 対象ごとに 1 件ずつ

    def test_same_input_same_brief_and_mountain_star_part_unchanged(self):
        a = build(self, "今週末のおすすめプランは?", ALL, "plan")
        b = build(self, "今週末のおすすめプランは?", ALL, "plan")
        self.assertEqual(json.dumps(a, ensure_ascii=False, sort_keys=True), json.dumps(b, ensure_ascii=False, sort_keys=True))
        plain = build(self, "今週末のおすすめプランは?", ["登山・ハイキング", "星空"], nature=None)
        self.assertEqual(a["facts"], plain["facts"])                                    # 山の事実は生きものを足しても同じ
        stars = a["stars"] | {"facts": [f for f in a["stars"]["facts"] if f["selected_by"] != "digest"]}      # 開いた質問の星空のベストで足した地点(2026-12-07)は除いて比べる
        self.assertEqual(stars, plain["stars"])
        mains = [(p["date"], p["main"], [x for x in p["adds"] if x["kind"] in ("stars", "mountain")]) for p in a["plans"] if p["main"]["kind"] != "nature"]
        self.assertEqual(mains, [(p["date"], p["main"], p["adds"]) for p in plain["plans"]])

    def test_mountain_site_ref_and_near(self):
        doc = build(self, "今週末、高尾山に登って紅葉も見たい", ["登山・ハイキング", "紅葉"], "takao-climb", mountains=["高尾山"])
        y = fact_of(doc, "高尾山", "2026-11-28")
        p = next(p for p in doc["plans"] if p["main"]["fact"] == y["id"])
        add = next(a for a in p["adds"] if a["kind"] == "nature")
        e = next(f for f in doc["nature"]["facts"] if f["id"] == add["fact"])
        self.assertEqual((e["name"], add["by"]), ("高尾山", "mountain_site_ref"))
        self.assertNotIn("score", e)                                                     # イキモノビヨリの点数は写さない


class Unavailable(unittest.TestCase):
    """受け入れ条件 3: イキモノビヨリが無い・失敗しても、止まらずに山・星だけで答え、1 文で言う。"""

    def assert_one_line(self, doc):
        texts = [g["text"] for g in doc["gaps"]]
        self.assertIn(NT.UNAVAILABLE, texts)
        self.assertFalse(any("まだ使えない" in t for t in texts))
        self.assertEqual(doc["nature"], {"available": False, "problem": doc["nature"]["problem"]})
        r = V.check(F.draft(doc), doc)
        self.assertTrue(r["ok"], r["errors"])
        self.assertIn(NT.UNAVAILABLE, r["final"])

    def test_no_folder(self):
        c = config()
        c["ikimonobiyori"] = {"path": str(tmpdir(self) / "nothing-here")}
        nat = NT.fetch("今週末のおすすめプランは?", NOW, c, run=lambda *a, **k: self.fail("子プロセスを呼んだ"))
        self.assertEqual(nat["problem"], "not_found")
        self.assert_one_line(build(self, "今週末のおすすめプランは?", ALL, nature=nat))

    def test_under_test_does_not_start_the_child(self):
        d = tmpdir(self)
        (d / "ikimonobiyori").mkdir()
        c = config()
        c["ikimonobiyori"] = {"path": str(d)}
        with mock.patch.dict("os.environ", {"BIYORI_UNDER_TEST": "1"}):
            nat = NT.fetch("q", NOW, c, run=lambda *a, **k: self.fail("子プロセスを呼んだ"))
        self.assertEqual(nat["problem"], "under_test")

    def test_child_failures(self):
        import subprocess
        d = tmpdir(self)
        (d / "ikimonobiyori").mkdir()
        c = config()
        c["ikimonobiyori"] = {"path": str(d)}
        bad_json = tmpdir(self) / "x.json"
        bad_json.write_text("{", encoding="utf-8")
        other = tmpdir(self) / "y.json"
        other.write_text(json.dumps({"schema": "something-else/1"}), encoding="utf-8")

        def timeout(*a, **k):
            raise subprocess.TimeoutExpired("ask", 1)
        cases = {"timeout": timeout,
                 "exit_1": lambda *a, **k: subprocess.CompletedProcess(a, 1, "", "err"),
                 "read_failed: JSONDecodeError": lambda *a, **k: subprocess.CompletedProcess(a, 0, f"id\n{bad_json}\nmd\n", ""),
                 "schema: something-else/1": lambda *a, **k: subprocess.CompletedProcess(a, 0, f"id\n{other}\nmd\n", "")}
        with mock.patch.dict("os.environ", {"BIYORI_UNDER_TEST": "0"}):
            for want, run in cases.items():
                with self.subTest(want):
                    nat = NT.fetch("q", NOW, c, run=run)
                    self.assertEqual(nat["problem"], want)
                    self.assert_one_line(build(self, "今週末、高尾山に登って紅葉も見たい", ["登山・ハイキング", "紅葉"], nature=nat))

    def test_the_child_command_and_timeout(self):
        import subprocess
        d = tmpdir(self)
        (d / "ikimonobiyori").mkdir()
        c = config()
        c["ikimonobiyori"] = {"path": str(d)}
        seen = []

        def run(argv, cwd, timeout):
            seen.append((argv[3:], timeout))
            if "ask" in argv[4]:
                return subprocess.CompletedProcess(argv, 0, f"id\n{IK / 'briefs' / 'plan.json'}\nmd\n", "")
            return subprocess.CompletedProcess(argv, 0, (IK / "wildflower" / "m027-11.json").read_text(encoding="utf-8"), "")
        with mock.patch.dict("os.environ", {"BIYORI_UNDER_TEST": "0"}):
            nat = NT.fetch("今週末のおすすめプランは?", NOW, c, run=run)
            self.assertIsNone(nat["problem"])
            self.assertEqual(nat["wildflower"]("m027", 11)["status"], "ok")
            nat["wildflower"]("m027", 11)                                                # 同じ山・月は 1 回だけ
        self.assertEqual(seen, [(["-m", "ikimonobiyori.ask", "brief", "今週末のおすすめプランは?", "--now", NOW], c["concierge"]["nature"]["timeout_s"]),
                                (["-m", "ikimonobiyori.guide", "wildflower", "--site", "m027", "--month", "11", "--json"],
                                 c["concierge"]["nature"]["wildflower_timeout_s"])])


class NoNature(unittest.TestCase):
    """受け入れ条件 5: 生きものの語の無い質問は、イキモノビヨリを読んでも資料が変わらない。"""

    def test_mountain_and_star_questions_are_byte_identical(self):
        for q, ints in (("今週末、登山に行くならどこ?", None), ("今週末のおすすめプランは?", ["登山・ハイキング", "星空"]), ("土曜の夜に星を見たい", ["星空"])):
            with self.subTest(q):
                a = build(self, q, ints, nature=None)
                b = build(self, q, ints, "plan")
                self.assertEqual(json.dumps(a, ensure_ascii=False, sort_keys=True), json.dumps(b, ensure_ascii=False, sort_keys=True))
                self.assertNotIn("nature", b)


class Verify(unittest.TestCase):
    def setUp(self):
        self.doc = build(self, "今週末、高尾山に登って紅葉も見たい", ["登山・ハイキング", "紅葉"], "takao-climb", mountains=["高尾山"])
        self.good = F.draft(self.doc)
        self.assertTrue(V.check(self.good, self.doc)["ok"], V.check(self.good, self.doc)["errors"])
        self.e = next(f for f in self.doc["nature"]["facts"] if f["name"] == "高尾山")
        self.e2 = next(f for f in self.doc["nature"]["facts"] if f["name"] != "高尾山")

    def codes(self, text):
        return {e["code"] for e in V.check(text, self.doc)["errors"]}

    def add(self, line):
        return self.good.replace("花・紅葉・野鳥では、次の名所があります。", "花・紅葉・野鳥では、次の名所があります。\n" + line)

    def test_place_state_date_and_source(self):
        e = self.e2
        cases = {
            "nature_place_unmarked": f"{e['name']}もきれいです。",
            "nature_state_mismatch": f"{e['name']}は11月3日時点で散り始めでした。[{e['id']}]",
            "date_mismatch": f"{e['name']}は11月9日時点で色づき始めでした。[{e['id']}]",
            "number_mismatch": f"{e['name']}は直線で約50kmです。[{e['id']}]",
            "nature_unmarked": "今週末は紅葉が見頃です。",
        }
        for code, line in cases.items():
            with self.subTest(code):
                self.assertIn(code, self.codes(self.add(line)))

    def test_place_not_used_in_the_brief(self):
        doc = build(self, "今週末の紅葉の情報は?", ["紅葉"], "kouyou")
        used = {f["name"] for f in doc["nature"]["facts"]}
        name = next(n for n in doc["nature"]["known_names"] if n not in used and "(" not in n and n not in ("高尾山",))
        text = F.draft(doc).replace("花・紅葉・野鳥では、次の名所があります。", "花・紅葉・野鳥では、次の名所があります。\n" + f"{name}も見頃の見込みです。")
        self.assertIn("nature_place_not_in_brief", {x["code"] for x in V.check(text, doc)["errors"]})

    def test_old_current_is_not_said_as_the_target_day(self):
        e = self.e2
        self.assertIn("nature_stale_as_now", self.codes(self.add(f"今週末の{e['name']}は色づき始めです。[{e['id']}]")))
        for ok in (f"{e['name']}は、11月3日時点では色づき始めでした。[{e['id']}]", f"今週末の{e['name']}は、見頃に向かう見込みです。[{e['id']}]"):
            with self.subTest(ok):
                self.assertNotIn("nature_stale_as_now", self.codes(self.add(ok)))
                self.assertNotIn("nature_state_mismatch", self.codes(self.add(ok)))

    def test_holes_found_in_the_review(self):
        """2026-11-30 の見直しで見つけた 3 つ: 古い現況の言い切り(対象の日の語なし)・時点の文に見込みの語・名所の名前の無い状態の文。"""
        e = self.e
        self.assertIn("nature_stale_as_now", self.codes(self.add(f"{e['name']}の紅葉は見頃です。[{e['id']}]")))
        self.assertIn("nature_state_mismatch", self.codes(self.add(f"{e['name']}は11月6日時点で見頃でした。[{e['id']}]")))
        self.assertIn("nature_unmarked", self.codes(self.add("新宿御苑は見頃です。")))
        # 2026-12-07 夜 第4部: 資料に phrase(見頃に入っている可能性があります)のある見込みは、その言い方も添える(添えないと nature_phrase_missing)
        self.assertIn("nature_phrase_missing", self.codes(self.add(f"{e['name']}の紅葉は見頃に向かう見込みです。[{e['id']}]")))
        for ok in (f"{e['name']}の紅葉は、例年は11月中旬から12月上旬が見頃です。[{e['id']}]",
                   f"{e['name']}の紅葉は見頃に向かう見込みです(見頃に入っている可能性があります)。[{e['id']}]"):
            with self.subTest(ok):
                self.assertEqual(self.codes(self.add(ok)), set())

    def test_no_current_is_not_asserted(self):
        doc = build(self, "今週末、野鳥を見に行きたい", ["野鳥"], "birds")
        e = next(f for f in doc["nature"]["facts"] if f["certainty"] in ("typical", "none"))      # 野鳥の見込みは外した(2026-11-30 夜 決定 A)
        text = F.draft(doc).replace("花・紅葉・野鳥では、次の名所があります。", f"花・紅葉・野鳥では、次の名所があります。\n{e['name']}は見頃です。[{e['id']}]")
        self.assertIn("nature_no_current_assert", {x["code"] for x in V.check(text, doc)["errors"]})

    def test_scores_are_not_compared(self):
        e = self.e
        self.assertIn("nature_score", self.codes(self.add(f"{e['name']}の紅葉は56.7点です。[{e['id']}]")))
        y = fact_of(self.doc, "高尾山", "2026-11-28")
        self.assertIn("score_across_biyori", self.codes(self.add(f"高尾山は79点で、星空の点よりも高いです。[{y['id']}]")))

    def test_attribution_is_required(self):
        na = self.doc["lines"]["nature_attribution"]
        used = [m for m in dict.fromkeys(re.findall(r"\[([EWR]\d{3})\]", self.good))]      # 送る文では、答えで使った名所の発信元だけ(2026-11-30 夜 決定 C)
        self.assertIn(NT.attribution(self.doc["nature"], used), V.check(self.good, self.doc)["final"])
        errs = V.check(self.good.replace(f"{na['text']}[{na['id']}]", ""), self.doc)["errors"]
        self.assertIn(("line_missing", na["id"]), {(e["code"], na["id"]) for e in errs if na["id"] in e["detail"]})

    def test_marks_are_removed_and_mountain_name_place_is_fine(self):
        r = V.check(self.good, self.doc)
        self.assertNotRegex(r["final"], r"\[[EWR]\d+\]")
        self.assertIn("高尾山(直線で約39km)", r["final"])

    def test_stop_hook_still_works_with_nature(self):
        base = tmpdir(self, "biyori-hook-")
        with mock.patch.dict("os.environ", {"BIYORI_CONCIERGE_DATA_DIR": str(base)}):
            B.save(self.doc, base)
            res = V.run(self.good, self.doc["id"], base, parse_now(NOW))
            self.assertEqual(res["status"], "PASS", res)
            last = json.loads((base / "last_answer.json").read_text(encoding="utf-8"))
            self.assertEqual(last["brief"], self.doc["id"])
            turn = SH.read_turn(_transcript(self.doc["id"], base))
            self.assertFalse(SH.decide(last["text"], turn, base)["block"])
            self.assertEqual(SH.decide(last["text"] + "\nほかに花の名所もあります。", turn, base)["why"], "mismatch")


def _transcript(bid, base):
    """Stop フックが読む会話の記録(brief → verify)。tests/fixtures/stop_hook/verified.jsonl の資料の id を置き換えたもの。"""
    from helpers import ROOT
    text = (FIX / "stop_hook" / "verified.jsonl").read_text(encoding="utf-8").replace("@ROOT@", ROOT.as_posix()).replace("@TMP@", base.as_posix())
    return text.replace("b20261015-080000-0000aaaa", bid).split("\n")


class QaQuestions(unittest.TestCase):
    def test_nature_questions_in_qa_are_not_skipped_by_the_stop_hook(self):
        import re
        from helpers import ROOT
        qs = re.findall(r"(?m)^\| \d+ \| ([^|]+?) \| ", (ROOT / "docs" / "qa.md").read_text(encoding="utf-8").split("## 生きものの問い", 1)[1].split("## 試した記録", 1)[0])
        self.assertEqual(len(qs), 4)
        for q in qs:
            with self.subTest(q):
                self.assertIsNone(SH.exempt({"prompt": q, "calls": []}))


class Markdown(unittest.TestCase):
    def test_nature_section(self):
        doc = build(self, "今週末のおすすめプランは?", ALL, "plan")
        md = B.render_md(doc)
        for s in ("## 生きもの(花・紅葉・野鳥。イキモノビヨリの資料から)", "### 名所 [E…]", "### 山の花 [W…]", "### 生きものの知識 [R…]",
                  "### 案に入った生きもの", "(生きものの出典。", "確かさ: 公式で確認(日付つき)"):
            self.assertIn(s, md)
        self.assertNotIn("score", json.dumps(doc["nature"], ensure_ascii=False).replace("_score", ""))

def setUpModule():
    # このファイルの例は出発地が横浜だったころに作った(距離・近い順・「横浜から」の文)。前提の横浜を固定する(helpers.pin_origin_yokohama。2026-12-14)
    helpers.pin_origin_yokohama()


def tearDownModule():
    helpers.unpin_origin()



if __name__ == "__main__":
    unittest.main()
