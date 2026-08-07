import json
import math
import os
import re
import urllib.error
import urllib.request


TARGET_MIN_CHARS = 4
TARGET_MAX_CHARS = 16
HARD_MAX_CHARS = 22


HARD_MAX_DURATION_SECONDS = 5.0
PAUSE_THRESHOLD_SECONDS = 0.35
MAX_WORDS_PER_LLM_BATCH = 600


BREAK_CHARS = ("。", "！", "？", "!", "?")
SOFT_BREAK_SUFFIXES = (
    "、",
    "から",
    "けど",
    "ので",
    "のに",
    "なら",
    "まで",
    "でも",
    "って",
    "という",
    "とか",
    "たり",
)
TOPIC_SHIFT_PREFIXES = (
    "さて",
    "ところで",
    "そして",
    "しかし",
    "だが",
    "つまり",
    "では",
    "それでは",
    "はい",
    "えー",
    "あの",
    "まず",
    "次に",
    "最後に",
    "要するに",
    "ちなみに",
    "一方",
    "結果として",
)
ALIGNMENT_IGNORED_CHARACTERS = set("、。！？!? \t\r\n")

UNNATURAL_START_PREFIXES = (
    "と思",
    "っていう",
    "というの",
    "なんで",
    "ので",
    "か取り",
)


def format_srt_time(seconds: float) -> str:
    total_milliseconds = max(0, round(seconds * 1000))
    hours, remainder = divmod(total_milliseconds, 3_600_000)
    minutes, remainder = divmod(remainder, 60_000)
    seconds_int, milliseconds = divmod(remainder, 1000)
    return f"{hours:02d}:{minutes:02d}:{seconds_int:02d},{milliseconds:03d}"


def _flatten_words(segments: list[dict]) -> list[dict]:
    words = []
    for segment in segments:
        for word in segment.get("words", []):
            text = str(word.get("word", ""))
            if not text:
                continue
            words.append(
                {
                    "word": text,
                    "start": float(word["start"]),
                    "end": float(word["end"]),
                }
            )
    if not words:
        raise ValueError("字幕に使用できる発話語がありません。")
    return words


def _is_sentence_boundary(text: str) -> bool:
    return any(char in text for char in BREAK_CHARS)


def _is_soft_boundary(text: str) -> bool:
    return _is_sentence_boundary(text) or text.endswith(SOFT_BREAK_SUFFIXES)


def _validate_break_indices(
    breaks: list,
    words: list[dict],
    *,
    max_chars: int = HARD_MAX_CHARS,
) -> list[int]:
    if not isinstance(breaks, list) or not breaks:
        raise ValueError("区切り位置が空です。")
    if any(isinstance(index, bool) or not isinstance(index, int) for index in breaks):
        raise ValueError("区切り位置は整数の配列である必要があります。")
    if breaks != sorted(set(breaks)):
        raise ValueError("区切り位置は重複のない昇順である必要があります。")
    if breaks[0] < 0 or breaks[-1] != len(words) - 1:
        raise ValueError("最後の語句まで字幕区間に含める必要があります。")

    total_chars = len("".join(word["word"] for word in words))
    maximum_blocks = max(1, math.ceil(total_chars / TARGET_MIN_CHARS) + 2)
    if len(breaks) > maximum_blocks:
        raise ValueError(
            f"字幕が{len(breaks)}個に細分化されています。"
            f"{maximum_blocks}個以下にまとめてください。"
        )

    previous = -1
    for end_index in breaks:
        if end_index >= len(words):
            raise ValueError("区切り位置が語句数の範囲外です。")
        block = words[previous + 1 : end_index + 1]
        text_length = len("".join(word["word"] for word in block))
        duration = block[-1]["end"] - block[0]["start"]
        if len(block) > 1 and text_length > max_chars:
            raise ValueError(
                f"{previous + 1}〜{end_index}番の字幕が{max_chars}文字を超えています。"
            )
        if len(block) > 1 and duration > HARD_MAX_DURATION_SECONDS:
            raise ValueError(
                f"{previous + 1}〜{end_index}番の字幕が{HARD_MAX_DURATION_SECONDS}秒を超えています。"
            )
        previous = end_index
    return breaks


