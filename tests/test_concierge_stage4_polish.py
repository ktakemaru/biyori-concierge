"""段階 4 の仕上げの直し(2026-11-30 夜。指示書 biyori-concierge-stage4-polish)。通信しない・子プロセスを呼ばない。
A 野鳥に「見頃」の見込みを使わない / B 山を使わない答えに山の決まった文を求めない / C 生きものの出典は答えで使った名所の発信元だけ /
D 何日先の文・ECMWF だけの夜の文は案の外 / E 外した見込みの言い方を止める。"""
import helpers  # noqa: E402  出発地の前提(横浜)の固定
import copy
import unittest

from test_concierge_nature import ALL, build
from concierge_helpers import plan_form

from concierge import brief as B
from concierge import fallback as F
from concierge import nature as NT
from concierge import verify as V

BIRDS_Q = "今週末、野鳥を見に行きたい"
TAKAO_Q = "今週末、高尾山に登って紅葉も見たい"
FRESH = "2026-11-24T09:00:00+09:00"          # 見本の棚(山 11/23 16:53)が古くない扱いになる今


def _codes(draft, doc):
    return {e["code"] for e in V.check(draft, doc)["errors"]}


def _e(doc, name):
    return next(f for f in doc["nature"]["facts"] if f["name"] == name)


def _na(doc):
    na = doc["lines"]["nature_attribution"]
    return f"{na['text']}[{na['id']}]"


def _birds_draft(doc, e, extra=""):
    """山を 1 つも書かない野鳥の答え(山の決まった文なし)。"""
    return (f"今週末の野鳥なら、{e['name']}が候補です。[{e['id']}]\n"
            f"{e['name']}では、11月27日時点の東京港野鳥公園 レンジャーブログの発表で、レンジャーが39種を確認していました。[{e['id']}]\n"
            + extra + "\n" + _na(doc) + "\n\n[おすすめ] " + e["id"] + "\n")


class BirdsHaveNoPeakOutlook(unittest.TestCase):
    """A: 野鳥の候補は、見込み(outlook)を資料・書いてよい表記・控えの文に出さない。観察の記録で書く。"""

    def setUp(self):
        self.doc = build(self, BIRDS_Q, ["野鳥"], "birds")
        self.e = _e(self.doc, "東京港野鳥公園")

    def test_outlook_is_dropped_and_kept_in_the_item(self):
        md = B.render_md(self.doc)
        self.assertNotIn("見頃に向かう見込み", md)
        self.assertNotIn("見頃中の見込み", md)
        for f in self.doc["nature"]["facts"]:
            if f["subject"] == "birds":
                self.assertIsNone(f["outlook"])
                self.assertFalse([x for x in f["say"] if "見頃" in x], f["say"])
        self.assertEqual((self.e["outlook_dropped"], self.e["outlook_dropped_why"]), ("見頃中の見込み", "birds"))
        self.assertIn("野鳥には「見頃」の見込みを使わない", md)

    def test_records_and_starts(self):
        rec = self.e["bird_records"]
        self.assertEqual((rec[0]["date"], rec[0]["count"]), ("2026-11-27", 39))
        self.assertIn("ジョウビタキ", rec[0]["names"])
        self.assertNotIn("タヒ", rec[0]["names"])                       # 途中で切れた名前は使わない
        sakai = _e(self.doc, "県立境川遊水地公園")
        self.assertEqual(sakai["bird_records"][0]["date"], "2026-11-18")
        starts = {self.doc["nature"]["facts"][int(p["main"]["fact"][1:]) - 1]["name"] for p in self.doc["plans"] if p["main"]["kind"] == "nature"}
        self.assertEqual(starts, {"東京港野鳥公園", "県立境川遊水地公園"})      # 記録の無い鶴見川多目的遊水地は起点にしない
        self.assertGreaterEqual(self.doc["nature"]["not_start"]["no_bird_record"], 1)

    def test_peak_word_on_a_bird_place_stops(self):
        for bad in (f"{self.e['name']}は、見頃に向かう見込みです。[{self.e['id']}]", f"{self.e['name']}の野鳥は、今週末が見ごろの見込みです。[{self.e['id']}]"):
            with self.subTest(bad):
                self.assertIn("nature_bird_peak", _codes(_birds_draft(self.doc, self.e, bad), self.doc))

    def test_fallback_passes_without_peak(self):
        for now in (None, FRESH):
            doc = build(self, BIRDS_Q, ["野鳥"], "birds", **({"now": now} if now else {}))
            for compact in (False, True):
                with self.subTest(now=now, compact=compact):
                    r = V.check(F.draft(doc, compact), doc)
                    self.assertTrue(r["ok"], r["errors"])
                    self.assertNotIn("見頃", r["final"])
                    self.assertNotIn("見ごろ", r["final"])
                    self.assertIn("39種", r["final"])


