"""プランの答えの並び(2026-12-01。指示書 biyori-night-20261201 第1部)。通信しない・子プロセスを呼ばない。
P1 一日の流れの案は枠ごとに行を分ける(plan_line_packed) / P2 決まった文の行にほかの印の文を続けない(fixed_line_followed) /
P3 生きものの出典の名前は、片方がもう片方を含むときは長いほうだけ。"""
import helpers  # noqa: E402  出発地の前提(横浜)の固定
import copy
import unittest

from test_concierge_nature import ALL, build
from concierge_helpers import plan_form

from concierge import brief as B
from concierge import fallback as F
from concierge import nature as NT
from concierge import verify as V

PLAN_Q = "今週末のおすすめプランは?"


def _codes(draft, doc):
    return {e["code"] for e in V.check(draft, doc)["errors"]}


def _ln(x):
    return f"{x['text']}[{x['id']}]"


def _plan_draft(doc, packed=False, follow_gap=False, sunday_on_gap=False):
    """見本 plan-1130 の古い棚で、手本の形(枠ごとに行を分けた)の下書き。packed で 1 番目の案を番号の 1 行に詰める。"""
    L = doc["lines"]
    y = next(f for f in doc["facts"] if f["name"] == "大山(伊勢原)" and f["date"] == "2026-11-28")
    e = next(f for f in doc["nature"]["facts"] if f["name"].startswith("大山寺"))
    sk = next(f for f in doc["nature"]["facts"] if f["name"] == "三溪園")
    s = next(f for f in doc["stars"]["facts"] if f["name"].startswith("丹沢湖") and f["date"] == "2026-11-28")
    rank = next(x for x in doc["rank_notes"] if x["fact"] == y["id"] and x["date"] == "2026-11-28")
    hz = next(h for h in L["hazards"] if h["fact"] == y["id"])
    we = next(x for x in L["star_window_ends"] if x["fact"] == s["id"])
    gap = next(g for g in doc["gaps"] if g["kind"] == "no_safety_info")
    near = next(g for g in doc["gaps"] if g["kind"] == "star_none_near" and g["text"].startswith("11月28日"))
    head = f"1. 朝〜日中は、大山です。11月28日(土)の大山(伊勢原)は76.3点で、雨天割合(活動時間)は29.7 %、稜線風速は6.2 m/s、雲はほとんど無い予報です。[{y['id']}]"
    mid = f"日中は、大山寺・大山阿夫利神社下社の紅葉が、11月27日時点の一般社団法人伊勢原市観光協会の発表では見頃でした。[{e['id']}]"
    night = f"夜は、11月28日(土)の夜に、丹沢湖(山北町)(大山から直線で約15km)で、18:01〜20:31に晴れ間の見込みです。[{y['id']}][{s['id']}]"
    plan1 = [head + mid + night, _ln(hz), _ln(we)] if packed else [head, _ln(hz), mid, night, _ln(we)]
    sunday = ["2. 日曜は、山を歩かずに街の紅葉を見る選び方もあります。",
              f"日中は、三溪園(神奈川県横浜市中区・直線で約6km)です。[{sk['id']}]11月28日時点の公益財団法人三溪園保勝会の発表で、見頃でした。[{sk['id']}]"]
    gap_line = _ln(gap)
    if follow_gap:
        gap_line += f"三溪園(神奈川県横浜市中区・直線で約6km)では、11月28日時点の公益財団法人三溪園保勝会の発表で、見頃でした。[{sk['id']}]"
        sunday = []
    rows = [_ln(L["data_time"]),
            f"古い予報では、11月28日(土)に大山(伊勢原)を歩き、大山寺・大山阿夫利神社下社の紅葉を見て、28日(土)の夜は丹沢湖(山北町)で星を見る一日が候補です。[{y['id']}][{e['id']}][{s['id']}]",
            _ln(L["coverage"]), _ln(L["star_data_time"]), _ln(L["star_mode"]), "",
            f"点数は陣馬山のほうが高いのですが、大山を先に挙げます。[{rank['id']}][{y['id']}][{rank['among'][0]}]大山には、大山寺・大山阿夫利神社下社の紅葉の名所があります。[{e['id']}][{y['id']}]",
            _ln(near), ""] + plan1 + ([""] + sunday if sunday else []) + ["", _ln(L["lead_time"]), _ln(L["star_regime"]), "", gap_line, "",
            _ln(L["refresh"]), "", _ln(L["attribution"]), _ln(L["nature_attribution"]), _ln(L["star_attribution"]), "",
            f"[おすすめ] {y['id']}, {s['id']}" + ("" if follow_gap else f", {sk['id']}")]
    return "\n".join(rows) + "\n"


