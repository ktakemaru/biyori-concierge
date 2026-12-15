"""動かせる答えの地図(2026-12-07 夜の自動運転 第8部。docs/answer-map.md「動かせる地図」)。通信しない。
見本は test_concierge_nature の棚(shelf_hl。星 16 地点・山 12 座)とイキモノビヨリの見本(plan)。"""
import copy
import json
import math
import re
import unittest
from pathlib import Path

from test_concierge_nature import ALL, base_hl, build

from concierge import brief as B
from concierge import closures as CL
from concierge import map as MP
from concierge import map_html as MH
from concierge.common import config

Q = "今週末のおすすめプランは?"


def marks(html):
    return [dict(re.findall(r'data-([a-z]+)="([^"]*)"', m)) for m in re.findall(r'<g class="mk"([^>]*)>', html)]


class Base(unittest.TestCase):
    def setUp(self):
        self.base = base_hl(self)
        self.doc = build(self, Q, ALL, "plan", base=self.base)
        self.shelf = self.base / "shelf"
        f = self.doc["facts"]
        s = (self.doc.get("stars") or {}).get("facts") or []
        e = self.doc["nature"]["facts"]
        self.ids = [f[0]["id"]] + ([s[0]["id"]] if s else []) + [e[0]["id"]]

    def render(self, **kw):
        return MH.render_html(self.doc, self.ids, shelf_dir=self.shelf, cards=kw.pop("cards", []), **kw)

    def stars(self):
        return json.loads((self.shelf / "hoshibiyori" / "stars.json").read_text(encoding="utf-8"))

    def cloud_on(self):
        """雲を出す設定(concierge.map.html.show_cloud = true。既定は false。2026-12-08)。"""
        c = copy.deepcopy(config())
        c["concierge"]["map"]["html"]["show_cloud"] = True
        return c

    def put_cloud(self, fn):
        p = self.shelf / "hoshibiyori" / "stars.json"
        d = json.loads(p.read_text(encoding="utf-8"))
        for r in d["requested_nights"]:
            r["cloud_all"] = fn(r)
        p.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")


class SelfContained(Base):
    def test_no_outside_reads(self):
        html, _ = self.render()
        for pat in (r'src="https?:', r'href="https?:', r"@import", r"fetch\(", r"XMLHttpRequest", r"<link\b", r"<iframe\b", r"url\(['\"]?https?:"):
            with self.subTest(pat):
                self.assertFalse(re.search(pat, html), pat)
        self.assertTrue(html.startswith("<!DOCTYPE html>"))
        self.assertIn('viewBox="0 0 380 416"', html)

    def test_same_input_same_output(self):
        self.assertEqual(self.render()[0], self.render()[0])


