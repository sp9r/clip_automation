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
):
    # 同じ秒に複数実行されても衝突しないディレクトリを作成
    run_dir = _create_run_dir(base_dir)
    
    transcript_path = run_dir / "transcript.json"
    edl_path = run_dir / "edl.json"
    clean_transcript_path = run_dir / "clean_transcript.json"
    srt_path = run_dir / "captions.srt"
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
    generate_subtitles(str(clean_transcript_path), str(srt_path))
    
    # 5. Render Video
    print("\n--- [5/6] Rendering Video ---")
    create_clip(str(video_path), str(edl_path), str(srt_path), str(final_video_path))
    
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
        "highlight_json_path": str(highlight_json_path),
        "highlight_data": highlight_data,
        "source_path": str(video_path),
    }

def main():
    parser = argparse.ArgumentParser(description="YouTube Clip Automation Pipeline (Phase 1.5)")
    parser.add_argument("source", help="YouTube video URL or Local file path")
    parser.add_argument("--local", action="store_true", help="Set this flag if the source is a local file")
    args = parser.parse_args()
    
    print("=== YouTube Clip Automation Pipeline Started ===")
    try:
        run_pipeline(args.source, is_local_file=args.local)
        print("処理が完了しました。")
    except Exception as e:
        print(f"\n[Error] パイプライン実行中にエラーが発生しました: {e}")
        sys.exit(1)
    
if __name__ == "__main__":
    main()
