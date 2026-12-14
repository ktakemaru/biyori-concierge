"""コンシェルの出発地をイキモノビヨリに --origin で渡す(2026-12-01。指示書 biyori-day-instructions-20261201 第2部 2-2。提案 I4)。
子プロセスは呼ばない(呼び出しの引数の組み立てと、戻ったときの道を、作り物の run で確かめる)。通信しない。"""
import copy
import os
import subprocess
import unittest
from unittest import mock

from helpers import FIX, tmpdir

from concierge import brief as B
from concierge import nature as NT
from concierge.common import config

SAMPLE = FIX / "ikimono" / "briefs" / "plan.json"
Q = "今週末のおすすめプランは?"
NOW = "2026-11-28T09:00:00+09:00"


class _Run:
    """作り物の子プロセス。replies: 呼ばれた順の (終了コード, 標準エラー)。成功なら資料の見本のパスを返す。"""

    def __init__(self, *replies):
        self.replies, self.calls = list(replies), []

    def __call__(self, argv, cwd, timeout):
        self.calls.append(argv)
        if "wildflower" in argv:
            return subprocess.CompletedProcess(argv, 1, "", "")
        rc, err = self.replies.pop(0) if self.replies else (0, "")
        out = f"b-x\n{SAMPLE}\n{SAMPLE.with_suffix('.md')}\n" if rc == 0 else ""
        return subprocess.CompletedProcess(argv, rc, out, err)


class Fetch(unittest.TestCase):
    def setUp(self):
        self.c = copy.deepcopy(config())
        root = tmpdir(self, "biyori-cio-")
        (root / "ikimonobiyori").mkdir()
        self.c["ikimonobiyori"] = {"path": str(root)}
        p = mock.patch.dict(os.environ, {"BIYORI_UNDER_TEST": "0"})       # テストの中でも fetch の本体を通す(run は作り物)
        p.start()
        self.addCleanup(p.stop)

    def org(self, spec):
        return B.resolve_origin(spec, self.c)[0]

    def fetch(self, run, spec=None, org=None):
        return NT.fetch(Q, NOW, self.c, run=run, origin=org if org is not None else self.org(spec))

    def test_default_origin_is_unchanged(self):
        run = _Run()
        r = self.fetch(run)
        self.assertEqual(run.calls[0][-4:], ["brief", Q, "--now", NOW])          # 今までと同じ呼び方
        self.assertNotIn("--origin", run.calls[0])
        self.assertNotIn("origin_call", r)
        self.assertIsNotNone(r["brief"])
        self.assertNotIn("origin_call", NT.fetch(Q, NOW, self.c, run=_Run()))    # 出発地を渡さない呼び方も同じ

    def test_other_origin_is_passed(self):
        run = _Run()
        org = {"name": "横浜", "lat": 35.466, "lon": 139.622, "source": "config"}    # 既定(東京)と違う出発地(2026-12-14 に既定を東京にしたので、例を東京から横浜にした)
        r = self.fetch(run, org=org)
        self.assertEqual(run.calls[0][-6:], ["brief", Q, "--now", NOW, "--origin", "横浜"])
        self.assertEqual(len([a for a in run.calls if "brief" in a]), 1)
        self.assertEqual(r["origin_call"], {"origin": "横浜", "path": "argument", "reason": None})

    def test_old_version_falls_back(self):
        run = _Run((2, "usage: ask ...\nask: error: unrecognized arguments: --origin 横浜\n"), (0, ""))
        r = self.fetch(run, org={"name": "横浜", "lat": 35.466, "lon": 139.622, "source": "config"})
        briefs = [a for a in run.calls if "brief" in a]
        self.assertEqual(len(briefs), 2)
        self.assertIn("--origin", briefs[0])
        self.assertNotIn("--origin", briefs[1])                                    # 質問の文のまま呼び直す
        self.assertEqual(r["origin_call"], {"origin": "横浜", "path": "question_only", "reason": "old_version"})
        self.assertIsNotNone(r["brief"])

    def test_not_in_table_falls_back(self):
        run = _Run((2, "出発地「ほげ」は出発地の表にありません(横浜・東京・…)\n"), (0, ""))
        r = self.fetch(run, org={"name": "ほげ", "lat": 35.0, "lon": 139.0, "source": "config"})
        self.assertEqual(r["origin_call"]["reason"], "not_in_table")
        self.assertEqual(len([a for a in run.calls if "brief" in a]), 2)

    def test_other_failures_still_fail(self):
        run = _Run((2, "質問の文がありません\n"))
        r = self.fetch(run, org={"name": "横浜", "lat": 35.466, "lon": 139.622, "source": "config"})
        self.assertEqual(len(run.calls), 1)                                        # 呼び直さない
        self.assertEqual((r["brief"], r["problem"]), (None, "exit_2"))
        self.assertEqual(r["origin_call"]["path"], "argument")

    def test_coordinates_are_passed(self):                                          # 2026-12-01 返事 9 イ(前は渡さず reason: coords)
        run = _Run()
        r = self.fetch(run, "35.68,139.77")
        self.assertEqual(run.calls[0][-2:], ["--origin", "35.68,139.77"])
        self.assertEqual(r["origin_call"], {"origin": "35.68,139.77", "path": "argument", "reason": None})

    def test_coordinates_with_an_old_version_fall_back(self):                       # 座標を受けない版は「表にありません」→ 今までの呼び方
        run = _Run((2, "出発地「35.68,139.77」は出発地の表にありません(横浜・東京・…)\n"), (0, ""))
        r = self.fetch(run, "35.68,139.77")
        briefs = [a for a in run.calls if "brief" in a]
        self.assertEqual((len(briefs), "--origin" in briefs[1]), (2, False))
        self.assertEqual(r["origin_call"], {"origin": "35.68,139.77", "path": "question_only", "reason": "not_in_table"})

    def test_no_refresh_is_never_added(self):
        for org in (None, {"name": "横浜", "lat": 35.466, "lon": 139.622, "source": "config"}):
            run = _Run()
            self.fetch(run, org=org)
            self.assertNotIn("--no-refresh", run.calls[0])