class Tiers(Base):
    def test_counts_match_brief_and_shelf(self):
        html, info = self.render()
        c = info["counts"]
        self.assertEqual([c[t] for t in (1, 2, 3, 4)], sorted(c[t] for t in (1, 2, 3, 4)))      # 段階が上がるほど増える
        ms = marks(html)
        for t in (1, 2, 3, 4):
            self.assertEqual(c[t], sum(1 for m in ms if int(m["tier"]) <= t))
        # 段階 1 = すすめた場所(同じ場所は 1 つ)、段階 1+2 = 資料の事実の場所の数
        keys = set()
        for f in self.doc["facts"]:
            keys.add(("Y", f["mountain_id"]))
        for f in (self.doc.get("stars") or {}).get("facts") or []:
            keys.add(("S", f["site_id"]))
        for f in self.doc["nature"]["facts"]:
            if f.get("lat") is not None:
                keys.add(("E", f.get("place_id") or f["name"]))
        self.assertEqual(c[2], len(keys))
        self.assertEqual(c[1], len(self.ids))
        # 段階 3 で足す山 = 棚の山のうち、対象の日に基準点以上・範囲の中で、資料の事実に無い山
        org = self.doc["origin"]
        ms_, props = MH._shelf_mountains(self.shelf)
        days = [d["date"] for d in self.doc["when"]["days"]]
        more = {mt["id"] for d in days for mt in ms_ if (d, mt["id"]) in props
                and (props[d, mt["id"]]["suitability"]["score"] or {}).get("value", 0) >= B.GO_THRESHOLD
                and B.distance_km(org["lat"], org["lon"], mt["lat"], mt["lon"]) <= self.doc["limits"]["max_straight_line_km"]}
        pool = {("E", f.get("place_id") or f["name"]) for f in self.doc["nature"]["map_pool"]}      # 2026-12-16: 段階 3 に生きものの候補も入れる(第4部)
        self.assertEqual(c[3] - c[2], len(more - {k[1] for k in keys if k[0] == "Y"}) + len(pool - keys))
        # 段階 4 で足す星 = その夜に条件を通った主な地点で、資料の事実に無い地点
        st = self.stars()
        idx = {s["site_id"]: s for s in st["site_index"]}
        passed = {s["site_id"] for r in st["requested_nights"] if r["night_date"] in days for s in r["sites"]
                  if s.get("is_primary") and s.get("status") == "passed"
                  and B.distance_km(org["lat"], org["lon"], idx[s["site_id"]]["lat"], idx[s["site_id"]]["lon"]) <= self.doc["limits"]["max_straight_line_km"]}
        self.assertEqual(c[4] - c[3], len(passed - {k[1] for k in keys if k[0] == "S"}))

    def test_only_tier1_has_labels(self):
        html, info = self.render()
        n_labels = len(re.findall(r'<text class="lb"', html))
        self.assertEqual(n_labels, info["counts"][1] + 1)                    # すすめた場所と出発地

    def test_start_tier_is_3(self):
        html, _ = self.render()
        self.assertIn('id="lv" min="1" max="4" step="1" value="3"', html)


class Slots(Base):
    def test_slot_buttons_and_membership(self):
        html, info = self.render()
        days = [d["date"] for d in self.doc["when"]["days"]]
        self.assertEqual(info["slots"], [f"{d}:{p}" for d in days for p in ("day", "night")])
        for m in marks(html):
            sl = m["slots"].split()
            self.assertTrue(sl)
            kinds = {s.split(":")[1] for s in sl}
            self.assertEqual(kinds, {"night"} if m["kind"] == "stars" else {"day"}, m)
        self.assertNotIn('value="all"', html)                                 # 「全部(まとめて)」は無い(2026-12-16)
        self.assertIn(f'value="{info["first"]}" checked', html)

    def test_star_marks_of_a_night_are_the_passed_sites(self):
        html, _ = self.render()
        st = self.stars()
        days = [d["date"] for d in self.doc["when"]["days"]]
        S = {f["name"]: f for f in (self.doc.get("stars") or {}).get("facts") or []}
        for d in days:
            got = {m["n"] for m in marks(html) if m["kind"] == "stars" and f"{d}:night" in m["slots"].split()}
            r = next((x for x in st["requested_nights"] if x["night_date"] == d), None)
            ok_sites = {s["site_id"] for s in (r or {}).get("sites") or [] if s.get("status") == "passed"}
            passed = {s["site_name"] for s in (r or {}).get("sites") or [] if s.get("status") == "passed"}
            facts = {f["name"] for f in S.values() if f["date"] == d or f["site_id"] in ok_sites}      # 別の夜の事実の名前で置いた地点も、この夜に通っていればよい
            for n in got:
                self.assertTrue(n in facts or n in passed, (d, n))

    def test_empty_slot_line_uses_the_shelf_counts(self):
        html, _ = self.render()
        D = json.loads(re.search(r"const D=(\{.*?\});let tier", html).group(1))
        for k, line in D["empty"].items():
            self.assertTrue(line.startswith("この夜は" if k.endswith(":night") else "この日は"), line)
            self.assertIn("がありません", line)

    def test_zero_night_line_has_dark_sky_candidates_and_no_light_pollution(self):
        """0 地点の夜の 1 行(2026-12-16): 答えの決まった文と同じ数え方(暗い空の候補。光害は書かない)。"""
        a = {"total": 897, "passed": 0, "failed": 897, "not_examined": 0, "cloud_examined": 897, "clear": 0,
             "failed_reasons": {"cloud_filter": 897, "light_pollution_filter": 349, "direction_filter": 0},
             "not_examined_reasons": {"no_window_at_site": 0}}
        got = MH._empty_lines([("2026-12-19:night", "土曜の夜")], [], {"rn": {"2026-12-19": {"counts": {"all": a}}}})
        self.assertEqual(got, {"2026-12-19:night": "この夜はすすめられる場所がありません(暗い空の候補 548 地点のすべてが雲で条件を通りませんでした)。"})


