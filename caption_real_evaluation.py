"""Real faster-whisper caption evaluation and human-review preparation.

This module deliberately keeps real utterance text outside tracked fixtures.  The
evaluation output is written below ``data/evaluations`` (ignored by git) and the
source run artifacts are opened read-only and verified by SHA-256 before/after.
"""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from contextlib import redirect_stdout
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import io
import json
from pathlib import Path
import tempfile
from typing import Any, Iterable

from caption import generate_subtitles
from caption_boundary_v2 import boundary_diagnostic
from caption_quality import evaluate_caption_quality


SCHEMA_VERSION = 1
RATINGS = {"good", "acceptable", "bad"}
REVIEW_STATUSES = {"pending", "reviewed"}
PREFERRED_SYSTEMS = {"heuristic", "llm", "tie", "neither"}
BOUNDARY_REASONS = {
    "particle",
    "auxiliary/predicate",
    "modifier",
    "compound word",
    "English/Japanese",
    "numeric/unit",
    "semantic chunk",
    "too long",
    "too short",
    "timing/pause",
    "transcription error",
    "other",
}


@dataclass(frozen=True)
class RunCandidate:
    path: Path
    transcript_sha256: str
    clean_sha256: str
    segment_count: int
    word_count: int
    missing_word_count: int
    segments: tuple[dict, ...]


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _payload_segments(payload: Any) -> list[dict]:
    if isinstance(payload, list):
        return [item for item in payload if isinstance(item, dict)]
    if isinstance(payload, dict) and isinstance(payload.get("segments"), list):
        return [item for item in payload["segments"] if isinstance(item, dict)]
    return []


def _normal_words(segment: dict) -> tuple[list[dict], int]:
    raw_words = segment.get("words")
    if not isinstance(raw_words, list):
        return [], 1
    words = []
    missing = 0
    for raw_word in raw_words:
        if not isinstance(raw_word, dict):
            missing += 1
            continue
        if not all(key in raw_word for key in ("word", "start", "end")):
            missing += 1
            continue
        try:
            start = float(raw_word["start"])
            end = float(raw_word["end"])
        except (TypeError, ValueError):
            missing += 1
            continue
        if not str(raw_word["word"]):
            missing += 1
            continue
        words.append({"word": str(raw_word["word"]), "start": start, "end": end})
    return words, missing


def load_segments(path: Path) -> tuple[list[dict], int]:
    """Load only transcript words; never writes to ``path``."""

    with path.open("r", encoding="utf-8") as file:
        payload = json.load(file)
    segments = []
    missing_words = 0
    for index, raw_segment in enumerate(_payload_segments(payload)):
        words, missing = _normal_words(raw_segment)
        missing_words += missing
        if not words:
            missing_words += 1
            continue
        segments.append({"segment_index": index, "words": words})
    return segments, missing_words


def discover_runs(runs_root: str | Path, *, min_words: int = 20) -> list[RunCandidate]:
    root = Path(runs_root)
    candidates = []
    if not root.exists():
        return candidates
    for run_path in sorted(path for path in root.iterdir() if path.is_dir()):
        transcript = run_path / "transcript.json"
        clean = run_path / "clean_transcript.json"
        if not transcript.exists() or not clean.exists():
            continue
        try:
            segments, missing_word_count = load_segments(clean)
            transcript_segments, _ = load_segments(transcript)
        except (OSError, UnicodeError, json.JSONDecodeError):
            continue
        word_count = sum(len(segment["words"]) for segment in segments)
        if word_count < min_words or not transcript_segments:
            continue
        candidates.append(
            RunCandidate(
                path=run_path,
                transcript_sha256=sha256_file(transcript),
                clean_sha256=sha256_file(clean),
                segment_count=len(segments),
                word_count=word_count,
                missing_word_count=missing_word_count,
                segments=tuple(segments),
            )
        )
    return candidates


def select_distinct_runs(candidates: Iterable[RunCandidate], run_count: int) -> list[RunCandidate]:
    """Select deterministic runs, ignoring duplicate source artifact pairs."""

    selected = []
    seen = set()
    for candidate in candidates:
        key = (candidate.transcript_sha256, candidate.clean_sha256)
        if key in seen:
            continue
        seen.add(key)
        selected.append(candidate)
        if len(selected) >= run_count:
            break
    return selected


