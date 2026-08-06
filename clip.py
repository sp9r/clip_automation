import os
import json
import subprocess

def create_clip(
    video_path: str,
    edl_json: str,
    subtitle_path: str,
    output_mp4: str,
    *,
    output_width: int = 1920,
    output_height: int = 1080,
    output_fps: int = 60,
):
    """
    EDLに基づいて元動画をジャンプカットし、ASS/SRT字幕を焼き込んで出力する。
    """
    with open(edl_json, 'r', encoding='utf-8') as f:
        edl = json.load(f)
        
    if not edl:
        print("EDLが空です。処理を中止します。")
        return
        
    # パス周りの整備
    os.makedirs(os.path.dirname(output_mp4) or '.', exist_ok=True)
    filter_script_path = os.path.join(os.path.dirname(output_mp4) or '.', "filter_script.txt")
    
    lines = []
    concat_inputs = ""
    for i, clip in enumerate(edl):
        start = clip['start']
        end = clip['end']
        
        # 映像のトリム
        lines.append(f"[0:v]trim=start={start}:end={end},setpts=PTS-STARTPTS[v{i}];")
        # 音声のトリム
        lines.append(f"[0:a]atrim=start={start}:end={end},asetpts=PTS-STARTPTS[a{i}];")
        
        concat_inputs += f"[v{i}][a{i}]"
        
    lines.append(f"{concat_inputs}concat=n={len(edl)}:v=1:a=1[vout][aout];")
    
    output_width = int(output_width)
    output_height = int(output_height)
    output_fps = int(output_fps)
    if output_width < 320 or output_height < 240:
        raise ValueError("出力解像度が小さすぎます。")
    if not 1 <= output_fps <= 240:
        raise ValueError("FPSは1〜240で指定してください。")

    # 字幕パスのエスケープ処理
    # Windows絶対パス (C:\...) を C\:/... に変換
    abs_subtitle = os.path.abspath(subtitle_path).replace('\\', '/')
    subtitle_escaped = abs_subtitle.replace(':', '\\:')

    video_filters = (
        f"scale=w={output_width}:h={output_height}:force_original_aspect_ratio=decrease,"
        f"pad={output_width}:{output_height}:(ow-iw)/2:(oh-ih)/2:color=black,"
        f"setsar=1,fps={output_fps},subtitles='{subtitle_escaped}'"
    )
    lines.append(f"[vout]{video_filters}[final_v]")
    
    with open(filter_script_path, 'w', encoding='utf-8') as f:
        f.write("\n".join(lines))
        
    # ハードウェアエンコーダ(NVENC)が使えるか判定するのは煩雑なので、安定のlibx264を使用
    command = [
        "ffmpeg",
        "-y",
        "-i", video_path,
        "-filter_complex_script", filter_script_path,
        "-map", "[final_v]",
        "-map", "[aout]",
        "-c:v", "libx264",
        "-preset", "fast",
        "-c:a", "aac",
        output_mp4
    ]
    
    print(
        f"動画を生成中... (カット数: {len(edl)}, 字幕: {subtitle_path}, "
        f"出力: {output_width}x{output_height} {output_fps}fps)"
    )
    subprocess.run(command, check=True)
    print(f"動画生成完了: {output_mp4}")

if __name__ == "__main__":
    import sys
    if len(sys.argv) > 4:
        create_clip(sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4])
    else:
        print("Usage: python clip.py <input_video.mp4> <edl.json> <captions.ass> <output_video.mp4>")
