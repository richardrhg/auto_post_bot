"""決定結尾問句、組出給 Gemini 的 prompt。只用標準函式庫，方便單獨測試。

貼文是程式組裝的（x_text.compose_post）：Gemini 只寫正文和 hashtag，
結尾問句和推廣連結由程式接在後面。

問句依「走勢圖那段期間」的漲跌決定，而行情清單上每個標的後面的漲跌是
24 小時內或當日的。兩個時間範圍的方向可能相反（近 5 日大跌、今天大漲），
這時正文會寫「強勢反彈」，後面接的問句卻是「跌破後何時反彈」。這裡做兩件事：
- pick_question()：兩個方向相反時，改用不帶方向的問句。
- build_post_prompt()：把問句和那段期間的漲跌一起告訴 Gemini，正文跟著寫。
"""
import re

# 行情清單的一行長這樣（main.get_prices 產生的）：
#   比特幣 (Bitcoin): $48329.0000 (24h: 🚀 9.51%) [CoinGecko]
#   輝達 (NVIDIA): $138.81 (漲跌: 🔻 -7.35%) [Yahoo]
_DAY_CHANGE_PATTERN = r"^{name}[^\n]*?\((?:24h|漲跌): [^\n\d+\-]*([+\-]?\d+(?:\.\d+)?)%\)"

_BIG_MOVE = 5       # 那段期間漲跌超過這個百分比，才用「突破」「跌破」的問句
_SIDEWAYS = 2       # 小於這個百分比算震盪；也是「24 小時往反方向走」的門檻


def find_day_change(data_text, symbol_name):
    """從行情清單找出某個標的 24 小時內（或當日）的漲跌百分比；找不到回傳 None。"""
    pattern = _DAY_CHANGE_PATTERN.format(name=re.escape(symbol_name))
    match = re.search(pattern, data_text, re.MULTILINE)
    return float(match.group(1)) if match else None


def pick_question(symbol_name, price, period_change, day_change=None):
    """決定接在正文後面的問句。

    period_change：走勢圖那段期間的漲跌百分比。
    day_change：24 小時內的漲跌百分比，不知道就傳 None。

    那段期間大漲或大跌，但 24 小時內往反方向走了 2% 以上時，
    「突破…下一個目標」「跌破…何時反彈」跟當下的行情對不上，改用不帶方向的問句。
    """
    against = day_change is not None and (
        (period_change > _BIG_MOVE and day_change <= -_SIDEWAYS)
        or (period_change < -_BIG_MOVE and day_change >= _SIDEWAYS)
    )
    if period_change > _BIG_MOVE and not against:
        return f"{symbol_name}突破${price:.0f}！下一個目標是多少？"
    if period_change < -_BIG_MOVE and not against:
        return f"{symbol_name}跌破${price:.0f}後，何時反彈？"
    if abs(period_change) < _SIDEWAYS:
        return f"{symbol_name}在${price:.0f}附近震盪，突破方向是？"
    return f"{symbol_name}現報${price:.0f}，接下來會如何？"


def build_post_prompt(data_text, body_char_limit, focus=None, question=""):
    """回傳給 Gemini 的 prompt。

    data_text：各標的的現價與漲跌，一行一個。
    focus：有走勢圖時傳 dict，要有 symbol_name、price、change_pct，
           以及 period_label（例如「近 5 日」）；沒有走勢圖就傳 None。
    question：程式會接在正文後面的問句；沒有就傳空字串。
    """
    lines = ["請根據市場數據寫一則繁體中文推文的正文：", "", data_text.rstrip()]

    if focus:
        period_label = focus.get("period_label") or "這段期間"
        lines += [
            "",
            f"重點標的：{focus['symbol_name']} 現價 ${focus['price']:.2f}，"
            f"{period_label} {focus['change_pct']:+.1f}%"
            "（上面每個標的後面的漲跌是 24 小時內或當日的，時間範圍不同）",
        ]
        angle = ["重點分析當前市場趨勢", "語氣專業但吸引人"]
    else:
        angle = ["分析 1-2 個波動最大標的", "包含市場情緒，呼籲理性投資"]

    requirements = [
        f"只寫正文，{body_char_limit} 個字以內。"
        "X 把中文字、全形標點、emoji 都算 2 個字元，超過上限會發不出去",
        *angle,
    ]
    if question:
        requirements += [
            f"正文後面會由程式接上這句問句：「{question}」。不要重複它",
            "正文的方向要跟這句問句一致，不能互相矛盾。"
            "24 小時的漲跌和重點標的那段期間的漲跌方向不同時，兩個都要交代",
        ]
    requirements += [
        "最後另起一行，放 2-3 個 hashtag",
        "不要放網址、推廣語句或結尾問句，這些會由程式另外加上",
        "不要使用 Markdown 語法（例如 **粗體**）",
        "不要提及這是AI生成的內容",
        "直接輸出推文內容，不要任何開場白或說明",
    ]

    lines += ["", "要求：", *(f"- {item}" for item in requirements), "", "直接開始推文內容："]
    return "\n".join(lines)
