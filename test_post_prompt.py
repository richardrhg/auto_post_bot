"""post_prompt 的測試。只用標準函式庫：python -m unittest

行情清單取自 GitHub Actions 的執行紀錄。2026-12-06 16:01（UTC）那次，清單上比特幣
24 小時 +9.76%，但近 5 日跌超過 5%，程式接上「比特幣跌破$46364後，何時反彈？」，
正文卻寫「加密市場強勢反彈！」。近 5 日的實際數字紀錄裡沒有印出來，這裡用 -6.2 當例子。
"""
import unittest

from post_prompt import build_post_prompt, find_day_change, pick_question

# 2026-12-06 16:01：24 小時上漲、近 5 日下跌
DATA_REBOUND = (
    "比特幣 (Bitcoin): $46390.0000 (24h: 🚀 9.76%) [CoinGecko]\n"
    "以太幣 (Ethereum): $1435.0500 (24h: 🚀 11.44%) [CoinGecko]\n"
    "輝達 (NVIDIA): $138.81 (漲跌: 🔻 -7.35%) [Yahoo]\n"
)
# 2026-12-06 08:38：24 小時和近 5 日都下跌
DATA_FALLING = (
    "比特幣 (Bitcoin): $43913.0000 (24h: 🔻 -2.73%) [CoinGecko]\n"
    "以太幣 (Ethereum): $1396.1600 (24h: 🔻 -1.04%) [CoinGecko]\n"
    "輝達 (NVIDIA): $138.81 (漲跌: 🔻 -7.35%) [Yahoo]\n"
)
FOCUS = {
    "symbol": "BTC",
    "symbol_name": "比特幣",
    "price": 46364.0,
    "change_pct": -6.2,
    "period_label": "近 5 日",
}
NEUTRAL = "比特幣現報$46364，接下來會如何？"


class FindDayChangeTest(unittest.TestCase):
    def test_reads_crypto_and_stock_lines(self):
        self.assertEqual(find_day_change(DATA_REBOUND, "比特幣"), 9.76)
        self.assertEqual(find_day_change(DATA_REBOUND, "以太幣"), 11.44)
        self.assertEqual(find_day_change(DATA_REBOUND, "輝達"), -7.35)
        self.assertEqual(find_day_change(DATA_FALLING, "比特幣"), -2.73)

    def test_missing_symbol_or_failed_line(self):
        self.assertIsNone(find_day_change(DATA_REBOUND, "狗狗幣"))
        self.assertIsNone(find_day_change("比特幣 (Bitcoin): 數據獲取失敗\n", "比特幣"))
        self.assertIsNone(find_day_change("", "比特幣"))


class PickQuestionTest(unittest.TestCase):
    def test_original_rules_without_day_change(self):
        self.assertEqual(pick_question("比特幣", 61000.4, 7.5), "比特幣突破$61000！下一個目標是多少？")
        self.assertEqual(pick_question("比特幣", 46364.0, -6.2), "比特幣跌破$46364後，何時反彈？")
        self.assertEqual(pick_question("比特幣", 59701.0, 0.8), "比特幣在$59701附近震盪，突破方向是？")
        self.assertEqual(pick_question("比特幣", 59193.0, 3.4), "比特幣現報$59193，接下來會如何？")
        self.assertEqual(pick_question("比特幣", 59193.0, -3.4), "比特幣現報$59193，接下來會如何？")

    def test_same_direction_keeps_the_directional_question(self):
        # 2026-12-06 08:38：近 5 日跌、24 小時也跌
        self.assertEqual(pick_question("比特幣", 43894.0, -6.2, -2.73), "比特幣跌破$43894後，何時反彈？")
        self.assertEqual(pick_question("比特幣", 61000.0, 7.5, 3.0), "比特幣突破$61000！下一個目標是多少？")

    def test_small_move_against_the_trend_keeps_it_too(self):
        self.assertEqual(pick_question("比特幣", 46364.0, -6.2, 1.9), "比特幣跌破$46364後，何時反彈？")
        self.assertEqual(pick_question("比特幣", 61000.0, 7.5, -1.9), "比特幣突破$61000！下一個目標是多少？")

    def test_opposite_direction_uses_the_neutral_question(self):
        # 2026-12-06 16:01 和 2026-12-07 09:35：近 5 日跌超過 5%，24 小時漲 9% 以上
        self.assertEqual(pick_question("比特幣", 46364.0, -6.2, 9.76), NEUTRAL)
        self.assertEqual(pick_question("比特幣", 46364.0, -6.2, 2.0), NEUTRAL)
        self.assertEqual(pick_question("比特幣", 61000.0, 7.5, -2.0), "比特幣現報$61000，接下來會如何？")

    def test_day_change_does_not_affect_the_other_two_questions(self):
        self.assertEqual(pick_question("比特幣", 59701.0, 0.8, 4.0), "比特幣在$59701附近震盪，突破方向是？")
        self.assertEqual(pick_question("比特幣", 59193.0, 3.4, -4.0), "比特幣現報$59193，接下來會如何？")

    def test_end_to_end_with_real_market_lines(self):
        day_change = find_day_change(DATA_REBOUND, FOCUS["symbol_name"])
        self.assertEqual(pick_question("比特幣", 46364.0, -6.2, day_change), NEUTRAL)
        day_change = find_day_change(DATA_FALLING, FOCUS["symbol_name"])
        self.assertEqual(pick_question("比特幣", 43894.0, -6.2, day_change), "比特幣跌破$43894後，何時反彈？")


