"""登録外の場所の取り直し(2026-12-04。concierge/livepoint.py・docs/brief-fields.md「登録外の場所」)。通信しない。
ヤマビヨリの呼び出しは作り物(tests/fixtures/livepoint/report.json を --json-out の場所に写すだけ)。"""
import helpers  # noqa: E402  出発地の前提(横浜)の固定
import io
import json
import shutil
import subprocess
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import timedelta
from pathlib import Path
from unittest import mock

from concierge_helpers import base_with_shelf
from helpers import FIX, tmpdir

from concierge import __main__ as CLI
from concierge import brief as B
from concierge import fallback as F
from concierge import livepoint as LP
from concierge import verify as V
from concierge.common import brief_schema_errors, config, parse_now

HL_FIX = FIX / "shelf_hl"
REPORT = FIX / "livepoint" / "report.json"
NOW = "2026-12-03T23:00:00+09:00"              # 今週末は 12/5(土)・12/6(日)
Q = "今週末、作り物キャンプ場の天気は?"
SPEC = "作り物キャンプ場,35.97,139.10,300"
NL = "\n"


class FakeRun:
    """ヤマビヨリの作り物。呼ばれた引数を覚え、--json-out の場所に見本を写す(code・raise で失敗を作る)。"""

    def __init__(self, code=0, raise_=None, report=REPORT):
        self.calls, self.code, self.raise_, self.report = [], code, raise_, report

    def __call__(self, argv, cwd, timeout):
        self.calls.append((list(argv), str(cwd), timeout))
        if self.raise_:
            raise self.raise_
        if self.code == 0:
            shutil.copy(self.report, argv[argv.index("--json-out") + 1])
        return subprocess.CompletedProcess(argv, self.code, "", "")


def _copy(test):
    base = base_with_shelf(test, shelf=False)
    shutil.copytree(HL_FIX, base / "shelf")
    return base


class Env:
    def __init__(self, test):
        self.base = _copy(test)
        self.c = config()
        self.org = B.resolve_origin(None, self.c)[0]
        self.mlist = json.loads((self.base / "shelf" / "yamabiyori" / "mountains.json").read_text(encoding="utf-8"))["mountains"]
        self.stars = LP.star_site_names(self.base)
        yama = tmpdir(test, "fake-yamabiyori-")                                         # 作り物のヤマビヨリの場所(入口のファイルがあるかだけ見る)
        (yama / "mountain_weather_detail.py").write_text("# 作り物", encoding="utf-8")
        (yama / ".claude-plugin").mkdir()
        (yama / ".claude-plugin" / "plugin.json").write_text('{"version": "9.9.9"}', encoding="utf-8")
        p = mock.patch.object(LP, "yama_path", return_value=yama)
        p.start()
        test.addCleanup(p.stop)

    def point(self, spec=SPEC, source=None, esrc=None):
        pt, why = LP.parse_point(spec, source, esrc, self.c)
        assert why is None, why
        return pt

    def prepare(self, pt, now=NOW, run=None, stars_only=False):
        return LP.prepare(pt, self.base, parse_now(now), self.c, self.org, self.mlist, self.stars, stars_only, run=run or FakeRun())

    def build(self, prep, now=NOW, interest=("登山・ハイキング",), q=Q):
        doc = B.build(question=q, when="今週末", interest=list(interest), now=parse_now(now), base=self.base, point=prep)
        assert brief_schema_errors(doc) == [], brief_schema_errors(doc)
        return doc



def final_of(test, doc):
    r = V.check(F.draft(doc), doc)
    if not r["ok"]:
        r = V.check(F.draft(doc, True), doc)
    test.assertTrue(r["ok"], r["errors"])
    return r["final"]


