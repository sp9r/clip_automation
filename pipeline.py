import sys
import os
import argparse

from download import download_video
from transcribe import transcribe_video
from jumpcut import generate_jumpcut_data
from caption import generate_subtitles
from clip import create_clip
from highlight import analyze_highlights

def main():
    parser = argparse.ArgumentParser(description="YouTube Clip Automation Pipeline (Phase 1)")
    parser.add_argument("url", help="YouTube video URL")
    args = parser.parse_args()
    
    print("=== YouTube Clip Automation Pipeline Started ===")
    
    # Paths
    temp_dir = "data/temp"
    clips_dir = "data/clips"
    os.makedirs(temp_dir, exist_ok=True)
    os.makedirs(clips_dir, exist_ok=True)
    
    transcript_path = os.path.join(temp_dir, "transcript.json")
    edl_path = os.path.join(temp_dir, "edl.json")
    clean_transcript_path = os.path.join(temp_dir, "clean_transcript.json")
    srt_path = os.path.join(temp_dir, "captions.srt")
    final_video_path = os.path.join(clips_dir, "final_jumpcut_video.mp4")
    highlight_json_path = os.path.join(temp_dir, "highlight.json")
    
    try:
        # 1. Download
        print("\n--- [1/6] Downloading Video ---")
        video_path = download_video(args.url, temp_dir)
        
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
        print(f"Final Video: {final_video_path}")
        print(f"Highlight Info: {highlight_json_path}")
        print("スペクトル様: 生成された動画とハイライト位置を確認してください。")
        
    except Exception as e:
        print(f"\n[Error] パイプライン実行中にエラーが発生しました: {e}")
        sys.exit(1)
    
if __name__ == "__main__":
    main()
