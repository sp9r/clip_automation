import math


PARTICLES = {"は", "が", "を", "に", "で", "と", "へ", "の", "も", "や", "から", "まで", "より"}
AUXILIARY_LEADS = {"いる", "ある", "ない", "ます", "です", "たい", "れる", "られる", "ください"}
SENTENCE_ENDINGS = ("。", "！", "？", "!", "?")


def assign_word_ids(words):
    return [{**word, "word_id": index} for index, word in enumerate(words)]


def _boundary_score(words, end_index):
    text = str(words[end_index].get("word", ""))
    next_text = str(words[end_index + 1].get("word", "")) if end_index + 1 < len(words) else ""
    pause = 0.0
    if end_index + 1 < len(words):
        pause = max(0.0, float(words[end_index + 1]["start"]) - float(words[end_index]["end"]))
    score = min(pause, 1.2) * 5.0
    if text.endswith(SENTENCE_ENDINGS):
        score += 5.0
    if text in PARTICLES:
        score -= 9.0
    if next_text in AUXILIARY_LEADS or text.endswith(("して", "って", "なく", "られ")):
        score -= 8.0
    return score


def optimize_boundaries(words, *, max_chars=22, max_duration=5.0, min_duration=0.35, target_chars=13):
    if not words:
        return []
    words = assign_word_ids(words)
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
            length_cost = abs(chars - min(target_chars, max_chars)) * 0.35
            cost = best[start] + length_cost - _boundary_score(words, end)
            if end == count - 1:
                cost -= 20.0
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
