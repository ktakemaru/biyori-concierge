"""返事の反映(2026-11-29。報告書 docs/conversation-fixes-20261129-report.md の「返事の反映」): 通信しない。
- 22(決めてほしいこと 1 の「ウ」): 見どころの時刻は、その夜の資料の星の地点(案に入る地点)の晴れ間を合わせた幅に切りそろえる。
- 25(決めてほしいこと 4 の「ア」と足したこと): 日曜の境目すぎの「今週末」を次の週末で答えるときは、答えの最初の文を
  「今週末の日中はもう終わるので、次の週末(12/5・12/6)で答えます。」にする(verify が最初に 1 回だけ置く)。
見本の棚は tests/fixtures/shelf/(山だけ)・shelf_hl/(山と星と見どころ)。作り物は作り物と書く。"""
import shutil
import unittest
from datetime import datetime

from concierge_helpers import base_with_shelf, build, edit_json
from helpers import FIX, tmpdir

from concierge import brief as B
from concierge import dates as D
from concierge import fallback as F
from concierge import stars as ST
from concierge import verify as V
from concierge.common import JST, brief_schema_errors

HL_FIX = FIX / "shelf_hl"
BOTH = ["登山・ハイキング", "星空"]
NOTICE_1205 = "今週末の日中はもう終わるので、次の週末(12/5・12/6)で答えます。"


def codes(r):
    return {e["code"] for e in r["errors"]}


def passing(doc):
    r = V.check(F.draft(doc), doc)
    if codes(r) == {"too_long"}:
        r = V.check(F.draft(doc, compact=True), doc)
    return r


def resolve_at(s, when="今週末", cutoff="16:00"):
    t = datetime.fromisoformat(s)
    return D.apply_today_cutoff(D.resolve(when, t.astimezone(JST).date()), t, cutoff)


# ---------------------------------------------------------------- 22
def hl_doc(test, edit=None, interest=BOTH, q="28日のおすすめプランは?"):
    base = tmpdir(test, "biyori-crep-")
    shutil.copytree(HL_FIX, base / "shelf")
    edit_json(base / "shelf" / "manifest.json", lambda m: m["agents"]["yamabiyori"].update(data_time="2026-11-27T04:53:19+09:00"))      # 作り物(山の時点だけ)
    if edit:
        for m in ("stars", "milkyway"):
            edit_json(base / "shelf" / "hoshibiyori" / f"{m}.json", edit)
    return build(base, question=q, when="2026-11-28", interest=interest, now="2026-11-27T10:00:00+09:00")


def clear_ends(ends, default=None):
    """作り物: 11/28 の夜の、条件を通った地点の晴れ間の終わりを変える(ends: site_id → 「HH:MM」。ほかの地点は default)。"""
    def fn(d):
        for r in d["requested_nights"]:
            if r["night_date"] != "2026-11-28":
                continue
            for s in r["sites"]:
                hm = ends.get(s["site_id"], default)
                if s["status"] == "passed" and s.get("clear_end") and hm:
                    s["clear_end"] = s["clear_start"][:11] + f"{hm}:00+09:00"
    return fn