class Flow(unittest.TestCase):
    """登録外では 予告 → 呼び出し → 答え。"""

    def setUp(self):
        self.e = Env(self)

    def test_notice_call_answer(self):
        pt = self.e.point()
        dec = LP.decide(pt, self.e.base, parse_now(NOW), self.e.c, self.e.org, self.e.mlist, self.e.stars)
        self.assertEqual(dec["action"], "fetch")
        self.assertEqual(LP.notice(dec, pt, self.e.c),
                         "作り物キャンプ場は登録の無い場所なので、最新の予報を取り直します。取り直しに 10 秒ほど、答えるまで 1 分ほどかかります。")
        run = FakeRun()
        prep = self.e.prepare(pt, run=run)
        self.assertEqual(len(run.calls), 1)
        argv = run.calls[0][0]
        for k, v in (("--name", "作り物キャンプ場"), ("--lat", "35.97"), ("--lon", "139.1"), ("--elevation", "300")):
            self.assertEqual(argv[argv.index(k) + 1], v)
        self.assertIn("mountain_weather_detail.py", argv)
        self.assertEqual(run.calls[0][2], self.e.c["concierge"]["livepoint"]["timeout_s"])
        self.assertTrue(argv[argv.index("--json-out") + 1].startswith(str(self.e.base)))   # 結果はコンシェルのデータ置き場に(棚ではない)
        self.assertTrue(LP.cache_path(self.e.base, pt).is_file())
        self.assertFalse((self.e.base / "shelf" / "livepoints").exists())
        doc = self.e.build(prep)
        self.assertEqual({f["mountain_id"] for f in doc["facts"]}, {"p001"})
        self.assertEqual([f["date"] for f in doc["facts"]], ["2026-12-05", "2026-12-06"])
        self.assertEqual(doc["point"]["action"], "fetch")
        self.assertEqual(doc["mountain_index"], [{"id": "p001", "name": "作り物キャンプ場"}])
        self.assertNotIn("digest", doc)
        y6 = next(f for f in doc["facts"] if f["date"] == "2026-12-06")
        self.assertEqual(y6["hazard_level"], "注意")                                    # 危険信号は棚と同じ形で入る
        final = final_of(self, doc)
        self.assertIn("作り物キャンプ場の緯度・経度は、会話で示された値で調べました。標高は300mで、会話で示された値です。", final)
        self.assertIn("ヤマビヨリの診断モードで取り直したもの", final)
        self.assertIn("指定の地点と標高に合わせて計算した値です。", final)

    def test_cli_notice_and_brief(self):
        args = ["--point", SPEC, "--now", NOW, "--interest", "登山・ハイキング"]
        with mock.patch.dict("os.environ", {"BIYORI_CONCIERGE_DATA_DIR": str(self.e.base)}):
            out = io.StringIO()
            with redirect_stdout(out):
                self.assertEqual(CLI.main(["point-notice"] + args), 0)
            self.assertIn("最新の予報を取り直します", out.getvalue())
            run = FakeRun()
            with mock.patch.object(LP, "_run", run), redirect_stdout(io.StringIO()) as o, redirect_stderr(io.StringIO()):
                self.assertEqual(CLI.main(["brief", "--question", Q] + args), 0)
            self.assertEqual(len(run.calls), 0)                                       # テストの中(BIYORI_UNDER_TEST)では呼ばない
            doc = json.loads(Path(o.getvalue().splitlines()[1]).read_text(encoding="utf-8"))
            self.assertEqual(doc["point"]["problem"], "under_test")

    def test_source_line_with_url(self):
        pt = self.e.point("作り物キャンプ場,35.97,139.10,300", "https://example.invalid/camp", "国土地理院の地図")
        doc = self.e.build(self.e.prepare(pt))
        self.assertEqual(doc["lines"]["coverage"]["text"],
                         "作り物キャンプ場の緯度・経度は、https://example.invalid/campで調べました。標高は300mで、国土地理院の地図です。")
        self.assertIn(doc["lines"]["coverage"]["text"], final_of(self, doc))

    def test_source_line_is_required(self):
        doc = self.e.build(self.e.prepare(self.e.point()))
        L = doc["lines"]["coverage"]
        text = F.draft(doc).replace(f"{L['text']}[{L['id']}]", "")
        r = V.check(text, doc)
        self.assertIn("line_missing", {e["code"] for e in r["errors"]})


