"""星の地点が無い夜の流星群と月・夜空の暦(highlights.calendar)・流星群の言い切りの検査(本人の決定 2026-12-16)。通信しない。
見本は shelf_hl(ホシビヨリ 1.2.0 の実物から減らしたもの)に、暦の欄を作り物で足したもの。"""
import json
import unittest

from test_concierge_nature import ALL, base_hl, build
from test_concierge_stars import edit_json

from concierge import fallback as F
from concierge import verify as V

ZERO = "2026-12-04"          # 見本で、条件を通った地点が 0 の夜
Q = "ふたご座流星群のころ、星を見たい"


def row(days, active, **kw):
    """暦の流星群 1 つ(作り物。活動の期間は試験の値)。"""
    return {"id": "geminids", "name": "ふたご座流星群", "peak_time": "2026-12-14T23:00:00+09:00", "peak_night_date": "2026-12-14", "nights_from_peak": days,
            "zhr": 150, "caveat": "理想の条件での目安で、実際に見える数はこれより少ない", "source": "試験", "radiant_start": None, "radiant_end": None,
            "active": active, "active_start": "2026-12-04" if active else None, "active_end": "2026-12-20" if active else None,
            "active_text": "ふたご座流星群の活動期間中(極大は12月14日)" if active else None, "active_source": "試験", **kw}


def make(test, when, rows, q=Q):
    base = base_hl(test)

    def fn(d):
        moon = {"illuminated_fraction": 0.15, "up_intervals": [{"start": "2026-12-05T04:00:00+09:00", "end": "2026-12-05T05:00:00+09:00"}]}
        if rows is not None:
            d["highlights"]["calendar"] = {ds: {"night_date": ds, "moon": moon, "showers": [r]} for ds, r in rows.items()}
    edit_json(base / "shelf" / "hoshibiyori" / "stars.json", fn)
    return build(test, q, ["星空"], nature=None, base=base, when=when)


def cal(doc):
    return [x["text"] for x in doc["lines"].get("star_calendar") or []]


class ZeroNight(unittest.TestCase):
    def test_peak_night_without_sites_is_said_with_the_moon(self):
        d = make(self, ZERO, {ZERO: row(0, True, peak_time="2026-12-05T12:00:00+09:00")})
        self.assertEqual(len(cal(d)), 1)
        self.assertTrue(cal(d)[0].startswith("12月4日(金)の夜は、"), cal(d))
        self.assertIn("すすめられる場所がありませんが、ふたご座流星群の極大(12月5日(土) 12:00)の夜です。", cal(d)[0])
        self.assertIn("月が出ているのは翌4:00〜翌5:00(輝面15%)", cal(d)[0])
        r = V.check(F.draft(d), d)
        self.assertTrue(r["ok"], r["errors"])
        self.assertIn(cal(d)[0], r["final"])
        bad = V.check(F.draft(d).replace(cal(d)[0], ""), d)
        self.assertIn("line_missing", [e["code"] for e in bad["errors"]])

    def test_night_beyond_the_forecast_uses_the_peak_night(self):
        """予報の範囲の外の夜でも、ホシビヨリの showers の極大の夜(今の棚にもある値)で書ける。"""
        d = make(self, "2026-12-14", None)
        self.assertIn("雲の予報をまだ調べていませんが、ふたご座流星群の極大", cal(d)[0])
        r = V.check(F.draft(d), d)
        self.assertTrue(r["ok"], r["errors"])

    def test_active_nights_in_a_row_are_one_line(self):
        ds = ["2026-12-11", "2026-12-12", "2026-12-13"]
        d = make(self, f"{ds[0]}..{ds[-1]}", {x: row(int(x[-2:]) - 14, True) for x in ds})
        self.assertEqual(cal(d), ["12月11日〜12月13日の夜は、ふたご座流星群の活動期間中(極大は12月14日)です。"])
        r = V.check(F.draft(d), d)
        self.assertTrue(r["ok"], r["errors"])

    def test_active_only_within_three_nights_of_the_peak(self):
        """期間の中でも、極大の夜から 4 夜以上離れた夜は「活動期間中」と書かない(本人の決定 2026-12-17。棚の active_text があっても)。"""
        for n in (-10, -4, 4):
            d = make(self, ZERO, {ZERO: row(n, True)})
            self.assertEqual((cal(d), d["stars"]["highlights"]["showers"]), ([], []), n)
            r = V.check(F.draft(d) + "\n\n4日(金)の夜は、ふたご座流星群の活動期間中です。", d)
            self.assertIn("shower_claim", [e["code"] for e in r["errors"]], n)
        for n in (-3, 3):
            self.assertEqual(cal(make(self, ZERO, {ZERO: row(n, True)})), ["12月4日(金)の夜は、ふたご座流星群の活動期間中(極大は12月14日)です。"], n)

    def test_outside_the_period_is_not_a_fact(self):
        d = make(self, ZERO, {ZERO: row(-10, False)})
        self.assertEqual((cal(d), d["stars"]["highlights"]["showers"]), ([], []))

    def test_unknown_period_never_says_active(self):
        d = make(self, ZERO, {ZERO: row(-3, None)})
        self.assertEqual(cal(d), ["12月4日(金)の夜は、ふたご座流星群の極大(12月14日)の3日前の夜です。"])
        self.assertNotIn("活動", json.dumps(d["stars"]["highlights"]["showers"], ensure_ascii=False))


