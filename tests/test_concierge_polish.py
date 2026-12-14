"""答えの直し(2026-11-29。指示書 conversation-fixes-20261129 第 4 部): 予報の時点の 1 行と古さ・末尾のモデルの回・「全76座」・
晴れ間が終わる理由・見どころの置き場所・点数が 1 位の山に触れる文・「今日」の境目(4 つのビヨリ共通の決まり 4)。通信しない。
見本の棚は tests/fixtures/shelf/(山だけ)・shelf_hl/(山と星と見どころ)。作り物は作り物と書く。"""
import helpers  # noqa: E402  出発地の前提(横浜)の固定
import shutil
from pathlib import Path
import unittest
from datetime import datetime

from concierge_helpers import base_with_shelf, build, edit_json
from helpers import FIX, ROOT, tmpdir

from concierge import dates as D
from concierge import fallback as F
from concierge import verify as V
from concierge.common import JST, brief_schema_errors

HL_FIX = FIX / "shelf_hl"
BOTH = ["登山・ハイキング", "星空"]
Q = "28日のおすすめプランは?"


def codes(r):
    return {e["code"] for e in r["errors"]}


def hl_base(test, edit=None):
    base = tmpdir(test, "biyori-cpol-")
    shutil.copytree(HL_FIX, base / "shelf")
    edit_json(base / "shelf" / "manifest.json", lambda m: m["agents"]["yamabiyori"].update(data_time="2026-11-27T04:53:19+09:00"))      # 作り物(山の時点だけ)
    if edit:
        edit(base / "shelf")
    return base


def hl_doc(test, when="2026-11-28", interest=BOTH, now="2026-11-27T10:00:00+09:00", edit=None):
    return build(hl_base(test, edit), question=Q, when=when, interest=interest, now=now)


def example(head):
    text = (ROOT / "docs" / "answer-voice.md").read_text(encoding="utf-8")
    return text.split(head, 1)[1].split("```", 2)[1].strip("\n") + "\n"


HL_HEAD = "### 山と星と見どころがそろった日の手本"