class Cloud(Base):
    def test_no_cloud_all_no_cloud(self):
        self.assertNotIn("cloud_all", json.dumps(self.stars()))
        html, info = self.render(c=self.cloud_on())
        self.assertFalse(info["cloud"])
        self.assertNotIn('class="cl"', html)
        self.assertIn("雲の値が棚に無いため、雲は出していません。", html)

    def test_cloud_is_off_by_default(self):
        """既定では、棚に cloud_all があっても雲を出さない(利用者の決定 2026-12-08)。雲の凡例の中身も「棚に無い」の文も出さない。"""
        ids = sorted(s["site_id"] for s in self.stars()["site_index"])
        self.put_cloud(lambda r: {sid: 80.0 for sid in ids})
        html, info = self.render()
        self.assertFalse(info["cloud"])
        self.assertNotIn('class="cl"', html)
        self.assertNotIn('fill="url(#hx)"', html)
        self.assertNotIn("雲の値が棚に無いため、雲は出していません。", html)
        self.assertNotIn("星と雲 = ホシビヨリ", html)
        self.assertIn("星 = ホシビヨリ", html)
        self.assertIn("位置は目安です。", html)
        self.assertNotIn("位置と雲は目安です。", html)

    def test_cells_and_three_levels(self):
        st = self.stars()
        idx = {s["site_id"]: s for s in st["site_index"]}
        vals = [10.0, 45.0, 80.0]
        ids = sorted(idx)
        self.put_cloud(lambda r: {sid: vals[i % 3] for i, sid in enumerate(ids)})
        fr = MH.Frame([], 0.1)
        cells, regime = MH.cloud_cells(self.stars(), idx, st["requested_nights"][0]["night_date"], fr, 60)
        lon_a, lon_b, lat_a, lat_b = fr.bounds()
        nx = math.floor(lon_b / MH.CELL) - math.floor(lon_a / MH.CELL) + 1
        ny = math.floor(lat_b / MH.CELL) - math.floor(lat_a / MH.CELL) + 1
        self.assertEqual(len(cells), nx * ny)                                  # 枠を覆う 0.25 度のマスの数
        # マスごとの平均で 3 段階(30 = 棚の thresholds、60 = 仮置き)・地点の無いマスは None(斜線)
        acc = {}
        for i, sid in enumerate(ids):
            s = idx[sid]
            acc.setdefault((math.floor(s["lat"] / MH.CELL), math.floor(s["lon"] / MH.CELL)), []).append(vals[i % 3])
        want = {0: 0, 1: 0, 2: 0, None: 0}
        for j in range(math.floor(lat_a / MH.CELL), math.floor(lat_b / MH.CELL) + 1):
            for i in range(math.floor(lon_a / MH.CELL), math.floor(lon_b / MH.CELL) + 1):
                v = acc.get((j, i))
                m = None if not v else sum(v) / len(v)
                want[None if m is None else 0 if m < 30 else 1 if m < 60 else 2] += 1
        got = {0: 0, 1: 0, 2: 0, None: 0}
        for c in cells:
            got[c[4]] += 1
        self.assertEqual(got, want)
        self.assertGreater(got[None], 0)
        html, info = self.render(c=self.cloud_on())
        self.assertTrue(info["cloud"])
        self.assertIn("星と雲 = ホシビヨリ", html)
        self.assertIn("位置と雲は目安です。", html)
        self.assertEqual(html.count('fill="url(#hx)"'), got[None] * sum(1 for k in info["slots"] if k.endswith(":night")
                                                                        if any(r["night_date"] == k[:10] for r in st["requested_nights"])))
        self.assertIn('fill-opacity="0.34"', html)
        self.assertIn('fill-opacity="0.66"', html)
        self.assertIn("多い(60 % 以上) = 星は見えにくい", html)


