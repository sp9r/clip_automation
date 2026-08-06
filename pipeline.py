import sys
import os
import argparse
import datetime

from download import download_video
from transcribe import transcribe_video
from jumpcut import generate_jumpcut_data
from caption import generate_subtitles
from clip import create_clip
from highlight import analyze_highlights

def run_pipeline(video_source: str, is_local_file: bool = False, base_dir: str = "data"):
    # 実行ごとに一意のディレクトリを作成
    timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    run_dir = os.path.join(base_dir, "runs", timestamp)
    os.makedirs(run_dir, exist_ok=True)
    
    transcript_path = os.path.join(run_dir, "transcript.json")
    edl_path = os.path.join(run_dir, "edl.json")
    clean_transcript_path = os.path.join(run_dir, "clean_transcript.json")
    srt_path = os.path.join(run_dir, "captions.srt")
    final_video_path = os.path.join(run_dir, "final_jumpcut_video.mp4")
    highlight_json_path = os.path.join(run_dir, "highlight.json")
    
    # 1. Acquire Video
    if is_local_file:
        print("\n--- [1/6] Using Local Video File ---")
        video_path = video_source
        if not os.path.exists(video_path):
            raise FileNotFoundError(f"ローカルファイルが見つかりません: {video_path}")
        print(f"Local file path: {video_path}")
    else:
        print("\n--- [1/6] Downloading Video ---")
        video_path = download_video(video_source, run_dir)
        
    # 2. Transcribe
    print("\n--- [2/6] Transcribing Video ---")
    transcribe_video(video_path, output_json=transcript_path)
    
    # 3. Jumpcut Analysis
    print("\n--- [3/6] Analyzing Jumpcuts ---")
    generate_jumpcut_data(transcript_path, edl_path, clean_transcript_path)
    
    # 4. Caption Generation
    print("\n--- [4/6] Generating Subtitles ---")
    generate_subtitles(clean_transcript_path, srt_path)
    
    # 5. Render Video
    print("\n--- [5/6] Rendering Video ---")
    create_clip(video_path, edl_path, srt_path, final_video_path)
    
    # 6. Highlight Extraction (Ollama)
    print("\n--- [6/6] Extracting Highlights (Ollama) ---")
    analyze_highlights(clean_transcript_path, highlight_json_path)
    
    print("\n=== Pipeline Completed Successfully ===")
    print(f"Run Directory: {run_dir}")
    print(f"Final Video: {final_video_path}")
    
    return {
        "run_dir": run_dir,
        "final_video_path": final_video_path,
        "srt_path": srt_path,
        "highlight_json_path": highlight_json_path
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
