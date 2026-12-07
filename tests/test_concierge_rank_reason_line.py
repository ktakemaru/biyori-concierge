"""先に挙げる理由の文を山の行とは別の行にする(2026-12-07 夜の自動運転 第3部 3-2。決定 8・12)。通信しない。
見本は test_concierge_polish の hl_doc(1 位の陣馬山でなく、風の弱い高尾山を 1 番目にする)。"""
import re
import unittest

from test_concierge_polish import hl_doc

from concierge import fallback as F
from concierge import verify as V

NL = "\n"


def codes(r):
    return {e["code"] for e in r["errors"]}


class ReasonLine(unittest.TestCase):
    def setUp(self):
        self.doc = hl_doc(self)
        self.text = F.draft(self.doc)
        self.rows = self.text.split(NL)
        self.k = next(i for i, r in enumerate(self.rows) if "先に挙げています" in r)

    def test_reason_is_its_own_row_with_the_top_score(self):
        row = self.rows[self.k]
        self.assertTrue(row.startswith("1位"), row)
        self.assertRegex(row, r"^1位(\(同点 \d+ 座\))?の.+\(\d+(\.\d+)?点\)")      # 相手の山は点数つき
        self.assertEqual(len(re.findall(r"\[C\d+\]", row)), 1)
        self.assertTrue(V.check(self.text, self.doc)["ok"])

    def test_mountain_row_has_only_mountain_marks(self):
        prev = self.rows[self.k - 1]
        self.assertFalse(re.search(r"\[C\d+\]", prev), prev)

    def test_same_row_stops(self):
        rows = list(self.rows)
        rows[self.k - 1] += rows.pop(self.k)
        r = V.check(NL.join(rows), self.doc)
        self.assertIn("rank_reason_same_line", codes(r))


if __name__ == "__main__":
    unittest.main()
