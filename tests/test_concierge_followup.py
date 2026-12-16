"""段階 4 のあとの直し(2026-11-30。指示書 biyori-stage4-followup)。通信しない・子プロセスを呼ばない。"""
import unittest

from concierge_helpers import NOW, base_with_shelf, plan_form

from concierge import brief as B
from concierge.common import parse_now


def _f(mid, score, wind, km=10.0):
    return {"mountain_id": mid, "name": mid, "score": score, "hazard_level": None, "hazards": [], "distance_km": km,
            "values": [{"key": "ridge_wind_ms", "value": wind}], "say": []}


class ShownScoreTie(unittest.TestCase):
    """3-5(決定 9): 点数は小数 1 桁に丸めてから比べる(ヤマビヨリの shown_score と同じ round)。点数の値そのものは変えない。"""

    def test_tie_is_decided_at_one_decimal(self):
        a, b = _f("m001", 84.64, 6.0), _f("m002", 84.56, 2.0)          # どちらも 84.6 点 → 風の弱い m002 が先
        above = [a, b]
        B._set_ranks(above)
        self.assertEqual([f["mountain_id"] for f in above], ["m002", "m001"])
        self.assertEqual([(f["rank"], f["rank_ties"]) for f in above], [(1, 2), (1, 2)])
        self.assertIn("1位(同点 2 座)", a["say"])
        self.assertEqual((a["score"], b["score"]), (84.64, 84.56))

    def test_different_shown_scores_are_not_tied(self):
        a, b = _f("m001", 84.66, 6.0), _f("m002", 84.64, 2.0)          # 84.7 と 84.6
        above = [b, a]
        B._set_ranks(above)
        self.assertEqual([f["mountain_id"] for f in above], ["m001", "m002"])
        self.assertEqual([(f["rank"], f["rank_ties"]) for f in above], [(1, 1), (2, 1)])

    def test_same_round_as_yamabiyori(self):
        self.assertEqual(B.shown_score({"score": 84.65}), round(84.65, 1))


class NoStillUnavailable(unittest.TestCase):
    """3-7(決定 4 ウ): 生きもの・星を聞かれていない質問に「まだ使えません」を出さない。"""

    def test_mountain_only_and_mountain_star_questions(self):
        base = base_with_shelf(self)
        for interest in (None, ["登山・ハイキング"], ["星空"]):
            with self.subTest(interest=interest):
                doc = B.build(question="今週末どこ?", when="今週末", interest=interest, now=parse_now(NOW), base=base)
                texts = [g["text"] for g in doc["gaps"]]
                self.assertFalse([t for t in texts if "まだ使えません" in t], texts)
                self.assertFalse({"no_creatures", "no_stars_creatures"} & {g["kind"] for g in doc["gaps"]})


# ---------------------------------------------------------------- 生きもの(見本の棚 shelf_hl・--now 2026-11-28T09:00)
from test_concierge_nature import ALL, build, fact_of, sample      # noqa: E402

from concierge import fallback as F                                 # noqa: E402
from concierge import verify as V                                   # noqa: E402

TAKAO_Q = "今週末、高尾山に登って紅葉も見たい"


def _e(doc, name):
    return next(f for f in doc["nature"]["facts"] if f["name"] == name)


def _codes(draft, doc):
    return {e["code"] for e in V.check(draft, doc)["errors"]}


def _replace_line(draft, eid, sentence):
    """控えの文の、その生きものの印で終わる行を、文に置き換える(ほかの行はそのまま)。"""
    rows = draft.split("\n")
    i = next(k for k, r in enumerate(rows) if r.rstrip().endswith(f"[{eid}]"))
    rows[i] = sentence
    return "\n".join(rows)