class Recorded(unittest.TestCase):
    """どちらの道を通ったかは、資料の nature.origin_call に残る(既定の出発地のときは項目ごと無い)。"""

    def _doc(self, nat, origin=None):
        base = tmpdir(self, "biyori-cio-b-")
        import shutil
        shutil.copytree(FIX / "shelf_hl", base / "shelf")
        from concierge.common import parse_now
        return B.build(question=Q, when="今週末", interest=["紅葉"], origin=origin, now=parse_now(NOW), base=base, nature=nat)

    def test_default_has_no_marker(self):
        nd = self._doc(NT.load_sample(SAMPLE, FIX / "ikimono" / "wildflower"))["nature"]
        self.assertNotIn("origin_call", nd)

    def test_marker_is_kept(self):
        nat = NT.load_sample(SAMPLE, FIX / "ikimono" / "wildflower")
        nat["origin_call"] = {"origin": "35.68,139.77", "path": "question_only", "reason": "coords"}
        nd = self._doc(nat, "35.68,139.77")["nature"]
        self.assertEqual(nd["origin_call"]["reason"], "coords")
        self.assertEqual(nd["origin_call"]["ikimono_origin"], "横浜")              # イキモノビヨリの資料は横浜のまま → 距離は座標のある候補だけ計算し直す
        nat2 = dict(nat, brief=None, problem="timeout")
        self.assertEqual(self._doc(nat2, "35.68,139.77")["nature"]["origin_call"]["reason"], "coords")


class NewDefault(unittest.TestCase):
    """本人の決定(2026-12-14): 出発地を言わなければ、ビヨリシリーズを通して東京駅。イキモノビヨリの既定は東京(東京駅)。
    コンシェルの出発地(config.yaml の origin.default)も東京(2026-12-14)。違う出発地(横浜など)のときだけ --origin で渡す。"""

    def setUp(self):
        self.c = copy.deepcopy(config())

    def test_config_value(self):
        self.assertEqual(self.c["concierge"]["nature"]["ikimono_default_origin"], "東京")

    def test_concierge_default_is_tokyo_station(self):
        o = self.c["origin"]["default"]
        self.assertEqual((o["name"], o["lat"], o["lon"]), ("東京", 35.681, 139.767))   # イキモノビヨリ・ヤマビヨリ・ホシビヨリと同じ東京駅
        self.assertEqual(NT.origin_arg(B.resolve_origin(None, self.c)[0], self.c), (None, None))   # 既定どうしは同じ名前 → --origin を渡さない

    def test_named_origins(self):
        for spec, want in (("東京駅", ("東京", 35.681)), ("横浜", ("横浜", 35.466)), ("横浜駅", ("横浜", 35.466))):
            o, unknown = B.resolve_origin(spec, self.c)
            self.assertEqual(((o["name"], o["lat"]), unknown), (want, None), spec)
        self.assertEqual(NT.origin_arg(B.resolve_origin("横浜", self.c)[0], self.c), ("横浜", None))

    def test_tokyo_is_not_passed(self):
        self.assertEqual(NT.origin_arg({"name": "東京", "lat": 35.681, "lon": 139.767}, self.c), (None, None))

    def test_concierge_default_is_passed_when_it_differs(self):
        org = B.resolve_origin(None, self.c)[0]
        want = (None, None) if org["name"] == "東京" else (org["name"], None)
        self.assertEqual(NT.origin_arg(org, self.c), want)


if __name__ == "__main__":
    unittest.main()