def _utterance_categories(words: list[dict]) -> list[str]:
    text = "".join(word["word"] for word in words)
    duration = max(0.0, words[-1]["end"] - words[0]["start"])
    pauses = [
        max(0.0, words[index + 1]["start"] - words[index]["end"])
        for index in range(len(words) - 1)
    ]
    categories = []
    if len(text) <= 12:
        categories.append("short")
    if len(text) >= 29:
        categories.append("long")
    if duration / max(len(words), 1) < 0.18:
        categories.append("fast")
    if any(pause >= 0.35 for pause in pauses):
        categories.append("pause")
    if any(token in text for token in ("えっと", "あの", "えー", "まあ", "なんか")):
        categories.append("filler")
    if any(("A" <= char <= "Z") or ("a" <= char <= "z") for char in text):
        categories.append("english_mixed")
    if any(char.isnumeric() for char in text):
        categories.append("numeric")
    if any(mark in text for mark in ("、", "。", "？", "！", "?", "!")):
        categories.append("punctuation")
    if len(words) >= 5:
        categories.append("long_token_sequence")
    if not categories:
        categories.append("ordinary")
    return categories


def _stratified_samples(runs: list[RunCandidate], target_count: int) -> list[dict]:
    pool = []
    for run_index, run in enumerate(runs):
        for segment in run.segments:
            words = segment["words"]
            categories = _utterance_categories(words)
            stable_key = hashlib.sha256(
                f"{run.clean_sha256}:{segment['segment_index']}".encode("utf-8")
            ).hexdigest()
            pool.append(
                {
                    "run_index": run_index,
                    "segment_index": segment["segment_index"],
                    "words": words,
                    "categories": categories,
                    "stable_key": stable_key,
                }
            )
    by_category: dict[str, list[dict]] = defaultdict(list)
    for item in pool:
        for category in item["categories"]:
            by_category[category].append(item)
    for values in by_category.values():
        values.sort(key=lambda item: item["stable_key"])
    selected = []
    selected_keys = set()
    category_names = sorted(by_category)
    cursor = 0
    while len(selected) < min(target_count, len(pool)) and category_names:
        category = category_names[cursor % len(category_names)]
        cursor += 1
        values = by_category[category]
        while values and values[0]["stable_key"] in selected_keys:
            values.pop(0)
        if not values:
            category_names = [name for name in category_names if by_category[name]]
            continue
        item = values.pop(0)
        selected.append(item)
        selected_keys.add(item["stable_key"])
    if len(selected) < min(target_count, len(pool)):
        for item in sorted(pool, key=lambda value: value["stable_key"]):
            if item["stable_key"] not in selected_keys:
                selected.append(item)
                selected_keys.add(item["stable_key"])
            if len(selected) >= target_count:
                break
    return selected


def _caption_ranges(words: list[dict], captions: list[dict]) -> list[tuple[int, int]]:
    source_text = "".join(word["word"] for word in words)
    cumulative = []
    total = 0
    for word in words:
        total += len(word["word"])
        cumulative.append(total)
    cursor = 0
    ranges = []
    for caption in captions:
        text = str(caption.get("text", ""))
        if not source_text.startswith(text, cursor):
            return []
        end_cursor = cursor + len(text)
        start_word = next((index for index, end in enumerate(cumulative) if end > cursor), None)
        end_word = next((index for index, end in enumerate(cumulative) if end >= end_cursor), None)
        if start_word is None or end_word is None or cumulative[end_word] != end_cursor:
            return []
        ranges.append((start_word, end_word))
        cursor = end_cursor
    return ranges if cursor == len(source_text) else []


