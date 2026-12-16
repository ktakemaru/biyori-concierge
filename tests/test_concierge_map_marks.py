"""地図の ★・山の無い日の理由・生きものだけの質問のマーク(本人の決定 2026-12-16)。通信しない。"""
import unittest

import helpers  # noqa: F401  (通信禁止)

from concierge import map_html as MH
from concierge import nature as NT

DAYS = [("2026-12-19:day", "土曜"), ("2026-12-20:day", "日曜")]


def place(kind, slots, tier=1, **kw):
    return {"kind": kind, "st": dict.fromkeys(slots, tier), **kw}


class Star(unittest.TestCase):
    def test_undated_creature_place_gives_no_star(self):
        both = [k for k, _ in DAYS]
        self.assertEqual(MH._starred(DAYS, [place("flowers", both)]), [])
        self.assertEqual(MH._starred(DAYS, [place("flowers", both, current=True)]), both)
        self.assertEqual(MH._starred(DAYS, [place("flowers", both), place("mountain", both[:1])]), both[:1])
        self.assertEqual(MH._starred(DAYS, [place("mountain", both, tier=3)]), [])

    def test_has_current(self):
        self.assertTrue(NT.has_current({"current_state": "見頃", "current_date": "2026-12-10"}))
        self.assertTrue(NT.has_current({"bird_records": [{}]}))
        self.assertFalse(NT.has_current({"current_state": "状態不明", "current_date": "2026-12-10"}))
        self.assertFalse(NT.has_current({"current_state": None, "season": "1月〜2月"}))


if __name__ == "__main__":
    unittest.main()