class Winter(Base):
    def test_closed_places_are_not_shown_partial_gets_a_note(self):
        html, _ = self.render()
        ms = marks(html)
        mts = [m for m in ms if m["kind"] == "mountain"]
        closed, partial = mts[0]["n"], mts[1]["n"]
        mid = {f["name"]: f["mountain_id"] for f in self.doc["facts"]}
        ms_, _ = MH._shelf_mountains(self.shelf)
        mid.update({m["name"]: m["id"] for m in ms_})
        card = lambda pid, name, dec: CL.check_card({"id": f"t-{pid}", "road": "試験の道", "text": "試験の通行止め", "checked": "2026-11-20",      # noqa: E731
                                                     "source": {"name": "試験", "url": "https://example.jp/"},
                                                     "periods": [{"start": "2026-11-01T00:00", "end": "2027-04-01T00:00"}],
                                                     "places": [{"type": "mountain", "id": pid, "name": name, "decision": dec,
                                                                 "caution": "試験の注意の文。" if dec == "partial" else None}]})
        html2, _ = self.render(cards=[card(mid[closed], closed, "closed"), card(mid[partial], partial, "partial")])
        names = {m["n"] for m in marks(html2)}
        self.assertNotIn(closed, names)
        self.assertIn(partial, names)
        self.assertIn("試験の注意の文。", next(m["i"] for m in marks(html2) if m["n"] == partial))


class Name(Base):
    """地図の呼び名は「週末レーダー」(利用者の決定 2026-12-08)。動かせる地図の図とページの <title> に入る。"""

    def test_name_is_in_titles(self):
        self.assertEqual(MP.NAME, "週末レーダー")
        html, _ = self.render()
        self.assertIn("<title>週末レーダー</title>", html)
        self.assertIn("<title>週末レーダー(", html)
class EdgeMarks(Base):
    """おすすめのマークを離す計算は、この図(幅 380)の枠で収める(2026-12-08。前は幅 680 の図の枠 x 72〜628・y 52〜634 で直していた)。"""

    def test_west_edge_pick_stays_at_its_place(self):
        f = next(x for x in self.doc["facts"] if x["mountain_id"] == "m008" or "木曽駒" in (x.get("name") or ""))
        html, _ = MH.render_html(self.doc, [f["id"]], shelf_dir=self.shelf, cards=[])
        want_x, want_y = MH.Frame([], 0.1).xy(f["lat"], f["lon"])
        self.assertLess(want_x, 72)                                   # 前の計算なら 72 へ動いていた位置
        m = re.search(r'<g class="mk"[^>]*data-tier="1"[^>]*transform="translate\(([-\d.]+),([-\d.]+)\)"', html)
        self.assertIsNotNone(m)
        self.assertAlmostEqual(float(m.group(1)), want_x, delta=0.06)
        self.assertAlmostEqual(float(m.group(2)), want_y, delta=0.06)

    def test_spread_bounds(self):
        self.assertEqual(MP.spread([[53.8, 200.0]], [[300.0, 300.0]], 20), [[72, 200.0]])                           # 渡さなければ今までどおり(幅 680 の図の枠)
        b = (MH.FX0 + 10, MH.FX1 - 10, MH.FY0 + 10, MH.FY1 - 10)
        self.assertEqual(MP.spread([[53.8, 200.0]], [[300.0, 300.0]], 20, bounds=b), [[53.8, 200.0]])
        self.assertEqual(MP.spread([[300.0, 23.5]], [[300.0, 300.0]], 20, bounds=b), [[300.0, 23.5]])
        out = MP.spread([[365.0, 405.0], [366.0, 405.0]], [], 20, bounds=b)                                         # 東・南の端: 枠の中に収まる
        for x, y in out:
            self.assertTrue(b[0] <= x <= b[1] and b[2] <= y <= b[3], (x, y))