class NewerCurrent(unittest.TestCase):
    """3-1: 候補の現況より新しい公式の現況の事実があれば、それを答えに使う現況にする。"""

    def setUp(self):
        self.doc = build(self, TAKAO_Q, ["登山・ハイキング", "紅葉"], "takao-climb-1130", mountains=["高尾山"])
        self.e = _e(self.doc, "高尾山")

    def test_the_newer_fact_is_the_current(self):
        e = self.e
        self.assertEqual(e["current_from"], "fact")
        self.assertEqual((e["current_date"], e["current_fact"]), ("2026-11-27", "F018"))
        self.assertEqual(e["current_state"], "麓・中腹・山頂・もみじ台散り始め、ケーブルカー沿線7割")     # 1 つの語に丸めない
        self.assertEqual(e["current_before"], {"state": "色づき始め", "date": "2026-11-06", "source": "高尾ビジターセンター"})
        self.assertEqual(e["certainty"], "official_current")
        self.assertEqual(e["evidence"][0]["source_fact"], "F018")                                         # 新しい事実が先
        md = B.render_md(self.doc)
        self.assertLess(md.index("いちばん新しい発表"), md.index("その前の発表「色づき始め」"))

    def test_old_brief_without_place_keeps_the_candidate_current(self):
        doc = build(self, TAKAO_Q, ["登山・ハイキング", "紅葉"], "takao-climb", mountains=["高尾山"])
        e = _e(doc, "高尾山")
        self.assertEqual((e["current_from"], e["current_date"], e["current_before"]), ("candidate", "2026-11-06", None))

    def test_checks(self):
        d = F.draft(self.doc)
        self.assertTrue(V.check(d, self.doc)["ok"], V.check(d, self.doc)["errors"])
        i = self.e["id"]

        def nat(text):
            return {c for c in _codes(_replace_line(d, i, text), self.doc) if c.startswith("nature")}
        good = f"高尾山の紅葉は、11月27日時点の高尾ビジターセンターの発表では、麓・中腹・山頂・もみじ台が散り始め、ケーブルカー沿線が7割です。[{i}]"
        self.assertEqual(nat(good), set())
        self.assertEqual(nat(good + f"その前の11月6日時点の発表では色づき始めでした。[{i}]"), set())
        old_only = f"高尾山の紅葉は、11月6日時点の高尾ビジターセンターの発表では色づき始めでした。[{i}]"
        self.assertIn("nature_newer_ignored", nat(old_only))
        self.assertIn("nature_newer_ignored", nat(old_only + f"その後の発表は、ここでは確かめられていません。[{i}]"))
        mixed = f"高尾山の紅葉は、11月27日時点の高尾ビジターセンターの発表では色づき始めでした。[{i}]"            # 日付と状態の取り違え
        self.assertIn("nature_state_mismatch", nat(mixed))
        undated = f"高尾山の紅葉は、高尾ビジターセンターの発表では色づき始めでした。[{i}]"                        # 日付の無い時点の文は新しい発表の語だけ
        self.assertIn("nature_state_mismatch", nat(undated))
        later_ok = f"高尾山の紅葉は、11月27日時点では散り始めでした。[{i}]その後の様子は確かめられていません。[{i}]"   # 新しい発表を書いたあとの「その後」は止めない
        self.assertEqual(nat(later_ok), set())

    def test_all_checks_pass_with_the_example_sentence(self):
        d = F.draft(self.doc)
        i = self.e["id"]
        good = f"高尾山の紅葉は、11月27日時点の高尾ビジターセンターの発表では、麓・中腹・山頂・もみじ台が散り始め、ケーブルカー沿線が7割です。[{i}]"
        r = V.check(_replace_line(d, i, good), self.doc)
        self.assertTrue(r["ok"], r["errors"])


class DayMismatchSentence(unittest.TestCase):
    """3-11 で見つけた: 対象の日がイキモノビヨリの期間に無いときの 1 文が、内部の言葉(資料)で止まっていた。"""

    def test_the_sentence_passes(self):
        doc = build(self, TAKAO_Q, ["登山・ハイキング", "紅葉"], "takao-climb-1130", mountains=["高尾山"], when="2026-11-30")
        g = next(g for g in doc["gaps"] if g["kind"] == "nature_day_mismatch")
        self.assertNotIn("資料", g["text"])
        r = V.check(F.draft(doc), doc)
        self.assertTrue(r["ok"], r["errors"])
        self.assertIn(g["text"], r["final"])


