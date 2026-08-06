import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from clip import create_clip
from pipeline import video_is_valid


class ClipRenderTests(unittest.TestCase):
    def test_single_decode_select_render(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            temp = Path(temp_dir)
            source = temp / "source.mp4"
            subprocess.run(
                [
                    "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                    "-f", "lavfi", "-i", "color=size=320x240:rate=10:duration=3",
                    "-f", "lavfi", "-i", "sine=frequency=440:duration=3",
                    "-c:v", "libx264", "-c:a", "aac", "-shortest", str(source),
                ],
                check=True,
            )
            edl = temp / "edl.json"
            edl.write_text(
                json.dumps([{"start": 0, "end": 1}, {"start": 2, "end": 3}]),
                encoding="utf-8",
            )
            output = temp / "output.mp4"
            progress = []
            result = create_clip(
                str(source),
                str(edl),
                None,
                str(output),
                output_width=320,
                output_height=240,
                output_fps=10,
                encoder="libx264",
                progress_callback=lambda value, message: progress.append(value),
            )

            self.assertTrue(video_is_valid(output))
            self.assertEqual(result["intervals"], 2)
            self.assertEqual(result["encoder"], "libx264")
            self.assertEqual(progress[-1], 1.0)
            filter_text = Path(result["filter_script_path"]).read_text(encoding="utf-8")
            self.assertGreaterEqual(len(filter_text.splitlines()), 2)
            self.assertIn("aselect", filter_text)



if __name__ == "__main__":
    unittest.main()
