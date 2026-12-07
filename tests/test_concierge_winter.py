"""冬の通行止めの知識カード(2026-12-07 夜 第1部。concierge/closures.py・docs/winter-closure.md)。通信しない。
見本は test_concierge_nature の棚(shelf_hl)とイキモノビヨリの見本(plan-1130)。カードはテストの中で一時フォルダに作る。"""
import os
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

import yaml

from helpers import tmpdir
from test_concierge_nature import ALL, build

from concierge import closures as CL
from concierge import verify as V
from concierge.common import config

PLAN_Q = "今週末のおすすめプランは?"
FRESH = "2026-11-24T09:00:00+09:00"          # 対象の日 11/28(土)・11/29(日)


def card(cid, places, period=None, periods=None, **kw):
    k = {"id": cid, "road": "テストの道路", "text": "テストの道路は冬期通行止めです(テストの発信元)。",
         "source": {"name": "テストの発信元", "url": "https://example.invalid/closure"}, "checked": "2026-12-07", "places": places}
    if periods is not None:
        k["periods"] = periods
    elif period is not None:
        k["period"] = period
    k.update(kw)
    return k


def with_cards(test, cards):
    d = tmpdir(test, "biyori-closures-")
    for k in cards:
        (Path(d) / f"{k['id']}.yaml").write_text(yaml.safe_dump(k, allow_unicode=True), encoding="utf-8")
    p = mock.patch.dict(os.environ, {"BIYORI_CONCIERGE_CLOSURES_DIR": str(d)})
    p.start()
    test.addCleanup(p.stop)
    return d


def no_cards(test):
    return with_cards(test, [])


class Periods(unittest.TestCase):
    def setUp(self):
        self.c = config()

    def k(self, **kw):
        return CL.check_card(card("t", [{"type": "site", "id": "s1", "name": "地点", "decision": "closed"}], **kw))

    def test_start_and_end_times(self):
        k = self.k(period={"start": "2026-11-19T11:00", "end": "2027-04-15T11:00"})
        self.assertFalse(CL.applies(k, date(2026, 11, 18), "mountain", self.c))      # 前の日(昼)は効かない
        self.assertTrue(CL.applies(k, date(2026, 11, 18), "site", self.c))           # 前の日の夜(翌 12:00 まで)は始まりにかかる
        self.assertTrue(CL.applies(k, date(2026, 11, 19), "mountain", self.c))       # 始まりの日(11:00 から)
        self.assertTrue(CL.applies(k, date(2027, 1, 2), "mountain", self.c))         # 年をまたぐ
        self.assertTrue(CL.applies(k, date(2027, 4, 15), "mountain", self.c))        # 終わりの日(11:00 まで)
        self.assertFalse(CL.applies(k, date(2027, 4, 16), "mountain", self.c))
        self.assertFalse(CL.applies(k, date(2027, 4, 15), "site", self.c))           # 終わりの日の夜(12:00 から)は効かない

    def test_no_period_uses_the_winter_season(self):
        k = self.k()
        self.assertTrue(CL.applies(k, date(2026, 11, 1), "mountain", self.c))
        self.assertTrue(CL.applies(k, date(2027, 4, 30), "mountain", self.c))
        self.assertFalse(CL.applies(k, date(2027, 5, 1), "mountain", self.c))
        self.assertFalse(CL.applies(k, date(2026, 10, 31), "mountain", self.c))

    def test_open_end_runs_to_the_season_end(self):
        k = self.k(period={"start": "2026-11-04T09:00"})
        self.assertFalse(CL.applies(k, date(2026, 11, 3), "mountain", self.c))
        self.assertTrue(CL.applies(k, date(2027, 3, 1), "mountain", self.c))
        self.assertFalse(CL.applies(k, date(2027, 5, 2), "mountain", self.c))

    def test_several_periods(self):
        k = self.k(periods=[{"start": "2026-12-07T00:00", "end": "2026-12-12T00:00"}, {"start": "2026-12-14T00:00", "end": "2026-12-19T00:00"}])
        self.assertTrue(CL.applies(k, date(2026, 12, 11), "mountain", self.c))
        self.assertFalse(CL.applies(k, date(2026, 12, 12), "mountain", self.c))
        self.assertFalse(CL.applies(k, date(2026, 12, 13), "mountain", self.c))
        self.assertTrue(CL.applies(k, date(2026, 12, 14), "mountain", self.c))

    def test_most_severe_decision_wins(self):
        ks = [CL.check_card(card("a", [{"type": "site", "id": "s1", "name": "地点", "decision": "unknown"}])),
              CL.check_card(card("b", [{"type": "site", "id": "s1", "name": "地点", "decision": "closed"}],
                                 period={"start": "2026-12-01T00:00", "end": "2026-12-31T00:00"}))]
        self.assertEqual(CL.lookup(ks, "site", "s1", date(2026, 12, 12), self.c)[0], "closed")
        self.assertEqual(CL.lookup(ks, "site", "s1", date(2027, 1, 12), self.c)[0], "unknown")
        self.assertEqual(CL.lookup(ks, "mountain", "s1", date(2026, 12, 12), self.c)[0], None)


