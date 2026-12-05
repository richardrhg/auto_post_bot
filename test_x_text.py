"""x_text 的測試。只用標準函式庫：python -m unittest

regression_posts.json 是從 GitHub Actions 的執行紀錄取出的 20 則實際貼文，
X 當時收下（accepted: true）或以超過 280 退回（accepted: false）的結果當作標準答案。
"""
import json
import pathlib
import unittest

from x_text import (
    X_MAX_LENGTH,
    compose_post,
    extract_urls,
    fit_to_x_limit,
    split_generated_text,
    x_weighted_length,
)

URL = "https://partner.bybit.com/b/COMEFROMX"
PROMO = "立即註冊 Bybit，把握交易機會 👉 " + URL
QUESTION = "比特幣在$59701附近震盪，突破方向是？"
HASHTAGS = ["#比特幣", "#加密貨幣", "#市場分析"]
CLOSING = "持續關注，掌握最新市場動態！"
KNOWN_CLOSINGS = (CLOSING, "關注我獲取更多市場分析！")

with open(pathlib.Path(__file__).parent / "regression_posts.json", encoding="utf-8") as _file:
    POSTS = json.load(_file)


def pick(date, accepted, containing=""):
    return next(
        post["text"] for post in POSTS
        if post["date"] == date and post["accepted"] == accepted and containing in post["text"]
    )


ACCEPTED = pick("2026-12-02", True)                          # len() 是 159
REJECTED = pick("2026-12-02", False)                         # len() 是 228
REJECTED_INLINE_LINK = pick("2026-11-18", False, "[Bybit](")  # len() 是 236


def urls_in(text):
    return [url for url, _, _ in extract_urls(text)]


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

    def test_markdown_bold_around_url_is_counted(self):
        # 審查時指出的案例：舊的寫法把結尾的 ** 併進網址，算成 280 而放行
        text = "中" * 127 + " **" + URL + "**"
        self.assertEqual(urls_in(text), [URL])
        self.assertEqual(x_weighted_length(text), 127 * 2 + 1 + 2 + 23 + 2)
        fitted = fit_to_x_limit(text)
        self.assertLessEqual(x_weighted_length(fitted), X_MAX_LENGTH)
        self.assertEqual(urls_in(fitted), [URL])

    def test_markdown_link_syntax(self):
        text = f"盡在 [Bybit]({URL})。"
        self.assertEqual(urls_in(text), [URL])
        self.assertEqual(x_weighted_length(text), 4 + 1 + 7 + 1 + 23 + 1 + 2)

    def test_url_without_protocol_counts_23(self):
        self.assertEqual(urls_in("註冊 bit.ly/abc 看看"), ["bit.ly/abc"])
        self.assertEqual(x_weighted_length("bit.ly/abc"), 23)
        self.assertEqual(x_weighted_length("Ether.fi"), 23)  # 產品名本身就會被 X 當成網址

    def test_unknown_tld_is_plain_text(self):
        text = "https://example.notarealtld/abcdefghijklmnopqrstuvwxyz"
        self.assertEqual(urls_in(text), [])
        self.assertEqual(x_weighted_length(text), len(text))

    def test_prices_are_not_urls(self):
        self.assertEqual(urls_in("比特幣 $58665.89 (-1.5%)，24h: 1.06%，NVDA."), [])

    def test_matches_what_x_accepted_and_rejected(self):
        self.assertLess(len(REJECTED), X_MAX_LENGTH)  # 舊的 len() 檢查擋不到
        self.assertEqual(x_weighted_length(ACCEPTED), 238)
        self.assertEqual(x_weighted_length(REJECTED), 325)
        self.assertEqual(x_weighted_length(REJECTED_INLINE_LINK), 313)