class WordsAndNames(unittest.TestCase):
    """3-10・3-3: 足した語と、花の名前にしない語。"""

    def test_flower_names_skip_common_words(self):
        from datetime import date
        from concierge import nature as NT
        from concierge.common import verify_rules
        NV = verify_rules()["nature"]
        ev = [{"kind": "current", "observed": "2026-11-27", "source_fact": "F1", "source": "x",
               "content": f"どこかの園: {t}(11/27時点、x)"} for t in ("今が見頃です", "花が満開", "現在は見頃", "サクラが開花")]
        got = NT.flower_names(ev, NV["states"], NV["flower_list_labels"], date(2026, 11, 28), NV["not_flower_names"])
        self.assertEqual([x["name"] for x in got], ["サクラ"])

    def test_sentence_state_is_shortened(self):
        """状態が 1 つの文のとき(くりはま花の国の「花の国一番の大きさを誇る立寒椿が見頃です」)。前回の「1月3日のおすすめ」で、
        「見頃ですでした」と崩れ、「一番」が比べ方の検査に当たった(2026-12-17)。"""
        from datetime import date
        from concierge import fallback as F
        from concierge import nature as NT
        from concierge.common import verify_rules
        NV = verify_rules()["nature"]

        def got(text):
            ev = [{"kind": "current", "observed": "2026-12-11", "source_fact": "F034", "source": "くりはま花の国", "part": "県木の広場",
                   "content": f"くりはま花の国(県木の広場): タチカンツバキ: {text}(12/11時点、くりはま花の国)"}]
            return NT.flower_names(ev, NV["states"], NV["flower_list_labels"], date(2027, 1, 3), NV["not_flower_names"], NV["not_now_words"])
        (x,) = got("県木の広場では花の国一番の大きさを誇る立寒椿が見頃です")
        self.assertEqual((x["name"], x["state"]), ("タチカンツバキ", "見頃"))
        s = F._nature_sentence({"id": "E005", "name": "くりはま花の国", "distance_say": None, "subject": "flowers", "flower_names": [x]})
        self.assertEqual(s, "くりはま花の国では、12月11日時点で、県木の広場のタチカンツバキが見頃でした。[E005]")
        self.assertEqual(got("開花中")[0]["state"], "開花中")                            # 語だけの状態は今までどおり
        self.assertEqual(got("もうすぐ立寒椿が見頃です")[0]["state"], "もうすぐ立寒椿が見頃")      # まだ先の文は縮めない(「です」だけ外す)

    def test_aoba_is_not_a_state(self):
        from concierge.common import verify_rules
        self.assertNotIn("青葉", verify_rules()["nature"]["states"])
        self.assertNotIn("だろう", verify_rules()["nature"]["hedge_words"])


class OutlookDroppedWithNewerCurrent(unittest.TestCase):
    """返事 2 ア: 新しい発表を使った名所(current_from: fact)は、前の現況から作られた見込みを資料から外す。"""

    def test_takao_outlook_is_dropped(self):
        for name in ("takao-climb-1130", "plan-1130", "tomorrow-1130"):
            with self.subTest(name=name):
                q, ints, when, mts = ((TAKAO_Q, ["登山・ハイキング", "紅葉"], "今週末", ["高尾山"]) if name.startswith("takao") else
                                      ("今週末のおすすめプランは?", ALL, "今週末", None) if name.startswith("plan") else
                                      ("明日なにかおすすめある?", ALL, "明日", None))
                doc = build(self, q, ints, name, when=when, mountains=mts)
                e = _e(doc, "高尾山")
                self.assertEqual(e["current_from"], "fact")
                self.assertIsNone(e["outlook"])
                self.assertEqual(e["outlook_dropped"], "見頃に向かう見込み")
                self.assertNotIn("見頃に向かう見込み", e["say"])
                line = next(r for r in B.render_md(doc).splitlines() if r.startswith(f"- [{e['id']}] "))
                self.assertIn("見込みなし(前の現況からの見込みのため外した)", line)
                self.assertNotIn("見頃に向かう見込み", line)
                d = F.draft(doc)
                self.assertTrue(V.check(d, doc)["ok"], V.check(d, doc)["errors"])

    def test_candidate_current_keeps_the_outlook(self):
        doc = build(self, TAKAO_Q, ["登山・ハイキング", "紅葉"], "takao-climb", mountains=["高尾山"])
        e = _e(doc, "高尾山")
        self.assertEqual((e["current_from"], e["outlook"], e["outlook_dropped"]), ("candidate", "見頃に向かう見込み", None))


