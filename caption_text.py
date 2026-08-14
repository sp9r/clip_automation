"""字幕のsource/display差分を一箇所で定義する共通ユーティリティ。"""

from __future__ import annotations

import re
from typing import Iterable


DISPLAY_PUNCTUATION_PATTERN = re.compile(r"[、。！？!?…・〜～]+")
TEXT_STATUSES = frozenset({"as_transcribed", "display_normalized", "manually_corrected"})


def normalize_caption_display_text(text: object) -> str:
    """現在の字幕表示仕様どおり、表示から対象句読点だけを除去する。"""
    return DISPLAY_PUNCTUATION_PATTERN.sub("", str(text))


def classify_caption_text_status(source_text: object, display_text: object) -> str:
    source = str(source_text)
    display = str(display_text)
    if display == source:
        return "as_transcribed"
    if display == normalize_caption_display_text(source):
        return "display_normalized"
    return "manually_corrected"


def align_caption_word_ownership(captions: list[dict], words: list[dict]) -> list[dict]:
    """字幕表示文字列を、単語途中で切らずに連続word範囲へ対応付ける。

    句読点だけのsource wordは直前のcaptionへ含める。先頭にある場合だけ
    次のcaptionへ含める。この規則により、editorへ空文字wordを出さず、
    source ownershipは失わない。
    """
    if not captions:
        raise ValueError("字幕が空です。")
    if not words:
        raise ValueError("字幕に使用できる発話語がありません。")

    result: list[dict] = []
    cursor = 0
    for caption_index, caption in enumerate(captions, 1):
        display_text = str(caption.get("text", ""))
        if not display_text:
            raise ValueError(f"字幕{caption_index}の本文が空です。")

        start_id = cursor
        # 前captionが存在しない場合の先頭句読点だけを次のcaptionへ持たせる。
        while cursor < len(words) and not normalize_caption_display_text(_word_text(words[cursor])):
            cursor += 1

        assembled = ""
        while cursor < len(words):
            token = normalize_caption_display_text(_word_text(words[cursor]))
            if not token:
                # 直前の表示語に続く句読点は直前captionへ帰属させる。
                cursor += 1
                continue
            candidate = assembled + token
            if not display_text.startswith(candidate):
                if assembled == display_text or display_text.startswith(assembled):
                    raise ValueError(
                        f"caption_boundary_inside_word: 字幕{caption_index}の境界がword途中です。"
                    )
                raise ValueError(
                    f"caption_word_ownership_mismatch: 字幕{caption_index}をword列へ対応付けできません。"
                )
            assembled = candidate
            cursor += 1
            if assembled == display_text:
                # 表示されない句読点wordは、直前の表示captionへ含める。
                while cursor < len(words) and not normalize_caption_display_text(_word_text(words[cursor])):
                    cursor += 1
                break

        if assembled != display_text:
            raise ValueError(
                f"caption_word_ownership_mismatch: 字幕{caption_index}をword列へ対応付けできません。"
            )
        end_id = cursor - 1
        if end_id < start_id:
            raise ValueError(f"字幕{caption_index}にsource wordがありません。")
        source_text = "".join(_word_text(word) for word in words[start_id : end_id + 1])
        status = classify_caption_text_status(source_text, display_text)
        result.append(
            {
                **caption,
                "start_word_id": start_id,
                "end_word_id": end_id,
                "source_text": source_text,
                "text_status": status,
            }
        )

    if cursor != len(words):
        # 残った句読点だけのwordは最後のcaptionへ含める。
        if result and all(
            not normalize_caption_display_text(_word_text(word)) for word in words[cursor:]
        ):
            result[-1]["end_word_id"] = len(words) - 1
            result[-1]["source_text"] = "".join(
                _word_text(word)
                for word in words[result[-1]["start_word_id"] :]
            )
            result[-1]["text_status"] = classify_caption_text_status(
                result[-1]["source_text"], result[-1]["text"]
            )
        else:
            raise ValueError("末尾のsource wordが字幕へ対応付けできません。")
    return result


def _word_text(word: dict) -> str:
    return str(word.get("word", word.get("text", "")))
