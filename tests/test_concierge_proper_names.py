"""地名・施設名の中の字(「印西市」の「印」など)を、内部の言葉の検査に掛けない(本人の決定 2026-12-16)。通信しない。"""
import re
import unittest

import helpers  # noqa: F401  (通信禁止)

from concierge import nature_verify as NV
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


class PublisherWithThePlaceName(unittest.TestCase):
    """発信元の名前が、資料の候補にある別の名所の名前と同じでも、「○○の発表では」は名所を書いたと数えない(2026-12-17 の C3)。"""
    PARK, TREES = "国営昭和記念公園", "国営昭和記念公園 かたらいのイチョウ並木"

    def index(self):
        fact = {"id": "E001", "name": self.TREES, "sources": [self.PARK], "current_source": self.PARK, "evidence": []}
        return NV.Index({"nature": {"facts": [fact], "flowers": [], "cards": [], "known_names": [self.TREES, self.PARK]}, "plans": []}, lambda x: x), fact

    def only(self, text, name=None):
        N, f = self.index()
        return NV._only_publisher(name or self.PARK, {"clean": text}, [f], N)

    def test_publisher_form_is_not_a_place(self):
        self.assertTrue(self.only(f"{self.TREES}は、10月31日時点の{self.PARK}の発表では「色づき始め」でした。"))

    def test_the_place_itself_is_still_checked(self):
        self.assertFalse(self.only(f"{self.PARK}は、10月31日時点の{self.PARK}の発表では「色づき始め」でした。"))
        self.assertFalse(self.only(f"{self.TREES}と{self.PARK}が見頃です。"))
        self.assertFalse(self.only("新宿御苑の発表では見頃です。", "新宿御苑"))      # その文の事実の発信元でない名前


if __name__ == "__main__":
    unittest.main()