class StarPlanSkipsOtherMountainSites(unittest.TestCase):
    """返事 3 イ: 星が起点の案に昼の山があるときは、for_mountain と同じに別の山の名所を添えない(その山自身の名所は残す)。"""

    def setUp(self):
        from concierge import nature as NT
        from concierge.common import config
        self.NT, self.c = NT, config()

        def f(name, ref, rank, dlat):
            return {"name": name, "mountain_site_ref": ref, "rank": rank, "lat": 35.40 + dlat, "lon": 139.20}
        self.nd = {"pool": [f("B神社", "yamabiyori:m-b", 1, 0.01), f("Bやま(ふもと)", None, 2, 0.01),
                            f("A寺", "yamabiyori:m-a", 3, 0.02), f("C公園", None, 4, 0.01)],
                   "_mnames": {"m-a": "Aやま", "m-b": "Bやま"}}
        self.star = {"lat": 35.40, "lon": 139.20}

    def name(self, mid):
        hit = self.NT.for_star(self.nd, self.star, B, self.c, mid)
        return hit[0]["name"] if hit else None

    def test_no_daytime_mountain_is_unchanged(self):
        self.assertEqual(self.name(None), "B神社")

    def test_other_mountain_sites_are_skipped(self):
        self.assertEqual(self.name("m-a"), "A寺")           # B神社(別の山の名所)・Bやま(ふもと)(名前が別の山)を外す
        self.assertEqual(self.name("m-b"), "B神社")         # その山自身の名所は残す

    def test_far_own_site_is_not_added(self):
        self.nd["pool"] = [dict(self.nd["pool"][2], lat=36.5)]  # 距離の決まりは星の地点のまま(山の名所でも遠ければ添えない)
        self.assertIsNone(self.name("m-a"))

    def test_oyama_star_plan_keeps_its_own_site(self):
        doc = build(self, "今週末のおすすめプランは?", ALL, "plan-1130")
        E = {f["id"]: f for f in doc["nature"]["facts"]}
        Y = {f["id"]: f for f in doc["facts"]}
        p = next(p for p in doc["plans"] if p["main"]["kind"] == "stars"
                 and any(a["kind"] == "mountain" and Y[a["fact"]]["name"] == "大山(伊勢原)" for a in p["adds"]))
        self.assertEqual([E[a["fact"]]["name"] for a in p["adds"] if a["kind"] == "nature"], ["大山寺・大山阿夫利神社下社"])


class OtherMountainIsNotNear(unittest.TestCase):
    """3-2: 別の山の名所を「近く」として添えない。同じ山の名所(mountain_site_ref が同じ)は今までどおり。"""

    def test_mitake_does_not_get_takao(self):
        for name in ("tomorrow", "tomorrow-1130"):
            with self.subTest(name=name):
                doc = build(self, "明日なにかおすすめある?", ALL, name, when="明日")
                y = fact_of(doc, "御岳山", "2026-11-29")
                E = {f["id"]: f for f in doc["nature"]["facts"]}
                adds = [E[a["fact"]] for p in doc["plans"] if p["main"]["kind"] == "mountain" and p["main"]["fact"] == y["id"]
                        for a in p["adds"] if a["kind"] == "nature"]
                self.assertFalse([f["name"] for f in adds if "高尾山" in f["name"] or (f["mountain_site_ref"] or "").startswith("yamabiyori:")])
                self.assertNotIn("近くの高尾山", F.draft(doc))

    def test_oyama_keeps_its_own_site(self):
        doc = build(self, "今週末、大山の紅葉は?", ["紅葉"], "oyama", mountains=["大山(伊勢原)"])
        y = fact_of(doc, "大山", "2026-11-28")
        E = {f["id"]: f for f in doc["nature"]["facts"]}
        p = next(p for p in doc["plans"] if p["main"]["fact"] == y["id"])
        adds = [a for a in p["adds"] if a["kind"] == "nature"]
        self.assertEqual([(E[a["fact"]]["name"], a["by"]) for a in adds], [("大山寺・大山阿夫利神社下社", "mountain_site_ref")])


