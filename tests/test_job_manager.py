import json
import tempfile
import threading
import unittest
from pathlib import Path

from job_control import PipelineCancelled
from job_manager import JobManager
from subtitle_project import create_caption_project, save_caption_project


class JobManagerTests(unittest.TestCase):
    def test_adopt_run_resumes_from_render(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            runs_dir = Path(temp_dir) / "runs"
            run_dir = runs_dir / "existing_run"
            run_dir.mkdir(parents=True)
            source = run_dir / "source.mp4"
            source.write_bytes(b"source-placeholder")
            transcript = [{"words": [{"start": 0, "end": 1, "word": "テスト"}]}]
            (run_dir / "transcript.json").write_text(
                json.dumps(transcript, ensure_ascii=False), encoding="utf-8"
            )
            (run_dir / "edl.json").write_text(
                json.dumps([{"start": 0, "end": 1}]), encoding="utf-8"
            )
            (run_dir / "clean_transcript.json").write_text(
                json.dumps(transcript, ensure_ascii=False), encoding="utf-8"
            )
            (run_dir / "captions.srt").write_text("subtitle", encoding="utf-8")
            (run_dir / "captions.ass").write_text("subtitle", encoding="utf-8")
            project = create_caption_project(
                captions=[{"start": 0, "end": 1, "text": "テスト"}],
                source_path=str(source),
                edl_path=str(run_dir / "edl.json"),
                run_dir=str(run_dir),
            )
            save_caption_project(project, run_dir / "caption_project.json")

            manager = JobManager(runs_dir)
            manifest = manager.adopt_run(run_dir)

            self.assertEqual(manifest["status"], "canceled")
            self.assertEqual(manifest["current_stage"], "render")
            self.assertEqual(manifest["overall_progress"], 50.0)
            self.assertTrue(manager.get("existing_run")["can_resume"])
            self.assertEqual(manifest["stages"]["captions"]["status"], "completed")

    def test_cancel_event_exception(self):
        event = threading.Event()
        event.set()
        from job_control import raise_if_cancelled

        with self.assertRaises(PipelineCancelled):
            raise_if_cancelled(event)


if __name__ == "__main__":
    unittest.main()
