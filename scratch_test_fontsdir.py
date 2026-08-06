import os
import subprocess

def test_fontsdir():
    ass_content = f"""[Script Info]
ScriptType: v4.00+
PlayResX: 1920
PlayResY: 1080

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,Arial,100,&H00FFFFFF,&H000000FF,&H00000000,&H80000000,0,0,0,0,100,100,0,0,1,5.0,0.0,2,40,40,80,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
Dialogue: 0,0:00:00.00,0:00:05.00,Default,,0,0,0,,fontsdir test
"""
    ass_path = "test_fontsdir.ass"
    with open(ass_path, "w", encoding="utf-8-sig") as f:
        f.write(ass_content)
        
    abs_ass = os.path.abspath(ass_path).replace("\\", "/")
    escaped_ass = abs_ass.replace(":", "\\:")
    
    cmd = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "debug",
        "-f", "lavfi", "-i", "color=c=blue:s=1920x1080:d=1",
        "-vf", f"subtitles='{escaped_ass}':fontsdir=test_fonts",
        "-vframes", "1",
        "test_fontsdir.png"
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    
    with open("ffmpeg_fontsdir_debug.log", "w", encoding="utf-8") as f:
        f.write(result.stderr)
    
    print("Done")

if __name__ == "__main__":
    test_fontsdir()