class MountainFreeAnswer(unittest.TestCase):
    """B: 山の印・山の名前が 1 つも無い答えには、山の決まった文を求めない。山が 1 つでも出たら今までどおり。"""

    def test_birds_only_answer_passes_without_mountain_lines(self):
        for now in (None, FRESH):
            doc = build(self, BIRDS_Q, ["野鳥"], "birds", **({"now": now} if now else {}))
            e = _e(doc, "東京港野鳥公園")
            with self.subTest(now=now):
                r = V.check(_birds_draft(doc, e), doc)
                self.assertTrue(r["ok"], r["errors"])
                L = doc["lines"]
                for key in ("data_time", "coverage", "attribution", "data_runs", "refresh", "lead_time"):
                    if L.get(key):
                        self.assertNotIn(L[key]["text"], r["final"], key)

    def test_one_mountain_needs_the_lines_again(self):
        doc = build(self, BIRDS_Q, ["野鳥"], "birds")
        e = _e(doc, "東京港野鳥公園")
        y = next(f for f in doc["facts"] if f["main_ok"])
        draft = _birds_draft(doc, e, f"山なら、{y['label']}の{y['name']}も候補です。[{y['id']}]")
        codes = _codes(draft, doc)
        self.assertIn("line_missing", codes)
        self.assertIn("stale_first", codes)                              # 見本の棚は古い

    def test_mountain_named_without_mark_needs_the_lines(self):
        doc = build(self, BIRDS_Q, ["野鳥"], "birds", now=FRESH)
        e = _e(doc, "東京港野鳥公園")
        self.assertIn("line_missing", _codes(_birds_draft(doc, e, "高尾山という名前の由来には、いくつかの説があるといわれます。"), doc))

    def test_nature_attribution_is_still_required(self):
        doc = build(self, BIRDS_Q, ["野鳥"], "birds", now=FRESH)
        e = _e(doc, "東京港野鳥公園")
        r = V.check(_birds_draft(doc, e).replace(_na(doc), ""), doc)
        self.assertIn("line_missing", {x["code"] for x in r["errors"]})

    def test_fallback_without_mountain_plans(self):
        """資料の案に山が無いときの、生きものだけの質問の控えの文は、山の決まった文を入れない(作り物: 案から山を外した資料)。"""
        for now in (None, FRESH):
            doc = build(self, BIRDS_Q, ["野鳥"], "birds", **({"now": now} if now else {}))
            doc = copy.deepcopy(doc)                     # 作り物: その日に基準点以上の山が無い資料(山の事実・危険信号の文・件数を外す)
            doc["plans"] = [p for p in doc["plans"] if p["main"]["kind"] == "nature"]
            doc["facts"], doc["hazard_counts"], doc["rank_notes"], doc["comparisons"] = [], [], [], []
            doc["lines"].update(hazards=[], skips=[], lead_time=None, hazard_note=None)
            for compact in (False, True):
                with self.subTest(now=now, compact=compact):
                    r = V.check(F.draft(doc, compact), doc)
                    self.assertTrue(r["ok"], r["errors"])
                    self.assertNotIn(doc["lines"]["attribution"]["text"], r["final"])
                    self.assertTrue(r["final"].startswith("花・紅葉・野鳥では、次の名所があります。"))


