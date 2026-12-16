"""地名・施設名の中の字(「印西市」の「印」など)を、内部の言葉の検査に掛けない(本人の決定 2026-12-16)。通信しない。"""
import re
import unittest

import helpers  # noqa: F401  (通信禁止)

from concierge import verify as V
from concierge.common import verify_rules

INTERNAL = verify_rules()["words"]["internal"]


def hits(text, brief):
    for n in V._proper_names(brief):
        text = text.replace(n, "　")
    return [m.group(0) for rx in INTERNAL for m in [re.search(rx, text)] if m]


class ProperNames(unittest.TestCase):
    BRIEF = {"nature": {"facts": [{"name": "本埜白鳥の郷", "prefecture": "千葉県", "city": "印西市", "sources": ["印西市立本埜小学校(本埜白鳥の郷のページ)"],
                                   "evidence": [{"source": "試験市郷土資料館"}]}],
                        "map_pool": [{"name": "試験の検査場跡公園"}]}}

    def test_place_and_facility_names_pass(self):
        self.assertEqual(hits("12月13日時点の印西市立本埜小学校(本埜白鳥の郷のページ)の発表と、印西市・印旛沼、試験市郷土資料館、試験の検査場跡公園。", self.BRIEF), [])

    def test_inner_words_still_stop(self):
        self.assertEqual(hits("印を付けた資料の検査です。", self.BRIEF), ["資料", "印", "検査"])
        self.assertEqual(hits("印象に残る景色です。", {}), [])

    def test_no_nature_part(self):
        self.assertEqual(V._proper_names({}), [])


if __name__ == "__main__":
    unittest.main()