class PlanLinesPerFrame(unittest.TestCase):
    """P1: 一日の流れの案は、番号の行に続けて、枠ごとに 1 行ずつ書く。番号の 1 行に 2 つ以上の枠を続けたら止める。"""

    def setUp(self):
        plan_form(self)                 # 一日の流れの案の形を見る(ダイジェストを入れない。2026-12-04)
        self.doc = build(self, PLAN_Q, ALL, "plan-1130")

    def test_example_form_passes(self):
        r = V.check(_plan_draft(self.doc), self.doc)
        self.assertTrue(r["ok"], r["errors"])
        rows = r["final"].split("\n")
        i = next(k for k, x in enumerate(rows) if x.startswith("1. 朝〜日中は、大山です。"))
        self.assertTrue(rows[i].endswith("雲はほとんど無い予報です。"), rows[i])
        self.assertTrue(any(x.startswith("夜は、11月28日(土)の夜に、丹沢湖") for x in rows[i + 1:i + 5]))

    def test_packed_line_stops(self):
        self.assertIn("plan_line_packed", _codes(_plan_draft(self.doc, packed=True), self.doc))

    def test_mountain_and_star_only_packed_stops(self):
        d = _plan_draft(self.doc).split("\n")
        i = next(k for k, x in enumerate(d) if x.startswith("1. "))
        j = next(k for k, x in enumerate(d) if x.startswith("夜は、11月28日"))
        d[i] += d.pop(j)
        self.assertIn("plan_line_packed", _codes("\n".join(d), self.doc))

    def test_first_line_is_not_a_plan(self):
        """番号の無い結論の行(山・生きもの・星の印が 1 行に並ぶ)は止めない。"""
        self.assertNotIn("plan_line_packed", _codes(_plan_draft(self.doc), self.doc))

    def test_rules_in_briefs(self):
        md = B.render_md(self.doc)
        self.assertIn("枠ごとに 1 行ずつ", md)
        self.assertIn("番号の付いた案として書く", md)

    def test_fallbacks_pass(self):
        for name, q, ints, kw in (("plan-1130", PLAN_Q, ALL, {}), ("tomorrow-1130", "明日なにかおすすめある?", ALL, {"when": "明日"}),
                                  ("takao-climb-1130", "今週末、高尾山に登って紅葉も見たい", ["登山・ハイキング", "紅葉"], {"mountains": ["高尾山"]})):
            doc = build(self, q, ints, name, **kw)
            for compact in (False, True):
                with self.subTest(name=name, compact=compact):
                    r = V.check(F.draft(doc, compact), doc)
                    self.assertTrue(r["ok"], r["errors"])


class FixedLineNotFollowed(unittest.TestCase):
    """P2: 決まった文 [L…]・足りないものの文 [G…] の行に、ほかの印の文を続けたら止める。別の日の提案は番号の案にする。"""

    def setUp(self):
        plan_form(self)                 # 一日の流れの案の形を見る(ダイジェストを入れない。2026-12-04)
        self.doc = build(self, PLAN_Q, ALL, "plan-1130")

    def test_place_after_gap_line_stops(self):
        self.assertIn("fixed_line_followed", _codes(_plan_draft(self.doc, follow_gap=True), self.doc))

    def test_numbered_sunday_plan_passes(self):
        r = V.check(_plan_draft(self.doc), self.doc)
        self.assertTrue(r["ok"], r["errors"])
        rows = r["final"].split("\n")
        i = next(k for k, x in enumerate(rows) if x.startswith("2. 日曜は、"))
        self.assertTrue(rows[i + 1].startswith("日中は、三溪園"), rows[i:i + 2])

    def test_gap_after_reason_still_passes(self):
        """手本の形「…先に挙げます。[C…][Y…][Y…]…見つかっていません。[G…]」(足りないものの文が後ろ)は止めない。"""
        d = _plan_draft(self.doc)
        near = next(g for g in self.doc["gaps"] if g["kind"] == "star_none_near" and g["text"].startswith("11月28日"))
        d = d.replace(f"の紅葉の名所があります。[", "の紅葉の名所があります。[", 1).replace(f"\n{_ln(near)}\n", f"{_ln(near)}\n", 1)
        self.assertNotIn("fixed_line_followed", _codes(d, self.doc))

    def test_hazard_line_followed_by_night_stops(self):
        d = _plan_draft(self.doc).split("\n")
        hz = next(k for k, x in enumerate(d) if "危険信号が出ています" in x and x.endswith("]"))
        night = next(k for k, x in enumerate(d) if x.startswith("夜は、11月28日"))
        d[hz] += d[night]
        del d[night]
        self.assertIn("fixed_line_followed", _codes("\n".join(d), self.doc))

    def test_skip_summary_with_count_passes(self):
        """見送りのまとめの文に件数の文 [N…] を続けるのは、今までの形(控えの文)として通す。"""
        sk = self.doc["lines"]["skips"][0]
        n = next(x for x in self.doc["hazard_counts"] if x["date"] == sk["date"])
        d = _plan_draft(self.doc).replace("\n\n" + _ln(self.doc["lines"]["refresh"]),
                                          f"\n\n{_ln(sk)}{n['say'][0]}で、{n['say'][1]}です。[{n['id']}]\n\n" + _ln(self.doc["lines"]["refresh"]), 1)
        self.assertNotIn("fixed_line_followed", _codes(d, self.doc))

    def test_mountain_only_brief_is_not_checked(self):
        """山だけの資料では P1・P2 の検査をしない(今までの答えを 1 バイトも変えない側。決めてほしいこと)。"""
        doc = build(self, "今週末、登山に行くならどこ?", ["登山・ハイキング"], nature=None)
        self.assertNotIn("stars", doc)
        self.assertNotIn("nature", doc)
        L = doc["lines"]
        y = doc["plans"][0]["main"]["fact"]
        f = next(x for x in doc["facts"] if x["id"] == y)
        d = (f"{_ln(L['data_time'])}今週末なら、{f['label']}の{f['name']}が候補です。[{y}]\n{_ln(L['coverage'])}\n"
             + (_ln(L["lead_time"]) + "\n" if L.get("lead_time") else "") + f"{_ln(L['attribution'])}\n\n[おすすめ] {y}\n")
        self.assertNotIn("fixed_line_followed", _codes(d, doc))
        self.assertNotIn("枠ごとに 1 行ずつ", B.render_md(doc))


