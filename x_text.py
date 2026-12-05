"""X (Twitter) 貼文的長度計算、組裝與截短。只用標準函式庫。

X 不是用字元數算長度。依 twitter-text 的規則（設定檔 v3），上限是 280，其中：
- 網址不論多長，一律算 23
- 拉丁字母、數字、半形標點、換行算 1
- 其他字元（中文、全形標點、emoji）算 2

「哪一段算網址」也照 twitter-text：沒有 http 開頭的 example.com、t.co/abc 也是網址，
頂級網域不存在的不算，網址結尾的 * ) 。 這類符號不屬於網址。
extract_urls() 是 twitter-text 3.1.0 的 extractUrlsWithIndices（JavaScript 版）移植過來的，
由 test_x_conformance.py 用官方的 conformance 測試資料驗證。
twitter-text 的著作權屬於 Twitter, Inc.，以 Apache License 2.0 授權
（https://github.com/twitter/twitter-text ；授權全文見 conformance/LICENSE）。

跟官方不同的地方只有 emoji：官方把一個組合型 emoji（膚色、家庭、國旗、按鍵）算 2，
這裡每個碼位各算一次，所以只會多算、不會少算。
"""
import re
import unicodedata

from x_tlds import COUNTRY_TLDS, GENERIC_TLDS

X_MAX_LENGTH = 280
X_URL_LENGTH = 23

# 算 1 的字元範圍，其餘算 2（twitter-text config/v3.json）
_LIGHT_RANGES = (
    (0x0000, 0x10FF),
    (0x2000, 0x200D),
    (0x2010, 0x201F),
    (0x2032, 0x2037),
)
# 落在上面範圍裡、但單獨出現也可能被當成 emoji（算 2）的字元
_LIGHT_RANGE_EMOJI = (0x00A9, 0x00AE)


# ───────────── 網址：移植自 twitter-text js/src/regexp/*.js ─────────────

_INVALID_CHARS_GROUP = r"￾﻿￿"
_DIRECTIONAL_MARKERS_GROUP = r"‪-‮؜‎‏⁦⁧⁨⁩"
_PUNCT = r"\!'#%&'\(\)*\+,\\\-\.\/:;<=>\?@\[\]\^_{|}~\$"
_SPACES_GROUP = r"\x09-\x0D\x20\x85\xA0 ᠎ -     　"
_LATIN_ACCENT_CHARS = (
    r"\xC0-\xD6\xD8-\xF6\xF8-\xFFĀ-ɏɓɔɖɗəɛ"
    r"ɣɨɯɲʉʋʻ̀-ͯḀ-ỿ"
)
_CYRILLIC = r"Ѐ-ӿ"

_VALID_DOMAIN_CHARS = (
    "[^" + _PUNCT + _SPACES_GROUP + _INVALID_CHARS_GROUP + _DIRECTIONAL_MARKERS_GROUP + "]"
)
_VALID_SUBDOMAIN = (
    "(?:(?:" + _VALID_DOMAIN_CHARS + "(?:[_-]|" + _VALID_DOMAIN_CHARS + ")*)?"
    + _VALID_DOMAIN_CHARS + r"\.)"
)
_VALID_DOMAIN_NAME = (
    "(?:(?:" + _VALID_DOMAIN_CHARS + "(?:-|" + _VALID_DOMAIN_CHARS + ")*)?"
    + _VALID_DOMAIN_CHARS + r"\.)"
)
_TLD_BOUNDARY = r"(?=[^0-9a-zA-Z@+-]|\Z)"
_VALID_GTLD = "(?:(?:" + "|".join(map(re.escape, GENERIC_TLDS)) + ")" + _TLD_BOUNDARY + ")"
_VALID_CCTLD = "(?:(?:" + "|".join(map(re.escape, COUNTRY_TLDS)) + ")" + _TLD_BOUNDARY + ")"
_VALID_PUNYCODE = r"(?:xn--[\-0-9a-z]+)"
_VALID_TLD = "(?:" + _VALID_GTLD + "|" + _VALID_CCTLD + "|" + _VALID_PUNYCODE + ")"
_VALID_DOMAIN = "(?:" + _VALID_SUBDOMAIN + "*" + _VALID_DOMAIN_NAME + _VALID_TLD + ")"
_VALID_ASCII_DOMAIN = r"(?:(?:[\-a-z0-9" + _LATIN_ACCENT_CHARS + r"]+)\.)+" + _VALID_TLD