class BuildPostPromptTest(unittest.TestCase):
    def test_question_is_given_as_context(self):
        prompt = build_post_prompt(DATA_REBOUND, 60, focus=FOCUS, question=NEUTRAL)
        self.assertIn(f"正文後面會由程式接上這句問句：「{NEUTRAL}」。不要重複它", prompt)
        self.assertIn("正文的方向要跟這句問句一致，不能互相矛盾", prompt)

    def test_both_time_ranges_are_spelled_out(self):
        prompt = build_post_prompt(DATA_REBOUND, 60, focus=FOCUS, question=NEUTRAL)
        self.assertIn("重點標的：比特幣 現價 $46364.00，近 5 日 -6.2%", prompt)
        self.assertIn("上面每個標的後面的漲跌是 24 小時內或當日的", prompt)
        self.assertIn("方向不同時，兩個都要交代", prompt)
        self.assertIn("(24h: 🚀 9.76%)", prompt)  # 行情清單原樣帶進去

    def test_fixed_requirements_are_kept(self):
        prompt = build_post_prompt(DATA_REBOUND, 60, focus=FOCUS, question=NEUTRAL)
        for line in (
            "- 只寫正文，60 個字以內。",
            "- 重點分析當前市場趨勢",
            "- 最後另起一行，放 2-3 個 hashtag",
            "- 不要放網址、推廣語句或結尾問句，這些會由程式另外加上",
            "- 不要使用 Markdown 語法（例如 **粗體**）",
            "- 不要提及這是AI生成的內容",
        ):
            self.assertIn(line, prompt)
        self.assertNotIn("http", prompt)  # 推廣連結不給 AI
        self.assertTrue(prompt.startswith("請根據市場數據寫一則繁體中文推文的正文："))
        self.assertTrue(prompt.endswith("直接開始推文內容："))

    def test_body_limit_is_configurable(self):
        self.assertIn("只寫正文，45 個字以內", build_post_prompt(DATA_REBOUND, 45))

    def test_without_chart_there_is_no_focus_or_question(self):
        prompt = build_post_prompt(DATA_REBOUND, 60)
        self.assertNotIn("重點標的", prompt)
        self.assertNotIn("問句：", prompt)
        self.assertIn("- 分析 1-2 個波動最大標的", prompt)
        self.assertIn("- 包含市場情緒，呼籲理性投資", prompt)

    def test_missing_period_label_falls_back(self):
        focus = {key: value for key, value in FOCUS.items() if key != "period_label"}
        prompt = build_post_prompt(DATA_REBOUND, 60, focus=focus, question=NEUTRAL)
        self.assertIn("這段期間 -6.2%", prompt)


if __name__ == "__main__":
    unittest.main()