class Loading(unittest.TestCase):
    def test_cards_without_source_stop(self):
        for broken in ({"source": {"name": "x", "url": ""}}, {"source": {"name": "", "url": "https://x"}}, {"checked": ""}, {"source": None}):
            k = card("t", [{"type": "site", "id": "s1", "name": "地点", "decision": "closed"}])
            k.update(broken)
            d = with_cards(self, [k])
            with self.assertRaises(CL.CardError):
                CL.load(d)

    def test_partial_needs_a_caution(self):
        d = with_cards(self, [card("t", [{"type": "site", "id": "s1", "name": "地点", "decision": "partial"}])])
        with self.assertRaises(CL.CardError):
            CL.load(d)

    def test_real_cards_load(self):
        ks = CL.load(Path(__file__).resolve().parent.parent / "concierge" / "data" / "cards" / "closures")
        self.assertTrue(ks)
        for k in ks:
            self.assertTrue(k["source"]["url"].startswith("https://"))
            self.assertEqual(k["checked"], "2026-12-07")


def first_star(doc):
    return doc["stars"]["facts"][0]


class Brief(unittest.TestCase):
    def test_closed_site_is_nowhere(self):
        no_cards(self)
        base = build(self, PLAN_Q, ALL, "plan-1130", now=FRESH)
        s = next(f for f in base["stars"]["facts"] if f["id"] in base["digest"]["stars"])
        with_cards(self, [card("t", [{"type": "site", "id": s["site_id"], "name": "地点", "decision": "closed"}])])
        doc = build(self, PLAN_Q, ALL, "plan-1130", now=FRESH)
        self.assertNotIn(s["site_id"], {f["site_id"] for f in doc["stars"]["facts"]})
        for ds, pool in doc["stars"].get("pool", {}).items() if isinstance(doc["stars"].get("pool"), dict) else []:
            self.assertNotIn(s["site_id"], {f["site_id"] for f in pool})
        closed = [x for x in doc["winter"]["closed"] if x["id"] == s["site_id"]]
        self.assertTrue(closed and any(x["candidate"] for x in closed))
        line = [x for x in doc["lines"]["winter"] if x["key"] == "winter_closed"]
        self.assertEqual(len(line), 1)
        self.assertIn(s["name"], line[0]["text"])

    def test_closed_mountain_is_nowhere(self):
        no_cards(self)
        base = build(self, PLAN_Q, ALL, "plan-1130", now=FRESH)
        y = next(f for f in base["facts"] if f["id"] in base["digest"]["mountains"])
        with_cards(self, [card("t", [{"type": "mountain", "id": y["mountain_id"], "name": y["name"], "decision": "closed"}])])
        doc = build(self, PLAN_Q, ALL, "plan-1130", now=FRESH)
        self.assertNotIn(y["mountain_id"], {f["mountain_id"] for f in doc["facts"]})
        self.assertNotIn(y["name"], [n for c in doc["candidates"] for n in c["outside_top_names"]])
        self.assertTrue(any(c["counts"].get("winter_closed") for c in doc["candidates"]))

    def test_outside_the_period_nothing_changes(self):
        no_cards(self)
        base = build(self, PLAN_Q, ALL, "plan-1130", now=FRESH)
        s = first_star(base)
        with_cards(self, [card("t", [{"type": "site", "id": s["site_id"], "name": "地点", "decision": "closed"}],
                               period={"start": "2026-12-01T00:00", "end": "2027-03-01T00:00"})])
        doc = build(self, PLAN_Q, ALL, "plan-1130", now=FRESH)
        self.assertEqual([f["site_id"] for f in doc["stars"]["facts"]], [f["site_id"] for f in base["stars"]["facts"]])
        self.assertFalse([x for x in (doc.get("winter") or {}).get("closed", [])])

    def test_generic_line_for_sites_without_cards(self):
        no_cards(self)
        doc = build(self, PLAN_Q, ALL, "plan-1130", now=FRESH)
        g = [x for x in doc["lines"]["winter"] if x["key"] == "winter_generic"]
        self.assertEqual(len(g), 1)
        self.assertEqual(g[0]["text"], config()["concierge"]["winter"]["generic_text"])
        self.assertTrue({f["id"] for f in doc["stars"]["facts"]} <= set(g[0]["facts"]))


