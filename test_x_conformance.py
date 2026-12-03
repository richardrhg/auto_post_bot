"""用 twitter-text 官方的 conformance 測試資料驗證 x_text。

資料在 conformance/（來源與授權見該資料夾的 README.md）。執行：python -m unittest
"""
import json
import pathlib
import unittest

from x_text import extract_urls, x_weighted_length
from x_tlds import COUNTRY_TLDS, GENERIC_TLDS

CONFORMANCE = pathlib.Path(__file__).parent / "conformance"

# 官方（設定檔 v3）把一個組合型 emoji（膚色、家庭、按鍵、旗子）算 2；x_text 每個碼位各算一次，
# 所以「折算 emoji」那一組裡這幾筆會比官方多。其餘每一筆都必須跟官方完全相同。
EMOJI_SEQUENCE_CASES = {
    "Count a mix of single byte single word, and double word unicode characters",
    "Count unicode emoji chars outside the basic multilingual plane with skin tone modifiers",
    "140 family emoji",
    "Emoji with a leading character in the latin range is counted as 2",
    "Unicode 10.0 emoji",
    "Unicode 9.0 emoji",
}


def load(name):
    with open(CONFORMANCE / name, encoding="ascii") as file:
        return json.load(file)


def utf16_index(text, index):
    """官方的位置是 UTF-16 單位，x_text 回傳的是字元索引。"""
    return len(text[:index].encode("utf-16-le", "surrogatepass")) // 2


class ExtractUrlsConformanceTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = load("extract_urls.json")

    def test_urls(self):
        self.assertEqual(len(self.cases["urls"]), 91)
        for case in self.cases["urls"]:
            with self.subTest(case["description"]):
                found = [url for url, _, _ in extract_urls(case["text"])]
                self.assertEqual(found, case["expected"])

    def test_urls_with_indices(self):
        for section in ("urls_with_indices", "urls_with_directional_markers", "tco_urls_with_params"):
            self.assertTrue(self.cases[section])
            for case in self.cases[section]:
                with self.subTest(f"{section}: {case['description']}"):
                    text = case["text"]
                    found = [
                        {"url": url, "indices": [utf16_index(text, start), utf16_index(text, end)]}
                        for url, start, end in extract_urls(text)
                    ]
                    expected = case["expected"]
                    if expected and isinstance(expected[0], str):
                        found = [item["url"] for item in found]
                    self.assertEqual(found, expected)

    def test_every_tld_in_tlds_yml(self):
        tlds = COUNTRY_TLDS + GENERIC_TLDS
        self.assertEqual((len(COUNTRY_TLDS), len(GENERIC_TLDS)), (315, 1259))
        for tld in tlds:
            url = f"https://twitter.{tld}"
            with self.subTest(tld):
                self.assertEqual([found for found, _, _ in extract_urls(url)], [url])


class WeightedLengthConformanceTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = load("weighted_length.json")

    def check(self, section, expected_count, counted_higher=()):
        cases = self.cases[section]
        self.assertEqual(len(cases), expected_count)
        self.assertLessEqual(set(counted_higher), {case["description"] for case in cases})
        for case in cases:
            with self.subTest(case["description"]):
                length = x_weighted_length(case["text"])
                if case["description"] in counted_higher:
                    self.assertGreater(length, case["weightedLength"])
                else:
                    self.assertEqual(length, case["weightedLength"])

    def test_weighted_tweets_counter(self):
        # 不折算 emoji 的那一組：全部要跟官方相同
        self.check("WeightedTweetsCounterTest", 20)

    def test_weighted_tweets_with_discounted_emoji_counter(self):
        self.check("WeightedTweetsWithDiscountedEmojiCounterTest", 22, EMOJI_SEQUENCE_CASES)

    def test_unicode_directional_marker_counter(self):
        self.check("UnicodeDirectionalMarkerCounterTest", 2)

    def test_never_shorter_than_official(self):
        for cases in self.cases.values():
            for case in cases:
                with self.subTest(case["description"]):
                    self.assertGreaterEqual(x_weighted_length(case["text"]), case["weightedLength"])


if __name__ == "__main__":
    unittest.main()
