"""Timeline Editor v1 のUI非依存command適用・永続履歴。"""

import json
import os
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path

from timeline_project import _atomic_json_write, atomic_replace, validate_timeline_project


COMMAND_TYPES = {
    "UpdateCaptionText": ("caption_id", "display_text"),
    "MoveBoundary": ("left_id", "right_id", "boundary_word_id"),
    "SplitCaption": ("caption_id", "after_word_id"),
    "MergeCaptions": ("left_id", "right_id"),
    "ApplyCaptionStyle": ("caption_ids", "template_id"),
    "SetTimingOverride": ("caption_id", "start", "end"),
}


def validate_command_envelope(command: dict) -> dict:
    if not isinstance(command, dict):
        raise ValueError("編集commandはJSON objectで指定してください。")
    command_type = command.get("type")
    if command_type not in COMMAND_TYPES:
        raise ValueError("未対応の編集commandです。")
    if not isinstance(command.get("command_id"), str) or not command["command_id"].strip():
        raise ValueError("command_idを指定してください。")
    if not isinstance(command.get("base_revision"), int) or command["base_revision"] < 0:
        raise ValueError("base_revisionは0以上の整数で指定してください。")
    for field in COMMAND_TYPES[command_type]:
        value = command.get(field)
        if value is None or (isinstance(value, str) and not value.strip()):
            raise ValueError(f"{command_type}には{field}が必要です。")
    if command_type == "ApplyCaptionStyle" and (
        not isinstance(command["caption_ids"], list) or not command["caption_ids"]
    ):
        raise ValueError("ApplyCaptionStyleのcaption_idsは空でない配列で指定してください。")
    for field in ("boundary_word_id", "after_word_id"):
        if field in command and (not isinstance(command[field], int) or command[field] < 0):
            raise ValueError(f"{field}は0以上の整数で指定してください。")
    if command_type == "SetTimingOverride":
        raise ValueError("manual timingはT1では未対応です。")
    return dict(command)


def _caption(project: dict, caption_id: str) -> tuple[int, dict]:
    for index, caption in enumerate(project["captions"]):
        if caption["id"] == caption_id:
            return index, caption
    raise ValueError(f"字幕が見つかりません: {caption_id}")


def _refresh_word_bound(caption: dict, words: list[dict]) -> None:
    start_id = caption["start_word_id"]
    end_id = caption["end_word_id"]
    caption["source_text"] = "".join(str(word.get("text", word.get("word", ""))) for word in words[start_id : end_id + 1])
    caption["start"] = words[start_id]["timeline_start"]
    caption["end"] = words[end_id]["timeline_end"]


def apply_command(project: dict, words: list[dict], command: dict) -> dict:
    """1 commandをコピーへ適用し、全体検証に成功したprojectだけを返す。"""
    command = validate_command_envelope(command)
    if command["base_revision"] != project.get("revision"):
        raise ValueError("revision競合です。projectを再読込してください。")
    result = deepcopy(project)
    command_type = command["type"]

    if command_type == "UpdateCaptionText":
        _, caption = _caption(result, command["caption_id"])
        caption["display_text"] = command["display_text"]
        caption["text_status"] = "manually_corrected"
    elif command_type == "ApplyCaptionStyle":
        for caption_id in command["caption_ids"]:
            _, caption = _caption(result, caption_id)
            caption["template_id"] = command["template_id"]
    elif command_type == "MoveBoundary":
        left_index, left = _caption(result, command["left_id"])
        right_index, right = _caption(result, command["right_id"])
        if right_index != left_index + 1:
            raise ValueError("境界移動は隣接字幕だけに適用できます。")
        boundary = command["boundary_word_id"]
        if boundary < left["start_word_id"] or boundary >= right["end_word_id"]:
            raise ValueError("境界移動で空字幕、word欠落、または重複が発生します。")
        left["end_word_id"] = boundary
        right["start_word_id"] = boundary + 1
        _refresh_word_bound(left, words)
        _refresh_word_bound(right, words)
    elif command_type == "SplitCaption":
        index, caption = _caption(result, command["caption_id"])
        after = command["after_word_id"]
        if after < caption["start_word_id"] or after >= caption["end_word_id"]:
            raise ValueError("split位置は字幕内の最終wordより前に指定してください。")
        if caption.get("text_status") != "as_transcribed" or caption.get("display_text") != caption.get("source_text"):
            raise ValueError("手動修正済み字幕のsplitにはword対応の明示が必要です。")
        left = deepcopy(caption)
        right = deepcopy(caption)
        left["end_word_id"] = after
        right["start_word_id"] = after + 1
        right["id"] = f"{caption['id']}_split_r{project['revision'] + 1}"
        _refresh_word_bound(left, words)
        _refresh_word_bound(right, words)
        left["display_text"] = left["source_text"]
        right["display_text"] = right["source_text"]
        result["captions"][index : index + 1] = [left, right]
    elif command_type == "MergeCaptions":
        left_index, left = _caption(result, command["left_id"])
        right_index, right = _caption(result, command["right_id"])
        if right_index != left_index + 1 or left["end_word_id"] + 1 != right["start_word_id"]:
            raise ValueError("mergeはword範囲が連続する隣接字幕だけに適用できます。")
        left["end_word_id"] = right["end_word_id"]
        _refresh_word_bound(left, words)
        left["display_text"] = str(left["display_text"]) + str(right["display_text"])
        left["text_status"] = "as_transcribed" if left["display_text"] == left["source_text"] else "manually_corrected"
        result["captions"].pop(right_index)

    result["revision"] += 1
    issues = validate_timeline_project(result, words)
    if issues:
        raise ValueError("command適用結果が不正です: " + "; ".join(issues))
    return result


