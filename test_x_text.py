"""x_text 的測試。只用標準函式庫：python -m unittest

三則貼文取自 GitHub Actions 的執行紀錄，X 實際的處理結果當作標準答案：
ACCEPTED 發成功；REJECTED、REJECTED_INLINE_LINK 被 403 退回（超過 280）。
"""
import unittest

from x_text import X_MAX_LENGTH, fit_to_x_limit, x_weighted_length

URL = "https://partner.bybit.com/b/COMEFROMX"

# 2026-12-02 發成功，len() 是 159
ACCEPTED = """今日加密貨幣市場多數下跌，比特幣、以太幣領跌 🔻。科技股表現則有亮點，輝達、AMD 領漲 🚀。比特幣在$59701附近震盪，突破方向是？

#比特幣 #加密貨幣 #市場分析

立即註冊 Bybit，把握交易機會：https://partner.bybit.com/b/COMEFROMX

持續關注，掌握最新市場動態！"""

# 2026-12-02 被退回，len() 是 228
REJECTED = """🚀 市場動態速覽！比特幣 ($59199) 及以太幣 ($1659) 領跌，多數幣種呈調整。科技股方面，輝達 ($151.72) 下滑，特斯拉 ($424.59) 及微軟 ($476.54) 逆勢上漲。比特幣在 $59237 附近震盪，突破方向是？

探索更多交易機會，立即透過 https://partner.bybit.com/b/COMEFROMX 註冊 Bybit，體驗無縫交易！

#加密貨幣 #比特幣 #市場分析

持續關注，掌握最新市場動態！"""

# 2026-11-18 被退回，len() 是 236；連結用 Markdown 寫在正文那一行
REJECTED_INLINE_LINK = """📈 市場速報！比特幣 $64535.00 (24h: 🚀 0.03%) 企穩，其他加密貨幣如 Solana (🚀 2.86%) 表現亮眼。科技巨頭普遍下跌，輝達 $155.46 (🔻 -0.44%)、蘋果 $351.91 (🔻 -0.50%)。比特幣跌破 $64527 後，何時反彈？ 🤔 立即探索更多可能，盡在 [Bybit](https://partner.bybit.com/b/COMEFROMX)。

#加密貨幣 #市場分析 #比特幣

關注我獲取更多市場分析！"""


class WeightedLengthTest(unittest.TestCase):
    def test_ascii_counts_one(self):
        self.assertEqual(x_weighted_length("BTC $59,199 (-1.5%)"), 19)

    def test_cjk_and_fullwidth_punctuation_count_two(self):
        self.assertEqual(x_weighted_length("比特幣，震盪。"), 14)

    def test_emoji_counts_two(self):
        self.assertEqual(x_weighted_length("🚀"), 2)

    def test_url_counts_23_whatever_its_length(self):
        self.assertEqual(x_weighted_length(URL), 23)
        self.assertEqual(x_weighted_length("https://x.co/a"), 23)

    def test_punctuation_after_url_is_not_part_of_it(self):
        self.assertEqual(x_weighted_length(f"({URL})。"), 1 + 23 + 1 + 2)

    def test_cjk_right_after_url_is_counted(self):
        self.assertEqual(x_weighted_length(f"{URL}註冊"), 23 + 4)

    def test_matches_what_x_accepted_and_rejected(self):
        self.assertLess(len(REJECTED), X_MAX_LENGTH)  # 舊的 len() 檢查擋不到
        self.assertEqual(x_weighted_length(ACCEPTED), 238)
        self.assertEqual(x_weighted_length(REJECTED), 325)
        self.assertEqual(x_weighted_length(REJECTED_INLINE_LINK), 313)


class FitToLimitTest(unittest.TestCase):
    def test_post_within_limit_is_unchanged(self):
        self.assertEqual(fit_to_x_limit(ACCEPTED), ACCEPTED)

    def test_rejected_posts_are_shortened_to_fit(self):
        for post in (REJECTED, REJECTED_INLINE_LINK):
            fitted = fit_to_x_limit(post)
            self.assertLessEqual(x_weighted_length(fitted), X_MAX_LENGTH)
            self.assertIn(URL, fitted)
            self.assertEqual(fitted.count("#"), post.count("#"))
            self.assertNotIn("…", fitted)  # 整句拿掉，不是截在句子中間

    def test_closing_line_goes_first_and_question_stays(self):
        fitted = fit_to_x_limit(REJECTED)
        self.assertNotIn("持續關注", fitted)
        self.assertIn("突破方向是？", fitted)
        self.assertTrue(fitted.startswith("🚀 市場動態速覽！"))

    def test_never_cuts_inside_a_url(self):
        text = "行情" * 130 + " " + URL
        fitted = fit_to_x_limit(text)
        self.assertLessEqual(x_weighted_length(fitted), X_MAX_LENGTH)
        self.assertTrue(URL in fitted or "http" not in fitted)

    def test_falls_back_to_a_plain_cut(self):
        text = " ".join(f"#標籤{i}" for i in range(60))
        fitted = fit_to_x_limit(text)
        self.assertLessEqual(x_weighted_length(fitted), X_MAX_LENGTH)
        self.assertTrue(fitted.endswith("…"))

    def test_respects_a_custom_limit(self):
        fitted = fit_to_x_limit(REJECTED, limit=200)
        self.assertLessEqual(x_weighted_length(fitted), 200)


if __name__ == "__main__":
    unittest.main()
