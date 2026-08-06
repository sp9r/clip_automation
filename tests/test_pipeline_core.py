import json
import tempfile
import unittest
from pathlib import Path

from caption import generate_subtitles
from highlight import _validate_highlight
from jumpcut import generate_jumpcut_data
from pipeline import _create_run_dir


class PipelineCoreTests(unittest.TestCase):
    def test_run_directories_do_not_collide(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            first = _create_run_dir(temp_dir)
            second = _create_run_dir(temp_dir)
            self.assertNotEqual(first, second)
            self.assertTrue(first.is_dir())
            self.assertTrue(second.is_dir())

    def test_jumpcut_and_caption_generation(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            temp = Path(temp_dir)
            transcript = temp / "transcript.json"
            transcript.write_text(
                json.dumps(
                    [
                        {
                            "words": [
                                {"start": 0.0, "end": 0.3, "word": "えー", "probability": 0.9},
                                {"start": 0.6, "end": 1.0, "word": "今日は", "probability": 0.9},
                                {"start": 1.1, "end": 1.6, "word": "晴れです。", "probability": 0.9},
                            ]
                        }
                    ],
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )

            edl = temp / "edl.json"
            clean = temp / "clean.json"
            srt = temp / "captions.srt"
            generate_jumpcut_data(str(transcript), str(edl), str(clean))
            generate_subtitles(str(clean), str(srt), use_llm=False)

            edl_data = json.loads(edl.read_text(encoding="utf-8"))
            self.assertEqual(edl_data, [{"start": 0.6, "end": 1.6}])
            self.assertIn("今日は晴れです。", srt.read_text(encoding="utf-8"))

    def test_highlight_validation(self):
        valid = _validate_highlight(
            {"start": 2, "end": 15, "reason": "要点"}, transcript_duration=20
        )
        self.assertEqual(valid["end"], 15.0)
        with self.assertRaises(ValueError):
            _validate_highlight(
                {"start": 10, "end": 30, "reason": "範囲外"},
                transcript_duration=20,
            )


if __name__ == "__main__":
    unittest.main()