_VALID_URL_PRECEDING_CHARS = (
    "(?:[^A-Za-z0-9@＠$#＃" + _INVALID_CHARS_GROUP + "]|["
    + _DIRECTIONAL_MARKERS_GROUP + "]|^)"
)
_GENERAL_PATH_CHARS = (
    "[a-z" + _CYRILLIC + r"0-9!\*';:=\+,\.\$\/%#\[\]\-–_~@\|&" + _LATIN_ACCENT_CHARS + "]"
)
_BALANCED_PARENS = (
    r"\((?:" + _GENERAL_PATH_CHARS + "+|(?:" + _GENERAL_PATH_CHARS + r"*\("
    + _GENERAL_PATH_CHARS + r"+\)" + _GENERAL_PATH_CHARS + r"*))\)"
)
# 原始碼就是把這個含「|」的片段直接接進 _VALID_URL_PATH，這裡照做，不另外加括號
_PATH_ENDING_CHARS = (
    r"[\+\-a-z" + _CYRILLIC + r"0-9=_#\/" + _LATIN_ACCENT_CHARS + "]|(?:" + _BALANCED_PARENS + ")"
)
_VALID_URL_PATH = (
    "(?:(?:" + _GENERAL_PATH_CHARS + "*(?:" + _BALANCED_PARENS + _GENERAL_PATH_CHARS + "*)*"
    + _PATH_ENDING_CHARS + ")|(?:@" + _GENERAL_PATH_CHARS + "+/))"
)
_QUERY_CHARS = r"[a-z0-9!?\*'@\(\);:&=\+\$\/%#\[\]\-_\.,~|]"
_QUERY_ENDING_CHARS = r"[a-z0-9\-_&=#\/]"

_EXTRACT_URL_RE = re.compile(
    "("                                           # 1 整段
    "(" + _VALID_URL_PRECEDING_CHARS + ")"        # 2 前一個字元
    "("                                           # 3 網址
    r"(https?:\/\/)?"                             # 4 協定（可省略）
    "(" + _VALID_DOMAIN + ")"                     # 5 網域
    "(?::([0-9]+))?"                              # 6 埠號
    r"(\/" + _VALID_URL_PATH + "*)?"              # 7 路徑
    r"(\?" + _QUERY_CHARS + "*" + _QUERY_ENDING_CHARS + ")?"  # 8 查詢字串
    ")"
    ")",
    re.IGNORECASE,
)
_ASCII_DOMAIN_RE = re.compile(_VALID_ASCII_DOMAIN, re.IGNORECASE)
_TCO_URL_RE = re.compile(
    r"^https?:\/\/t\.co\/([a-z0-9]+)(?:\?" + _QUERY_CHARS + "*" + _QUERY_ENDING_CHARS + ")?",
    re.IGNORECASE,
)

_DEFAULT_PROTOCOL = "https://"
_MAX_URL_LENGTH = 4096
_MAX_TCO_SLUG_LENGTH = 40
_MAX_DOMAIN_LABEL_LENGTH = 63


def _utf16_length(text):
    return len(text.encode("utf-16-le", "surrogatepass")) // 2


def _has_valid_labels(domain):
    """網域的每一段轉成 punycode 後要在 1–63 個字元之間（idna.js）。"""
    if domain[:4] == "xn--" and not _ASCII_DOMAIN_RE.search(domain):
        return False
    for label in domain.split("."):
        if label.isascii():
            length = len(label)
        else:
            try:
                length = len("xn--") + len(label.encode("punycode"))
            except UnicodeError:
                return False
        if length < 1 or length > _MAX_DOMAIN_LABEL_LENGTH:
            return False
    return True


def extract_urls(text):
    """找出 X 會當成網址的片段，回傳 [(網址, 起點, 終點), ...]，位置是字元索引。"""
    if not text or "." not in text:
        return []
    urls = []
    for match in _EXTRACT_URL_RE.finditer(text):
        before, url, protocol, domain, path = match.group(2, 3, 4, 5, 7)
        end = match.end()
        start = end - len(url)
        length = _utf16_length(protocol or _DEFAULT_PROTOCOL) + _utf16_length(url)
        if not _has_valid_labels(domain) or length > _MAX_URL_LENGTH:
            continue
        if not protocol:
            if before and before in "-_./":
                continue
            last = None
            ascii_end = 0
            for ascii_match in _ASCII_DOMAIN_RE.finditer(domain):
                ascii_domain = ascii_match.group(0)
                ascii_start = domain.find(ascii_domain, ascii_end)
                ascii_end = ascii_start + len(ascii_domain)
                last = [ascii_domain, start + ascii_start, start + ascii_end]
                urls.append(last)
            if last is None:
                continue
            if path:
                last[0] = url.replace(domain, last[0], 1)
                last[2] = end
        else:
            tco = _TCO_URL_RE.match(url)
            if tco:
                if len(tco.group(1)) > _MAX_TCO_SLUG_LENGTH:
                    continue
                url = tco.group(0)
                end = start + len(url)
            urls.append([url, start, end])
    return [tuple(item) for item in urls]