class PeakInPeriod(unittest.TestCase):
    """期間を聞かれた答えには、極大の夜が期間に入るときだけ、極大の夜の 1 行(本人の決定 2026-12-17)。"""
    TEXT = "12月14日(月)の夜は、ふたご座流星群の極大(12月14日(月) 23:00)の夜です。"

    def digest(self, when):
        base = base_hl(self)

        def fn(d):
            d["highlights"]["calendar"] = {f"2026-12-{n}": {"night_date": f"2026-12-{n}", "moon": {}, "showers": [row(n - 14, True)]} for n in range(11, 17)}
            for x in d["highlights"]["showers"]:
                x.update(peak_time="2026-12-14T23:00:00+09:00", night_date="2026-12-14")
        edit_json(base / "shelf" / "hoshibiyori" / "stars.json", fn)
        return build(self, "来週のおすすめを教えて", ALL, nature=None, base=base, when=when)

    def test_digest_of_a_period_says_the_peak_night(self):
        d = self.digest("2026-12-12..2026-12-16")
        self.assertTrue(d.get("digest"))
        self.assertEqual([x["text"] for x in d["lines"]["star_peak"]], [self.TEXT])
        r = V.check(F.draft(d), d)
        self.assertTrue(r["ok"], r["errors"])
        self.assertIn(self.TEXT, r["final"])
        self.assertIn("line_missing", [e["code"] for e in V.check(F.draft(d).replace(self.TEXT, ""), d)["errors"]])

    def test_not_when_the_peak_is_outside_or_one_day(self):
        for when in ("2026-12-15..2026-12-16", "2026-12-11..2026-12-13"):
            d = self.digest(when)
            self.assertNotIn("star_peak", d["lines"], when)
        self.assertEqual([x["text"] for x in self.digest("2026-12-14")["lines"]["star_peak"]], [self.TEXT])      # 1 日だけでも入れる(2026-12-17 の C2 で変えた)

    def test_one_day_with_sites_says_the_peak_night(self):
        """1 日だけの質問でも、その夜が極大の夜なら 1 行を入れる(2026-12-17 の C2)。極大の夜でなければ入れない。"""
        day, text = "2026-11-28", "11月28日(土)の夜は、ふたご座流星群の極大(11月28日(土) 23:00)の夜です。"
        peak = {"peak_time": "2026-11-28T23:00:00+09:00", "peak_night_date": day}
        d = make(self, day, {day: row(0, True, **peak)}, q="11月28日のおすすめ")
        self.assertTrue(d["stars"]["facts"])
        self.assertEqual(([x["text"] for x in d["lines"]["star_peak"]], cal(d)), ([text], []))
        r = V.check(F.draft(d), d)
        self.assertTrue(r["ok"], r["errors"])
        self.assertIn(text, r["final"])
        self.assertIn("line_missing", [e["code"] for e in V.check(F.draft(d).replace(text, ""), d)["errors"]])
        self.assertNotIn("star_peak", make(self, day, {day: row(-2, True)}, q="11月28日のおすすめ")["lines"])

    def test_other_answers_need_the_calendar_line(self):
        d = make(self, "2026-12-12..2026-12-16", {"2026-12-14": row(0, True, peak_time="2026-12-14T23:00:00+09:00")}, q="来週、星を見たい")
        self.assertNotIn("star_peak", d["lines"])
        (line,) = cal(d)
        text = F.draft(d)
        self.assertTrue(V.check(text, d)["ok"])
        self.assertIn("line_missing", [e["code"] for e in V.check(text.replace(line, ""), d)["errors"]])