class AttributionOfUsedPlaces(unittest.TestCase):
    """C: 生きものの出典の文の発信元は、送る文に出た名所 [E…]・山の花 [W…] の発信元だけ(verify が送る文を作るときに直す)。"""

    def test_oyama_only_answer_has_no_sankeien(self):
        plan_form(self)                 # 一日の流れの案の形を見る(ダイジェストを入れない。2026-12-04)
        doc = build(self, "今週末のおすすめプランは?", ALL, "plan-1130")
        na = doc["lines"]["nature_attribution"]
        self.assertIn("三溪園", na["text"])                               # 資料の文は今までどおり(全部の名所から)
        oyama = next(f for f in doc["nature"]["facts"] if f["name"].startswith("大山寺"))
        rows = [x for x in F.draft(doc).split("\n") if not any(f"[{f['id']}]" in x for f in doc["nature"]["facts"])]
        i = next(k for k, x in enumerate(rows) if x.startswith("花・紅葉・野鳥では、"))
        rows.insert(i + 1, f"{oyama['name']}({oyama['distance_say']})も候補です。[{oyama['id']}]")      # 大山寺・大山阿夫利神社下社だけを使った答え
        r = V.check("\n".join(rows), doc)
        self.assertTrue(r["ok"], r["errors"])
        line = next(x for x in r["final"].split("\n") if x.startswith("花・紅葉・野鳥の情報は、イキモノビヨリ"))
        self.assertNotIn("三溪園", line)
        self.assertIn(oyama["sources"][0], line)

    def test_same_as_before_when_every_place_is_used(self):
        doc = build(self, BIRDS_Q, ["野鳥"], "birds")
        nd = doc["nature"]
        ids = [f["id"] for f in nd["facts"]] + [w["id"] for w in nd["flowers"]]
        self.assertEqual(NT.attribution(nd, ids), doc["lines"]["nature_attribution"]["text"])

    def test_cards_only(self):
        doc = build(self, BIRDS_Q, ["野鳥"], "birds")
        nd = doc["nature"]
        k = nd["cards"][0]
        self.assertEqual(NT.attribution(nd, [k["id"]]), f"花・紅葉・野鳥の情報は、イキモノビヨリ {nd['generator']['version']} が集めた、{k['source']}などの発表と例年の目安です。")


class LinesOutsidePlans(unittest.TestCase):
    """D: 何日先の文・ECMWF だけの夜の文は、案の番号の行の続きに置かない(山だけの資料も。返事の反映 2026-12-01 決定 2 イ)。"""

    def test_regime_line_inside_a_numbered_plan_stops(self):
        doc = build(self, "今週末のおすすめプランは?", ALL, "plan-1130")
        L = doc["lines"]
        reg = L.get("star_regime")
        self.assertTrue(reg)
        d = F.draft(doc)
        self.assertTrue(V.check(d, doc)["ok"])
        para = next(p for p in d.split("\n\n") if reg["text"] in p)       # 控えの文: 案の番号の行と同じ段落に置かない
        self.assertFalse([x for x in para.split("\n") if V.NUMBER_HEAD.match(x)], para)
        rows = d.split("\n")
        i = next(k for k, r in enumerate(rows) if r.startswith(reg["text"]))
        moved = rows[:i] + rows[i + 1:]
        j = next(k for k, r in enumerate(moved) if r.startswith("1. "))
        moved.insert(j + 1, f"{reg['text']}[{reg['id']}]")
        self.assertIn("line_in_plan", _codes("\n".join(moved), doc))

    def test_fallbacks_keep_them_outside(self):
        for name, q, ints in (("plan-1130", "今週末のおすすめプランは?", ALL), ("tomorrow-1130", "明日なにかおすすめある?", ALL),
                              ("takao-climb-1130", TAKAO_Q, ["登山・ハイキング", "紅葉"])):
            kw = {"mountains": ["高尾山"]} if "takao" in name else ({"when": "明日"} if "tomorrow" in name else {})
            doc = build(self, q, ints, name, **kw)
            for compact in (False, True):
                with self.subTest(name=name, compact=compact):
                    r = V.check(F.draft(doc, compact), doc)
                    self.assertTrue(r["ok"], r["errors"])


class DroppedOutlookStops(unittest.TestCase):
    """E: 新しい発表を使った名所で、外した見込み(outlook_dropped)と同じ言い方を書いたら止める。よい判断の文は止めない。"""

    GOOD = ("紅葉は、11月27日時点の高尾ビジターセンターの発表では、麓・中腹・山頂・もみじ台散り始め、ケーブルカー沿線7割でした。[{e}]"
            "今週末は見頃を過ぎているかもしれません。[{e}]")

    def setUp(self):
        self.doc = build(self, TAKAO_Q, ["登山・ハイキング", "紅葉"], "takao-climb-1130", mountains=["高尾山"])
        self.e = next(f for f in self.doc["nature"]["facts"] if f.get("current_from") == "fact")
        self.base = F.draft(self.doc)

    def _add(self, s):
        rows = self.base.split("\n")
        i = next(k for k, r in enumerate(rows) if r.startswith("花・紅葉・野鳥では、"))
        return "\n".join(rows[:i + 1] + [s] + rows[i + 1:])

    def test_dropped_phrase_stops(self):
        self.assertEqual(self.e["outlook_dropped"], "見頃に向かう見込み")
        for bad in (f"高尾山の紅葉は、見頃に向かう見込みです。[{self.e['id']}]", f"高尾山の紅葉は、今週末は見頃に向かうかもしれません。[{self.e['id']}]"):
            with self.subTest(bad):
                self.assertIn("nature_outlook_dropped", _codes(self._add(bad), self.doc))

    def test_production_sentence_passes(self):
        good = self.GOOD.format(e=self.e["id"])
        r = V.check(self._add(good), self.doc)
        self.assertTrue(r["ok"], r["errors"])
        self.assertIn("今週末は見頃を過ぎているかもしれません。", r["final"])


