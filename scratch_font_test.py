import os
import subprocess
from pathlib import Path

def test_font(font_name, output_mp4):
    ass_content = f"""[Script Info]
ScriptType: v4.00+
PlayResX: 1920
PlayResY: 1080

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,{font_name},100,&H00FFFFFF,&H000000FF,&H00000000,&H80000000,0,0,0,0,100,100,0,0,1,5.0,0.0,2,40,40,80,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
Dialogue: 0,0:00:00.00,0:00:05.00,Default,,0,0,0,,テストテキスト: {font_name}
"""
    ass_path = "test_font.ass"
    with open(ass_path, "w", encoding="utf-8-sig") as f:
        f.write(ass_content)
        
    abs_ass = os.path.abspath(ass_path).replace("\\", "/")
    escaped_ass = abs_ass.replace(":", "\\:")
    
    cmd = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "info",
        "-f", "lavfi", "-i", "color=c=blue:s=1920x1080:d=1",
        "-vf", f"subtitles='{escaped_ass}'",
        "-c:v", "libx264", output_mp4
    ]
    subprocess.run(cmd, check=True)
    print(f"Generated {output_mp4} using font: {font_name}")

if __name__ == "__main__":
    # Noto Sans JPがインストールされていればテスト
    test_font("Meiryo", "test_meiryo.mp4")
    test_font("Meiryo Bold", "test_meiryo_bold.mp4")
    test_font("MS Gothic", "test_msgothic.mp4")
    # 適当なフォント名
    test_font("Yu Gothic UI Semibold", "test_yugothic.mp4")