def draft_with(doc, body, picks="なし"):
    L = doc["lines"]
    head = [L["data_time"]["text"] + f"[{L['data_time']['id']}]"]
    tail = [L[k]["text"] + f"[{L[k]['id']}]" for k in ("coverage", "attribution") if L.get(k)]
    return "\n".join(head + body + tail + [f"[おすすめ] {picks}"])


class Verify(unittest.TestCase):
    def codes(self, doc, body):
        return {e["code"] for e in V.check(draft_with(doc, body), doc)["errors"]}

    def test_naming_a_closed_place_stops(self):
        no_cards(self)
        base = build(self, PLAN_Q, ALL, "plan-1130", now=FRESH)
        s = first_star(base)
        with_cards(self, [card("t", [{"type": "site", "id": s["site_id"], "name": "地点", "decision": "closed"}])])
        doc = build(self, PLAN_Q, ALL, "plan-1130", now=FRESH)
        self.assertIn("winter_closed_named", self.codes(doc, [f"{s['name']}もおすすめです。"]))
        line = next(x for x in doc["lines"]["winter"] if x["key"] == "winter_closed")
        self.assertNotIn("winter_closed_named", self.codes(doc, [f"{line['text']}[{line['id']}]"]))

    def test_partial_and_unknown_need_their_line(self):
        no_cards(self)
        base = build(self, PLAN_Q, ALL, "plan-1130", now=FRESH)
        s1, s2 = base["stars"]["facts"][0], base["stars"]["facts"][1]
        with_cards(self, [card("p", [{"type": "site", "id": s1["site_id"], "name": "地点1", "decision": "partial"}], caution="地点1の注意の文です。"),
                          card("u", [{"type": "site", "id": s2["site_id"], "name": "地点2", "decision": "unknown"}])])
        doc = build(self, PLAN_Q, ALL, "plan-1130", now=FRESH)
        S = {f["site_id"]: f for f in doc["stars"]["facts"]}
        W = {x["key"]: x for x in doc["lines"]["winter"]}
        self.assertEqual(W["winter_unknown"]["text"], config()["concierge"]["winter"]["unknown_text"])
        a, b = S[s1["site_id"]], S[s2["site_id"]]
        body = [f"{a['label']}の夜は、{a['name']}で星を見られる見込みです。[{a['id']}]"]
        self.assertIn("winter_note_missing", self.codes(doc, body))
        self.assertNotIn("winter_note_missing", self.codes(doc, body + [W["winter_partial"]["text"] + f"[{W['winter_partial']['id']}]"]))
        body = [f"{b['label']}の夜は、{b['name']}で星を見られる見込みです。[{b['id']}]"]
        self.assertIn("winter_note_missing", self.codes(doc, body))
        self.assertNotIn("winter_note_missing", self.codes(doc, body + [W["winter_unknown"]["text"] + f"[{W['winter_unknown']['id']}]"]))


if __name__ == "__main__":
    unittest.main()