def _heuristic_break_indices(
    words: list[dict],
    *,
    max_chars: int = HARD_MAX_CHARS,
) -> list[int]:
    """ポーズ間隔や文節・話題転換を最優先した字幕分割。"""
    breaks = []
    start_index = 0

    while start_index < len(words):
        current_chars = 0
        soft_candidate = None
        end_index = start_index

        while end_index < len(words):
            word = words[end_index]
            word_text = word["word"]
            next_chars = current_chars + len(word_text)
            duration = word["end"] - words[start_index]["start"]

            # ポーズ（無音間隔）による話題・発話の切れ目検知
            has_pause_after = False
            if end_index < len(words) - 1:
                gap = words[end_index + 1]["start"] - word["end"]
                if gap >= PAUSE_THRESHOLD_SECONDS:
                    has_pause_after = True

            # 話題転換接続詞が次の単語に来る場合
            next_is_topic_shift = False
            if end_index < len(words) - 1:
                next_word_text = words[end_index + 1]["word"]
                if any(next_word_text.startswith(prefix) for prefix in TOPIC_SHIFT_PREFIXES):
                    next_is_topic_shift = True

            if end_index > start_index and (
                next_chars > min(TARGET_MAX_CHARS, max_chars)
                or duration > HARD_MAX_DURATION_SECONDS
            ):
                break

            current_chars = next_chars
            if _is_soft_boundary(word_text):
                soft_candidate = end_index

            # 強い区切り（文末句読点、ポーズ間隔、次が話題転換）
            if (
                _is_sentence_boundary(word_text)
                or has_pause_after
                or next_is_topic_shift
            ):
                end_index += 1
                break

            end_index += 1

        proposed_end = end_index - 1
        if proposed_end < start_index:
            proposed_end = start_index

        # 助詞直後で切れるのを防ぎ、Soft Boundary を優先
        if (
            soft_candidate is not None
            and soft_candidate >= start_index
            and proposed_end > soft_candidate
        ):
            remaining_chars = sum(
                len(w["word"])
                for w in words[soft_candidate + 1 : proposed_end + 1]
            )
            if remaining_chars >= 2:
                proposed_end = soft_candidate

        breaks.append(proposed_end)
        start_index = proposed_end + 1

    return _validate_break_indices(breaks, words, max_chars=max_chars)



def _make_llm_batches(words: list[dict]):
    start = 0
    while start < len(words):
        end = min(start + MAX_WORDS_PER_LLM_BATCH, len(words))
        if end < len(words):
            minimum_end = start + MAX_WORDS_PER_LLM_BATCH // 2
            for candidate in range(end - 1, minimum_end - 1, -1):
                if _is_sentence_boundary(words[candidate]["word"]):
                    end = candidate + 1
                    break
        yield start, end
        start = end


def _build_llm_prompt(
    words: list[dict],
    previous_error: str = "",
    *,
    max_chars: int = HARD_MAX_CHARS,
) -> str:
    source_text = "".join(word["word"] for word in words)
    target_length = max(TARGET_MIN_CHARS, min(16, max_chars - 4))
    target_blocks = max(1, math.ceil(len(source_text) / target_length))
    minimum_blocks = max(1, target_blocks - 2)
    maximum_blocks = target_blocks + 4
    retry_note = ""
    if previous_error:
        retry_note = f"\n前回の出力エラー: {previous_error}\nこの問題を修正してください。\n"

    return f"""
あなたは日本語YouTube切り抜き動画のプロ字幕編集者です。
以下の原文を、視聴者がストレスなく読める「自然な話し言葉のテンポ・文節・息継ぎ」で字幕分割してください。

【ユーザー指定の理想の切り分け手本パターン】:
・「俺もうさ」「〜かと思ってさ」「〜と思ったらさ」「〜だけどね」「〜みたいなね」「おいガキ」「いや」「うん」「あでも」などの終助詞・話し言葉の相槌・語尾・ポーズで美しく区切る。
・「無理」「多分」「当然」「うん」「ガキで」などの2〜4文字の短い感情表現・感動詞も、単独の1字幕としてテンポよく分割する。
・「なんで○○くんのこと」「フォローしたんですか」「フォロバしたんですか」のように、質問・ツッコミの呼応単位で分ける。

【最重要・必須ルール】:
1. 出力は {{"captions":["字幕1","字幕2",...]}} のJSON形式のみ。
2. captionsを順番に連結した文字列は、原文と1文字単位で完全一致させること（文字の変更・追加・削除は1文字たりとも禁止）。
3. 単語や形態素を途中で切ることは厳禁:
   - 「フォロバ」「フォロー」「モッスー」等の単語を途中で切らない（✕「フォロ」「バしたって」 → ○「フォロバしたって」）。
   - 数値＋述語（「100いない」等）を途中で切らない（✕「100い」「ないんだよ」 → ○「100いないんだよ」）。
   - 述語・補助動詞（「〜と思っている」「〜してねえんだよ」「〜やってくださいよ」）の途中で切らない（✕「〜いけ」「ねえんだよ」 → ○「〜いけねえんだよ」）。
4. 1字幕の長さは 6〜14 文字程度を基本とし、最大でも 20 文字以内（画面いっぱいに文字を詰め込まない）。
{retry_note}
原文(JSON文字列):
{json.dumps(source_text, ensure_ascii=False)}
""".strip()