class OnShelf(unittest.TestCase):
    """棚にある山・星の地点では取り直さない。"""

    def setUp(self):
        self.e = Env(self)

    def test_mountain_on_shelf(self):
        name = self.e.mlist[0]["name"]
        pt = self.e.point(f"{name},35.6,139.2,500")
        self.assertEqual(LP.decide(pt, self.e.base, parse_now(NOW), self.e.c, self.e.org, self.e.mlist, self.e.stars)["action"], "shelf_mountain")
        args = ["--point", f"{name},35.6,139.2,500", "--now", NOW, "--interest", "登山・ハイキング"]
        with mock.patch.dict("os.environ", {"BIYORI_CONCIERGE_DATA_DIR": str(self.e.base)}), mock.patch.object(LP, "fetch") as f:
            out = io.StringIO()
            with redirect_stdout(out):
                self.assertEqual(CLI.main(["point-notice"] + args), 0)
            self.assertEqual(out.getvalue(), "")                                       # 予告も出さない
            with redirect_stdout(io.StringIO()) as o, redirect_stderr(io.StringIO()):
                self.assertEqual(CLI.main(["brief", "--question", Q] + args), 0)
            f.assert_not_called()
        doc = json.loads(Path(o.getvalue().splitlines()[1]).read_text(encoding="utf-8"))
        self.assertNotIn("point", doc)
        self.assertEqual(doc["filters"]["mountains"], [name])                             # 今までどおり名指しの山として

    def test_star_site_on_shelf(self):
        name = sorted(self.e.stars)[0]
        pt = self.e.point(f"{name},35.6,139.2,500")
        self.assertEqual(LP.decide(pt, self.e.base, parse_now(NOW), self.e.c, self.e.org, self.e.mlist, self.e.stars)["action"], "shelf_stars")


class Registered(unittest.TestCase):
    """棚に無いが、手元のヤマビヨリに登録済みの山は --mountain で呼ぶ(2026-12-17。武甲山)。一覧は作り物。"""
    CORE = '''MOUNTAINS = [{"id": "m901", "name": "作り物の新しい山", "lat": 35.95, "lon": 139.09, "elevation_m": 1304, "access": "登山", "region": "関東甲信"}]
'''

    def setUp(self):
        self.e = Env(self)
        (LP.yama_path(self.e.c) / "mountain_weather_core.py").write_text(self.CORE, encoding="utf-8")

    def read(self, spec):
        return LP.read_point(spec, "https://example.invalid/x", None, self.e.mlist, self.e.c)

    def test_called_with_mountain(self):
        for spec in ("作り物の新しい山,35.9,139.0,1200", "作り物の新しい山,35.9,139.0", "作り物の新しい山"):
            with self.subTest(spec):
                pt, why = self.read(spec)
                self.assertIsNone(why)
                self.assertEqual((pt["lat"], pt["lon"], pt["elevation_m"]), (35.95, 139.09, 1304))       # 渡された値でなく、ヤマビヨリの一覧の値
                argv = LP.argv_of("py", pt, "out.json")
                self.assertEqual(argv[3:], ["mountain_weather_detail.py", "--mountain", "m901", "--json-out", "out.json"])

    def test_notice_and_answer(self):
        pt, _ = self.read("作り物の新しい山")
        dec = LP.decide(pt, self.e.base, parse_now(NOW), self.e.c, self.e.org, self.e.mlist, self.e.stars)
        self.assertEqual(dec["action"], "fetch")
        self.assertEqual(LP.notice(dec, pt, self.e.c), "作り物の新しい山は手元の予報にまだ入っていない山なので、最新の予報を取り直します。"
                                                       "取り直しに 10 秒ほど、答えるまで 1 分ほどかかります。")
        run = FakeRun()
        doc = self.e.build(self.e.prepare(pt, run=run), q="今週末、作り物の新しい山の天気は?")
        self.assertIn("--mountain", run.calls[0][0])
        self.assertEqual(doc["point"]["registered_id"], "m901")
        self.assertIsNone(doc["lines"]["coverage"])
        final = final_of(self, doc)
        self.assertIn("作り物の新しい山の予報は、", final)
        self.assertIn("山頂の標高に合わせて計算した値です。", final)
        for w in ("登録", "緯度", "指定の地点"):
            self.assertNotIn(w, final)

    def test_failed_answer(self):
        pt, _ = self.read("作り物の新しい山")
        doc = self.e.build(self.e.prepare(pt, run=FakeRun(code=1)), q="今週末、作り物の新しい山の天気は?")
        final = final_of(self, doc)
        self.assertIn("作り物の新しい山の予報は、取り直せませんでした", final)
        self.assertNotIn("緯度", final)

    def test_other_places_are_as_before(self):
        pt, _ = LP.read_point(SPEC, None, None, self.e.mlist, self.e.c)
        self.assertEqual(pt, self.e.point())
        self.assertIn("--name", LP.argv_of("py", pt, "out.json"))
        self.assertIsNotNone(self.read("作り物のどこにも無い場所")[1])                  # 名前だけで、どの一覧にも無い: 座標を推測しない
        on = self.e.mlist[0]["name"]
        self.assertNotIn("registered", self.read(f"{on},35.6,139.2,500")[0])             # 棚の山は今までどおり(取り直さない)

    def test_unreadable_list_falls_back(self):
        (LP.yama_path(self.e.c) / "mountain_weather_core.py").write_text("MOUNTAINS = [", encoding="utf-8")
        self.assertNotIn("registered", self.read("作り物の新しい山,35.9,139.0,1200")[0])