class HistoricalPostsTest(unittest.TestCase):
    def test_fixture(self):
        self.assertEqual(len(POSTS), 20)
        self.assertEqual(sum(post["accepted"] for post in POSTS), 10)

    def test_length_agrees_with_x_on_every_post(self):
        for post in POSTS:
            with self.subTest(post["date"], accepted=post["accepted"]):
                self.assertEqual(len(post["text"]), post["python_len"])
                self.assertLess(post["python_len"], X_MAX_LENGTH)
                over = x_weighted_length(post["text"]) > X_MAX_LENGTH
                self.assertEqual(over, not post["accepted"])

    def test_accepted_posts_are_left_alone(self):
        for post in POSTS:
            if post["accepted"]:
                with self.subTest(post["date"]):
                    self.assertEqual(fit_to_x_limit(post["text"]), post["text"])

    def test_rejected_posts_are_shortened_with_link_and_hashtags_kept(self):
        for post in POSTS:
            if not post["accepted"]:
                with self.subTest(post["date"]):
                    fitted = fit_to_x_limit(post["text"])
                    self.assertLessEqual(x_weighted_length(fitted), X_MAX_LENGTH)
                    self.assertEqual(urls_in(fitted), [URL])
                    self.assertEqual(fitted.count("#"), post["text"].count("#"))
                    self.assertNotIn("…", fitted)  # 整句拿掉，不是截在句子中間

    def test_old_style_ai_output_can_be_reassembled(self):
        # 這 20 則是 AI 把連結、hashtag、結尾句全寫在一起的舊格式。
        # 就算 AI 不照新的 prompt 寫，拆開再組裝後也要是一則合格的貼文。
        for post in POSTS:
            with self.subTest(post["date"], accepted=post["accepted"]):
                body, hashtags = split_generated_text(post["text"], drop=KNOWN_CLOSINGS)
                self.assertTrue(body)
                self.assertEqual(urls_in(body), [])
                self.assertNotIn("#", body)
                self.assertGreaterEqual(len(hashtags), 2)
                text = compose_post(body, hashtags=hashtags, promo=PROMO, closing=CLOSING)
                self.assertLessEqual(x_weighted_length(text), X_MAX_LENGTH)
                self.assertEqual(urls_in(text), [URL])
                self.assertIn(PROMO, text)
                self.assertIn(" ".join(hashtags), text)
                self.assertLessEqual(text.count(CLOSING), 1)


class FitToLimitTest(unittest.TestCase):
    def test_post_within_limit_is_unchanged(self):
        self.assertEqual(fit_to_x_limit(ACCEPTED), ACCEPTED)

    def test_closing_line_goes_first_and_question_stays(self):
        fitted = fit_to_x_limit(REJECTED)
        self.assertNotIn("持續關注", fitted)
        self.assertIn("突破方向是？", fitted)
        self.assertTrue(fitted.startswith("🚀 市場動態速覽！"))

    def test_link_always_survives(self):
        cases = {
            "body and link in one sentence": "行情" * 130 + " " + URL,
            "link first": URL + " " + "行情" * 140,
            "link in the middle of one long sentence": "行情" * 80 + " " + URL + " " + "走勢" * 80,
            "sixty hashtags then link": " ".join(f"#標籤{i}" for i in range(60)) + "\n" + URL,
            "very long promotion sentence": "今天大漲。\n\n" + "超長的推廣語句" * 30 + " " + URL,
            "markdown bold link": "中" * 127 + " **" + URL + "**",
            "markdown link": "行情" * 135 + f"，盡在 [Bybit]({URL})。",
            "question, hashtags and link only": "走勢如何" * 40 + "？\n#比特幣 #加密貨幣\n" + PROMO,
            "two links": "行情" * 120 + "\n" + URL + "\nhttps://www.ether.fi/refer/c4fd485d",
        }
        for name, text in cases.items():
            with self.subTest(name):
                self.assertGreater(x_weighted_length(text), X_MAX_LENGTH)
                fitted = fit_to_x_limit(text)
                self.assertLessEqual(x_weighted_length(fitted), X_MAX_LENGTH)
                self.assertEqual(urls_in(fitted), urls_in(text))

    def test_body_is_cut_before_link_text_is_touched(self):
        text = "行情" * 130 + "。\n\n" + PROMO
        fitted = fit_to_x_limit(text)
        self.assertLessEqual(x_weighted_length(fitted), X_MAX_LENGTH)
        self.assertTrue(fitted.endswith(PROMO))
        self.assertTrue(fitted.startswith("行情"))

    def test_hashtags_are_dropped_from_the_end(self):
        tags = [f"#標籤{i}" for i in range(60)]
        fitted = fit_to_x_limit(" ".join(tags) + "\n" + URL)
        kept = fitted.split("\n")[0].split()
        self.assertGreater(len(kept), 10)
        self.assertEqual(kept, tags[: len(kept)])

    def test_text_without_link_or_hashtag_is_cut_with_ellipsis(self):
        fitted = fit_to_x_limit("行情" * 200)
        self.assertLessEqual(x_weighted_length(fitted), X_MAX_LENGTH)
        self.assertTrue(fitted.endswith("…"))
        self.assertGreater(x_weighted_length(fitted), X_MAX_LENGTH - 4)

    def test_respects_a_custom_limit(self):
        fitted = fit_to_x_limit(REJECTED, limit=200)
        self.assertLessEqual(x_weighted_length(fitted), 200)
        self.assertEqual(urls_in(fitted), [URL])


