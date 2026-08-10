import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from caption_commands import CaptionCommandService, apply_command
from timeline_project import build_transcript_words, migrate_v1_project


class CaptionCommandServiceTests(unittest.TestCase):
    def setUp(self):
        raw = [{"start": 0, "words": [
            {"word": "A", "start": 0, "end": 1}, {"word": "B", "start": 1, "end": 2},
            {"word": "C", "start": 2, "end": 3}, {"word": "D", "start": 3, "end": 4},
        ]}]
        self.words = build_transcript_words(raw)
        v1 = {"schema_version": 1, "captions": [{"text": "AB"}, {"text": "CD"}]}
        self.project = migrate_v1_project(v1, self.words)

    def command(self, command_type, **payload):
        return {"command_id": "cmd", "type": command_type, "base_revision": self.project["revision"], **payload}

    def test_revision_conflict_is_rejected(self):
        command = self.command("UpdateCaptionText", caption_id="cap_000001", display_text="修正")
        command["base_revision"] = 99
        with self.assertRaisesRegex(ValueError, "revision競合"):
            apply_command(self.project, self.words, command)

    def test_text_edit_changes_only_display_fields_and_revision(self):
        original = dict(self.project["captions"][0])
        result = apply_command(self.project, self.words, self.command(
            "UpdateCaptionText", caption_id="cap_000001", display_text="AX"
        ))
        edited = result["captions"][0]
        for field in ("source_text", "start_word_id", "end_word_id", "start", "end"):
            self.assertEqual(edited[field], original[field])
        self.assertEqual(edited["display_text"], "AX")
        self.assertEqual(edited["text_status"], "manually_corrected")

    def test_boundary_move_updates_only_adjacent_captions_without_word_loss(self):
        result = apply_command(self.project, self.words, self.command(
            "MoveBoundary", left_id="cap_000001", right_id="cap_000002", boundary_word_id=2
        ))
        self.assertEqual((result["captions"][0]["start_word_id"], result["captions"][0]["end_word_id"]), (0, 2))
        self.assertEqual((result["captions"][1]["start_word_id"], result["captions"][1]["end_word_id"]), (3, 3))
        bad = dict(self.command("MoveBoundary", left_id="cap_000001", right_id="cap_000002", boundary_word_id=3))
        with self.assertRaisesRegex(ValueError, "空字幕"):
            apply_command(self.project, self.words, bad)

    def test_split_then_merge_restores_word_range_and_text(self):
        split = apply_command(self.project, self.words, self.command(
            "SplitCaption", caption_id="cap_000001", after_word_id=0
        ))
        merged = apply_command(split, self.words, {
            "command_id": "merge", "type": "MergeCaptions", "base_revision": 1,
            "left_id": split["captions"][0]["id"], "right_id": split["captions"][1]["id"],
        })
        self.assertEqual(merged["captions"][0]["source_text"], "AB")
        self.assertEqual(merged["captions"][0]["display_text"], "AB")
        self.assertEqual((merged["captions"][0]["start_word_id"], merged["captions"][0]["end_word_id"]), (0, 1))

    def test_history_undo_redo_survives_service_restart(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "project.json"
            path.write_text(json.dumps(self.project), encoding="utf-8")
            service = CaptionCommandService(path, self.words)
            service.execute(self.command("UpdateCaptionText", caption_id="cap_000001", display_text="AX"))
            undone = service.undo()
            self.assertEqual(undone["captions"][0]["display_text"], "AB")
            self.assertEqual(undone["revision"], 2)
            restarted = CaptionCommandService(path, self.words)
            redone = restarted.redo()
            self.assertEqual(redone["captions"][0]["display_text"], "AX")
            self.assertEqual(redone["revision"], 3)
            history_lines = (Path(temp) / "caption_history.jsonl").read_text(encoding="utf-8").splitlines()
            self.assertEqual(json.loads(history_lines[-1]), {"record_type": "state", "cursor": 1})

    def test_history_keeps_at_least_one_hundred_operations(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "project.json"
            path.write_text(json.dumps(self.project), encoding="utf-8")
            service = CaptionCommandService(path, self.words)
            for revision in range(105):
                service.execute({
                    "command_id": f"cmd_{revision}", "type": "UpdateCaptionText", "base_revision": revision,
                    "caption_id": "cap_000001", "display_text": f"edit-{revision}",
                })
            restarted = CaptionCommandService(path, self.words)
            self.assertEqual(len(restarted._history["entries"]), 100)
            self.assertEqual(restarted._history["cursor"], 100)

    def test_atomic_replace_failure_keeps_last_valid_snapshot(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "project.json"
            path.write_text(json.dumps(self.project), encoding="utf-8")
            service = CaptionCommandService(path, self.words)
            with patch("timeline_project.os.replace", side_effect=OSError("interrupted")):
                with self.assertRaises(OSError):
                    service.execute(self.command("UpdateCaptionText", caption_id="cap_000001", display_text="AX"))
            self.assertEqual(json.loads(path.read_text(encoding="utf-8"))["revision"], 0)


if __name__ == "__main__":
    unittest.main()