class Failure(unittest.TestCase):
    """呼び出しの失敗・時間切れでは止めず、「取り直せませんでした」を 1 行で。"""

    def setUp(self):
        self.e = Env(self)

    def check(self, run, why):
        pt = self.e.point()
        prep = self.e.prepare(pt, run=run)
        self.assertIsNone(prep["result"]["report"])
        self.assertFalse(LP.cache_path(self.e.base, pt).exists())                     # 失敗は控えに残さない(次は取り直す)
        doc = self.e.build(prep)
        self.assertEqual(doc["facts"], [])
        g = [x for x in doc["gaps"] if x["kind"] == "point_failed"]
        self.assertEqual([x["text"] for x in g], [f"作り物キャンプ場の予報は、取り直せませんでした({why})。"])
        self.assertFalse([x for x in doc["gaps"] if x["kind"] in LP.NAMED_GAPS + ("day_not_in_forecast",)])
        final = final_of(self, doc)
        self.assertIn(g[0]["text"], final.split(NL))                                   # 1 行で
        self.assertIn("作り物キャンプ場の緯度・経度は、会話で示された値で調べました。", final)
        return doc

    def test_exit_code(self):
        self.check(FakeRun(code=1), "ヤマビヨリの診断がうまくいかなかったため")

    def test_reason_from_yamabiyori(self):
        """終了コード 2 の理由を、ヤマビヨリの文(標準出力)から分ける。元の文は problem_detail にだけ残す(2026-12-17)。"""
        start = "作り物キャンプ場の予報を取ります(約10秒)"
        cases = (("registered", "「作り物キャンプ場」は登録済みの山です。--mountain 作り物キャンプ場 で指定してください(登録済みは地形データも使われます)。", "ヤマビヨリに登録済みの山だったため"),
                 ("network", "取得に失敗しました: HTTPSConnectionPool(host='api.open-meteo.com', port=443): Read timed out.", "予報の取得の通信に失敗したため"),
                 ("rate_limit", "取得に失敗しました: HTTP 429(利用上限、種類=daily、reason=Daily API request limit exceeded.)。提供元の1日の区切りは…", "予報の提供元の利用の上限に達したため"),
                 ("unknown", "--lat 3.0 は範囲外です(24.0〜46.0)。", "理由は分かりません"))
        for kind, said, why in cases:
            with self.subTest(kind):
                def run(argv, cwd, timeout, said=said):
                    # 途中で 1 分の上限の待ちがあっても、理由は最後の「取得に失敗しました」で決める
                    return subprocess.CompletedProcess(argv, 2, f"  (api.open-meteo.com が429(利用上限、種類=minutely)を返しました。)\n{said}\n", start)
                doc = self.check(run, why)
                self.assertEqual((doc["point"]["problem"], doc["point"]["problem_kind"]), ("exit_2", kind))
                self.assertIn(said, doc["point"]["problem_detail"])
                self.assertNotIn(said, B.render_md(doc))

    def test_no_words_from_yamabiyori(self):
        doc = self.check(FakeRun(code=2), "理由は分かりません")
        self.assertNotIn("problem_detail", doc["point"])

    def test_timeout(self):
        doc = self.check(FakeRun(raise_=subprocess.TimeoutExpired("x", 1)), "時間内に終わらなかったため")
        self.assertEqual(doc["point"]["problem"], "timeout")

    def test_broken_output(self):
        bad = self.e.base / "bad.json"
        bad.write_text(json.dumps({"schema": "x"}), encoding="utf-8")
        self.check(FakeRun(report=bad), "ヤマビヨリの出力を読めなかったため")

    def test_no_elevation(self):
        pt = self.e.point("作り物キャンプ場,35.97,139.10")
        run = FakeRun()
        prep = self.e.prepare(pt, run=run)
        self.assertEqual((prep["action"], len(run.calls)), ("no_elevation", 0))         # 標高を推測しない・呼ばない
        doc = self.e.build(prep)
        self.assertIn("標高が分からないため", [x for x in doc["gaps"] if x["kind"] == "point_failed"][0]["text"])
        self.assertEqual(doc["lines"]["coverage"]["text"], "作り物キャンプ場の緯度・経度は、会話で示された値で調べました。")
        final_of(self, doc)

    def test_under_test_guard(self):
        pt = self.e.point()
        r = LP.fetch(pt, self.e.base, parse_now(NOW), self.e.c)
        self.assertEqual(r["problem"], "under_test")