def _percentile(values: list[int | float], fraction: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(float(value) for value in values)
    position = (len(ordered) - 1) * fraction
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    weight = position - lower
    return ordered[lower] + (ordered[upper] - ordered[lower]) * weight


def _bucket_counts(values: list[float], buckets: list[tuple[str, float, float | None]]) -> dict[str, int]:
    counts = {name: 0 for name, _, _ in buckets}
    for value in values:
        for name, lower, upper in buckets:
            if value >= lower and (upper is None or value < upper):
                counts[name] += 1
                break
    return counts


def _length_buckets(lengths: list[int]) -> dict[str, int]:
    return _bucket_counts(
        [float(length) for length in lengths],
        [("8-12", 8, 13), ("13-16", 13, 17), ("17-20", 17, 21), ("21-24", 21, 25), ("25-28", 25, 29), ("29-32", 29, 33), ("over_32", 33, None)],
    )


def _duration_buckets(durations: list[float]) -> dict[str, int]:
    return _bucket_counts(
        durations,
        [("under_1s", 0, 1), ("1-2s", 1, 2), ("2-3s", 2, 3), ("3-4s", 3, 4), ("4-5s", 4, 5), ("over_5s", 5, None)],
    )


def _preanalyze(words: list[dict], captions: list[dict], max_chars: int, max_duration: float) -> tuple[dict, list[dict]]:
    ranges = _caption_ranges(words, captions)
    lengths = [len(str(caption.get("text", ""))) for caption in captions]
    durations = [max(0.0, float(caption["end"]) - float(caption["start"])) for caption in captions]
    boundaries = []
    generic_protected_count = 0
    forced_count = 0
    for caption_index, ((_, end_word), caption) in enumerate(zip(ranges[:-1], captions[:-1])):
        next_start, next_end = ranges[caption_index + 1]
        diagnostic = boundary_diagnostic(words, end_word)
        if diagnostic.get("generic_protected"):
            generic_protected_count += 1
        combined_text_length = len(str(caption.get("text", ""))) + len(str(captions[caption_index + 1].get("text", "")))
        combined_duration = float(captions[caption_index + 1]["end"]) - float(caption["start"])
        forced = combined_text_length > max_chars or combined_duration > max_duration
        if forced:
            forced_count += 1
        pause = max(0.0, words[next_start]["start"] - words[end_word]["end"])
        boundaries.append(
            {
                "boundary_index": end_word,
                "caption_index": caption_index,
                "pause_before": pause,
                "pause_after": pause,
                "diagnostic": diagnostic,
                "forced_due_to_constraint": forced,
            }
        )
    metrics = {
        "caption_count": len(captions),
        "word_count": len(words),
        "average_char_count": (sum(lengths) / len(lengths)) if lengths else 0.0,
        "median_char_count": _percentile(lengths, 0.5),
        "p75_char_count": _percentile(lengths, 0.75),
        "p90_char_count": _percentile(lengths, 0.90),
        "max_char_count": max(lengths) if lengths else 0,
        "average_duration_seconds": (sum(durations) / len(durations)) if durations else 0.0,
        "length_buckets": _length_buckets(lengths),
        "duration_buckets": _duration_buckets(durations),
        "generic_protected_boundary_count": generic_protected_count,
        "forced_constraint_boundary_count": forced_count,
        "max_chars_violation_count": sum(length > max_chars for length in lengths),
        "max_lines_application": "renderer_owned",
        "visual_max_lines_verified": False,
    }
    return metrics, boundaries


def _json_safe_words(words: list[dict]) -> list[dict]:
    return [{"word": word["word"], "start": word["start"], "end": word["end"]} for word in words]


def _sample_document(sample: dict, run: RunCandidate, sample_id: str, max_chars: int, max_lines: int) -> dict:
    words = sample["words"]
    generation_error = None
    captions = []
    with tempfile.TemporaryDirectory() as temp_dir:
        transcript_path = Path(temp_dir) / "clean_transcript.json"
        output_path = Path(temp_dir) / "captions.srt"
        transcript_path.write_text(
            json.dumps([{"words": words}], ensure_ascii=False), encoding="utf-8"
        )
        output = io.StringIO()
        try:
            with redirect_stdout(output):
                result = generate_subtitles(
                    str(transcript_path),
                    str(output_path),
                    use_llm=False,
                    max_chars=max_chars,
                    max_lines=max_lines,
                )
            captions = result["captions"]
        except (OSError, ValueError, TypeError, KeyError) as exc:
            generation_error = {"type": type(exc).__name__, "message": str(exc)}
    metrics, boundaries = _preanalyze(words, captions, max_chars, 5.0)
    quality = evaluate_caption_quality(
        words,
        captions,
        max_chars=max_chars,
        max_lines=max_lines,
    )
    metrics.update(
        {
            "generation_status": "generation_error" if generation_error else "ok",
            "generation_error": generation_error,
            "exact_source_fidelity": quality.exact_source_fidelity and generation_error is None,
            "order_preserved": quality.order_preserved,
            "timestamp_preserved": quality.timestamp_preserved and generation_error is None,
            "omitted_character_count": quality.omitted_character_count,
            "duplicated_character_count": quality.duplicated_character_count,
        }
    )
    return {
        "sample_id": sample_id,
        "source_ref": {
            "run_index": sample["run_index"],
            "segment_index": sample["segment_index"],
            "clean_sha256": run.clean_sha256,
        },
        "categories": sample["categories"],
        "source_words": _json_safe_words(words),
        "source_text": "".join(word["word"] for word in words),
        "step2": {
            "status": "generation_error" if generation_error else "ok",
            "captions": captions,
            "boundaries": boundaries,
        },
        "llm_assisted": {
            "available": False,
            "status": "not_run",
            "captions": [],
            "boundaries": [],
        },
        "metrics": metrics,
        "human_review": {
            "status": "pending",
            "rating": None,
            "segmentation_bad": False,
            "transcription_bad": False,
            "exclude_from_boundary_evaluation": False,
            "bad_boundaries": [],
            "preferred_boundaries": [],
            "reasons": [],
            "preferred_system": None,
            "notes": "",
        },
    }


def _aggregate(samples: list[dict]) -> dict:
    lengths = [length for sample in samples for length in [len(caption["text"]) for caption in sample["step2"]["captions"]]]
    durations = [
        max(0.0, float(caption["end"]) - float(caption["start"]))
        for sample in samples
        for caption in sample["step2"]["captions"]
    ]
    ratings = Counter(sample["human_review"]["rating"] for sample in samples if sample["human_review"]["rating"])
    return {
        "sample_count": len(samples),
        "caption_count": sum(len(sample["step2"]["captions"]) for sample in samples),
        "word_count": sum(len(sample["source_words"]) for sample in samples),
        "average_char_count": (sum(lengths) / len(lengths)) if lengths else 0.0,
        "median_char_count": _percentile(lengths, 0.5),
        "p75_char_count": _percentile(lengths, 0.75),
        "p90_char_count": _percentile(lengths, 0.90),
        "max_char_count": max(lengths) if lengths else 0,
        "length_buckets": _length_buckets(lengths),
        "duration_buckets": _duration_buckets(durations),
        "generic_protected_boundary_count": sum(sample["metrics"]["generic_protected_boundary_count"] for sample in samples),
        "forced_constraint_boundary_count": sum(sample["metrics"]["forced_constraint_boundary_count"] for sample in samples),
        "generation_error_count": sum(sample["metrics"].get("generation_status") == "generation_error" for sample in samples),
        "exact_source_fidelity_count": sum(sample["metrics"]["exact_source_fidelity"] for sample in samples),
        "timestamp_preserved_count": sum(sample["metrics"]["timestamp_preserved"] for sample in samples),
        "human_rated_count": sum(sample["human_review"]["status"] == "reviewed" for sample in samples),
        "pending_review_count": sum(sample["human_review"]["status"] == "pending" for sample in samples),
        "rating_counts": dict(ratings),
        "automatic_acceptance_count": ratings.get("good", 0) + ratings.get("acceptable", 0),
    }


def build_evaluation_document(
    runs_root: str | Path,
    *,
    run_count: int = 5,
    target_utterances: int = 100,
    max_chars: int = 32,
    max_lines: int = 2,
) -> dict:
    candidates = discover_runs(runs_root)
    runs = select_distinct_runs(candidates, run_count)
    if not runs:
        raise ValueError("評価対象のtranscript.json / clean_transcript.jsonがありません。")
    samples = _stratified_samples(runs, target_utterances)
    if not samples:
        raise ValueError("word timestampを持つ評価sampleがありません。")
    sample_documents = []
    for index, sample in enumerate(samples, start=1):
        run = runs[sample["run_index"]]
        sample_id = f"real_{index:04d}"
        sample_documents.append(_sample_document(sample, run, sample_id, max_chars, max_lines))
    source_integrity = []
    for run_index, run in enumerate(runs):
        transcript = run.path / "transcript.json"
        clean = run.path / "clean_transcript.json"
        transcript_after = sha256_file(transcript)
        clean_after = sha256_file(clean)
        source_integrity.append(
            {
                "run_index": run_index,
                "transcript_sha256_before": run.transcript_sha256,
                "transcript_sha256_after": transcript_after,
                "clean_sha256_before": run.clean_sha256,
                "clean_sha256_after": clean_after,
                "unchanged": transcript_after == run.transcript_sha256 and clean_after == run.clean_sha256,
                "segment_count": run.segment_count,
                "word_count": run.word_count,
                "missing_word_count": run.missing_word_count,
            }
        )
    document = {
        "schema_version": SCHEMA_VERSION,
        "artifact_type": "caption_review.v1",
        "corpus_id": "caption_quality_real_step3",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "orientation": "horizontal",
        "settings": {
            "max_chars": max_chars,
            "max_lines": max_lines,
            "max_lines_application": "renderer_owned",
            "visual_max_lines_verified": False,
            "primary_algorithm": "heuristic_step2",
            "llm_comparison": "not_run",
        },
        "source_policy": {
            "read_only": True,
            "source_paths_embedded": False,
            "real_text_tracked": False,
            "human_rating_automated": False,
        },
        "source_integrity": source_integrity,
        "sampled_run_count": len(runs),
        "sampled_utterance_count": len(sample_documents),
        "samples": sample_documents,
        "aggregate": _aggregate(sample_documents),
    }
    if not all(item["unchanged"] for item in source_integrity):
        raise RuntimeError("評価中にsource artifactのhashが変化しました。")
    return document


def validate_rating(rating: Any) -> None:
    if rating is not None and rating not in RATINGS:
        raise ValueError(f"ratingは{sorted(RATINGS)}またはnullです。")


def validate_review_document(document: dict) -> dict:
    if not isinstance(document, dict) or document.get("schema_version") != SCHEMA_VERSION:
        raise ValueError("caption_review.v1のschema_versionが不正です。")
    samples = document.get("samples")
    if not isinstance(samples, list):
        raise ValueError("samplesが配列ではありません。")
    for sample in samples:
        if not isinstance(sample, dict) or not sample.get("sample_id"):
            raise ValueError("sample_idがありません。")
        review = sample.get("human_review")
        if not isinstance(review, dict) or review.get("status") not in REVIEW_STATUSES:
            raise ValueError("human_review.statusが不正です。")
        validate_rating(review.get("rating"))
        if not isinstance(review.get("segmentation_bad"), bool) or not isinstance(review.get("transcription_bad"), bool):
            raise ValueError("segmentation_bad / transcription_badはboolです。")
        if not isinstance(review.get("exclude_from_boundary_evaluation"), bool):
            raise ValueError("exclude_from_boundary_evaluationはboolです。")
        for field in ("bad_boundaries", "preferred_boundaries", "reasons"):
            if not isinstance(review.get(field), list):
                raise ValueError(f"{field}が配列ではありません。")
        if any(isinstance(index, bool) or not isinstance(index, int) for index in review["bad_boundaries"] + review["preferred_boundaries"]):
            raise ValueError("boundary annotationは整数配列です。")
        if any(reason not in BOUNDARY_REASONS for reason in review["reasons"]):
            raise ValueError("未知のboundary reasonです。")
        preferred_system = review.get("preferred_system")
        if preferred_system is not None and preferred_system not in PREFERRED_SYSTEMS:
            raise ValueError("preferred_systemが不正です。")
    return document


def refresh_aggregate(document: dict) -> dict:
    document["aggregate"] = _aggregate(document.get("samples", []))
    document["sampled_utterance_count"] = len(document.get("samples", []))
    return document


def load_review_document(path: str | Path) -> dict:
    try:
        with Path(path).open("r", encoding="utf-8") as file:
            document = json.load(file)
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"review artifactを読み込めません: {exc}") from exc
    return validate_review_document(document)