class MoonAndPlanets(unittest.TestCase):
    """月と惑星の接近・見える惑星(ホシビヨリの highlights.calendar の moon_conjunctions・planets。2026-12-17 の C5)。"""
    DAY, MOON = "2026-11-28", {"illuminated_fraction": 0.8, "up_intervals": []}

    def night(self, when=None, near=True, extra=None, q="11月28日の星空のおすすめ"):
        base = base_hl(self)
        row = lambda name, t, sep, alt, unv=False: {"id": name, "name": name, "kind": "惑星", "start": t, "end": t, "closest_time": t, "separation_deg": sep,      # noqa: E731
                                                    "az_deg": 100.0, "alt_deg": alt, "moon_alt_deg": alt, "coordinates_unverified": unv}

        def fn(d):
            g = {"night_date": self.DAY, "moon": self.MOON, "showers": [],
                 "planets": [{"id": "saturn", "name": "土星", "start": "2026-11-28T17:15:00+09:00", "end": "2026-11-28T23:45:00+09:00", "peak_time": "2026-11-28T19:00:00+09:00", "peak_az": 180.0, "peak_alt": 50.0}],
                 "moon_conjunctions": [row("木星", "2026-11-29T00:00:00+09:00", 1.46, 41.9), row("レグルス", "2026-11-29T03:00:00+09:00", 2.0, 60.0, True)] if near else []}
            d["highlights"]["calendar"] = {self.DAY: g, **(extra or {})}
        edit_json(base / "shelf" / "hoshibiyori" / "stars.json", fn)
        return build(self, q, ["星空"], nature=None, base=base, when=when or self.DAY)

    def test_one_line_and_it_is_required(self):
        d = self.night()
        (x,) = d["lines"]["star_sky"]
        self.assertTrue(x["text"].startswith("11月28日(土)の夜は、月が、翌0:00 ごろに木星(高さ41度)へ約1.5度まで近づきます。高さ20度以上に見える惑星は、土星("), x["text"])
        self.assertNotIn("レグルス", x["text"])                 # 座標を照らしていない対象は書かない
        self.assertTrue(x["text"].endswith("近づく時刻の雲は見ていません。"))
        r = V.check(F.draft(d), d)
        self.assertTrue(r["ok"], r["errors"])
        self.assertIn(x["text"], r["final"])
        self.assertIn("line_missing", [e["code"] for e in V.check(F.draft(d).replace(x["text"], ""), d)["errors"]])

    def test_planet_times_stay_in_the_clear_window(self):
        d = self.night(near=False)
        (f,) = d["stars"]["highlights"]["sky"]
        wins = [v["value"] for s in d["stars"]["facts"] for v in s["values"] if v["key"] == "clear_window"]
        self.assertTrue(min(a for a, _ in wins) <= f["planets"][0]["start"] < f["planets"][0]["end"] <= max(b for _, b in wins))
        self.assertNotIn("近づ", d["lines"]["star_sky"][0]["text"])

    def test_claim_without_the_fact_is_stopped(self):
        for d in (self.night(near=False), make(self, self.DAY, None)):      # 接近の無い夜・欄の無い棚
            r = V.check(F.draft(d) + "\n\n28日(土)の夜は、月と木星が接近します。", d)
            self.assertIn("sky_claim", [e["code"] for e in r["errors"]])

    def test_old_shelf_is_unchanged(self):
        d = make(self, self.DAY, {self.DAY: row(-20, False)})
        self.assertNotIn("star_sky", d["lines"])
        self.assertNotIn("sky", d["stars"]["highlights"])

    def test_night_not_examined_says_only_the_conjunction(self):
        far = "2026-12-14"
        near = {"id": "venus", "name": "金星", "kind": "惑星", "start": None, "end": None, "closest_time": "2026-12-14T17:30:00+09:00", "separation_deg": 3.0,
                "az_deg": 200.0, "alt_deg": 20.0, "moon_alt_deg": 20.0, "coordinates_unverified": False}
        g = {"night_date": far, "moon": self.MOON, "showers": [], "planets": [{"id": "saturn", "name": "土星", "start": "2026-12-14T17:15:00+09:00", "end": "2026-12-14T22:00:00+09:00"}],
             "moon_conjunctions": [near]}
        d = self.night(when=far, extra={far: g}, q="12月14日、星を見たい")
        self.assertEqual([x["text"] for x in d["lines"]["star_sky"]], ["12月14日(月)の夜は、月が、17:30 ごろに金星(高さ20度)へ約3.0度まで近づきます。雲の予報はまだ調べていません。"])
        r = V.check(F.draft(d), d)
        self.assertTrue(r["ok"], r["errors"])


class Claims(unittest.TestCase):
    """「活動している」「よく見える」は、活動の期間の事実がある夜だけ。"""

    def codes(self, active, text):
        d = make(self, ZERO, {ZERO: row(-3, active)})
        m = d["stars"]["highlights"]["showers"][0]["id"]
        return [e["code"] for e in V.check(F.draft(d) + f"\n\n{text}[{m}]", d)["errors"]]

    def test_active_fact_is_needed(self):
        for t in ("4日(金)の夜は、ふたご座流星群が活動しています。", "4日(金)の夜は、ふたご座流星群がよく見えます。"):
            self.assertIn("shower_claim", self.codes(None, t), t)
            self.assertNotIn("shower_claim", self.codes(True, t), t)

    def test_peak_night_in_both_showers_and_calendar_is_active(self):
        """極大の夜は showers と暦の両方にある。活動の期間の事実は暦から入り、「活動しています」と書ける。"""
        ds = "2026-12-14"
        for active in (True, None):
            d = make(self, ds, {ds: row(0, active)})
            (f,) = d["stars"]["highlights"]["showers"]
            self.assertEqual((f["phase_kind"], f["active"], f["active_source"]), ("peak", bool(active), "試験"))
            r = V.check(F.draft(d) + f"\n\n14日(月)の夜は、ふたご座流星群が活動しています。[{f['id']}]", d)
            self.assertEqual("shower_claim" in [e["code"] for e in r["errors"]], not active)

    def test_peak_word_only_on_the_peak_night(self):
        self.assertIn("shower_claim", self.codes(True, "4日(金)の夜は、ふたご座流星群の極大の夜です。"))


if __name__ == "__main__":
    unittest.main()