class Reuse(unittest.TestCase):
    """24 時間(collect.stale_after_hours)以内は控えを使い、予告を出さない。"""

    def setUp(self):
        self.e = Env(self)

    def test_reuse_within_24h(self):
        pt = self.e.point()
        self.e.prepare(pt)
        later = (parse_now(NOW) + timedelta(hours=23)).isoformat()
        dec = LP.decide(pt, self.e.base, parse_now(later), self.e.c, self.e.org, self.e.mlist, self.e.stars)
        self.assertEqual(dec["action"], "cached")
        self.assertIsNone(LP.notice(dec, pt, self.e.c))
        run = FakeRun()
        prep = self.e.prepare(pt, now=later, run=run)
        self.assertEqual(len(run.calls), 0)
        self.assertTrue(prep["result"]["reused"])
        doc = self.e.build(prep, now=later)
        self.assertIn("(約23時間前)", doc["lines"]["data_time"]["text"])
        final_of(self, doc)
        after = (parse_now(NOW) + timedelta(hours=24)).isoformat()                     # 24 時間で控えは使わない
        run2 = FakeRun()
        prep2 = self.e.prepare(pt, now=after, run=run2)
        self.assertEqual((prep2["action"], len(run2.calls)), ("fetch", 1))

    def test_other_place_is_not_reused(self):
        self.e.prepare(self.e.point())
        dec = LP.decide(self.e.point("作り物キャンプ場,35.98,139.10,300"), self.e.base, parse_now(NOW), self.e.c, self.e.org, self.e.mlist, self.e.stars)
        self.assertEqual(dec["action"], "fetch")


class Range(unittest.TestCase):
    """出発地から直線 250km より遠い場所は、今の決まりどおり範囲の外(呼ばない)。"""

    def setUp(self):
        self.e = Env(self)

    def test_out_of_range(self):
        pt = self.e.point("作り物の北の場所,43.06,141.35,20")
        run = FakeRun()
        prep = self.e.prepare(pt, run=run)
        self.assertEqual((prep["action"], len(run.calls)), ("out_of_range", 0))
        self.assertIsNone(LP.notice({"action": prep["action"]}, pt, self.e.c))
        doc = self.e.build(prep)
        g = [x["text"] for x in doc["gaps"] if x["kind"] == "point_out_of_range"]
        self.assertEqual(g, ["作り物の北の場所は、出発地(横浜)から直線 250km より遠いため、予報を取り直していません。"])
        self.assertIn(g[0], final_of(self, doc))


class Stars(unittest.TestCase):
    """登録外の場所の夜空は、今回は取り直さない。"""

    def setUp(self):
        self.e = Env(self)

    def test_stars_only(self):
        pt = self.e.point()
        run = FakeRun()
        prep = self.e.prepare(pt, run=run, stars_only=True)
        self.assertEqual((prep["action"], len(run.calls)), ("stars_only", 0))
        doc = self.e.build(prep, interest=["星空"], q="今週末、作り物キャンプ場で星は見える?")
        self.assertNotIn("stars", doc)
        self.assertEqual([x["text"] for x in doc["gaps"] if x["kind"].startswith("point_")], ["この場所の夜空の予報は、まだ取り直せません。"])
        self.assertIn("この場所の夜空の予報は、まだ取り直せません。", final_of(self, doc))

    def test_weather_and_stars(self):
        doc = self.e.build(self.e.prepare(self.e.point()), interest=["登山・ハイキング", "星空", "紅葉", "花", "野鳥"])
        self.assertNotIn("digest", doc)                                                 # 名指しの場所の質問(開いた質問ではない)
        self.assertNotIn("stars", doc)
        self.assertIn("point_no_stars", [x["kind"] for x in doc["gaps"]])
        self.assertTrue(doc["facts"])
        final_of(self, doc)

    def test_cli_stars_only_no_notice(self):
        args = ["--point", SPEC, "--now", NOW, "--interest", "星空"]
        with mock.patch.dict("os.environ", {"BIYORI_CONCIERGE_DATA_DIR": str(self.e.base)}):
            out = io.StringIO()
            with redirect_stdout(out):
                self.assertEqual(CLI.main(["point-notice"] + args), 0)
        self.assertEqual(out.getvalue(), "")