class HighlightSpan(unittest.TestCase):
    """22: 見どころの時刻は、その夜の資料の星の地点の晴れ間を合わせた幅(いちばん早い始まり〜いちばん遅い終わり)に切りそろえる。"""

    def setUp(self):
        self.plain = hl_doc(self)
        self.sites = [f["site_id"] for f in self.plain["stars"]["facts"]]
        self.assertGreaterEqual(len(self.sites), 2)

    def hl(self, doc, name):
        return next((f for f in doc["stars"]["highlights"]["facts"] if f["name"] == name), None)

    def test_span_ends_at_the_latest_clear_end_of_the_sites_in_the_brief(self):
        doc = hl_doc(self, clear_ends({self.sites[1]: "20:00"}, default="19:30"))      # 作り物: 1 地点だけ 20:00、ほかは 19:30
        self.assertEqual([f["site_id"] for f in doc["stars"]["facts"]], self.sites)        # 地点の選び方は変わらない
        sat = self.hl(doc, "土星")
        self.assertEqual([sl["say"][0] for sl in sat["slots"]], ["18:03〜20:00"])
        self.assertIsNone(self.hl(doc, "オリオン座"))                                     # 20:18 からの対象は、晴れ間の外なので入れない
        self.assertEqual(brief_schema_errors(doc), [])
        self.assertTrue(passing(doc)["ok"])

    def test_sites_outside_the_brief_do_not_widen_the_span(self):
        doc = hl_doc(self, clear_ends({}, default="19:30"))                               # 作り物: どの地点も 19:30
        self.assertEqual([sl["say"][0] for sl in self.hl(doc, "土星")["slots"]], ["18:03〜19:30"])
        pool_only = None
        for r in __import__("json").loads((HL_FIX / "hoshibiyori" / "stars.json").read_text(encoding="utf-8"))["requested_nights"]:
            if r["night_date"] == "2026-11-28":
                pool_only = next(s["site_id"] for s in r["sites"] if s["status"] == "passed" and s.get("site_id") and s["site_id"] not in self.sites)
        doc = hl_doc(self, clear_ends({pool_only: "20:30"}, default="19:30"))             # 作り物: 資料に入らない地点だけ 20:30
        self.assertNotIn(pool_only, [f["site_id"] for f in doc["stars"]["facts"]])
        self.assertEqual([sl["say"][0] for sl in self.hl(doc, "土星")["slots"]], ["18:03〜19:30"])

    def test_the_old_moon_free_end_is_stopped(self):
        doc = hl_doc(self, clear_ends({}, default="19:30"), interest=["星空"], q="土曜の夜に星を見たい。昼は何をするといい?")
        f = self.hl(doc, "土星")
        good = F.draft(doc)
        self.assertTrue(V.check(good, doc)["ok"])
        at = next(ln for ln in good.split("\n") if "に見られる星や惑星の目安は" in ln)
        for t, ok in (("18:03〜19:30", True), ("18:03〜20:33", False)):
            with self.subTest(t):
                r = V.check(good.replace(at + "\n", f"{at}\n28日(土)の夜は、宵の{t}に土星が見られる目安です。[{f['id']}]\n", 1), doc)
                self.assertEqual(r["ok"], ok, r["errors"])
                if not ok:
                    self.assertIn("time_mismatch", codes(r))

    def test_clear_span_and_fallback_to_the_moon_free_window(self):
        facts = [{"date": "2026-11-28", "values": [{"key": "clear_window", "value": ["2026-11-28T18:10:00+09:00", "2026-11-28T19:00:00+09:00"]}]},
                 {"date": "2026-11-28", "values": [{"key": "clear_window", "value": ["2026-11-28T22:00:00+09:00", "2026-11-29T01:00:00+09:00"]}]},
                 {"date": "2026-11-29", "values": [{"key": "clear_window", "value": ["2026-11-29T18:00:00+09:00", "2026-11-29T23:00:00+09:00"]}]}]
        self.assertEqual(ST.clear_span(facts, "2026-11-28"), ("2026-11-28T18:10:00+09:00", "2026-11-29T01:00:00+09:00"))      # 間があいても 1 つの幅
        self.assertEqual(ST.clear_span(facts, "2026-11-29"), ("2026-11-29T18:00:00+09:00", "2026-11-29T23:00:00+09:00"))      # 夜ごと
        self.assertIsNone(ST.clear_span(facts, "2026-11-30"))
        self.assertIsNone(ST.clear_span([{"date": "2026-11-28", "values": []}], "2026-11-28"))      # 晴れ間の無い地点だけなら、月の無い時間帯(今まで)


# ---------------------------------------------------------------- 25
def fresh_sunday(test, now="2026-10-18T17:00:00+09:00", when="今週末", stale=False):
    """山だけの見本(2026-10-15)。作り物: 山の時点を now の 3 時間前にする(stale=True なら見本のまま = 古い予報)。"""
    t = datetime.fromisoformat(now)
    edit = None if stale else (lambda d: edit_json(d / "manifest.json", lambda m: m["agents"]["yamabiyori"].update(
        data_time=t.replace(hour=t.hour - 3).isoformat())))
    base = base_with_shelf(test, edit=edit)
    return build(base, question="今週末、登山に行くならどこ?", when=when, now=now)


