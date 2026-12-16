"""登山が必要な星の地点を、登山を前提にした質問のときだけ候補にする(2026-12-16 利用者の決定。concierge/star_access.py)。通信しない。"""
import copy
import json
import unittest

from test_concierge_stars import DAY_FIX, STARS, make, stars_edit

from concierge import star_access as SA
from concierge.common import config

Q_PLAIN, Q_CLIMB = "土曜の夜に星を見たい", "山小屋に泊まって星を撮りたい"


def first_passed(d):
    """見本の 11/28 の夜に条件を通った、出発地に近い主な地点(何もしなければ資料に入る地点)の id。"""
    n = next(r for r in d["requested_nights"] if r["night_date"] == "2026-11-28")
    return [s["site_id"] for s in n["sites"] if s["status"] == "passed"]


class Apply(unittest.TestCase):
    def setUp(self):
        self.c = config()
        self.n = json.loads((DAY_FIX / "hoshibiyori" / "stars.json").read_text(encoding="utf-8"))
        self.sid = first_passed(self.n)[0]

    def mark(self, value):
        for x in self.n["site_index"]:
            x["access"] = value if x["site_id"] == self.sid else None

    def night(self, n):
        return next(r for r in n["requested_nights"] if r["night_date"] == "2026-11-28")

    def test_words(self):
        for q in (Q_CLIMB, "テント泊で天の川を撮りたい", "登山して山の上で星を見たい"):
            self.assertTrue(SA.climbing(q, self.c), q)
        for q in (Q_PLAIN, "今週末のおすすめを教えて", "来週1週間で、登山に良い日は?"):
            self.assertFalse(SA.climbing(q, self.c), q)

    def test_no_access_column_is_unchanged(self):
        out, acc = SA.apply(self.n, False, self.c)
        self.assertIs(out, self.n)
        self.assertEqual(acc, {})

    def test_fallback_names_only_without_the_column(self):
        x = next(x for x in self.n["site_index"] if x["site_id"] == self.sid)
        x["name"], x["label"] = "剱沢キャンプ場", "剱沢キャンプ場(立山町)"
        self.assertEqual(SA.access_of(self.n, self.c), {self.sid: SA.MOUNTAINEERING})
        for y in self.n["site_index"]:
            y["access"] = None
        self.assertEqual(SA.access_of(self.n, self.c), {})                # 棚に欄が載ったら、欄の値だけを見る

    def test_dropped_from_list_and_counts(self):
        self.mark("mountaineering")
        before = copy.deepcopy(self.n)
        out, _ = SA.apply(self.n, False, self.c)
        self.assertEqual(self.n, before)
        a, b = self.night(self.n), self.night(out)
        self.assertNotIn(self.sid, {s["site_id"] for s in b["sites"]})
        self.assertEqual(b["counts"]["all"]["passed"], a["counts"]["all"]["passed"] - 1)
        self.assertEqual(b["counts"]["all"]["total"], a["counts"]["all"]["total"] - 1)

    def test_new_shelf_gives_them_back_when_climbing(self):
        self.mark("mountaineering")
        r = self.night(self.n)
        s = next(x for x in r["sites"] if x["site_id"] == self.sid)
        r["sites"].remove(s)
        r["mountaineering_sites"] = [s]
        self.assertNotIn(self.sid, {x["site_id"] for x in self.night(SA.apply(self.n, False, self.c)[0])["sites"]})
        b = self.night(SA.apply(self.n, True, self.c)[0])
        self.assertIn(self.sid, {x["site_id"] for x in b["sites"]})
        self.assertEqual(b["counts"]["all"]["passed"], r["counts"]["all"]["passed"] + 1)

    def test_excluded_is_never_listed(self):
        self.mark("excluded")
        for climb in (False, True):
            self.assertNotIn(self.sid, {x["site_id"] for x in self.night(SA.apply(self.n, climb, self.c)[0])["sites"]})


class InBrief(unittest.TestCase):
    def test_plain_question_hides_and_climbing_question_marks(self):
        plain = make(self, interest=STARS, q=Q_PLAIN)
        sid = next(f for f in plain["stars"]["facts"] if f["date"] == "2026-11-28")["site_id"]

        def mark(d):
            for x in d["site_index"]:
                x["access"] = "mountaineering" if x["site_id"] == sid else None
        hidden = make(self, interest=STARS, q=Q_PLAIN, edit=stars_edit(mark))
        self.assertNotIn(sid, {f["site_id"] for f in hidden["stars"]["facts"]})
        self.assertNotIn(SA.NOTE, json.dumps(hidden["lines"], ensure_ascii=False))
        shown = make(self, interest=STARS, q=Q_CLIMB, edit=stars_edit(mark))
        f = next(f for f in shown["stars"]["facts"] if f["site_id"] == sid)
        self.assertEqual(f["access"], SA.MOUNTAINEERING)
        self.assertIn(SA.NOTE, next(x["text"] for x in shown["lines"]["star_lifts"] if x["fact"] == f["id"]))


if __name__ == "__main__":
    unittest.main()