class HazardAndGaps(unittest.TestCase):
    """警戒・危険の日のある場所、足りないものの文が必ず要ること。"""

    def setUp(self):
        self.e = Env(self)

    def test_danger_day(self):
        rep = json.loads(REPORT.read_text(encoding="utf-8"))
        for d in rep["days"]:
            if d["date"] in ("2026-12-05", "2026-12-06"):
                d["hazards"] = {"thunder": "-", "wind": "危険", "cold": "-", "any": True}
        src = self.e.base / "danger.json"
        src.write_text(json.dumps(rep, ensure_ascii=False), encoding="utf-8")
        doc = self.e.build(self.e.prepare(self.e.point(), run=FakeRun(report=src)))
        self.assertTrue(all(f["rank"] is None and not f["main_ok"] for f in doc["facts"]))
        self.assertFalse([x for f in doc["facts"] for x in f["say"] if x.endswith("位") or "番目" in x])   # 1 座だけの順位は書けない
        self.assertFalse(any(n["many"] for n in doc["hazard_counts"]))                      # 「警戒以上の山が多い日」にしない
        final = final_of(self, doc)
        self.assertIn("強風危険", final)
        self.assertNotIn("座", final.replace("76座", ""))                                  # 件数の文を書かない

    def test_point_gaps_are_required(self):
        cases = ((self.e.point(), FakeRun(code=1), False, ["登山・ハイキング"]),
                 (self.e.point("作り物の北の場所,43.06,141.35,20"), None, False, ["登山・ハイキング"]),
                 (self.e.point(), None, True, ["星空"]))
        for pt, run, so, ints in cases:
            prep = self.e.prepare(pt, run=run, stars_only=so)
            with self.subTest(prep["action"]):
                doc = self.e.build(prep, interest=ints)
                g = next(x for x in doc["gaps"] if x["kind"] in LP.GAP_KINDS)
                text = F.draft(doc)
                self.assertTrue(V.check(text, doc)["ok"])
                bad = text.replace(f"{g['text']}[{g['id']}]", "")
                self.assertIn("point_gap_missing", {e["code"] for e in V.check(bad, doc)["errors"]})


class ShelfState(unittest.TestCase):
    """取り直した場所の資料は、手元の棚の状態(無い・古い)に左右されない(1 座だけの棚で作るため)。"""

    def test_no_shelf_and_stale_shelf(self):
        e = Env(self)
        e.prepare(e.point())
        for label, edit in (("古い棚(見本の棚は 11 月の予報)", None), ("棚が無い", lambda b: shutil.rmtree(b / "shelf"))):
            with self.subTest(label):
                if edit:
                    edit(e.base)
                later = (parse_now(NOW) + timedelta(hours=5)).isoformat()
                doc = e.build(e.prepare(e.point(), now=later), now=later)
                self.assertFalse(doc["shelf"]["stale"])
                self.assertIsNone(doc["lines"]["refresh"])
                self.assertTrue(doc["lines"]["data_time"]["text"].startswith("作り物キャンプ場の予報は、"))
                final = final_of(self, doc)
                self.assertNotIn("古い予報", final)


class Unchanged(unittest.TestCase):
    def test_brief_without_point_is_unchanged(self):
        base = _copy(self)
        kw = dict(question="今週末、登山に行くならどこ?", when="今週末", interest=["登山・ハイキング"], now=parse_now(NOW), base=base)
        a, b = B.build(**kw), B.build(**kw, point=None)
        self.assertNotIn("point", a)
        self.assertEqual(json.dumps(a, ensure_ascii=False, sort_keys=True), json.dumps(b, ensure_ascii=False, sort_keys=True))

    def test_parse_point(self):
        c = config()
        self.assertEqual(LP.parse_point("a,b,c", c=c)[0], None)
        self.assertEqual(LP.parse_point("名前,35", c=c)[0], None)
        self.assertEqual(LP.parse_point("名前,95,139", c=c)[0], None)
        pt, _ = LP.parse_point("名前、35.5、139.5、1200.0", c=c)
        self.assertEqual((pt["lat"], pt["lon"], pt["elevation_m"]), (35.5, 139.5, 1200))

def setUpModule():
    # このファイルの例は出発地が横浜だったころに作った(距離・近い順・「横浜から」の文)。前提の横浜を固定する(helpers.pin_origin_yokohama。2026-12-14)
    helpers.pin_origin_yokohama()


def tearDownModule():
    helpers.unpin_origin()



if __name__ == "__main__":
    unittest.main()