class TimeLine(unittest.TestCase):
    """4-5・4-6: 結論のあとの 1 行は時点と古さだけ。モデルの回は末尾(data_runs)。古い予報の文は今までどおり。"""

    def test_mountain_only_line_has_the_age(self):
        doc = build(base_with_shelf(self))
        L = doc["lines"]
        self.assertEqual(L["data_time"]["text"], "山の予報は 10月15日(木) 5:00 時点(約3時間前)のものです。")
        self.assertEqual(L["data_runs"]["text"], "山の予報のもとにしたモデルの回は、気象庁 MSM は 9月24日(木) 12時の回、ECMWF は 9月24日(木) 9時の回です。")
        self.assertEqual(brief_schema_errors(doc), [])
        self.assertEqual(build(base_with_shelf(self), now="2026-10-15T05:30:00+09:00")["lines"]["data_time"]["text"],
                         "山の予報は 10月15日(木) 5:00 時点(1時間以内)のものです。")

    def test_stale_line_is_as_before(self):
        doc = build(base_with_shelf(self), now="2026-10-16T08:00:00+09:00")             # 27 時間前 = 古い予報(境目 24 時間は変えない)
        self.assertEqual(doc["lines"]["data_time"]["text"],
                         "山の予報は 10月15日(木) 5:00 時点のもので、27 時間前の古い予報です(気象庁 MSM は 9月24日(木) 12時の回、ECMWF は 9月24日(木) 9時の回)。")
        self.assertIsNone(doc["lines"]["data_runs"])
        r = V.check(F.draft(doc), doc)
        self.assertTrue(r["ok"], r["errors"])
        self.assertTrue(r["final"].startswith(doc["lines"]["data_time"]["text"]))

    def test_mountain_and_stars_in_one_line(self):
        doc = hl_doc(self)
        L = doc["lines"]
        self.assertEqual(L["data_time"]["text"], "山の予報は 11月27日(金) 4:53 時点(約5時間前)、星の予報は 11月27日(金) 9:06 時点(1時間以内)のものです。")
        self.assertEqual(L["star_data_time"]["text"], "星の予報のもとにしたモデルの回は、記録にありません。")
        same = hl_doc(self, edit=lambda d: edit_json(d / "manifest.json", lambda m: m["agents"]["yamabiyori"].update(data_time="2026-11-27T09:30:00+09:00")))
        self.assertEqual(same["lines"]["data_time"]["text"], "山と星の予報は、11月27日(金) 9:30・9:06 時点(1時間以内)のものです。")

    def test_coverage_says_all_mountains(self):
        self.assertEqual(hl_doc(self)["lines"]["coverage"]["text"], "山は、ヤマビヨリの全76座を調べた予報です。")
        self.assertIn("76 座のうち 3 座", build(base_with_shelf(self))["lines"]["coverage"]["text"])

    def test_runs_line_is_placed_after_coverage_when_missing(self):
        doc = build(base_with_shelf(self))
        L = doc["lines"]
        y = next(f for f in doc["facts"] if f["main_ok"] and f["rank"] == 1 and not f["hazards"])
        body = [f"いちばんのおすすめは、{y['label']}の{y['name']}です。[{y['id']}]", f"{L['data_time']['text']}[{L['data_time']['id']}]", "",
                f"{doc['gaps'][0]['text']}[{doc['gaps'][0]['id']}]", "", f"{L['coverage']['text']}[{L['coverage']['id']}]", "",
                f"{L['attribution']['text']}[{L['attribution']['id']}]", "", f"[おすすめ] {y['id']}"]
        r = V.check("\n".join(body) + "\n", doc)
        self.assertTrue(r["ok"], r["errors"])
        rows = r["final"].split("\n")
        self.assertEqual(rows[rows.index(L["coverage"]["text"]) + 1], L["data_runs"]["text"])
        self.assertEqual(r["final"].count(L["data_runs"]["text"]), 1)
        body.insert(6, f"{L['data_runs']['text']}[{L['data_runs']['id']}]")      # 書いてあれば、そのまま(2 回にしない)
        self.assertEqual(V.check("\n".join(body) + "\n", doc)["final"].count(L["data_runs"]["text"]), 1)

    def test_fallback_puts_the_details_at_the_end(self):
        for doc in (build(base_with_shelf(self)), hl_doc(self)):
            r = V.check(F.draft(doc), doc)
            self.assertTrue(r["ok"], r["errors"])
            t, L = r["final"], doc["lines"]
            self.assertLess(t.index(L["data_time"]["text"]), t.index(L["coverage"]["text"]))
            self.assertLess(t.index(L["coverage"]["text"]), t.index(L["data_runs"]["text"]))
            self.assertLess(t.index(L["data_runs"]["text"]), t.index(L["attribution"]["text"]))
            self.assertEqual(t.split("\n")[1], L["data_time"]["text"])             # 結論のすぐあと


class Names(unittest.TestCase):
    def test_fallback_shortens_the_second_mention(self):
        def same_wind(shelf_dir):          # 土曜の横岳の稜線の風を八ヶ岳と同じにして、八ヶ岳(赤岳)を 1 番目にする(同点の並びは風 → 距離)
            def f(d):
                for p in d["proposals"]:
                    if p["id"] == "yamabiyori:explore:2026-10-17:m003":
                        next(e for e in p["evidence"] if e["metric"] == "ridge_wind_ms")["value"] = 5.4
            edit_json(Path(shelf_dir) / "proposals" / "yamabiyori.json", f)
        doc = build(base_with_shelf(self, edit=same_wind))
        t = V.check(F.draft(doc), doc)["final"]
        self.assertIn("いちばんのおすすめは、10月17日(土)の八ヶ岳(赤岳)です。", t)
        self.assertIn("10月17日(土)の八ヶ岳(標高", t)                          # 2 回目からは短い名前(決まった文の中はそのまま)
        self.assertNotIn("八ヶ岳(赤岳)(標高", t)

    def test_brief_shows_the_access_without_the_vehicle_kind(self):
        from concierge import brief as B
        doc = hl_doc(self)
        md = B.render_md(doc)
        self.assertNotIn("ロープウェイ/ゴンドラ", md)
        self.assertIn("ケーブルカー・ロープウェイ等あり", md)
        self.assertIn("ロープウェイ/ゴンドラ", {f["access"] for f in doc["facts"]})      # 資料の値は棚のまま


