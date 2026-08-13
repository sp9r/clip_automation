import hashlib
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from edit_project_adapter import (
    EditProjectBuildError,
    build_edit_project_from_artifacts,
)
from edit_project_io import load_edit_project, write_edit_project


ROOT = Path(__file__).resolve().parent
FIXTURE = ROOT / "fixtures" / "edit_project_v1"


class EditProjectAdapterTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.run = Path(self.temp.name) / "fixture_run"
        self.run.mkdir()
        for path in FIXTURE.iterdir():
            shutil.copy2(path, self.run / path.name)
        (self.run / "source.mp4").write_bytes(b"deterministic fixture source")
        self.probe = {"duration": 30.0, "width": 1920, "height": 1080, "fps": 30.0, "codec": "h264"}

    def tearDown(self):
        self.temp.cleanup()

    def _hashes(self):
        names = [
            "caption_project.v2.json",
            "transcript_words.json",
            "edl.json",
            "edit_regions.json",
            "source.mp4",
        ]
        return {name: hashlib.sha256((self.run / name).read_bytes()).hexdigest() for name in names}

    def test_cross_edl_fixture_generates_matching_video_audio_and_caption_sequence(self):
        result = build_edit_project_from_artifacts(self.run, source_media_probe=self.probe)
        project = result.project
        self.assertFalse([item for item in result.diagnostics if item.severity == "error"])
        self.assertEqual(project["schema_version"], "edit_project.v1")
        self.assertEqual(project["sequence"]["duration"], 2.0)
        video = project["tracks"][0]["clips"]
        audio = project["tracks"][1]["clips"]
        self.assertEqual(len(video), 2)
        self.assertEqual(len(audio), 2)
        self.assertEqual(
            [(clip["source"]["start"], clip["source"]["duration"]) for clip in video],
            [(11.0, 1.0), (20.0, 1.0)],
        )
        self.assertEqual(
            [(clip["timeline"]["start"], clip["timeline"]["duration"]) for clip in video],
            [(0.0, 1.0), (1.0, 1.0)],
        )
        self.assertEqual(
            [(video_clip["source"], video_clip["timeline"]) for video_clip in video],
            [(audio_clip["source"], audio_clip["timeline"]) for audio_clip in audio],
        )
        self.assertEqual([caption["text"] for caption in project["captions"]], ["い", "う"])
        self.assertEqual([caption["timeline"] for caption in project["captions"]], [
            {"start": 0.0, "duration": 1.0},
            {"start": 1.0, "duration": 1.0},
        ])

    def test_generation_is_deterministic_and_inputs_are_not_modified(self):
        before = self._hashes()
        first = build_edit_project_from_artifacts(self.run, source_media_probe=self.probe)
        second = build_edit_project_from_artifacts(self.run, source_media_probe=self.probe)
        self.assertEqual(first.project, second.project)
        self.assertEqual(first.diagnostics, second.diagnostics)
        self.assertEqual(before, self._hashes())
        self.assertEqual(first.project["metadata"]["schema_version"], "edit_project.v1")
        self.assertEqual(first.project["metadata"]["source_run_id"], "fixture_run")
        self.assertEqual(len(first.project["metadata"]["input_hashes"]), 5)

    def test_atomic_write_load_validate_round_trip_is_semantic(self):
        result = build_edit_project_from_artifacts(self.run, source_media_probe=self.probe)
        path = self.run / "edit_project.json"
        write_edit_project(path, result.project)
        loaded = load_edit_project(path)
        self.assertEqual(loaded, result.project)
        self.assertFalse((self.run / "edit_project.json.tmp").exists())

    def test_manually_corrected_caption_crossing_delete_is_explicitly_unsupported(self):
        path = self.run / "caption_project.v2.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        data["captions"][0]["display_text"] = "手動修正"
        data["captions"][0]["text_status"] = "manually_corrected"
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        with self.assertRaises(EditProjectBuildError) as context:
            build_edit_project_from_artifacts(self.run, source_media_probe=self.probe)
        self.assertTrue(any(item.code == "caption_split_unsafe" and item.severity == "unsupported" for item in context.exception.diagnostics))

    def test_fully_deleted_caption_is_omitted_without_changing_caption_input(self):
        path = self.run / "caption_project.v2.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        data["captions"][1]["deleted"] = True
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        result = build_edit_project_from_artifacts(self.run, source_media_probe=self.probe)
        self.assertEqual([caption["source_caption_id"] for caption in result.project["captions"]], ["cap_000001"])


if __name__ == "__main__":
    unittest.main()
