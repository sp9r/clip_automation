from pathlib import Path
import json
from caption import generate_subtitles, _flatten_words, _llm_subtitles
from subtitle_project import load_caption_project, save_caption_project
from pipeline import run_pipeline




RUN_DIR = Path(r"C:\Storage\30_Software\90_Self_Made\Apps\clip_automation\data\runs\20260807_081656")

def test_rebuild_and_render():
    print("=== Re-generating Smart Subtitles with Enhanced Natural Chunking Engine ===")
    clean_path = RUN_DIR / "clean_transcript.json"
    project_path = RUN_DIR / "caption_project.json"
    srt_path = RUN_DIR / "captions.srt"

    # 新エンジンで字幕を生成
    info = generate_subtitles(
        str(clean_path),
        str(srt_path),
        use_llm=True,
        model="gemma3:latest",
        max_chars=22
    )

    with open(clean_path, "r", encoding="utf-8") as f:
        words = _flatten_words(json.load(f))

    # _llm_subtitles の実行結果を得る
    from caption import _llm_subtitles
    subtitles, method = _llm_subtitles(words, model="gemma3:latest", timeout=120, max_chars=22)




    print(f"\n[Generated Subtitles Count: {len(subtitles)} using {method}]")
    print("--- First 15 Subtitles Preview ---")
    for i, sub in enumerate(subtitles[:15], 1):
        print(f"{i:02d}. [{sub['start']:.2f}s - {sub['end']:.2f}s] {sub['text']}")


    # caption_project.json を更新
    project = load_caption_project(project_path)
    updated_captions = []
    for i, sub in enumerate(subtitles, 1):
        updated_captions.append({
            "id": i,
            "start": round(sub["start"], 3),
            "end": round(sub["end"], 3),
            "text": sub["text"],
            "template_id": ""
        })
    project["captions"] = updated_captions
    save_caption_project(project, project_path)
    print("\nUpdated caption_project.json successfully!")

    # clip.py の create_clip を直接呼び出して最高品質レンダリング
    print("\n=== Re-rendering Final Video with Pixel-Perfect Font Scale & Natural Subtitles ===")
    from clip import create_clip
    final_output = RUN_DIR / "final_jumpcut_video.mp4"
    create_clip(
        project["source_path"],
        str(RUN_DIR / "edl.json"),
        str(RUN_DIR / "captions.ass"),
        str(final_output),
        caption_project_path=str(project_path),
        output_width=1920,
        output_height=1080,
        output_fps=60,
        encoder="auto"
    )
    print("\nVideo Rendering Completed Successfully!")
    print("Final Output Video:", final_output)






if __name__ == "__main__":
    test_rebuild_and_render()
