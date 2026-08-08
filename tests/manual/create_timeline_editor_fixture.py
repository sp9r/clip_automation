"""既存runへ触れずTimeline Editorの短尺GUI受入fixtureを作る。"""

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from timeline_project import _atomic_json_write, build_transcript_words, migrate_v1_project


RUN = ROOT / "data" / "runs" / "timeline_editor_fixture"


def main():
    RUN.mkdir(parents=True, exist_ok=True)
    words = build_transcript_words([{"words": [
        {"word": "タイムライン", "start": 0.0, "end": 0.7},
        {"word": "編集の", "start": 0.7, "end": 1.2},
        {"word": "確認です。", "start": 1.2, "end": 2.0},
        {"word": "字幕を", "start": 2.0, "end": 2.5},
        {"word": "直せます。", "start": 2.5, "end": 3.5},
    ]}])
    v1 = {
        "schema_version": 1,
        "output": {"width": 640, "height": 360, "fps": 30},
        "default_template_id": "standard",
        "captions": [{"text": "タイムライン編集の確認です。"}, {"text": "字幕を直せます。"}],
    }
    project = migrate_v1_project(v1, words)
    _atomic_json_write(RUN / "transcript_words.json", words)
    _atomic_json_write(RUN / "caption_project.v2.json", project)
    subprocess.run([
        "ffmpeg", "-y", "-f", "lavfi", "-i", "color=c=0x1b2435:s=640x360:d=4",
        "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-shortest", "-r", "30",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", str(RUN / "preview_proxy.mp4"),
    ], check=True, capture_output=True)
    print(RUN)


if __name__ == "__main__":
    main()
