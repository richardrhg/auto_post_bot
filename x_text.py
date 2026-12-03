"""X (Twitter) 貼文的長度計算與截短。

X 不是用字元數算長度。依 twitter-text 的規則，上限是 280，其中：
- 網址不論多長，一律算 23
- 拉丁字母、數字、半形標點、換行算 1
- 其他字元（中文、全形標點、emoji）算 2

所以一則中文貼文用 len() 算只有 200 出頭時，X 那邊可能已經超過 280，
發文會被 403 退回。這個模組不依賴任何第三方套件，方便單獨測試。
"""
import re
import unicodedata

X_MAX_LENGTH = 280
X_URL_LENGTH = 23

# 算 1 的字元範圍，其餘算 2（twitter-text 設定檔 v3）
_LIGHT_RANGES = (
    (0x0000, 0x10FF),
    (0x2000, 0x200D),
    (0x2010, 0x201F),
    (0x2032, 0x2037),
)

_URL_RE = re.compile(r"https?://[A-Za-z0-9\-._~:/?#\[\]@!$&'()*+,;=%]+")
_URL_TRAILING = ".,;:!?'\")]"  # 接在網址後面的標點不算網址的一部分
_HASHTAG_RE = re.compile(r"#\w")
_QUESTION_RE = re.compile(r"[？?]\W*$")
_HAS_WORD_RE = re.compile(r"\w")
_SENTENCE_END = "。！？!?"
_ELLIPSIS = "…"
_MIN_HEADLINE_LENGTH = 20  # 第一句截到比這個還短就不值得留


def _char_weight(ch):
    code = ord(ch)
    for low, high in _LIGHT_RANGES:
        if low <= code <= high:
            return 1
    return 2


def _plain_length(text):
    return sum(_char_weight(ch) for ch in text)


def _url_spans(text):
    """回傳文字裡每個網址的 (起點, 終點)。"""
    spans = []
    for match in _URL_RE.finditer(text):
        url = match.group(0).rstrip(_URL_TRAILING)
        if url:
            spans.append((match.start(), match.start() + len(url)))
    return spans


def x_weighted_length(text):
    """照 X 的規則算貼文長度。

    emoji 一律每個碼位算 2，組合型 emoji 會多算一點；寧可多算，不要少算。
    """
    text = unicodedata.normalize("NFC", text)
    total = 0
    position = 0
    for start, end in _url_spans(text):
        total += _plain_length(text[position:start]) + X_URL_LENGTH
        position = end
    return total + _plain_length(text[position:])


def _split_sentences(line):
    """把一行切成句子。句尾是 。！？!?，網址裡的符號不算。"""
    spans = _url_spans(line)
    sentences = []
    start = 0
    i = 0
    while i < len(line):
        url_end = next((stop for begin, stop in spans if begin <= i < stop), None)
        if url_end is not None:
            i = url_end
            continue
        if line[i] in _SENTENCE_END:
            while i < len(line) and line[i] in _SENTENCE_END:
                i += 1
            sentences.append(line[start:i])
            start = i
            continue
        i += 1
    rest = line[start:]
    if rest:
        # 句尾後面只剩符號或空白（例如「！** 🚨」）就併回前一句
        if sentences and not _HAS_WORD_RE.search(rest):
            sentences[-1] += rest
        else:
            sentences.append(rest)
    return sentences


def _must_keep(sentence):
    """有網址、有 hashtag，或是問句（貼文結尾的提問）的句子不拿掉。"""
    return bool(
        _URL_RE.search(sentence)
        or _HASHTAG_RE.search(sentence)
        or _QUESTION_RE.search(sentence)
    )


def _render(lines):
    """把句子組回文字：拿掉變空的行，連續的空行併成一個。"""
    out = []
    for original, sentences in lines:
        text = "".join(sentences).strip()
        if not text:
            if original.strip():
                continue  # 這一行的句子都被拿掉了
            if out and out[-1] == "":
                continue
        out.append(text)
    while out and out[-1] == "":
        out.pop()
    while out and out[0] == "":
        out.pop(0)
    return "\n".join(out)


def _cut_to(text, budget):
    """從尾端截掉字元直到長度不超過 budget，結尾補刪節號。不會截在網址中間。"""
    if x_weighted_length(text) <= budget:
        return text
    room = budget - _plain_length(_ELLIPSIS)
    if room <= 0:
        return ""
    spans = _url_spans(text)
    end = len(text)
    while end > 0 and x_weighted_length(text[:end]) > room:
        end -= 1
        for start, stop in spans:
            if start < end < stop:
                end = start
    kept = text[:end].rstrip()
    return kept + _ELLIPSIS if kept else ""


def fit_to_x_limit(text, limit=X_MAX_LENGTH):
    """超過 X 的長度上限時把貼文縮短；沒超過就原樣回傳。

    做法：
    1. 從最後面往前，一句一句拿掉，直到放得下。
       有網址、有 hashtag 的句子和問句不拿；整則的第一句也留著。
    2. 還是放不下，把第一句截短。
    3. 再不行，整則從尾端截。
    """
    text = text.strip()
    if x_weighted_length(text) <= limit:
        return text

    lines = [(line, _split_sentences(line)) for line in text.split("\n")]
    first = next(
        ((i, 0) for i, (_, sentences) in enumerate(lines) if sentences), None
    )

    # 1. 從後面往前拿掉句子
    for i in reversed(range(len(lines))):
        sentences = lines[i][1]
        for j in reversed(range(len(sentences))):
            if (i, j) == first or _must_keep(sentences[j]):
                continue
            sentences[j] = ""
            if x_weighted_length(_render(lines)) <= limit:
                return _render(lines)

    # 2. 截短第一句
    if first is not None:
        i, j = first
        headline = lines[i][1][j]
        if not _must_keep(headline):
            over = x_weighted_length(_render(lines)) - limit
            shortened = _cut_to(headline.rstrip(), x_weighted_length(headline) - over)
            if x_weighted_length(shortened) >= _MIN_HEADLINE_LENGTH:
                lines[i][1][j] = shortened
                if x_weighted_length(_render(lines)) <= limit:
                    return _render(lines)

    # 3. 最後手段
    return _cut_to(_render(lines), limit)