# ───────────── 長度 ─────────────

def _char_weight(ch):
    code = ord(ch)
    if code in _LIGHT_RANGE_EMOJI:
        return 2
    for low, high in _LIGHT_RANGES:
        if low <= code <= high:
            return 1
    return 2


def x_weighted_length(text):
    """照 X 的規則算貼文長度（parseTweet.js 的 weightedLength）。"""
    text = unicodedata.normalize("NFC", text)
    url_end_at = {start: end for _, start, end in extract_urls(text)}
    total = 0
    index = 0
    while index < len(text):
        end = url_end_at.get(index)
        if end is not None:
            total += X_URL_LENGTH
            index = end
        else:
            total += _char_weight(text[index])
            index += 1
    return total


# ───────────── 句子 ─────────────

_HASHTAG_RE = re.compile(r"#[^\s#]+")
_QUESTION_RE = re.compile(r"[？?]\W*$")
_HAS_WORD_RE = re.compile(r"\w")
_SENTENCE_END = "。！？!?"
_ELLIPSIS = "…"
_MIN_HEADLINE_LENGTH = 20  # 第一句截到比這個還短就不值得留


def _split_sentences(line):
    """把一行切成句子。句尾是 。！？!?，網址裡的符號不算。"""
    spans = [(start, end) for _, start, end in extract_urls(line)]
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


def _kind(sentence):
    if extract_urls(sentence):
        return "url"
    if _HASHTAG_RE.search(sentence):
        return "hashtag"
    if _QUESTION_RE.search(sentence):
        return "question"
    return "body"


def _parse(text):
    return [[line, _split_sentences(line)] for line in text.split("\n")]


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


def _positions_from_end(lines):
    return [
        (i, j)
        for i in reversed(range(len(lines)))
        for j in reversed(range(len(lines[i][1])))
    ]


def _first_position(lines):
    return next(((i, 0) for i, (_, sentences) in enumerate(lines) if sentences), None)


def _cut_to(text, budget):
    """從尾端截掉字元直到長度不超過 budget，結尾補刪節號。不會截在網址中間。"""
    if x_weighted_length(text) <= budget:
        return text
    room = budget - x_weighted_length(_ELLIPSIS)
    if room <= 0:
        return ""
    spans = [(start, end) for _, start, end in extract_urls(text)]
    end = len(text)
    while end > 0 and x_weighted_length(text[:end]) > room:
        end -= 1
        for start, stop in spans:
            if start < end < stop:
                end = start
    kept = text[:end].rstrip()
    return kept + _ELLIPSIS if kept else ""


def _shrink_around_urls(sentence, over):
    """把一句話裡網址以外的文字截短 over 這麼多（先截網址後面的，再截前面的），網址不動。"""
    pieces = []  # [是不是網址, 文字]
    position = 0
    for url, start, end in extract_urls(sentence):
        pieces.append([False, sentence[position:start]])
        pieces.append([True, url])
        position = end
    pieces.append([False, sentence[position:]])

    for piece in reversed(pieces):
        if over <= 0:
            break
        is_url, text = piece
        if is_url or not text.strip():
            continue
        length = x_weighted_length(text)
        shortened = _cut_to(text.rstrip(), length - over) if length > over else ""
        if shortened and text != text.rstrip():
            shortened += " "  # 保留跟後面網址之間的空白
        over -= length - x_weighted_length(shortened)
        piece[1] = shortened
    return "".join(text for _, text in pieces)


def _fit_body(body, budget):
    """把正文縮到 budget 以內：從後面往前一句一句拿掉，只剩第一句還太長才截字。

    放不下任何像樣的內容時回傳空字串。
    """
    body = body.strip()
    if budget <= 0:
        return ""
    if x_weighted_length(body) <= budget:
        return body
    lines = _parse(body)
    first = _first_position(lines)
    for i, j in _positions_from_end(lines):
        if (i, j) == first:
            continue
        lines[i][1][j] = ""
        if x_weighted_length(_render(lines)) <= budget:
            return _render(lines)
    headline = _cut_to(_render(lines), budget)
    return headline if x_weighted_length(headline) >= _MIN_HEADLINE_LENGTH else ""


# ───────────── 組裝與截短 ─────────────