def write_review_document(path: str | Path, document: dict) -> None:
    validate_review_document(document)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(document, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def apply_review(
    document: dict,
    sample_id: str,
    *,
    rating: str,
    bad_boundaries: list[int] | None = None,
    preferred_boundaries: list[int] | None = None,
    reasons: list[str] | None = None,
    segmentation_bad: bool = False,
    transcription_bad: bool = False,
    exclude_from_boundary_evaluation: bool = False,
    preferred_system: str | None = None,
    notes: str = "",
) -> dict:
    validate_rating(rating)
    if rating is None:
        raise ValueError("review済みsampleにはratingが必要です。")
    if reasons and any(reason not in BOUNDARY_REASONS for reason in reasons):
        raise ValueError("未知のboundary reasonです。")
    if preferred_system is not None and preferred_system not in PREFERRED_SYSTEMS:
        raise ValueError("preferred_systemが不正です。")
    matches = [sample for sample in document.get("samples", []) if sample.get("sample_id") == sample_id]
    if len(matches) != 1:
        raise ValueError("sample_idが一意に見つかりません。")
    matches[0]["human_review"] = {
        "status": "reviewed",
        "rating": rating,
        "segmentation_bad": bool(segmentation_bad),
        "transcription_bad": bool(transcription_bad),
        "exclude_from_boundary_evaluation": bool(exclude_from_boundary_evaluation),
        "bad_boundaries": sorted(set(bad_boundaries or [])),
        "preferred_boundaries": sorted(set(preferred_boundaries or [])),
        "reasons": sorted(set(reasons or [])),
        "preferred_system": preferred_system,
        "notes": str(notes),
    }
    return refresh_aggregate(validate_review_document(document))


def _parse_int_list(value: str) -> list[int]:
    if not value.strip():
        return []
    try:
        return [int(item.strip()) for item in value.split(",") if item.strip()]
    except ValueError as exc:
        raise ValueError("boundary indexはカンマ区切り整数です。") from exc


def review_interactive(path: str | Path, *, limit: int | None = None) -> None:
    document = load_review_document(path)
    reviewed = 0
    while True:
        pending = [sample for sample in document["samples"] if sample["human_review"]["status"] == "pending"]
        if not pending or (limit is not None and reviewed >= limit):
            break
        sample = pending[0]
        print(f"\n[{sample['sample_id']}] categories={','.join(sample.get('categories', []))}")
        print(f"原文: {sample['source_text']}")
        print("字幕:")
        for index, caption in enumerate(sample["step2"]["captions"]):
            print(f"  {index}: {caption['text']} ({caption['start']:.3f}-{caption['end']:.3f})")
        print("rating: good / acceptable / bad / skip / quit")
        rating = input("> ").strip().lower()
        if rating == "quit":
            break
        if rating == "skip":
            continue
        if rating not in RATINGS:
            print("不正なratingです。")
            continue
        bad = _parse_int_list(input("bad boundary index (comma separated): "))
        preferred = _parse_int_list(input("preferred boundary index (comma separated): "))
        raw_reasons = input("reasons (comma separated): ").strip()
        reasons = [item.strip() for item in raw_reasons.split(",") if item.strip()]
        segmentation_bad = input("segmentation_bad? [y/N] ").strip().lower() == "y"
        transcription_bad = input("transcription_bad? [y/N] ").strip().lower() == "y"
        exclude = input("exclude from boundary evaluation? [y/N] ").strip().lower() == "y"
        preferred_system = input("preferred system (heuristic/llm/tie/neither/blank): ").strip().lower() or None
        notes = input("notes: ")
        document = apply_review(
            document,
            sample["sample_id"],
            rating=rating,
            bad_boundaries=bad,
            preferred_boundaries=preferred,
            reasons=reasons,
            segmentation_bad=segmentation_bad,
            transcription_bad=transcription_bad,
            exclude_from_boundary_evaluation=exclude,
            preferred_system=preferred_system,
            notes=notes,
        )
        write_review_document(path, document)
        reviewed += 1
        print(f"保存しました。残りpending: {document['aggregate']['pending_review_count']}")


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Real faster-whisper caption evaluation / human review")
    subparsers = parser.add_subparsers(dest="command", required=True)
    evaluate = subparsers.add_parser("evaluate")
    evaluate.add_argument("--runs-root", default="data/runs")
    evaluate.add_argument("--output", required=True)
    evaluate.add_argument("--run-count", type=int, default=5)
    evaluate.add_argument("--target-utterances", type=int, default=100)
    evaluate.add_argument("--max-chars", type=int, default=32)
    evaluate.add_argument("--max-lines", type=int, default=2)
    validate = subparsers.add_parser("validate")
    validate.add_argument("artifact")
    review = subparsers.add_parser("review")
    review.add_argument("artifact")
    review.add_argument("--limit", type=int, default=None)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    if args.command == "evaluate":
        output = Path(args.output)
        if output.exists():
            raise SystemExit(f"output already exists: {output}")
        document = build_evaluation_document(
            args.runs_root,
            run_count=args.run_count,
            target_utterances=args.target_utterances,
            max_chars=args.max_chars,
            max_lines=args.max_lines,
        )
        write_review_document(output, document)
        print(json.dumps({
            "artifact": str(output),
            "sampled_run_count": document["sampled_run_count"],
            "sampled_utterance_count": document["sampled_utterance_count"],
            "word_count": document["aggregate"]["word_count"],
            "pending_review_count": document["aggregate"]["pending_review_count"],
            "source_unchanged": all(item["unchanged"] for item in document["source_integrity"]),
        }, ensure_ascii=False, indent=2))
        return 0
    if args.command == "validate":
        document = load_review_document(args.artifact)
        print(json.dumps({"valid": True, "pending_review_count": document["aggregate"]["pending_review_count"]}, ensure_ascii=False))
        return 0
    review_interactive(args.artifact, limit=args.limit)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