class ApproxSay(unittest.TestCase):
    """2026-11-30 第2部 2-2: 資料の Markdown の「約の表記」に時刻が混じらない(表示だけ。資料の JSON と照合は変えない)。"""
    def doc(self, peak):
        def fn(shelf_dir):
            def f(d):
                p = next(p for p in d["proposals"] if p["id"] == "yamabiyori:explore:2026-10-17:m002")
                next(e for e in p["evidence"] if e["metric"] == "day_peak_wind_ms")["value"] = peak
            edit_json(Path(shelf_dir) / "proposals" / "yamabiyori.json", f)
        return build(base_with_shelf(self, edit=fn))

    def line(self, doc, head):
        from concierge import brief as B
        rows = [x for x in B.render_md(doc).splitlines() if x.startswith(f"  - 行動時間帯のピークの風速: {head}")]
        self.assertEqual(len(rows), 1, rows)
        return rows[0]

    def test_integer_value_has_no_approx_and_shows_the_hour_apart(self):
        doc = self.doc(8.0)
        self.assertEqual(self.line(doc, "8 m/s"), "  - 行動時間帯のピークの風速: 8 m/s(時刻: 5時、05時)")
        v = next(v for f in doc["facts"] if f["mountain_id"] == "m002" and f["date"] == "2026-10-17"
                 for v in f["values"] if v["key"] == "day_peak_wind_ms")
        self.assertEqual(v["say"], ["8 m/s", "5時", "05時"])                    # 資料の JSON は今までどおり

    def test_rounded_value_keeps_only_the_number_in_approx(self):
        self.assertEqual(self.line(self.doc(13.7), "13.7 m/s"), "  - 行動時間帯のピークの風速: 13.7 m/s(約の表記: 約14 m/s)(時刻: 5時、05時)")


class WindowEnd(unittest.TestCase):
    """4-2: すすめた地点の、晴れ間が終わる理由の決まった文は必ず要る。"""

    def test_missing_window_end_line_is_stopped(self):
        doc = hl_doc(self)
        good = example(HL_HEAD)
        self.assertTrue(V.check(good, doc)["ok"])
        x = next(x for x in doc["lines"]["star_window_ends"] if x["fact"] == "S006")
        bad = good.replace(f"{x['text']}[{x['id']}]\n", "")
        r = V.check(bad, doc)
        self.assertIn("line_missing", codes(r))
        self.assertTrue(any(x["id"] in e["detail"] for e in r["errors"]))


class HighlightPlace(unittest.TestCase):
    """4-3: 見どころは、夜ごとに 1 つの段落で 1 回。案の段落に混ぜない。"""

    def setUp(self):
        self.doc = hl_doc(self)
        self.good = example(HL_HEAD)
        self.hl = "28日(土)の夜は、宵の18:03〜20:31に土星と夏の大三角、20:18からオリオン座が見られる目安です。[H1][H3][H2]"

    def test_in_the_plan_paragraph_is_stopped(self):
        bad = self.good.replace("\n\n" + self.hl, "\n" + self.hl, 1)
        self.assertIn("highlight_in_plan", codes(V.check(bad, self.doc)))

    def test_twice_is_stopped(self):
        bad = self.good.replace("[L22]\n", f"[L22]\n{self.hl}\n", 1)
        self.assertIn("highlight_repeated", codes(V.check(bad, self.doc)))

    def test_time_outside_the_window_is_stopped(self):
        bad = self.good.replace("宵の18:03〜20:31に", "宵の18:03〜22:00に")
        self.assertIn("time_mismatch", codes(V.check(bad, self.doc)))


class RankNote(unittest.TestCase):
    """4-4: 点数が 1 位の山を 1 番目にしないときは、[C…](rank_note)の印の文が要る。"""

    def test_facts(self):
        doc = hl_doc(self)
        n = next(x for x in doc["rank_notes"] if x["name"] == "大山(伊勢原)")
        top = next(f for f in doc["facts"] if f["id"] in n["among"])
        self.assertEqual((top["name"], top["rank"]), ("陣馬山", 1))
        self.assertEqual(n["say"], ["点数は陣馬山のほうが高い"])
        self.assertFalse(any(x["fact"] == top["id"] for x in doc["rank_notes"]))       # 1 位の山には作らない

    def test_missing_reason_is_stopped(self):
        doc = hl_doc(self)
        bad = example(HL_HEAD).replace("点数は陣馬山のほうが高いのですが、大山を先に挙げます。[C6][Y001][Y005]", "")
        self.assertIn("rank_reason_missing", codes(V.check(bad, doc)))

    def test_not_needed_when_the_first_is_rank_one_or_the_question_is_about_stars(self):
        doc = build(base_with_shelf(self))
        self.assertTrue(V.check(F.draft(doc), doc)["ok"])                       # 控えの文は 1 位の山から
        stars = hl_doc(self, interest=["星空"])
        r = V.check(example("### 見どころが無い夜の手本"), stars)
        self.assertNotIn("rank_reason_missing", codes(r))


