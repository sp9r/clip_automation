import os
import subprocess
from ui_helpers import parse_font_weight

def test_final(font_name, is_bold, output_mp4):
    base_family, parsed_weight = parse_font_weight(font_name, is_bold)
    
    ass_content = f"""[Script Info]
ScriptType: v4.00+
PlayResX: 1920
PlayResY: 1080

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,{base_family},100,&H00FFFFFF,&H000000FF,&H00000000,&H80000000,0,0,0,0,100,100,0,0,1,5.0,0.0,2,40,40,80,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
Dialogue: 0,0:00:00.00,0:00:05.00,Default,,0,0,0,,{{\\b{parsed_weight}}}最終テスト: {font_name} (Family: {base_family}, Weight: {parsed_weight})
"""
    ass_path = "test_final.ass"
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
    test_final("Meiryo UI Bold", False, "test_final_meiryo.mp4")
    test_final("Yu Gothic UI Semibold", False, "test_final_yugothic.mp4")
    # Bold flag test
    test_final("MS Gothic", True, "test_final_msgothic_bold.mp4")
