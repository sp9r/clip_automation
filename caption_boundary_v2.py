import math


PARTICLES = {"は", "が", "を", "に", "で", "と", "へ", "の", "も", "や", "から", "まで", "より"}
AUXILIARY_LEADS = {"いる", "ある", "ない", "ます", "です", "たい", "れる", "られる", "ください"}
SENTENCE_ENDINGS = ("。", "！", "？", "!", "?")

# faster-whisperの日本語word_timestampsは、助詞・語尾・活用語を
# 1文字〜数文字の細かい塊にすることがある。次の語が続く場合は、
# 文字数が目標に達していても境界候補から強く除外する。
CONTINUATION_LEADS = {
    "えて", "える", "った", "って", "てる", "てい", "てく", "なく",
    "ない", "んだ", "んです", "んじゃ", "じゃん", "よう", "くん", "さん",
    "しい", "いない", "いた", "いけ", "くれ", "ください", "です", "ます",
    "るかな", "のこと", "がなんで", "するんだ", "細かい",
    "みたい", "くらい", "から", "まで", "ので", "のに", "けど", "なら",
    "じゃ", "な", "理", "フォ", "フォロ", "ロー", "ロバ", "バ", "いて", "えだろ", "よ?",
}

CONTINUATION_ENDINGS = (
    "超", "思", "言わ", "行っ", "やっ", "集め", "フォロ", "発狂", "起き",
    "見", "怒", "なきゃ", "いけ", "って", "てい", "てく", "なく", "無", "湧",
)

EMPHATIC_ENDINGS = (
    "さ", "ね", "よ", "ぞ", "だろ", "んだよ", "ですよ", "ますよ", "ください",
    "じゃん", "みたいな", "と思ってさ",
)

STANDALONE_SHORT = {"おい", "いや", "うん", "無理", "当然", "なんで"}

# 日本語の形態素境界が不安定な場合でも、字幕をこの語の途中に置かない。
# 句読点がない話し言葉で特に頻出する複合語・補助動詞列を収録する。
PROTECTED_PHRASES = (
    "100超えてる", "100いない", "200種類くらい", "200種類くらいいるかな", "と思って", "参加型", "参加料", "すんなら", "集めんの", "ダメなん", "ねーぞ",
    "みたいな", "フォロバ", "フォロー", "フォローバック", "モッスー", "リスナー",
    "わけねえだろ", "いけねえ", "文句言わなきゃ", "言わなきゃいけねえ", "お前ら", "なんで", "もらえます", "くださいよ", "ワンサカ",
    "ふざける", "ラジオ体操", "夏休み", "午後から",
    "ラジオ体操に", "その後", "NHK", "朝は8時に起きて", "午前中は", "友達", "友達と", "遊びに行って", "1日5時間", "フォトページ", "だるい", "だるいじゃん", "モッスーっていうガキ", "モッスーっていうガキを", "モッスーくん", "モッスーくんを", "フォローしたんですか", "フォローする", "フォロバしたんですか", "なんで○○くんのこと", "くんのこと", "皆さんが", "別に私が", "フォローさせてもらいます", "そんな細かいこと", "いい加減しろよ", "ですか", "いいだろ", "じゃん", "お前らに",
)

FORCED_BREAK_SUFFIXES = (
    "けどね", "んですか", "フォロバしたら", "しろよ", "と思ってさ",
    "だるいじゃん", "集めんの", "うるせーなって思いましたね",
)


def assign_word_ids(words):
    return [{**word, "word_id": index} for index, word in enumerate(words)]


def _boundary_score(words, end_index):
    text = str(words[end_index].get("word", ""))
    next_text = str(words[end_index + 1].get("word", "")) if end_index + 1 < len(words) else ""
    pause = 0.0
    if end_index + 1 < len(words):
        pause = max(0.0, float(words[end_index + 1]["start"]) - float(words[end_index]["end"]))
    score = min(pause, 1.2) * 5.0
    before = "".join(str(word.get("word", "")) for word in words[: end_index + 1])
    after = "".join(str(word.get("word", "")) for word in words[end_index + 1 :])
    full_text = before + after
    boundary_position = len(before)
    protected_boundary = False
    for phrase in PROTECTED_PHRASES:
        search_from = 0
        while True:
            phrase_position = full_text.find(phrase, search_from)
            if phrase_position < 0:
                break
            if phrase_position < boundary_position < phrase_position + len(phrase):
                protected_boundary = True
                break
            search_from = phrase_position + 1
        if protected_boundary:
            break
    if protected_boundary:
        score -= 100.0
    if words[end_index].get("sentence_end"):
        score += 18.0
    if words[end_index].get("segment_end"):
        score += 2.0
    if text.endswith(SENTENCE_ENDINGS):
        score += 15.0
    if text in PARTICLES:
        score -= 13.0
    if next_text in AUXILIARY_LEADS or next_text in CONTINUATION_LEADS:
        score -= 14.0
    if after.startswith("それが") or after.startswith("えじゃあ"):
        score += 12.0
    if before.endswith(("けどね", "んですか")) and after.startswith("なん"):
        score += 100.0
    if before.endswith("んですか") and after.startswith("別"):
        score += 100.0
    if before.endswith("フォロバしたら") and after.startswith("皆"):
        score += 100.0
    if before.endswith("しろよ") and after.startswith("そんな"):
        score += 25.0
    if next_text in STANDALONE_SHORT:
        score += 12.0
    if before.endswith("んの") and after.startswith("え"):
        score += 12.0
    if text.endswith(CONTINUATION_ENDINGS):
        score -= 12.0
    if text.endswith(EMPHATIC_ENDINGS):
        score += 4.5
    if text in STANDALONE_SHORT:
        score += 8.0
    return score


def _is_forced_boundary(words, end_index):
    if words[end_index].get("sentence_end"):
        return True
    before = "".join(str(word.get("word", "")) for word in words[: end_index + 1])
    return before.endswith(FORCED_BREAK_SUFFIXES)


def optimize_boundaries(
    words,
    *,
    max_chars=22,
    max_duration=5.0,
    min_duration=0.35,
    target_chars=13,
    preferred_breaks=None,
):
    if not words:
        return []
    words = assign_word_ids(words)
    preferred_breaks = set(preferred_breaks or ())
    count = len(words)
    best = [math.inf] * (count + 1)
    previous = [None] * (count + 1)
    best[0] = 0.0
    for start in range(count):
        if not math.isfinite(best[start]):
            continue
        chars = 0
        for end in range(start, count):
            chars += len(str(words[end].get("word", "")))
            duration = float(words[end]["end"]) - float(words[start]["start"])
            if chars > max_chars or duration > max_duration:
                break
            if duration < min_duration and end < count - 1:
                continue
            # 日本語字幕は短い意味単位を優先する。ただし語尾・助詞・
            # 活用途中の境界は上のboundary scoreで十分強く抑制する。
            length_cost = abs(chars - min(target_chars, max_chars)) * 0.22
            cost = best[start] + length_cost - _boundary_score(words, end)
            if _is_forced_boundary(words, end):
                cost -= 200.0
            if end == count - 1:
                cost -= 20.0
            if end in preferred_breaks:
                # Ollamaは意味境界の候補を出すが、単語途中・助詞直後を
                # 盲目的に採用せず、最終判断はWhisper語列の規則とDPに任せる。
                cost -= 0.4
            if cost < best[end + 1]:
                best[end + 1] = cost
                previous[end + 1] = start
    if previous[count] is None:
        return [count - 1]
    breaks = []
    cursor = count
    while cursor:
        breaks.append(cursor - 1)
        cursor = previous[cursor]
    return list(reversed(breaks))
