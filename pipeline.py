import sys
import os
import argparse
import datetime
from pathlib import Path

from download import download_video
from transcribe import transcribe_video
from jumpcut import generate_jumpcut_data
from caption import generate_subtitles
from clip import create_clip
from highlight import analyze_highlights
from subtitle_project import (
    create_caption_project,
    save_caption_project,
    write_ass_subtitles,
)

PROJECT_ROOT = Path(__file__).resolve().parent


def _create_run_dir(base_dir: str | os.PathLike | None = None) -> Path:
    data_dir = Path(base_dir) if base_dir else PROJECT_ROOT / "data"
    timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    runs_dir = data_dir / "runs"
    run_dir = runs_dir / timestamp
    suffix = 1
    while run_dir.exists():
        run_dir = runs_dir / f"{timestamp}_{suffix:02d}"
        suffix += 1
    run_dir.mkdir(parents=True)
    return run_dir


def run_pipeline(
    video_source: str,
    is_local_file: bool = False,
    base_dir: str | os.PathLike | None = None,
    *,
    output_width: int = 1920,
    output_height: int = 1080,
    output_fps: int = 60,
    max_chars: int = 32,
    use_llm_captions: bool = True,
    caption_model: str = "qwen2.5:14b",
    default_template_id: str = "standard",
):
    # 同じ秒に複数実行されても衝突しないディレクトリを作成
    run_dir = _create_run_dir(base_dir)
    
    transcript_path = run_dir / "transcript.json"
    edl_path = run_dir / "edl.json"
    clean_transcript_path = run_dir / "clean_transcript.json"
    srt_path = run_dir / "captions.srt"
    ass_path = run_dir / "captions.ass"
    caption_project_path = run_dir / "caption_project.json"
    final_video_path = run_dir / "final_jumpcut_video.mp4"
    highlight_json_path = run_dir / "highlight.json"
    
    # 1. Acquire Video
    if is_local_file:
        print("\n--- [1/6] Using Local Video File ---")
        video_path = Path(video_source).expanduser().resolve()
        if not video_path.is_file():
            raise FileNotFoundError(f"ローカルファイルが見つかりません: {video_path}")
        print(f"Local file path: {video_path}")
    else:
        print("\n--- [1/6] Downloading Video ---")
        video_path = Path(download_video(video_source, str(run_dir)))
        
    # 2. Transcribe
    print("\n--- [2/6] Transcribing Video ---")
    transcribe_video(str(video_path), output_json=str(transcript_path))
    
    # 3. Jumpcut Analysis
    print("\n--- [3/6] Analyzing Jumpcuts ---")
    generate_jumpcut_data(str(transcript_path), str(edl_path), str(clean_transcript_path))
    
    # 4. Caption Generation
    print("\n--- [4/6] Generating Subtitles ---")
    caption_result = generate_subtitles(
        str(clean_transcript_path),
        str(srt_path),
        use_llm=use_llm_captions,
        model=caption_model,
        max_chars=max_chars,
    )

    caption_project = create_caption_project(
        captions=caption_result["captions"],
        source_path=str(video_path),
        edl_path=str(edl_path),
        run_dir=str(run_dir),
        default_template_id=default_template_id,
        width=output_width,
        height=output_height,
        fps=output_fps,
        max_chars=max_chars,
    )
    save_caption_project(caption_project, caption_project_path)
    write_ass_subtitles(caption_project, ass_path)
    
    # 5. Render Video
    print("\n--- [5/6] Rendering Video ---")
    create_clip(
        str(video_path),
        str(edl_path),
        str(ass_path),
        str(final_video_path),
        output_width=output_width,
        output_height=output_height,
        output_fps=output_fps,
    )
    
    # 6. Highlight Extraction (Ollama)
    print("\n--- [6/6] Extracting Highlights (Ollama) ---")
    highlight_data = analyze_highlights(str(clean_transcript_path), str(highlight_json_path))
    
    print("\n=== Pipeline Completed Successfully ===")
    print(f"Run Directory: {run_dir}")
    print(f"Final Video: {final_video_path}")
    
    return {
        "run_dir": str(run_dir),
        "final_video_path": str(final_video_path),
        "srt_path": str(srt_path),
        "ass_path": str(ass_path),
        "caption_project_path": str(caption_project_path),
        "highlight_json_path": str(highlight_json_path),
        "highlight_data": highlight_data,
        "caption_result": caption_result,
        "source_path": str(video_path),
    }

def main():
    parser = argparse.ArgumentParser(description="YouTube Clip Automation Pipeline (Phase 1.5)")
    parser.add_argument("source", help="YouTube video URL or Local file path")
    parser.add_argument("--local", action="store_true", help="Set this flag if the source is a local file")
    parser.add_argument("--width", type=int, default=1920)
    parser.add_argument("--height", type=int, default=1080)
    parser.add_argument("--fps", type=int, default=60)
    parser.add_argument("--max-chars", type=int, default=32)
    parser.add_argument("--no-llm-captions", action="store_true")
    parser.add_argument("--caption-model", default="qwen2.5:14b")
    args = parser.parse_args()
    
    print("=== YouTube Clip Automation Pipeline Started ===")
    try:
        run_pipeline(
            args.source,
            is_local_file=args.local,
            output_width=args.width,
            output_height=args.height,
            output_fps=args.fps,
            max_chars=args.max_chars,
            use_llm_captions=not args.no_llm_captions,
            caption_model=args.caption_model,
        )
        print("処理が完了しました。")
    except Exception as e:
        print(f"\n[Error] パイプライン実行中にエラーが発生しました: {e}")
        sys.exit(1)
    
if __name__ == "__main__":
    main()