class AttributionNamesMerged(unittest.TestCase):
    """P3: 生きものの出典の名前で、片方がもう片方を含むとき(公益財団法人三溪園保勝会・三溪園)は長いほうだけ。上限 4 つはまとめたあとの数。"""

    def setUp(self):
        plan_form(self)                 # 一日の流れの案の形を見る(ダイジェストを入れない。2026-12-04)
        self.doc = build(self, PLAN_Q, ALL, "plan-1130")
        self.nd = self.doc["nature"]
        self.sk = next(f for f in self.nd["facts"] if f["name"] == "三溪園")

    def test_sankeien_once(self):
        self.assertEqual(self.sk["sources"][:2], ["公益財団法人三溪園保勝会", "三溪園"])      # 見本の形(前提)
        t = NT.attribution(self.nd, [self.sk["id"]])
        self.assertIn("公益財団法人三溪園保勝会などの", t)
        self.assertNotIn("・三溪園", t)
        self.assertNotIn("三溪園・", t)

    def test_limit_counts_after_merge(self):
        nd = copy.deepcopy(self.nd)
        f = next(x for x in nd["facts"] if x["id"] == self.sk["id"])
        others = [x for x in nd["facts"] if x["id"] != self.sk["id"]][:2]
        others[0]["sources"] = ["発信元A", "発信元B"]
        others[1]["sources"] = ["発信元C", "発信元D"]
        t = NT.attribution(nd, [f["id"], others[0]["id"], others[1]["id"]])
        self.assertIn("、公益財団法人三溪園保勝会・発信元A・発信元B・発信元Cなどの", t)      # 三溪園を外したので、4 つ目に C が入る

    def test_production_like_answer(self):
        """本番の答え(12/1)と同じく三溪園と大山寺を使った答えの出典の文で、三溪園が 2 つ並ばない。"""
        r = V.check(_plan_draft(self.doc), self.doc)
        self.assertTrue(r["ok"], r["errors"])
        line = next(x for x in r["final"].split("\n") if x.startswith("花・紅葉・野鳥の情報は、イキモノビヨリ"))
        self.assertIn("公益財団法人三溪園保勝会", line)
        self.assertNotIn("・三溪園・", line)
        self.assertNotIn("・三溪園などの", line)

    def test_brief_text_and_rebuild_agree(self):
        ids = [x["id"] for x in self.nd["facts"]] + [w["id"] for w in self.nd["flowers"]]
        self.assertEqual(NT.attribution(self.nd, ids), self.doc["lines"]["nature_attribution"]["text"])

def setUpModule():
    # このファイルの例は出発地が横浜だったころに作った(距離・近い順・「横浜から」の文)。前提の横浜を固定する(helpers.pin_origin_yokohama。2026-12-14)
    helpers.pin_origin_yokohama()


def tearDownModule():
    helpers.unpin_origin()



if __name__ == "__main__":
    unittest.main()


class PlanVoiceExample(unittest.TestCase):
    """docs/answer-voice.md 8 章の一日の流れの手本が、見本の資料で照合に通る。7 章の手本の案も枠ごとに行が分かれている。"""

    def test_example_passes(self):
        from helpers import ROOT
        text = (ROOT / "docs" / "answer-voice.md").read_text(encoding="utf-8")
        ex = text.split("### 山・生きもの・星の一日の流れの手本", 1)[1].split("```", 2)[1].strip("\n") + "\n"
        plan_form(self)                 # 一日の流れの案の形を見る(ダイジェストを入れない。2026-12-04)
        doc = build(self, PLAN_Q, ALL, "plan-1130")
        r = V.check(ex, doc)
        self.assertTrue(r["ok"], r["errors"])
        self.assertIn("3. 日曜は、", r["final"])
        heads = [x for x in text.split("\n") if V.NUMBER_HEAD.match(x) and "朝〜日中は" in x]
        self.assertTrue(heads)
        self.assertFalse([x for x in heads if "夜は、" in x], heads)          # どの手本も、番号の行に夜の文を続けていない
