import os
import subprocess

def test_font_weight(font_name, weight, output_mp4):
    ass_content = f"""[Script Info]
ScriptType: v4.00+
PlayResX: 1920
PlayResY: 1080

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,{font_name},100,&H00FFFFFF,&H000000FF,&H00000000,&H80000000,{weight},0,0,0,100,100,0,0,1,5.0,0.0,2,40,40,80,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
Dialogue: 0,0:00:00.00,0:00:05.00,Default,,0,0,0,,テスト: {font_name} (Weight: {weight})
"""
    ass_path = "test_weight.ass"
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

if __name__ == "__main__":
    # Noto Sans JPがインストールされていなくてもシステムフォントで試す
    test_font_weight("Yu Gothic UI", 400, "test_yugo_400.mp4")
    test_font_weight("Yu Gothic UI", 700, "test_yugo_700.mp4")
    test_font_weight("Yu Gothic UI", 900, "test_yugo_900.mp4")