class BirdsVoiceExample(unittest.TestCase):
    """docs/answer-voice.md 8 章の野鳥の手本が、見本の資料で照合に通り、山の決まった文が送る文に無い。"""

    def test_example_passes(self):
        from helpers import ROOT
        text = (ROOT / "docs" / "answer-voice.md").read_text(encoding="utf-8")
        ex = text.split("### 野鳥だけの答えの手本", 1)[1].split("```", 2)[1].strip("\n") + "\n"
        doc = build(self, BIRDS_Q, ["野鳥"], "birds")
        r = V.check(ex, doc)
        self.assertTrue(r["ok"], r["errors"])
        self.assertNotIn(doc["lines"]["data_time"]["text"], r["final"])
        self.assertNotIn("見頃", r["final"])



class MountainOnlyLinesOutsidePlans(unittest.TestCase):
    """返事の反映(2026-12-01 決定 2 イ): D を山だけの答えにも当てはめる。資料の決まりにも入れる(星の決まりより前)。"""

    def test_lead_time_inside_a_numbered_plan_stops(self):
        doc = build(self, "今週末、登山に行くならどこ?", None, nature=None)
        lt = doc["lines"]["lead_time"]
        self.assertTrue(lt)
        self.assertIn(B.OUTSIDE_PLANS_RULE, doc["rules"])
        d = F.draft(doc)
        self.assertTrue(V.check(d, doc)["ok"])
        para = next(p for p in d.split("\n\n") if lt["text"] in p)
        self.assertFalse([x for x in para.split("\n") if V.NUMBER_HEAD.match(x)], para)
        rows = d.split("\n")
        i = next(k for k, r in enumerate(rows) if r.startswith(lt["text"]))
        moved = rows[:i] + rows[i + 1:]
        j = next(k for k, r in enumerate(moved) if r.startswith("1. "))
        moved.insert(j + 1, f"{lt['text']}[{lt['id']}]")
        self.assertIn("line_in_plan", _codes("\n".join(moved), doc))

    def test_fallbacks_pass(self):
        for q, kw in (("今週末、登山に行くならどこ?", {}), ("今週末、高尾山と陣馬山に登りたい", {"mountains": ["高尾山", "陣馬山"]}), ("明日どこの山がいい?", {"when": "明日"})):
            for now in (None, FRESH):
                doc = build(self, q, None, nature=None, **kw, **({"now": now} if now else {}))
                self.assertNotIn("stars", doc)
                for compact in (False, True):
                    with self.subTest(q=q, now=now, compact=compact):
                        r = V.check(F.draft(doc, compact), doc)
                        self.assertTrue(r["ok"], r["errors"])


