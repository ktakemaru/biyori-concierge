"""日中の作業(2026-12-01。指示書 biyori-day-instructions-20261201 第1部)。通信しない・子プロセスを呼ばない。
B イ: 山を使わない星だけの答えで、モデルの回の文(data_runs)を、星のモードの文のすぐあと(無ければ星の出典の文のすぐ前)に置く(末尾の 1 つの段落)。
C イ: 控えの文も、末尾(足りないもの〜出典)を 1 つの段落にする(手本 1 章・返事 14 イの形)。"""
import shutil
import unittest

from concierge_helpers import build, plan_form
from helpers import FIX, tmpdir
from test_concierge_nature import ALL
from test_concierge_nature import build as n_build
from test_concierge_replies2 import STAR_Q, doc_of, same_runs
import test_concierge_stage4_polish as S4P

from concierge import fallback as F
from concierge import verify as V

NL = "\n"


def _star_only(test):
    """山と星のモデルの回が 1 行(「山と星の予報のもとにした…」)の資料と、山を書かない星だけの下書き(モデルの回の文を書かない)。"""
    doc = doc_of(test, **STAR_Q, manifest=same_runs)
    return doc, S4P.StarOnlyAnswer._draft(doc, with_data_time=True)


def _paragraph(final, text):
    """送る文で text を含む行の段落(空行で区切った行のまとまり)。"""
    paras = [p.split(NL) for p in final.strip(NL).split(NL + NL)]
    return next(p for p in paras if any(text in r for r in p))


class StarOnlyRunsPlace(unittest.TestCase):
    """B イ: 星だけの答えで、モデルの回の文は末尾の 1 つの段落に入る。"""

    def test_runs_after_star_mode_in_one_paragraph(self):
        doc, d = _star_only(self)
        L = doc["lines"]
        self.assertIn("星", L["data_runs"]["text"])
        self.assertNotIn(L["data_runs"]["text"], d)
        r = V.check(d, doc)
        self.assertTrue(r["ok"], r["errors"])
        rows = r["final"].split(NL)
        k = rows.index(L["star_mode"]["text"])
        self.assertEqual(rows[k + 1], L["data_runs"]["text"])                  # 星のモードの文のすぐあと
        self.assertTrue(rows[k + 2].startswith("星の気象データ"))              # 星の出典の文が続く(空行を入れない)
        self.assertEqual(r["final"].count(L["data_runs"]["text"]), 1)
        para = _paragraph(r["final"], L["data_runs"]["text"])
        self.assertIn(L["star_mode"]["text"], para)
        self.assertTrue(any(x.startswith("星の気象データ") for x in para))

    def test_written_runs_stay_where_written(self):
        doc, d = _star_only(self)
        L = doc["lines"]
        mine = d.replace(F._ln(L["star_mode"]) + NL, F._ln(L["data_runs"]) + NL + F._ln(L["star_mode"]) + NL)
        r = V.check(mine, doc)
        self.assertTrue(r["ok"], r["errors"])
        rows = r["final"].split(NL)
        self.assertEqual(rows[rows.index(L["data_runs"]["text"]) + 1], L["star_mode"]["text"])      # 書いた位置のまま
        self.assertEqual(r["final"].count(L["data_runs"]["text"]), 1)

    def test_before_star_attribution_when_no_mode_line(self):
        doc, _ = _star_only(self)
        L = doc["lines"]
        body = NL.join(["結論の文です。", "", F._ln(L["star_attribution"]), "", "[おすすめ] S001"])
        out = V.place_runs(body, _X(doc))
        rows = out.split(NL)
        k = next(i for i, x in enumerate(rows) if x.startswith(L["star_attribution"]["text"]))
        self.assertEqual(rows[k - 1], F._ln(L["data_runs"]))                    # 星の出典の文のすぐ前(空行を入れない)

    def test_mountain_answer_unchanged(self):
        doc, _ = _star_only(self)
        L = doc["lines"]
        body = NL.join([F._ln(L["coverage"]), F._ln(L["star_mode"]), "", F._ln(L["attribution"]), "", "[おすすめ] Y001"])
        rows = V.place_runs(body, _X(doc)).split(NL)
        self.assertEqual(rows[1], F._ln(L["data_runs"]))                       # 山の座数の文があれば、今までどおりそのすぐあと


def _X(doc):
    """place_runs が読むのは X.b だけ。"""
    class _B:
        b = doc
    return _B()


def _tail_rows(final, doc):
    """送る文の末尾の段落(出典の文を含む段落)。"""
    L = doc["lines"]
    key = next(L[k]["text"] for k in ("attribution", "star_attribution", "star_attribution_plain", "nature_attribution") if L.get(k) and L[k]["text"] in final)
    return _paragraph(final, key)


class FallbackTailOneParagraph(unittest.TestCase):
    """C イ: 控えの文の末尾(足りないもの・調べた座数・モデルの回・モード・新しくする方法・出典)は 1 つの段落。"""

    def _check(self, doc, compact=False):
        r = V.check(F.draft(doc, compact), doc)
        self.assertTrue(r["ok"], r["errors"])
        L = doc["lines"]
        tail = _tail_rows(r["final"], doc)
        lead = r["final"].split(NL + NL)[0]                                      # 結論の段落に使った足りないもの(予報が無い日など)は除く
        texts = [g["text"] for g in doc["gaps"] if g["text"] not in lead] + [L[k]["text"] for k in ("data_runs", "refresh", "attribution") if L.get(k)]
        if not doc["shelf"].get("stale") and L.get("coverage"):
            texts.append(L["coverage"]["text"])
        for t in texts:
            if t in r["final"]:
                self.assertTrue(any(t in x for x in tail), (t, tail))
        return r["final"]

    def test_mountain_only_fresh_and_stale(self):
        for now in ("2026-10-15T08:00:00+09:00", "2026-10-20T08:00:00+09:00"):
            base = tmpdir(self, "biyori-ctail-")
            shutil.copytree(FIX / "shelf", base / "shelf")
            doc = build(base, question="今週末、登山に行くならどこ?", now=now)
            for compact in (False, True):
                with self.subTest(now=now, compact=compact):
                    final = self._check(doc, compact)
                    self.assertNotIn(NL + NL + doc["lines"]["attribution"]["text"], final)      # 出典の前に空行を入れない

    def test_plan_with_stars_and_nature(self):
        plan_form(self)                 # 一日の流れの案の形を見る(ダイジェストを入れない。2026-12-04)
        for name, now in (("plan", None), ("plan", "2026-11-24T09:00:00+09:00"), ("takao", None)):
            q = "今週末のおすすめプランは?" if name == "plan" else "今週末、高尾山で紅葉を見たい"
            ints = ALL if name == "plan" else ["紅葉"]
            kw = {"now": now} if now else {}
            if name == "takao":
                kw["mountains"] = ["高尾山"]
            doc = n_build(self, q, ints, name, **kw)
            for compact in (False, True):
                with self.subTest(name=name, now=now, compact=compact):
                    final = self._check(doc, compact)
                    rows = final.split(NL)
                    head = next(i for i, x in enumerate(rows) if x.startswith("花・紅葉・野鳥では、次の名所があります。"))
                    tail = _tail_rows(final, doc)
                    self.assertLess(head, rows.index(tail[0]))                   # 生きものの行は末尾の段落の前(段落を割らない)

    def test_star_only_fallback(self):
        doc, _ = _star_only(self)
        self._check(doc)


if __name__ == "__main__":
    unittest.main()
