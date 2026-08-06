import os
import subprocess
from ui_helpers import parse_font_weight

def test_notosans(font_name, is_bold, output_img):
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
Dialogue: 0,0:00:00.00,0:00:05.00,Default,,0,0,0,,{{\\b{parsed_weight}}}検証: {font_name}
"""
    ass_path = "test_notosans.ass"
    with open(ass_path, "w", encoding="utf-8-sig") as f:
        f.write(ass_content)
        
    abs_ass = os.path.abspath(ass_path).replace("\\", "/")
    escaped_ass = abs_ass.replace(":", "\\:")
    
    cmd = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "info",
        "-f", "lavfi", "-i", "color=c=blue:s=1920x1080:d=1",
        "-vf", f"subtitles='{escaped_ass}'",
        "-vframes", "1",
        output_img
    ]
    subprocess.run(cmd, check=True)
    print(f"Generated {output_img}")

if __name__ == "__main__":
    test_notosans("Noto Sans JP ExtraBold", False, "test_notosans.png")
