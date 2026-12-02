"""資料(biyori-brief/1)の generator(2026-12-03): 作った版 {name, version, commit, dirty, generated_at}。形はイキモノビヨリの資料と同じ。
項目を足すだけ(今ある項目の名前・値・順番は変えない・id の計算に入れない)・git の無い置き場では落ちずに null・照合は見ない。"""
import copy
import hashlib
import json
import os
import subprocess
import types
import unittest
from unittest import mock

from concierge_helpers import NOW, QUESTION, base_with_shelf, build

from concierge import __version__
from concierge import brief as B
from concierge import fallback as F
from concierge import verify as V
from concierge.common import brief_schema_errors, parse_now

SHA = "0123456789abcdef0123456789abcdef01234567"


def fake_git(top=None, head=SHA, status="", fail=False):
    def run(argv, **kw):
        if fail:
            raise OSError("git が無い")
        sub = argv[argv.index("--no-optional-locks") + 1:]
        out = {("rev-parse", "--show-toplevel"): top, ("rev-parse", "HEAD"): head + "\n", ("status", "--porcelain", "--untracked-files=no"): status}
        v = out.get(tuple(sub))
        return types.SimpleNamespace(returncode=0 if v is not None else 128, stdout=v if v is not None else "")
    return run


class Shape(unittest.TestCase):
    def setUp(self):
        self.base = base_with_shelf(self)
        self.doc = build(self.base, question=QUESTION, when="今週末", now=NOW)

    def test_generator_is_last_and_valid(self):
        g = self.doc["generator"]
        self.assertEqual(list(g), ["name", "version", "commit", "dirty", "generated_at"])
        self.assertEqual((g["name"], g["version"]), ("biyori-concierge", __version__))
        self.assertEqual((g["commit"], g["dirty"]), (None, None))                     # テストの中は git を呼ばない
        self.assertEqual(g["generated_at"], NOW)                                       # テストの中は now(同じ資料が同じになる)
        self.assertEqual(list(self.doc)[-1], "generator")                               # 今ある項目の順番は変えない(いちばんあと)
        self.assertEqual(brief_schema_errors(self.doc), [])

    def test_id_does_not_include_generator(self):
        d = copy.deepcopy(self.doc)
        d.pop("generator")
        bid = d["id"]
        d["id"] = None
        h = hashlib.sha256(json.dumps(d, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()[:8]
        self.assertTrue(bid.endswith(h))

    def test_markdown_says_do_not_write(self):
        md = B.render_md(self.doc)
        self.assertIn(f"- 作った版(答えに書かない): biyori-concierge {__version__}(commit 不明・{NOW})", md)

    def test_verify_does_not_look_at_generator(self):
        draft = F.draft(self.doc)
        a = V.check(draft, self.doc)
        d = copy.deepcopy(self.doc)
        d.pop("generator")
        self.assertEqual(a, V.check(draft, d))
        self.assertTrue(a["ok"], a["errors"])


class GitState(unittest.TestCase):
    def test_no_git_gives_nulls(self):
        self.assertEqual(B._git_state(fake_git(fail=True)), (None, None))
        self.assertEqual(B._git_state(fake_git(top=None)), (None, None))                 # git の無い置き場(rev-parse が失敗)
        self.assertEqual(B._git_state(fake_git(top="C:/somewhere/else\n")), (None, None))  # 別のリポジトリの commit を拾わない

    def test_own_repo(self):
        from pathlib import Path
        top = str(Path(B.__file__).resolve().parent.parent) + "\n"
        self.assertEqual(B._git_state(fake_git(top=top)), (SHA, False))
        self.assertEqual(B._git_state(fake_git(top=top, status=" M concierge/brief.py\n")), (SHA, True))

    def test_outside_tests_uses_wall_clock_and_git(self):
        from pathlib import Path
        top = str(Path(B.__file__).resolve().parent.parent) + "\n"
        with mock.patch.dict(os.environ, {"BIYORI_UNDER_TEST": "0", "BIYORI_CONCIERGE_TEST_CLOCK": "0"}):
            g = B.generator_info(parse_now(NOW), run=fake_git(top=top))
        self.assertEqual(g["commit"], SHA)
        self.assertNotEqual(g["generated_at"], NOW)

    def test_timeout_is_not_fatal(self):
        def slow(argv, **kw):
            raise subprocess.TimeoutExpired(argv, 5)
        self.assertEqual(B._git_state(slow), (None, None))


if __name__ == "__main__":
    unittest.main()
