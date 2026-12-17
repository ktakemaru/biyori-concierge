"""登山が必要な星の地点を、登山を前提にした質問のときだけ候補にする(2026-12-16 利用者の決定。concierge/star_access.py)。通信しない。"""
import copy
import json
import unittest
from datetime import date
from unittest import mock

from test_concierge_stars import DAY_FIX, STARS, make, stars_edit

from concierge import fallback as F
from concierge import star_access as SA
from concierge import verify as V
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


class WinterNote(unittest.TestCase):
    """登山の地点の冬山の注意(本人の決定 2026-12-17)。棚の欄を使い、欄の無い棚では同じ条件(11〜5 月)で決める。"""

    def test_months_without_the_column(self):
        for m in range(1, 13):
            self.assertEqual(SA.winter_note({}, date(2026, m, 15)), SA.WINTER_NOTE if m >= 11 or m <= 5 else None, m)

    def test_hut_note_is_from_december_to_march(self):
        """N4(本人の決定 2026-12-17): 12〜3 月だけ、山小屋と道の注意を足す。冬山の注意と同じことは重ねない。"""
        for m in range(1, 13):
            self.assertEqual(SA.hut_note(date(2026, m, 15)), SA.HUT_NOTE if m in (12, 1, 2, 3) else None, m)
        self.assertNotIn("雪山", SA.HUT_NOTE)

    def test_hut_note_in_the_line(self):
        """見本の夜は 11 月なので、月の表だけを替えて通す。"""
        def mark(d):
            for x in d["site_index"]:
                x["access"] = "mountaineering"
        with mock.patch.object(SA, "HUT_MONTHS", (11,)):
            b = make(self, interest=STARS, q=Q_CLIMB, edit=stars_edit(mark))
        line = b["lines"]["star_lifts"][0]
        self.assertTrue(line["text"].endswith(f"{SA.NOTE}。{SA.WINTER_NOTE}。{SA.HUT_NOTE}。"), line)
        text = F.draft(b)
        self.assertIn(SA.HUT_NOTE, text)
        r = V.check(text, b)
        self.assertTrue(r["ok"], r["errors"])

    def test_the_column_wins(self):
        self.assertEqual(SA.winter_note({"winter_note": "棚の文。"}, date(2026, 7, 1)), "棚の文")
        self.assertIsNone(SA.winter_note({"winter_note": None}, date(2026, 12, 1)))

    def test_in_the_answer_and_required(self):
        plain = make(self, interest=STARS, q=Q_PLAIN)
        sid = next(f for f in plain["stars"]["facts"] if f["date"] == "2026-11-28")["site_id"]

        def mark(d):
            for x in d["site_index"]:
                x["access"] = "mountaineering" if x["site_id"] == sid else None
        b = make(self, interest=STARS, q=Q_CLIMB, edit=stars_edit(mark))
        f = next(f for f in b["stars"]["facts"] if f["site_id"] == sid)
        line = next(x for x in b["lines"]["star_lifts"] if x["fact"] == f["id"])
        self.assertTrue(line["text"].endswith(f"は、{SA.NOTE}。{SA.WINTER_NOTE}。"), line)
        self.assertNotIn(SA.WINTER_NOTE, json.dumps(plain["lines"], ensure_ascii=False))
        text = F.draft(b)
        self.assertIn(line["text"], text)
        r = V.check(text, b)
        self.assertTrue(r["ok"], r["errors"])
        bad = V.check(text.replace(SA.WINTER_NOTE + "。", ""), b)
        self.assertFalse(bad["ok"])


class SiteNote(unittest.TestCase):
    def test_site_note_is_said_and_required(self):
        """棚に地点の注意の文(site_note)があれば、その地点をすすめるときに必ず出す(本人の決定 2026-12-17)。"""
        note = "冬期は富士スバルラインが通行止めになります"
        plain = make(self, interest=STARS, q=Q_PLAIN)
        sid = next(f for f in plain["stars"]["facts"] if f["date"] == "2026-11-28")["site_id"]

        def mark(d):
            for x in d["site_index"]:
                x["site_note"] = note if x["site_id"] == sid else None
        b = make(self, interest=STARS, q=Q_PLAIN, edit=stars_edit(mark))
        f = next(f for f in b["stars"]["facts"] if f["site_id"] == sid)
        (line,) = [x for x in b["lines"]["star_lifts"] if note in x["text"] and x["fact"] == f["id"]]
        text = F.draft(b)
        self.assertIn(line["text"], text)
        r = V.check(text, b)
        self.assertTrue(r["ok"], r["errors"])
        self.assertIn("line_missing", [e["code"] for e in V.check(text.replace(line["text"], ""), b)["errors"]])
        self.assertNotIn(note, json.dumps(plain["lines"], ensure_ascii=False))

    def test_road_note_replaces_the_general_winter_line(self):
        """道路の注意の文がある地点には、一般の冬の道路の文を重ねない。道路のことでない注意の文なら、今までどおり両方(2026-12-17 の C1)。"""
        plain = make(self, interest=STARS, q=Q_PLAIN)
        sid = next(f for f in plain["stars"]["facts"] if f["date"] == "2026-11-28")["site_id"]

        def general(note):
            def mark(d):
                for x in d["site_index"]:
                    x["site_note"] = note if x["site_id"] == sid else None
            b = make(self, interest=STARS, q=Q_PLAIN, edit=stars_edit(mark))
            mine = {f["id"] for f in b["stars"]["facts"] if f["site_id"] == sid}
            return mine, {i for x in b["lines"].get("winter") or [] if x["key"] == "winter_generic" for i in x["facts"]}
        mine, ids = general("冬季は交通規制があり、車で通行できない期間があります")
        self.assertFalse(mine & ids)
        self.assertTrue(ids)                        # ほかの地点には残る
        mine, ids = general("柵の外に出ないでください")
        self.assertTrue(mine <= ids)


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