class MountainLinesAreRemoved(unittest.TestCase):
    """返事の反映(2026-12-01 決定 1 イ): 山を使わない答えに山の決まった文が写してあったら、verify が送る文から取り除く。
    山が 1 つでも出る答えは今までどおり(取り除かない)。"""

    @staticmethod
    def _pasted(doc, keys, extra=""):
        e = _e(doc, "東京港野鳥公園")
        L = doc["lines"]
        head = [F._ln(L[k]) for k in keys if L.get(k)]
        return "\n".join(head) + "\n" + _birds_draft(doc, e, extra)

    def test_pasted_mountain_lines_are_removed(self):
        keys = ("data_time", "coverage", "data_runs", "lead_time", "attribution", "refresh")
        for now in (None, FRESH):
            doc = build(self, BIRDS_Q, ["野鳥"], "birds", **({"now": now} if now else {}))
            with self.subTest(now=now):
                r = V.check(self._pasted(doc, keys), doc)
                self.assertTrue(r["ok"], r["errors"])
                for key in keys:
                    if doc["lines"].get(key):
                        self.assertNotIn(doc["lines"][key]["text"], r["final"], key)
                self.assertEqual(r["final"], V.check(_birds_draft(doc, _e(doc, "東京港野鳥公園")), doc)["final"])     # 写さなかった答えと同じ
                self.assertIn("花・紅葉・野鳥の情報は、イキモノビヨリ", r["final"])

    def test_one_mountain_keeps_the_lines(self):
        doc = build(self, BIRDS_Q, ["野鳥"], "birds", now=FRESH)
        y = next(f for f in doc["facts"] if f["main_ok"])
        keys = ("data_time", "coverage", "data_runs", "attribution")
        r = V.check(self._pasted(doc, keys, f"山なら、{y['label']}の{y['name']}も候補です。[{y['id']}]"), doc)
        for key in keys:
            if doc["lines"].get(key):
                self.assertIn(doc["lines"][key]["text"], r["final"], key)

    def test_star_only_keeps_the_combined_time_line(self):
        from test_concierge_polish import hl_doc
        doc = hl_doc(self)
        L = doc["lines"]
        d = StarOnlyAnswer._draft(doc, with_data_time=True)
        pasted = d.replace("\n[おすすめ]", "\n" + "\n".join(F._ln(L[k]) for k in ("coverage", "data_runs", "attribution")) + "\n\n[おすすめ]")
        r = V.check(pasted, doc)
        self.assertTrue(r["ok"], r["errors"])
        self.assertIn(L["data_time"]["text"], r["final"])
        for key in ("coverage", "data_runs", "attribution"):
            self.assertNotIn(L[key]["text"], r["final"], key)
        self.assertIn(L["star_attribution"]["text"], r["final"])


class StarOnlyAnswer(unittest.TestCase):
    """B: 星だけを使う答え(山を書かない)。星の決まった文は今までどおり要る。星の時点の入った data_time は今までどおり要る。"""

    @staticmethod
    def _draft(doc, with_data_time=False, drop=None):
        L = doc["lines"]
        S = {s["id"]: s for s in doc["stars"]["facts"]}
        p = next(p for p in doc["plans"] if p["main"]["kind"] == "stars" and not any(a.get("kind") == "mountain" for a in p["adds"]))
        s = S[p["main"]["fact"]]
        out = ([F._ln(L["data_time"])] if with_data_time else []) + [f"{s['label']}は、{s['name']}が星の候補です。[{s['id']}]", F._star_sentences(s)]
        out += F._window_end(doc, s) + F._star_notes(doc, [s]) + [""]
        out += [F._ln(L[k]) for k in ("star_data_time", "star_mode", "star_attribution") if L.get(k) and k != drop]
        return "\n".join(out + ["", "[おすすめ] " + s["id"]]) + "\n"

    def test_stale_shelf(self):
        plan_form(self)                 # 一日の流れの案の形を見る(ダイジェストを入れない。2026-12-04)
        doc = build(self, "今週末のおすすめプランは?", ALL, "plan-1130")
        self.assertTrue(doc["shelf"]["stale"])
        r = V.check(self._draft(doc), doc)
        self.assertTrue(r["ok"], r["errors"])
        for key in ("data_time", "coverage", "attribution", "refresh"):
            self.assertNotIn(doc["lines"][key]["text"], r["final"], key)
        for key in ("star_data_time", "star_mode", "star_attribution"):
            with self.subTest(key):
                self.assertIn("line_missing", _codes(self._draft(doc, drop=key), doc))

    def test_fresh_shelf_keeps_the_combined_time_line(self):
        from test_concierge_polish import hl_doc
        doc = hl_doc(self)
        L = doc["lines"]
        self.assertIn("星の予報", L["data_time"]["text"])
        self.assertNotIn("星", L["data_runs"]["text"])
        errs = V.check(self._draft(doc), doc)["errors"]
        self.assertEqual([e["code"] for e in errs], ["line_missing"])
        self.assertIn(L["data_time"]["id"], errs[0]["detail"])
        r = V.check(self._draft(doc, with_data_time=True), doc)
        self.assertTrue(r["ok"], r["errors"])
        for key in ("coverage", "attribution", "data_runs"):
            self.assertNotIn(L[key]["text"], r["final"], key)

def setUpModule():
    # このファイルの例は出発地が横浜だったころに作った(距離・近い順・「横浜から」の文)。前提の横浜を固定する(helpers.pin_origin_yokohama。2026-12-14)
    helpers.pin_origin_yokohama()


def tearDownModule():
    helpers.unpin_origin()



if __name__ == "__main__":
    unittest.main()
