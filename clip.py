import os
import json
import subprocess

def create_clip(video_path: str, edl_json: str, srt_path: str, output_mp4: str):
    """
    EDLに基づいて元動画をジャンプカットし、SRT字幕を焼き込んで出力する。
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
    
    # 字幕パスのエスケープ処理
    # Windows絶対パス (C:\...) を C\:/... に変換
    abs_srt = os.path.abspath(srt_path).replace('\\', '/')
    srt_escaped = abs_srt.replace(':', '\\:')
    
    # 字幕のスタイル (ゴシック体、太字、縁取り付きを想定)
    style = 'FontName=Meiryo,FontSize=24,PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,BorderStyle=1,Outline=2,Shadow=1'
    lines.append(f"[vout]subtitles='{srt_escaped}':force_style='{style}'[final_v]")
    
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
    
    print(f"動画を生成中... (カット数: {len(edl)}, 字幕: {srt_path})")
    subprocess.run(command, check=True)
    print(f"動画生成完了: {output_mp4}")

if __name__ == "__main__":
    import sys
    if len(sys.argv) > 4:
        create_clip(sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4])
    else:
        print("Usage: python clip.py <input_video.mp4> <edl.json> <captions.srt> <output_video.mp4>")
