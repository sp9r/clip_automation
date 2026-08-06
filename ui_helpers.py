import html
import os
import re
from functools import lru_cache


RESOLUTION_PRESETS = {
    "hd_landscape": (1280, 720, "720p 横（16:9）"),
    "fhd_landscape": (1920, 1080, "FHD 横（16:9）"),
    "uhd_landscape": (3840, 2160, "4K 横（16:9）"),
    "hd_portrait": (720, 1280, "720p 縦（9:16）"),
    "fhd_portrait": (1080, 1920, "FHD 縦（9:16）"),
    "uhd_portrait": (2160, 3840, "4K 縦（9:16）"),
    "square": (1080, 1080, "正方形（1:1）"),
}

RESOLUTION_CHOICES = [
    (label, preset_id)
    for preset_id, (_, _, label) in RESOLUTION_PRESETS.items()
] + [("カスタム（数値入力）", "custom")]

COMMON_FONT_NAMES = [
    "Meiryo",
    "Meiryo UI",
    "Yu Gothic",
    "Yu Gothic UI",
    "Yu Mincho",
    "MS Gothic",
    "MS PGothic",
    "MS Mincho",
    "Noto Sans JP",
    "Noto Serif JP",
    "BIZ UDPGothic",
    "BIZ UDPMincho",
    "Arial",
    "Arial Black",
    "Segoe UI",
    "Impact",
]


def apply_resolution_preset(preset_id: str, current_width, current_height):
    preset = RESOLUTION_PRESETS.get(str(preset_id))
    if preset is None:
        return int(current_width), int(current_height)
    return preset[0], preset[1]


def detect_resolution_preset(width, height) -> str:
    try:
        size = (int(width), int(height))
    except (TypeError, ValueError):
        return "custom"
    for preset_id, (preset_width, preset_height, _) in RESOLUTION_PRESETS.items():
        if size == (preset_width, preset_height):
            return preset_id
    return "custom"


@lru_cache(maxsize=1)
def installed_font_names() -> list[str]:
    names = set(COMMON_FONT_NAMES)
    if os.name == "nt":
        try:
            import winreg

            registry_locations = [
                (
                    winreg.HKEY_LOCAL_MACHINE,
                    r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Fonts",
                ),
                (
                    winreg.HKEY_CURRENT_USER,
                    r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Fonts",
                ),
            ]
            for hive, registry_path in registry_locations:
                try:
                    with winreg.OpenKey(hive, registry_path) as key:
                        index = 0
                        while True:
                            try:
                                value_name = winreg.EnumValue(key, index)[0]
                            except OSError:
                                break
                            index += 1
                            cleaned = re.sub(
                                r"\s+\((?:TrueType|OpenType|All Res)\)$",
                                "",
                                value_name,
                                flags=re.IGNORECASE,
                            ).strip()
                            if not cleaned:
                                continue
                            names.add(cleaned)
                            for family_name in cleaned.split(" & "):
                                if family_name.strip():
                                    names.add(family_name.strip())
                except OSError:
                    continue
        except ImportError:
            pass

    priority = {name.casefold(): index for index, name in enumerate(COMMON_FONT_NAMES)}
    return sorted(
        names,
        key=lambda name: (
            priority.get(name.casefold(), len(priority)),
            name.casefold(),
        ),
    )


def _number(value, default, minimum=None, maximum=None):
    try:
        result = float(value)
    except (TypeError, ValueError):
        result = float(default)
    if minimum is not None:
        result = max(float(minimum), result)
    if maximum is not None:
        result = min(float(maximum), result)
    return result


def _safe_color(value, fallback):
    value = str(value or "").upper()
    return value if re.fullmatch(r"#[0-9A-F]{6}", value) else fallback


def _safe_font(value):
    cleaned = re.sub(r"[;'\"\\<>]", "", str(value or "Meiryo")).strip()
    return cleaned or "Meiryo"


def build_template_preview(
    sample_text,
    font_name,
    font_size,
    primary_color,
    outline_color,
    bold,
    italic,
    outline,
    shadow,
    alignment,
    margin_v,
    use_custom_position,
    position_x,
    position_y,
    output_width,
    output_height,
) -> str:
    width = int(_number(output_width, 1920, 320, 7680))
    height = int(_number(output_height, 1080, 240, 7680))
    size = _number(font_size, 54, 8, 300)
    outline_size = _number(outline, 3, 0, 20)
    shadow_size = _number(shadow, 1, 0, 20)
    margin = _number(margin_v, 80, 0, height)
    try:
        alignment_id = int(alignment)
    except (TypeError, ValueError):
        alignment_id = 2
    if alignment_id not in range(1, 10):
        alignment_id = 2

    if use_custom_position and position_x is not None and position_y is not None:
        left_percent = _number(position_x, width / 2, 0, width) / width * 100
        top_percent = _number(position_y, height / 2, 0, height) / height * 100
        translate_x = -50
        translate_y = -50
        alignment_label = "座標指定"
    else:
        column = (alignment_id - 1) % 3
        row = (alignment_id - 1) // 3
        left_percent = (5, 50, 95)[column]
        translate_x = (0, -50, -100)[column]
        margin_percent = margin / height * 100
        if row == 0:
            top_percent = 100 - margin_percent
            translate_y = -100
        elif row == 1:
            top_percent = 50
            translate_y = -50
        else:
            top_percent = margin_percent
            translate_y = 0
        alignment_label = dict(
            enumerate(
                [
                    "左下",
                    "中央下",
                    "右下",
                    "左中央",
                    "中央",
                    "右中央",
                    "左上",
                    "中央上",
                    "右上",
                ],
                start=1,
            )
        )[alignment_id]

    max_width = 960 if width >= height else 420
    if width == height:
        max_width = 620
    font_percent = size / height * 100
    outline_percent = outline_size / height * 100
    shadow_percent = shadow_size / height * 100
    primary = _safe_color(primary_color, "#FFFFFF")
    outline_color_value = _safe_color(outline_color, "#000000")
    font = _safe_font(font_name)
    text = html.escape(str(sample_text or "字幕プレビューを入力してください。"))
    font_css = html.escape(font, quote=True)
    weight = 700 if bool(bold) else 400
    style = "italic" if bool(italic) else "normal"

    return f"""
    <div class="template-preview-shell">
      <div class="template-preview-stage" style="aspect-ratio:{width}/{height};max-width:{max_width}px;">
        <div class="template-preview-scene">
          <div class="template-preview-light light-one"></div>
          <div class="template-preview-light light-two"></div>
          <div class="template-preview-subject"></div>
        </div>
        <div class="template-preview-safe"></div>
        <div class="template-preview-text" style="
          left:{left_percent:.4f}%;top:{top_percent:.4f}%;
          transform:translate({translate_x}%,-0%) translateY({translate_y}%);
          font-family:'{font_css}',sans-serif;
          font-size:max(10px,{font_percent:.5f}cqh);
          color:{primary};font-weight:{weight};font-style:{style};
          -webkit-text-stroke:{outline_percent:.5f}cqh {outline_color_value};
          paint-order:stroke fill;
          text-shadow:{shadow_percent:.5f}cqh {shadow_percent:.5f}cqh {max(shadow_percent * 1.5, 0.01):.5f}cqh rgba(0,0,0,.9);
        ">{text}</div>
        <div class="template-preview-meta">{width}×{height} / {alignment_label} / {html.escape(font)}</div>
      </div>
      <p class="template-preview-note">出力解像度に対する文字サイズ・位置・縁取りの比率で表示しています。</p>
    </div>
    """