class TodayCutoff(unittest.TestCase):
    """決まり 4(4 つのビヨリ共通。docs/wait-notice.md 7 章): 日にちを言っていない質問は、16:00(仮の値)を過ぎたら明日から数える。"""

    def at(self, s, when="今週末", cutoff="16:00"):
        t = datetime.fromisoformat(s)
        return D.apply_today_cutoff(D.resolve(when, t.astimezone(JST).date()), t, cutoff)

    def test_saturday(self):
        self.assertEqual([d["date"] for d in self.at("2026-11-28T15:59:00+09:00")["days"]], ["2026-11-28", "2026-11-29"])
        for s in ("2026-11-28T16:00:00+09:00", "2026-11-28T23:30:00+09:00"):
            with self.subTest(s):
                r = self.at(s)
                self.assertEqual([d["date"] for d in r["days"]], ["2026-11-29"])
                self.assertEqual(r["tonight"]["date"], "2026-11-28")             # 夜の星は今夜を候補にしてよい
                self.assertEqual(r["rule"], "weekend_after_cutoff")

    def test_sunday_after_the_cutoff_is_the_next_weekend(self):
        r = self.at("2026-11-29T16:30:00+09:00")
        self.assertEqual([d["date"] for d in r["days"]], ["2026-12-05", "2026-12-06"])
        self.assertEqual(r["tonight"]["date"], "2026-11-29")
        self.assertEqual([d["date"] for d in self.at("2026-11-29T15:59:00+09:00")["days"]], ["2026-11-29"])

    def test_other_specs_and_weekdays_are_unchanged(self):
        for when in ("明日", "2026-11-28", "来週末"):
            with self.subTest(when):
                self.assertNotIn("tonight", self.at("2026-11-28T23:30:00+09:00", when))
        self.assertNotIn("tonight", self.at("2026-11-25T23:30:00+09:00"))      # 水曜(今日は対象の日に無い)
        self.assertNotIn("tonight", self.at("2026-11-28T23:30:00+09:00", cutoff=None))
        from concierge.common import config
        self.assertEqual(config()["concierge"]["dates"]["today_cutoff"], "16:00")

    def test_brief_keeps_tonight_only_for_the_stars(self):
        doc = hl_doc(self, when="今週末", now="2026-11-28T23:30:00+09:00")
        self.assertEqual([d["date"] for d in doc["when"]["days"]], ["2026-11-29"])
        self.assertEqual(doc["when"]["tonight"]["date"], "2026-11-28")
        self.assertFalse(any(f["date"] == "2026-11-28" for f in doc["facts"]))      # 山は今日を入れない
        self.assertIn("2026-11-28", {t["date"] for t in doc["stars"]["counts"]})       # 星は今夜も見る
        self.assertEqual(brief_schema_errors(doc), [])
        r = V.check(F.draft(doc), doc)
        if codes(r) == {"too_long"}:
            r = V.check(F.draft(doc, compact=True), doc)
        self.assertTrue(r["ok"], r["errors"])
        early = hl_doc(self, when="今週末", now="2026-11-28T10:00:00+09:00")
        self.assertEqual([d["date"] for d in early["when"]["days"]], ["2026-11-28", "2026-11-29"])
        self.assertNotIn("tonight", early["when"])


class Docs(unittest.TestCase):
    def test_the_common_rules_are_in_wait_notice_section_7(self):
        t = (ROOT / "docs" / "wait-notice.md").read_text(encoding="utf-8")
        sec = t.split("## 7. 4つのビヨリ共通の答え方(2026-11-29)", 1)[1]
        for w in ("決まり 1", "許可を待たずに実行する", "最初の長い作業の直前に 1 回だけ", "決まり 2", "決まり 3", "ファイルの名前を、答えの最後に 1 行",
                  "決まり 4", "16:00(仮の値)", "夜の星は別"):
            with self.subTest(w):
                self.assertIn(w, sec)
        self.assertIn("docs/wait-notice.md`(4 つのビヨリ共通。決まり 1〜4 は 7 章)", (ROOT / "AGENTS.md").read_text(encoding="utf-8"))

def setUpModule():
    # このファイルの例は出発地が横浜だったころに作った(距離・近い順・「横浜から」の文)。前提の横浜を固定する(helpers.pin_origin_yokohama。2026-12-14)
    helpers.pin_origin_yokohama()


def tearDownModule():
    helpers.unpin_origin()



if __name__ == "__main__":
    unittest.main()