DAYS7 = "2026-11-28..2026-12-04"
# 見本(C:/temp の HTML)と同じ材料: 名前 → (質問, 興味, 期間, すすめた場所の選び方)
SAMPLES = {
    "mountain-2days": ("今週末、登山のおすすめは?", ["登山・ハイキング"], "今週末", "y_last_day"),
    "mountain-7days": ("これから 1 週間で、登山に良い日は?", ["登山・ハイキング"], DAYS7, "y_third_day"),
    "stars": ("今週末、星空を見に行きたい", ["星空"], "今週末", "s"),
    "mountain-stars": ("今週末、山と星のおすすめは?", ["登山・ハイキング", "星空"], "今週末", "ys"),
    "no-picks": ("今週末、山と星のおすすめは?", ["登山・ハイキング", "星空"], "今週末", "none"),
}


def sample_map(test, name):
    """見本の 1 つを作る → (資料, すすめた id, HTML, 情報)。通信しない。"""
    q, interest, when, how = SAMPLES[name]
    base = base_hl(test)
    doc = build(test, q, interest, nature=None, base=base, when=when)
    days = [d["date"] for d in doc["when"]["days"]]
    y = {d: [f["id"] for f in doc["facts"] if f["date"] == d] for d in days}
    s = [f["id"] for f in (doc.get("stars") or {}).get("facts") or []]
    ids = {"y_last_day": y[days[-1]][:1], "y_third_day": (y[days[min(2, len(days) - 1)]][:1] + y[days[0]][:1]), "s": s[:1], "ys": y[days[0]][:1] + s[:1], "none": []}[how]
    html, info = MH.render_html(doc, ids, shelf_dir=base / "shelf", cards=[])
    return doc, ids, html, info


def buttons(html):
    return re.findall(r'<input type="radio" name="sl" id="sl\d+" value="([^"]+)"( checked)?><label for="sl\d+">([^<]+)</label>', html)


