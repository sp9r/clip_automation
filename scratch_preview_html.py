import os
import subprocess
from ui_helpers import build_template_preview

# HTMLを出力（cqh, cqw を直接ピクセルに手動置換）
# font_size=100 は、PlayResY=1080 なら 100px 相当
html_snippet = f"""
<div class="template-preview-text" style="
    font-family: 'Noto Sans JP';
    font-weight: 800;
    font-style: normal;
    font-size: 100px;
    color: #FFFFFF;
    text-shadow:
        -5px -5px 0 #000000,
        5px -5px 0 #000000,
        -5px 5px 0 #000000,
        5px 5px 0 #000000,
        -5px 0 0 #000000,
        5px 0 0 #000000,
        0 -5px 0 #000000,
        0 5px 0 #000000;
">検証: Noto Sans JP ExtraBold</div>
"""

full_html = f"""<!DOCTYPE html>
<html lang="ja">
<head>
<meta charset="UTF-8">
<style>
  @import url('https://fonts.googleapis.com/css2?family=Noto+Sans+JP:wght@400;600;700;800;900&display=swap');
  body {{
    margin: 0;
    padding: 0;
    background-color: blue;
    width: 1920px;
    height: 1080px;
    overflow: hidden;
  }}
  .template-preview-stage {{
    width: 1920px;
    height: 1080px;
    background: blue;
    position: relative;
  }}
  .template-preview-text {{
    position: absolute;
    white-space: pre-wrap;
    text-align: center;
    line-height: 1.2;
    bottom: 80px;
    left: 50%;
    transform: translateX(-50%);
  }}
</style>
</head>
<body>
<div class="template-preview-stage">
{html_snippet}
</div>
</body>
</html>
"""

output_path = "preview_test.html"
with open(output_path, "w", encoding="utf-8") as f:
    f.write(full_html)
    
print(f"Generated {output_path}")