class FlowerNames(unittest.TestCase):
    """3-3: 花は名前で。名前の無い花の候補は、生きものが起点の案にしない。"""

    def setUp(self):
        plan_form(self)                 # 一日の流れの案の形を見る(ダイジェストを入れない。2026-12-04)
        self.doc = build(self, "明日なにかおすすめある?", ALL, "tomorrow-1130", when="明日")

    def test_names_state_and_date(self):
        e = _e(self.doc, "県立相模原公園")
        self.assertEqual([(x["name"], x["state"], x["date"]) for x in e["flower_names"]], [("サザンカ", "開花中", "2026-11-27")])
        self.assertIn("サザンカ", e["say"])
        self.assertIn("花の名前(この名前で書く", B.render_md(self.doc))
        self.assertIn("サザンカが開花中でした", F.draft(self.doc))
        starts = [self.doc["nature"]["facts"][int(p["main"]["fact"][1:]) - 1] for p in self.doc["plans"] if p["main"]["kind"] == "nature"]
        self.assertTrue(all(f["flower_names"] for f in starts if f["subject"] == "flowers"))
        self.assertGreater(self.doc["nature"]["not_start"]["no_flower_name"], 0)

    def test_unnamed_flower_sentence_is_stopped(self):
        d = F.draft(self.doc)
        i = _e(self.doc, "県立相模原公園")["id"]
        self.assertIn("nature_flower_unnamed", _codes(_replace_line(d, i, f"県立相模原公園の花は、11月27日時点で開花中でした。[{i}]"), self.doc))
        self.assertNotIn("nature_flower_unnamed", _codes(_replace_line(d, i, f"県立相模原公園では、11月27日時点で、サザンカが開花中でした。[{i}]"), self.doc))

    def test_unknown_state_date_is_not_a_point(self):
        from datetime import date
        from concierge import nature as NT
        from concierge.common import config
        nd, _ = NT.select(sample("tomorrow-1130"), ["flowers"], [date(2026, 11, 29)], {"name": "横浜", "lat": 35.4437, "lon": 139.638},
                          config(), B)
        e = next(f for f in nd["pool"] if f["name"] == "ヴェルニー公園")
        self.assertEqual((e["current_state"], e["current_date"]), ("状態不明", "2026-11-25"))
        self.assertNotIn("11月25日時点", e["say"])


class OldDateIsNotCurrent(unittest.TestCase):
    """3-4: 対象の日より 1 年以上前の現況の日付は、現況として数えない。"""

    def test_zama_2002(self):
        doc = build(self, "今週末、野鳥を見に行きたい", ["野鳥"], "birds")
        e = _e(doc, "県立座間谷戸山公園")
        self.assertEqual((e["old_current_date"], e["current_date"], e["current_state"]), ("2002-11-30", None, None))
        self.assertIn(e["certainty"], ("typical", "none"))
        self.assertFalse([x for x in e["say"] + e["say_more"] if "2002" in x or "11月30日" in x or "11/30" in x])
        self.assertIn("古い日付(2002-11-30)のため現況として数えない", B.render_md(doc))

    def test_this_year(self):
        from datetime import date
        from concierge import nature as NT
        first = date(2026, 11, 28)
        self.assertTrue(NT.this_year("2025-11-29", first))
        self.assertFalse(NT.this_year("2025-11-28", first))
        self.assertFalse(NT.this_year("2002-11-30", first))