def split_generated_text(text, question="", drop=(), max_hashtags=3):
    """把 AI 回傳的文字拆成 (正文, hashtag 清單)。

    prompt 要求 AI 只寫正文和 hashtag，但不保證它照做，所以這裡把不該留在正文的清掉：
    有網址的整句、hashtag、跟程式要加的問句重複的句子，以及 drop 指定的句子。
    """
    def same(a, b):
        return "".join(a.split()) == "".join(b.split())

    hashtags = []
    kept = []
    for line in text.strip().split("\n"):
        sentences = []
        for sentence in _split_sentences(line):
            urls = extract_urls(sentence)
            without_urls = sentence
            for _, start, end in reversed(urls):
                without_urls = without_urls[:start] + " " + without_urls[end:]
            for tag in _HASHTAG_RE.findall(without_urls):
                if tag not in hashtags:
                    hashtags.append(tag)
            if urls:
                continue
            sentence = _HASHTAG_RE.sub("", sentence)
            if not _HAS_WORD_RE.search(sentence):
                continue
            if question and same(sentence, question):
                continue
            if any(same(sentence, item) for item in drop):
                continue
            sentences.append(sentence)
        kept.append([line, sentences])
    return _render(kept), hashtags[:max_hashtags]


def compose_post(body, question="", hashtags=(), promo="", closing="", limit=X_MAX_LENGTH):
    """組出一則貼文：正文 → 問句 → hashtag → 推廣連結 → 結尾句。

    問句、hashtag、推廣連結先保留字數，超過上限時只縮短正文；
    結尾句放得下才加。promo 裡的網址一定會留在結果裡。
    """
    fixed = [part for part in (question.strip(), " ".join(hashtags), promo.strip()) if part]

    def build(*parts):
        return "\n\n".join(part for part in parts if part)

    body = body.strip()
    text = build(body, *fixed)
    if x_weighted_length(text) > limit:
        separator = x_weighted_length("\n\n") if fixed else 0
        budget = limit - x_weighted_length(build(*fixed)) - separator
        text = build(_fit_body(body, budget), *fixed)
        if x_weighted_length(text) > limit:
            # 固定的部分自己就超過上限（例如推廣語句太長）
            return fit_to_x_limit(text, limit)
        return text
    with_closing = build(text, closing.strip())
    if x_weighted_length(with_closing) <= limit:
        return with_closing
    return text


def fit_to_x_limit(text, limit=X_MAX_LENGTH):
    """超過 X 的長度上限時把一則現成的貼文縮短；沒超過就原樣回傳。

    網址不會被拿掉。依序做到放得下為止：
    1. 正文從最後面往前一句一句拿掉（整則的第一句先留著）。
    2. 第一句截短，再不行就拿掉。
    3. 拿掉問句。
    4. hashtag 從最後一個開始拿掉。
    5. 有網址的句子，截短網址以外的文字。
    6. 只留網址，一行一個。
    """
    text = text.strip()
    if x_weighted_length(text) <= limit:
        return text

    lines = _parse(text)
    positions = _positions_from_end(lines)
    first = _first_position(lines)

    def fits():
        return x_weighted_length(_render(lines)) <= limit

    def sentence_at(position):
        return lines[position[0]][1][position[1]]

    def replace(position, value):
        lines[position[0]][1][position[1]] = value

    # 1. 正文
    for position in positions:
        if position != first and _kind(sentence_at(position)) == "body":
            replace(position, "")
            if fits():
                return _render(lines)

    # 2. 第一句
    if first is not None and _kind(sentence_at(first)) == "body":
        headline = sentence_at(first)
        over = x_weighted_length(_render(lines)) - limit
        shortened = _cut_to(headline.rstrip(), x_weighted_length(headline) - over)
        if x_weighted_length(shortened) < _MIN_HEADLINE_LENGTH:
            shortened = ""
        replace(first, shortened)
        if fits():
            return _render(lines)

    # 3. 問句
    for position in positions:
        if _kind(sentence_at(position)) == "question":
            replace(position, "")
            if fits():
                return _render(lines)

    # 4. hashtag，從最後一個開始
    for position in positions:
        while _kind(sentence_at(position)) == "hashtag":
            sentence = sentence_at(position)
            last = list(_HASHTAG_RE.finditer(sentence))[-1]
            replace(position, (sentence[: last.start()].rstrip() + sentence[last.end():]))
            if fits():
                return _render(lines)

    # 5. 有網址的句子：截短網址以外的文字
    for position in positions:
        if extract_urls(sentence_at(position)):
            over = x_weighted_length(_render(lines)) - limit
            replace(position, _shrink_around_urls(sentence_at(position), over))
            if fits():
                return _render(lines)

    # 6. 只留網址
    kept = []
    for url, _, _ in extract_urls(_render(lines)):
        if x_weighted_length("\n".join(kept + [url])) <= limit:
            kept.append(url)
    return "\n".join(kept)