class DayButtons(unittest.TestCase):
    """日ごと・時間帯ごとのボタン(本人の決定 2026-12-15)。ボタンの並び・最初に開くボタン・★・0 件の文。"""

    def check(self, name, want, first, star):
        doc, ids, html, info = sample_map(self, name)
        bs = buttons(html)
        self.assertEqual([b[2].replace(" ★", "") for b in bs], want)
        self.assertEqual([b[2].replace(" ★", "") for b in bs if b[1]], [first])
        self.assertEqual([b[2][:-2] for b in bs if b[2].endswith(" ★")], star)
        self.assertEqual([b[0] for b in bs if b[2].endswith(" ★")], sorted({f"{f['date']}:{'night' if f['id'][0] == 'S' else 'day'}" for f in doc["facts"] + ((doc.get("stars") or {}).get("facts") or []) if f["id"] in ids}))
        self.assertNotIn("全部(まとめて)", html)
        D = json.loads(re.search(r"const D=(\{.*?\});let tier", html).group(1))
        self.assertEqual(set(D["empty"]), {b[0] for b in bs if not b[2].endswith(" ★")})      # おすすめの無いボタンを押すと 1 行出る
        self.assertIn(f'let tier=D.start,slot="{info["first"]}";', html)
        for m in marks(html):                                                  # すすめた場所は、すすめた日だけ大きい(ほかの日はその日の段階)
            if m.get("pick"):
                self.assertEqual(m["tier"], "1")
                self.assertIn(m["low"], ("2", "3", "4"))
        for k in (b[0] for b in bs):                                           # つまみの横の数 = 選んだ時間帯に出るマークの数
            self.assertEqual(D["counts"][k][4], sum(1 for m in marks(html) if k in m["slots"].split()))
        return D, html, bs

    def test_mountain_two_days(self):
        D, html, _ = self.check("mountain-2days", ["土曜", "日曜"], "日曜", ["日曜"])
        self.assertEqual(D["empty"], {"2026-11-28:day": "この日はすすめられる山がありません。"})
        self.assertFalse(any(m["kind"] == "stars" for m in marks(html)))
        self.assertNotIn('class="two"', html)

    def test_mountain_seven_days(self):
        self.check("mountain-7days", ["土曜", "日曜", "月曜", "火曜", "水曜", "木曜", "金曜"], "月曜", ["土曜", "月曜"])

    def test_stars_only(self):
        D, html, _ = self.check("stars", ["土曜の夜", "日曜の夜"], "土曜の夜", ["土曜の夜"])
        self.assertTrue(D["empty"]["2026-11-29:night"].startswith("この夜はすすめられる場所がありません"))
        self.assertEqual({m["kind"] for m in marks(html)}, {"stars"})          # ボタンの無い昼の山は置かない

    def test_mountain_and_stars(self):
        self.check("mountain-stars", ["土曜の昼", "土曜の夜", "日曜の昼", "日曜の夜"], "土曜の昼", ["土曜の昼", "土曜の夜"])

    def test_no_picks_keeps_every_button(self):
        D, _, _ = self.check("no-picks", ["土曜の昼", "土曜の夜", "日曜の昼", "日曜の夜"], "土曜の昼", [])
        self.assertEqual(D["empty"]["2026-11-28:day"], "この日はすすめられる山がありません。")

    def test_picked_mountain_in_a_star_answer_is_not_hidden(self):
        """星だけの質問でも、答えで山をすすめたら昼のボタンを出す(すすめた場所が見えなくならないように)。"""
        base = base_hl(self)
        doc = build(self, "今週末、星空を見に行きたい", ["星空"], nature=None, base=base)
        y = doc["facts"][0]
        html, info = MH.render_html(doc, [y["id"]], shelf_dir=base / "shelf", cards=[])
        self.assertIn(f"{y['date']}:day", info["slots"])
        self.assertEqual(info["first"], f"{y['date']}:day")

    def test_more_than_seven_buttons_make_two_rows(self):
        brief = {"when": {"days": [{"date": f"2026-12-{d:02d}"} for d in range(14, 21)]}, "stars": {"facts": []}, "filters": {"interest_resolved": ["hiking"]}}
        names = [n for _, n in MH.slot_keys(brief)]
        self.assertEqual(names[:3], ["月曜の昼", "月曜の夜", "火曜の昼"])
        self.assertEqual(len(names), 14)
        base = base_hl(self)
        doc = build(self, "これから 1 週間のおすすめは?", ["登山・ハイキング", "星空"], nature=None, base=base, when=DAYS7)
        html, _ = MH.render_html(doc, [], shelf_dir=base / "shelf", cards=[])
        self.assertIn('class="two" style="grid-template-columns:repeat(7,minmax(0,1fr));grid-template-rows:auto auto;grid-auto-flow:column"', html)

    def test_same_weekday_twice_gets_the_day_number(self):
        brief = {"when": {"days": [{"date": f"2026-12-{d:02d}"} for d in range(14, 23)]}}
        self.assertEqual([n for _, n in MH.slot_keys(brief)][0], "14日(月)")

    def test_rim_follows_the_chosen_day(self):
        """危険信号の縁は、選んだ日の段階だけ(前は「全部」で、いちばん重い日の縁を出していた)。"""
        g = MH._mark_svg("mountain", 5.5, {"2026-12-19:day": "注意", "2026-12-20:day": "警戒"})
        self.assertEqual(re.findall(r'class="rm" data-slot="([^"]+)"[^>]*stroke="([^"]+)"', g),
                         [("2026-12-19:day", MH.RIM["注意"]), ("2026-12-20:day", MH.RIM["警戒"])])


class StaticSvgUnchanged(Base):
    def test_svg_has_no_cities_and_no_html(self):
        svg, _ = MP.render(self.doc, self.ids, MP.load_land())
        self.assertTrue(svg.startswith("<svg"))
        self.assertNotIn("<script", svg)


class Cities(unittest.TestCase):
    def test_cities_file(self):
        cs = MH.load_cities()
        self.assertGreaterEqual(len(cs), 10)
        for x in cs:
            self.assertTrue(x["name"] and isinstance(x["lat"], float) and isinstance(x["lon"], float))


if __name__ == "__main__":
    unittest.main()