def _ollama_generate(prompt: str, model: str, timeout: int) -> str:
    payload = {
        "model": model,
        "prompt": prompt,
        "stream": False,
        "format": "json",
        "options": {"temperature": 0.1},
    }
    request = urllib.request.Request(
        "http://localhost:11434/api/generate",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        envelope = json.loads(response.read().decode("utf-8"))
    return str(envelope.get("response", ""))


def _build_subtitles_from_caption_texts(
    words: list[dict], captions: list[str]
) -> list[dict]:
    timed_characters = []
    for word in words:
        text = word["word"]
        character_count = len(text)
        duration = max(0.0, word["end"] - word["start"])
        for index, character in enumerate(text):
            timed_characters.append(
                {
                    "character": character,
                    "start": word["start"] + duration * index / character_count,
                    "end": word["start"] + duration * (index + 1) / character_count,
                }
            )

    subtitles = []
    cursor = 0
    for caption in captions:
        caption_characters = timed_characters[cursor : cursor + len(caption)]
        if not caption_characters:
            raise ValueError("空の字幕が含まれています。")
        subtitles.append(
            {
                "start": caption_characters[0]["start"],
                "end": caption_characters[-1]["end"],
                "text": caption,
            }
        )
        cursor += len(caption)
    if cursor != len(timed_characters):
        raise ValueError("字幕が原文の全文字を消費していません。")
    return _clean_unnatural_subtitles(subtitles)


UNNATURAL_SPLIT_PREFIXES = (
    "と思", "っていう", "というの", "なんで", "ので", "か取り", "バした", "ないんだよ", "ねえんだよ", "行って", "てるか", "バ"
)

FORBIDDEN_SPLIT_PAIRS = [
    ("フォロ", "バ"),
    ("100い", "ない"),
    ("100", "い"),
    ("いけ", "ねえ"),
    ("いけ", "ない"),
    ("なきゃ", "いけ"),
    ("したっ", "て"),
    ("やって", "くだ"),
    ("スーパー", "チャット"),
]



def _force_merge_broken_phrases(subtitles: list[dict], max_chars: int = 24) -> list[dict]:
    """絶対に切ってはいけない単語・述語ペアが不自然に分断されていた場合、強制結合する。"""
    if not subtitles or len(subtitles) <= 1:
        return subtitles

    merged = []
    skip_next = False
    for i in range(len(subtitles)):
        if skip_next:
            skip_next = False
            continue

        curr = dict(subtitles[i])
        if i < len(subtitles) - 1:
            nxt = subtitles[i + 1]
            curr_text = curr["text"].strip()
            nxt_text = nxt["text"].strip()

            # 不自然切断ペアの判定
            is_broken = any(
                curr_text.endswith(p1) and nxt_text.startswith(p2)
                for p1, p2 in FORBIDDEN_SPLIT_PAIRS
            )

            if is_broken and (len(curr_text) + len(nxt_text)) <= max_chars:
                curr["text"] = curr_text + nxt_text
                curr["end"] = max(curr["end"], nxt["end"])
                skip_next = True

        merged.append(curr)

    return merged


def _clean_unnatural_subtitles(subtitles: list[dict], max_chars: int = 24) -> list[dict]:

    """不自然な単語分断や超短時間字幕を前後の文節へ自動結合するプロ仕様後処理。"""
    if not subtitles or len(subtitles) <= 1:
        return subtitles

    pass1 = _force_merge_broken_phrases(subtitles, max_chars=max_chars)
    cleaned = [dict(pass1[0])]
    for current in pass1[1:]:
        prev = cleaned[-1]
        duration = current["end"] - current["start"]
        text = current["text"].strip()
        combined_text = prev["text"] + text
        combined_len = len(combined_text)

        is_too_short = duration < 0.55 and len(text) <= 4
        starts_unnatural = any(text.startswith(prefix) for prefix in UNNATURAL_SPLIT_PREFIXES)
        ends_unnatural = any(prev["text"].endswith(suffix) for suffix in ("100い", "フォロ", "いけ", "100", "あ", "なきゃ"))

        if (is_too_short or starts_unnatural or ends_unnatural) and combined_len <= max_chars:
            prev["end"] = max(prev["end"], current["end"])
            prev["text"] = combined_text
        else:
            cleaned.append(dict(current))

    return _force_merge_broken_phrases(cleaned, max_chars=max_chars)





def _align_caption_texts(captions: list[str], source_text: str) -> list[str]:
    """Align LLM boundaries while preserving the exact Whisper source text."""
    significant_source = []
    source_positions = []
    for index, character in enumerate(source_text):
        if character not in ALIGNMENT_IGNORED_CHARACTERS:
            significant_source.append(character)
            source_positions.append(index)

    significant_captions = [
        "".join(
            character
            for character in caption
            if character not in ALIGNMENT_IGNORED_CHARACTERS
        )
        for caption in captions
    ]
    if any(not caption for caption in significant_captions):
        raise ValueError("句読点・空白だけの字幕が含まれています。")
    if "".join(significant_captions) != "".join(significant_source):
        raise ValueError("LLM字幕が原文の文字を追加・削除・変更しています。")

    aligned = []
    normalized_cursor = 0
    source_cursor = 0
    for normalized_caption in significant_captions:
        normalized_cursor += len(normalized_caption)
        source_end = source_positions[normalized_cursor - 1] + 1
        while (
            source_end < len(source_text)
            and source_text[source_end] in ALIGNMENT_IGNORED_CHARACTERS
        ):
            source_end += 1
        aligned.append(source_text[source_cursor:source_end])
        source_cursor = source_end

    if source_cursor != len(source_text):
        raise ValueError("LLM字幕の区切りを原文末尾まで対応付けできません。")
    return aligned


def _split_at_sentence_boundaries(captions: list[str]) -> list[str]:
    split_captions = []
    for caption in captions:
        buffer = ""
        for character in caption:
            buffer += character
            if character in BREAK_CHARS:
                split_captions.append(buffer)
                buffer = ""
        if buffer:
            split_captions.append(buffer)
    return split_captions


def _consolidate_caption_candidates(
    candidates: list[str],
    words: list[dict],
    *,
    max_chars: int = HARD_MAX_CHARS,
) -> list[str]:
    """Select a readable subset of LLM-proposed semantic boundaries."""
    candidates = _split_at_sentence_boundaries(candidates)
    candidate_subtitles = _build_subtitles_from_caption_texts(words, candidates)
    count = len(candidates)
    costs = [math.inf] * (count + 1)
    previous = [None] * (count + 1)
    costs[0] = 0.0

    for start in range(count):
        if math.isinf(costs[start]):
            continue
        text = ""
        for end in range(start + 1, count + 1):
            text += candidates[end - 1]
            duration = (
                candidate_subtitles[end - 1]["end"]
                - candidate_subtitles[start]["start"]
            )
            if len(text) > max_chars or duration > HARD_MAX_DURATION_SECONDS:
                break
            if any(character in text.strip()[:-1] for character in BREAK_CHARS):
                break

            stripped_text = text.strip()
            if (
                end < count
                and len(stripped_text) < TARGET_MIN_CHARS
                and not _is_sentence_boundary(stripped_text)
            ):
                continue
            if start > 0 and stripped_text.startswith(UNNATURAL_START_PREFIXES):
                continue

            target_length = max(TARGET_MIN_CHARS, min(20, max_chars - 2))
            length_cost = abs(len(text) - target_length)
            if len(text) < TARGET_MIN_CHARS:
                # 短い字幕へのペナルティを弱め、意味の区切りで切りやすくする
                length_cost += (TARGET_MIN_CHARS - len(text)) * 1.2
            duration_cost = abs(duration - 3.0) * 0.5
            boundary_bonus = 0.0
            if _is_sentence_boundary(stripped_text):
                boundary_bonus = -6.0
            elif _is_soft_boundary(stripped_text):
                boundary_bonus = -3.0
            cost = costs[start] + length_cost + duration_cost + boundary_bonus
            if cost < costs[end]:
                costs[end] = cost
                previous[end] = start

    if previous[count] is None:
        raise ValueError("LLMの意味境界から字幕制約を満たす組み合わせを作れません。")

    consolidated = []
    cursor = count
    while cursor > 0:
        start = previous[cursor]
        consolidated.append("".join(candidates[start:cursor]))
        cursor = start
    consolidated.reverse()
    return consolidated


def _validate_caption_texts(
    captions: list,
    words: list[dict],
    *,
    max_chars: int = HARD_MAX_CHARS,
) -> list[dict]:
    if not isinstance(captions, list) or not captions:
        raise ValueError("captionsが空です。")
    if any(not isinstance(caption, str) or not caption for caption in captions):
        raise ValueError("captionsには空でない文字列だけを入れてください。")

    source_text = "".join(word["word"] for word in words)
    captions = _align_caption_texts(captions, source_text)
    captions = _consolidate_caption_candidates(captions, words, max_chars=max_chars)

    target_length = max(TARGET_MIN_CHARS, min(20, max_chars - 2))
    maximum_blocks = max(1, math.ceil(len(source_text) / target_length) + 4)
    if len(captions) > maximum_blocks:
        raise ValueError(
            f"字幕が{len(captions)}個に細分化されています。"
            f"{maximum_blocks}個以下にまとめてください。"
        )

    subtitles = _build_subtitles_from_caption_texts(words, captions)
    for index, subtitle in enumerate(subtitles):
        text_length = len(subtitle["text"])
        duration = subtitle["end"] - subtitle["start"]
        stripped_text = subtitle["text"].strip()
        if text_length > max_chars:
            raise ValueError(f"字幕{index + 1}が{max_chars}文字を超えています。")
        if duration > HARD_MAX_DURATION_SECONDS:
            raise ValueError(
                f"字幕{index + 1}が{HARD_MAX_DURATION_SECONDS}秒を超えています。"
            )
        if (
            index != len(subtitles) - 1
            and text_length < TARGET_MIN_CHARS
            and not _is_sentence_boundary(subtitle["text"])
        ):
            raise ValueError(
                f"字幕{index + 1}が{text_length}文字しかなく、文末でもありません。"
            )
        if (
            index != len(subtitles) - 1
            and duration < 0.8
            and not _is_sentence_boundary(subtitle["text"])
        ):
            raise ValueError(f"字幕{index + 1}が{duration:.2f}秒しかありません。")
        if any(character in stripped_text[:-1] for character in BREAK_CHARS):
            raise ValueError(
                f"字幕{index + 1}が文末をまたいでいます。句点・感嘆符・疑問符で区切ってください。"
            )
        if index > 0 and stripped_text.startswith(UNNATURAL_START_PREFIXES):
            raise ValueError(
                f"字幕{index + 1}が接続表現「{stripped_text[:6]}」から始まっています。"
            )
    return subtitles


def _parse_llm_captions(
    response_text: str,
    words: list[dict],
    *,
    max_chars: int = HARD_MAX_CHARS,
) -> list[dict]:
    match = re.search(r"\{.*\}", response_text, re.DOTALL)
    if not match:
        raise ValueError("LLM応答にJSONがありません。")
    data = json.loads(match.group(0))
    return _validate_caption_texts(data.get("captions"), words, max_chars=max_chars)


def _request_llm_subtitles(
    words: list[dict],
    *,
    model: str,
    timeout: int,
    max_chars: int,
) -> list[dict]:
    previous_error = ""
    for attempt in range(2):
        prompt = _build_llm_prompt(words, previous_error, max_chars=max_chars)
        try:
            response_text = _ollama_generate(prompt, model, timeout)
            return _parse_llm_captions(response_text, words, max_chars=max_chars)
        except (json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
            previous_error = str(exc)
            if attempt == 1:
                raise
    raise RuntimeError("LLM字幕分割に失敗しました。")


def _llm_subtitles(
    words: list[dict],
    *,
    model: str,
    timeout: int,
    max_chars: int,
) -> tuple[list[dict], str]:
    all_subtitles = []
    used_fallback = False
    llm_failed = False

    for start, end in _make_llm_batches(words):
        batch = words[start:end]
        if llm_failed:
            local_breaks = _heuristic_break_indices(batch, max_chars=max_chars)
            batch_subtitles = _build_subtitles(batch, local_breaks)
            used_fallback = True
        else:
            try:
                batch_subtitles = _request_llm_subtitles(
                    batch,
                    model=model,
                    timeout=timeout,
                    max_chars=max_chars,
                )
            except (OSError, urllib.error.URLError, TimeoutError, ValueError) as exc:
                print(f"LLM字幕分割に失敗したためルール方式へ切り替えます: {exc}")
                local_breaks = _heuristic_break_indices(batch, max_chars=max_chars)
                batch_subtitles = _build_subtitles(batch, local_breaks)
                used_fallback = True
                llm_failed = True
        all_subtitles.extend(batch_subtitles)

    if "".join(subtitle["text"] for subtitle in all_subtitles) != "".join(
        word["word"] for word in words
    ):
        raise ValueError("字幕を連結した文字列が全体原文と一致しません。")
    return all_subtitles, "llm+fallback" if used_fallback else "llm"


def _build_subtitles(words: list[dict], breaks: list[int]) -> list[dict]:
    subtitles = []
    start_index = 0
    for end_index in breaks:
        block = words[start_index : end_index + 1]
        subtitles.append(
            {
                "start": block[0]["start"],
                "end": block[-1]["end"],
                "text": "".join(word["word"] for word in block),
            }
        )
        start_index = end_index + 1
    return subtitles


def generate_subtitles(
    clean_transcript_json: str,
    output_srt: str,
    *,
    use_llm: bool = True,
    model: str = "qwen2.5:14b",
    timeout: int = 120,
    max_chars: int = HARD_MAX_CHARS,
) -> dict:
    """Generate SRT captions with LLM-selected semantic boundaries."""
    max_chars = int(max_chars)
    if not 8 <= max_chars <= 80:
        raise ValueError("字幕の文字数上限は8〜80で指定してください。")
    with open(clean_transcript_json, "r", encoding="utf-8") as file:
        segments = json.load(file)

    words = _flatten_words(segments)
    if use_llm:
        subtitles, method = _llm_subtitles(
            words,
            model=model,
            timeout=timeout,
            max_chars=int(max_chars),
        )
    else:
        breaks = _heuristic_break_indices(words, max_chars=int(max_chars))
        subtitles = _build_subtitles(words, breaks)
        method = "heuristic"

    # 字幕から無駄な記号（句読点、感嘆符、疑問符、中黒、三点リーダー、波ダッシュなど）を取り除く
    for subtitle in subtitles:
        subtitle["text"] = re.sub(r"[、。！？!?…・〜～]+", "", subtitle["text"])

    os.makedirs(os.path.dirname(output_srt) or ".", exist_ok=True)
    with open(output_srt, "w", encoding="utf-8") as file:
        for index, subtitle in enumerate(subtitles, 1):
            file.write(f"{index}\n")
            file.write(
                f"{format_srt_time(subtitle['start'])} --> "
                f"{format_srt_time(subtitle['end'])}\n"
            )
            file.write(f"{subtitle['text']}\n\n")

    print(
        f"スマート字幕(SRT)生成完了: {len(subtitles)}ブロック "
        f"(区切り方式: {method})"
    )
    print(f" - 保存先: {output_srt}")
    return {"blocks": len(subtitles), "method": method, "captions": subtitles}


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="スマート字幕SRTを生成")
    parser.add_argument("clean_transcript_json")
    parser.add_argument("output_srt")
    parser.add_argument("--no-llm", action="store_true")
    parser.add_argument("--model", default="qwen2.5:14b")
    parser.add_argument("--max-chars", type=int, default=HARD_MAX_CHARS)
    args = parser.parse_args()
    generate_subtitles(
        args.clean_transcript_json,
        args.output_srt,
        use_llm=not args.no_llm,
        model=args.model,
        max_chars=args.max_chars,
    )