class NextWeekendNotice(unittest.TestCase):
    """25: 日曜の 16:00(境目)すぎの「今週末」は次の週末で答え、答えの最初の文で、そのことを日付つきで言う。"""

    def test_text_and_when_it_is_made(self):
        self.assertEqual(B.when_notice(resolve_at("2026-11-29T16:30:00+09:00")), NOTICE_1205)
        self.assertEqual(B.when_notice(resolve_at("2026-11-29T16:00:00+09:00")), NOTICE_1205)
        self.assertEqual(B.when_notice(resolve_at("2026-12-27T20:00:00+09:00")), "今週末の日中はもう終わるので、次の週末(1/2・1/3)で答えます。")      # 年をまたぐ
        for s, when in (("2026-11-29T15:59:00+09:00", "今週末"),     # 境目の前(今日の日曜のまま)
                        ("2026-11-28T16:30:00+09:00", "今週末"),     # 土曜の境目すぎ(日曜だけ。次の週末ではない)
                        ("2026-11-29T17:00:00+09:00", "来週末"),     # 来週末と言われた(境目を見ない)
                        ("2026-11-29T17:00:00+09:00", "明日"),
                        ("2026-11-25T17:00:00+09:00", "今週末")):    # 平日
            with self.subTest(s=s, when=when):
                self.assertIsNone(B.when_notice(resolve_at(s, when)))
        self.assertIsNone(B.when_notice(resolve_at("2026-11-29T17:00:00+09:00", cutoff=None)))

    def test_brief_has_the_line_after_the_other_lines_and_the_rule_first(self):
        doc = fresh_sunday(self)
        L = doc["lines"]
        self.assertEqual(doc["when"]["rule"], "next_weekend_after_cutoff")
        self.assertEqual(L["when_notice"]["text"], "今週末の日中はもう終わるので、次の週末(10/24・10/25)で答えます。")
        ids = [int(x["id"][1:]) for x in [L[k] for k in L if isinstance(L[k], dict)] + [y for k in L if isinstance(L[k], list) for y in L[k]]]
        self.assertEqual(int(L["when_notice"]["id"][1:]), max(ids))      # 前からある文の番号は変えない
        self.assertEqual(doc["rules"][0], B.WHEN_NOTICE_RULE)
        self.assertEqual(brief_schema_errors(doc), [])
        self.assertIn(L["when_notice"]["text"], B.render_md(doc))
        before = fresh_sunday(self, now="2026-10-18T15:00:00+09:00")
        self.assertIsNone(before["lines"]["when_notice"])
        self.assertNotIn(B.WHEN_NOTICE_RULE, before["rules"])

    def test_verify_puts_it_first_exactly_once(self):
        doc = fresh_sunday(self)
        w = doc["lines"]["when_notice"]
        good = F.draft(doc)
        self.assertNotIn(w["text"], good)                                  # 控えの文には書かない(verify が置く)
        r = V.check(good, doc)
        self.assertTrue(r["ok"], r["errors"])
        self.assertTrue(r["final"].startswith(w["text"] + "\n"))
        self.assertEqual(r["final"].count(w["text"]), 1)
        rows = good.split("\n")
        for name, draft in (("first", "\n".join([f"{w['text']}[{w['id']}]"] + rows)),
                            ("middle", "\n".join(rows[:3] + [f"{w['text']}[{w['id']}]"] + rows[3:])),
                            ("same_line", "\n".join([rows[0] + f"{w['text']}[{w['id']}]"] + rows[1:]))):
            with self.subTest(name):
                r2 = V.check(draft, doc)
                self.assertTrue(r2["ok"], r2["errors"])
                self.assertEqual(r2["final"], r["final"])
        r3 = V.check(F.draft(doc, compact=True), doc)
        self.assertTrue(r3["ok"], r3["errors"])
        self.assertTrue(r3["final"].startswith(w["text"] + "\n"))

    def test_altered_notice_is_stopped(self):
        doc = fresh_sunday(self)
        w = doc["lines"]["when_notice"]
        r = V.check(f"{w['text'].replace('次の週末', '来週末')}[{w['id']}]\n" + F.draft(doc), doc)
        self.assertIn("line_altered", codes(r))

    def test_stale_forecast_starts_with_the_notice_then_the_time(self):
        """古い予報(最初の文は予報の時点。利用者の決定 2026-11-25)でも、次の週末の文をいちばん最初にし、予報の時点はその次。"""
        doc = fresh_sunday(self, stale=True)
        self.assertTrue(doc["shelf"]["stale"])
        r = passing(doc)
        self.assertTrue(r["ok"], r["errors"])
        rows = r["final"].split("\n")
        self.assertEqual(rows[0], doc["lines"]["when_notice"]["text"])
        self.assertTrue(rows[1].startswith(doc["lines"]["data_time"]["text"]))

    def test_run_writes_the_final_with_the_notice(self):
        import os
        from pathlib import Path
        doc = fresh_sunday(self)
        base = Path(os.environ["BIYORI_CONCIERGE_DATA_DIR"])              # 置き場(fresh_sunday の base_with_shelf が向けた)
        res = V.run(F.draft(doc), doc["id"], base, datetime.fromisoformat("2026-10-18T17:01:00+09:00"))
        self.assertEqual(res["status"], "PASS", res["errors"])
        self.assertTrue(res["text"].startswith(doc["lines"]["when_notice"]["text"] + "\n"))

    def test_stars_brief_on_sunday_evening(self):
        base = tmpdir(self, "biyori-crep-")
        shutil.copytree(HL_FIX, base / "shelf")
        doc = build(base, question="今週末の山と星は?", when="今週末", interest=BOTH, now="2026-11-29T17:00:00+09:00")
        self.assertEqual(doc["lines"]["when_notice"]["text"], NOTICE_1205)
        self.assertEqual(doc["when"]["tonight"]["date"], "2026-11-29")      # 今夜の星は残す(今まで)
        r = passing(doc)
        self.assertTrue(r["ok"], r["errors"])
        self.assertTrue(r["final"].startswith(NOTICE_1205 + "\n"))


if __name__ == "__main__":
    unittest.main()
