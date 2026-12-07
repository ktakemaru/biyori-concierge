"""手元が古いときに気づける表示(2026-12-07 第5部)。一時フォルダの git だけを使う(本物の GitHub に通信しない)。"""
import unittest
from unittest import mock

from concierge_helpers import NOW, base_with_shelf
from helpers import tmpdir
from test_concierge_base import git, make_repos

from concierge import shelf as S
from concierge import status as ST
from concierge.common import parse_now

LINE = "手元のビヨリコンシェルは、GitHub の main より 2 つ古い状態です。git pull で新しくできます。"


def push_two_commits(test, work):
    """別の作業フォルダから origin の main に 2 つ進める(GitHub の main が進んだ状態)。"""
    t = tmpdir(test, "biyori-other-")
    remote = git(work, "remote", "get-url", "origin").strip()
    git(t, "clone", "-q", remote, str(t / "o"))
    for i in (1, 2):
        (t / "o" / f"n{i}.txt").write_text(f"{i}\n", encoding="utf-8")
        git(t / "o", "add", f"n{i}.txt")
        git(t / "o", "-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-q", "-m", f"n{i}")
    git(t / "o", "push", "-q", "origin", "main")


class Behind(unittest.TestCase):
    def setUp(self):
        self.work = make_repos(self)
        self.base = base_with_shelf(self)

    def test_sync_fetches_main_and_status_says_how_far_behind(self):
        self.assertIsNone(S.main_behind(self.work))
        push_two_commits(self, self.work)
        self.assertIsNone(S.main_behind(self.work))                       # まだ取り込んでいない(通信しないので気づけない)
        r = S.sync(self.base, parse_now(NOW), repo=self.work)
        self.assertTrue(r["main_fetched"])
        self.assertEqual(S.main_behind(self.work), 2)
        self.assertEqual(S.behind_line(self.work), LINE)
        self.assertIn(f"- {LINE}", ST.render(self.base, parse_now(NOW), repo=self.work))
        self.assertEqual(git(self.work, "rev-parse", "HEAD"), git(self.work, "rev-parse", "main"))      # 手元の main は動かさない(pull しない)

    def test_other_branches_show_nothing(self):
        push_two_commits(self, self.work)
        S.sync(self.base, parse_now(NOW), repo=self.work)
        git(self.work, "switch", "-q", "-c", "feature/x")
        self.assertIsNone(S.main_behind(self.work))
        self.assertNotIn("古い状態です", ST.render(self.base, parse_now(NOW), repo=self.work))

    def test_up_to_date_or_no_git_shows_nothing(self):
        S.sync(self.base, parse_now(NOW), repo=self.work)
        self.assertIsNone(S.behind_line(self.work))
        with mock.patch("concierge.shelf._git", side_effect=FileNotFoundError("git")):
            self.assertIsNone(S.main_behind(self.work))
            self.assertNotIn("古い状態です", ST.render(self.base, parse_now(NOW), repo=self.work))

    def test_failed_main_fetch_does_not_stop_the_sync(self):
        real = S._git

        def fake(repo, *args):
            if args[:3] == ("fetch", "--quiet", "origin") and args[3:] == ("main",):
                raise OSError("network")
            return real(repo, *args)
        with mock.patch("concierge.shelf._git", side_effect=fake):
            r = S.sync(self.base, parse_now(NOW), repo=self.work)
        self.assertTrue(r["ok"], r)
        self.assertFalse(r["main_fetched"])


if __name__ == "__main__":
    unittest.main()
