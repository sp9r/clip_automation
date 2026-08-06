import json
import os
from jumpcut import generate_jumpcut_data
from caption import generate_subtitles

run_dir = r"C:\Storage\30_Software\90_Self_Made\Apps\clip_automation\data\runs\20260806_144133"
raw_transcript = os.path.join(run_dir, "sample_45s_transcript.json")
edl_path = os.path.join(run_dir, "test_edl.json")
clean_path = os.path.join(run_dir, "test_clean_transcript.json")
srt_path = os.path.join(run_dir, "test_captions.srt")

# ジャンプカットとクリーンアップ
generate_jumpcut_data(raw_transcript, edl_path, clean_path)

# Ollama で字幕生成 (最大32文字、短尺テスト)
generate_subtitles(
    clean_path, srt_path,
    use_llm=True, model="gemma3", max_chars=32
)

with open(srt_path, "r", encoding="utf-8") as f:
    print(f.read())