class NatureOnlyFallback(unittest.TestCase):
    """3-6(決定 5 イ): 生きものの語だけの質問の控えの文は、生きものの行から(予報が古いときは、その決まった文を最初に置く決まりのまま)。"""

    def test_birds(self):
        doc = build(self, "今週末、野鳥を見に行きたい", ["野鳥"], "birds")
        r = V.check(F.draft(doc), doc)
        self.assertTrue(r["ok"], r["errors"])
        rows = [x for x in r["final"].split("\n") if x.strip()]
        self.assertTrue(rows[0].startswith(doc["lines"]["data_time"]["text"]))       # 見本の棚は古い(stale_first)
        self.assertEqual(rows[1], "花・紅葉・野鳥では、次の名所があります。")
        self.assertIn("東京港野鳥公園", rows[2])
        self.assertLess(r["final"].index("東京港野鳥公園"), r["final"].index("陣馬山"))      # 山の行は後

    def test_birds_with_a_fresh_shelf_and_the_short_form(self):
        doc = build(self, "今週末、野鳥を見に行きたい", ["野鳥"], "birds", now="2026-11-24T09:00:00+09:00")
        self.assertFalse(doc["shelf"].get("stale"))
        for compact in (False, True):
            r = V.check(F.draft(doc, compact), doc)
            self.assertTrue(r["ok"], r["errors"])
            self.assertEqual(r["final"].split("\n")[0], "花・紅葉・野鳥では、次の名所があります。")

    def test_mountain_question_keeps_the_old_order(self):
        doc = build(self, "今週末、大山の紅葉は?", ["登山・ハイキング", "紅葉"], "oyama")
        d = F.draft(doc)
        self.assertGreater(d.index("花・紅葉・野鳥では"), d.index("[Y"))


class RankReasonNature(unittest.TestCase):
    """3-8: 1 位でない山を先に挙げる理由に、その山の名所の生きものの事実を使える(資料にあるときだけ)。"""

    def test_note_has_the_nature_fact(self):
        doc = build(self, "今週末のおすすめプランは?", ALL, "plan-1130")
        n = next(x for x in doc["rank_notes"] if x["name"] == "大山(伊勢原)" and x["date"] == "2026-11-28")
        E = {f["id"]: f for f in doc["nature"]["facts"]}
        self.assertEqual([E[i]["name"] for i in n["nature"]], ["大山寺・大山阿夫利神社下社"])
        self.assertIn("理由に書ける生きもの", B.render_md(doc))
        self.assertTrue(any("理由に書ける生きもの" in r for r in doc["rules"]))
        other = next(i for i in E if i not in n["nature"])
        y1 = next(f["id"] for f in doc["facts"] if f["name"] == "陣馬山" and f["date"] == "2026-11-28")
        line = f"点数は陣馬山のほうが高いのですが、大山を先に挙げます。[{n['id']}][{n['fact']}][{y1}]大山には紅葉の名所があります。[{n['fact']}]"
        rows = F.draft(doc).split("\n")
        rows = [r.replace("[おすすめ] ", f"[おすすめ] {n['fact']}, ") if r.startswith("[おすすめ]") else r for r in rows]
        rows.insert(1, line + "[@]")                          # 1 番目にすすめる山を大山に(理由の文と、すぐ次の文)
        bad = "\n".join(rows).replace("[@]", f"[{other}]")
        self.assertIn("rank_reason_nature", _codes(bad, doc))
        ok = "\n".join(rows).replace("[@]", f"[{n['nature'][0]}]")
        codes = _codes(ok, doc)
        self.assertNotIn("rank_reason_nature", codes)
        self.assertNotIn("rank_reason_missing", codes)
        self.assertNotIn("nature_score", codes)
        rows2 = list(rows)
        rows2.insert(2, f"{E[other]['name']}もあります。[{other}]")             # 次の行の別の名所の文は、理由の文の続きとして見ない
        self.assertNotIn("rank_reason_nature", _codes("\n".join(rows2).replace("[@]", f"[{n['nature'][0]}]"), doc))

    def test_mountain_only_brief_has_no_nature_in_notes(self):
        base = base_with_shelf(self)
        doc = B.build(question="今週末どこ?", when="今週末", now=parse_now(NOW), base=base)
        self.assertFalse([x for x in doc["rank_notes"] if "nature" in x])


if __name__ == "__main__":
    unittest.main()