class CaptionCommandService:
    """project snapshotとUndo/Redo可能な履歴をatomicに永続化する。"""

    def __init__(self, project_path, words, history_path=None, history_limit=100):
        self.project_path = Path(project_path)
        self.history_path = Path(history_path or self.project_path.with_name("caption_history.jsonl"))
        self.words = deepcopy(words)
        self.history_limit = max(100, int(history_limit))
        self._history = self._load_history()

    def _load_project(self):
        return json.loads(self.project_path.read_text(encoding="utf-8"))

    def _load_history(self):
        if not self.history_path.exists():
            return {"cursor": 0, "entries": []}
        records = [json.loads(line) for line in self.history_path.read_text(encoding="utf-8").splitlines() if line.strip()]
        if not records or records[-1].get("record_type") != "state":
            raise ValueError("caption historyのstate recordがありません。")
        entries = [record["entry"] for record in records[:-1] if record.get("record_type") == "command"]
        history = {"cursor": records[-1].get("cursor"), "entries": entries}
        if not isinstance(history.get("entries"), list) or not isinstance(history.get("cursor"), int):
            raise ValueError("caption historyが不正です。")
        return history

    def _write_history(self, history):
        self.history_path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.history_path.with_suffix(self.history_path.suffix + ".tmp")
        with temporary.open("w", encoding="utf-8") as file:
            for entry in history["entries"]:
                file.write(json.dumps({"record_type": "command", "entry": entry}, ensure_ascii=False) + "\n")
            file.write(json.dumps({"record_type": "state", "cursor": history["cursor"]}, ensure_ascii=False) + "\n")
            file.flush()
            os.fsync(file.fileno())
        atomic_replace(temporary, self.history_path)

    def _save_state(self, project, history):
        # projectを先に確定する。history保存失敗時も正常project snapshotは壊れない。
        _atomic_json_write(self.project_path, project)
        self._write_history(history)
        self._history = history

    def execute(self, command):
        before = self._load_project()
        after = apply_command(before, self.words, command)
        entries = self._history["entries"][: self._history["cursor"]]
        entries.append({
            "command": validate_command_envelope(command),
            "before": before,
            "after": after,
            "applied_at": datetime.now(timezone.utc).isoformat(),
        })
        if len(entries) > self.history_limit:
            entries = entries[-self.history_limit :]
        history = {"cursor": len(entries), "entries": entries}
        self._save_state(after, history)
        return deepcopy(after)

    def undo(self):
        if self._history["cursor"] == 0:
            raise ValueError("Undoできる操作がありません。")
        history = deepcopy(self._history)
        history["cursor"] -= 1
        project = deepcopy(history["entries"][history["cursor"]]["before"])
        # Undo/Redoも新しいsnapshotとして扱い、revisionを単調増加させる。
        # 過去snapshotのrevisionをそのまま戻すと、直後の編集が409競合になる。
        current = self._load_project()
        project["revision"] = int(current.get("revision", 0)) + 1
        self._save_state(project, history)
        return deepcopy(project)

    def redo(self):
        if self._history["cursor"] >= len(self._history["entries"]):
            raise ValueError("Redoできる操作がありません。")
        history = deepcopy(self._history)
        project = deepcopy(history["entries"][history["cursor"]]["after"])
        current = self._load_project()
        project["revision"] = int(current.get("revision", 0)) + 1
        history["cursor"] += 1
        self._save_state(project, history)
        return deepcopy(project)