class ComposePostTest(unittest.TestCase):
    BODY = "今日加密貨幣市場多數下跌，比特幣、以太幣領跌 🔻。科技股表現則有亮點，輝達、AMD 領漲 🚀。"

    def test_layout(self):
        text = compose_post(self.BODY, QUESTION, HASHTAGS, PROMO, CLOSING)
        self.assertEqual(
            text,
            "\n\n".join([self.BODY, QUESTION, " ".join(HASHTAGS), PROMO, CLOSING]),
        )
        self.assertLessEqual(x_weighted_length(text), X_MAX_LENGTH)

    def test_closing_is_left_out_when_there_is_no_room(self):
        def assembled(body, *tail):
            return "\n\n".join([body, QUESTION, " ".join(HASHTAGS), PROMO, *tail])

        # 把正文加長到「加上結尾句會超過、不加剛好放得下」
        body = self.BODY
        while x_weighted_length(assembled(body, CLOSING)) <= X_MAX_LENGTH:
            body += "觀望。"
        self.assertLessEqual(x_weighted_length(assembled(body)), X_MAX_LENGTH)
        self.assertEqual(compose_post(body, QUESTION, HASHTAGS, PROMO, CLOSING), assembled(body))

    def test_only_the_body_is_shortened(self):
        body = self.BODY + "整體市場呈現分化。" * 12
        text = compose_post(body, QUESTION, HASHTAGS, PROMO, CLOSING)
        self.assertLessEqual(x_weighted_length(text), X_MAX_LENGTH)
        self.assertTrue(text.endswith("\n\n".join([QUESTION, " ".join(HASHTAGS), PROMO])))
        self.assertTrue(text.startswith("今日加密貨幣市場多數下跌"))
        self.assertNotIn("…", text)

    def test_one_long_sentence_is_cut_but_the_rest_is_intact(self):
        text = compose_post("行情" * 200, QUESTION, HASHTAGS, PROMO, CLOSING)
        self.assertLessEqual(x_weighted_length(text), X_MAX_LENGTH)
        self.assertTrue(text.endswith("\n\n".join([QUESTION, " ".join(HASHTAGS), PROMO])))
        self.assertIn("…", text.split("\n\n")[0])

    def test_link_survives_even_if_fixed_parts_are_too_long(self):
        promo = "超長的推廣語句" * 40 + " 👉 " + URL
        text = compose_post(self.BODY, QUESTION, HASHTAGS, promo, CLOSING)
        self.assertLessEqual(x_weighted_length(text), X_MAX_LENGTH)
        self.assertEqual(urls_in(text), [URL])

    def test_without_question_or_hashtags(self):
        text = compose_post(self.BODY, promo=PROMO)
        self.assertEqual(text, self.BODY + "\n\n" + PROMO)


class SplitGeneratedTextTest(unittest.TestCase):
    def test_body_and_hashtags(self):
        body, hashtags = split_generated_text("比特幣回調。科技股走高。\n#加密貨幣 #比特幣")
        self.assertEqual(body, "比特幣回調。科技股走高。")
        self.assertEqual(hashtags, ["#加密貨幣", "#比特幣"])

    def test_old_style_output_is_cleaned(self):
        body, hashtags = split_generated_text(REJECTED, drop=KNOWN_CLOSINGS)
        self.assertEqual(urls_in(body), [])
        self.assertNotIn("#", body)
        self.assertNotIn("Bybit", body)
        self.assertNotIn("持續關注", body)
        self.assertTrue(body.startswith("🚀 市場動態速覽！"))
        self.assertEqual(hashtags, ["#加密貨幣", "#比特幣", "#市場分析"])

    def test_question_added_by_the_program_is_not_duplicated(self):
        body, _ = split_generated_text("比特幣回調。" + QUESTION + "\n#比特幣", question=QUESTION)
        self.assertEqual(body, "比特幣回調。")

    def test_hashtags_are_deduplicated_and_capped(self):
        _, hashtags = split_generated_text("行情。\n#a #b #a #c #d")
        self.assertEqual(hashtags, ["#a", "#b", "#c"])

    def test_nothing_usable(self):
        body, hashtags = split_generated_text(f"立即註冊：{URL}\n#比特幣")
        self.assertEqual(body, "")
        self.assertEqual(hashtags, ["#比特幣"])


if __name__ == "__main__":
    unittest.main()
