"""Timeline Editor v1 のUI非依存command契約。

実際の適用・履歴・Undo/RedoはT1で実装する。ここではUIがproject全体を
上書きせず、revision付きの最小変更だけを送るための形式を固定する。
"""


COMMAND_TYPES = {
    "UpdateCaptionText": ("caption_id", "display_text"),
    "MoveBoundary": ("left_id", "right_id", "boundary_word_id"),
    "SplitCaption": ("caption_id", "after_word_id"),
    "MergeCaptions": ("left_id", "right_id"),
    "ApplyCaptionStyle": ("caption_ids", "template_id"),
    "SetTimingOverride": ("caption_id", "start", "end"),
}


def validate_command_envelope(command: dict) -> dict:
    """commandの形だけを検証してコピーを返す。project状態は変更しない。"""
    if not isinstance(command, dict):
        raise ValueError("編集commandはJSON objectで指定してください。")
    command_type = command.get("type")
    if command_type not in COMMAND_TYPES:
        raise ValueError("未対応の編集commandです。")
    if not isinstance(command.get("command_id"), str) or not command["command_id"].strip():
        raise ValueError("command_idを指定してください。")
    if not isinstance(command.get("base_revision"), int) or command["base_revision"] < 0:
        raise ValueError("base_revisionは0以上の整数で指定してください。")
    for field in COMMAND_TYPES[command_type]:
        value = command.get(field)
        if value is None or (isinstance(value, str) and not value.strip()):
            raise ValueError(f"{command_type}には{field}が必要です。")
    if command_type == "ApplyCaptionStyle" and not isinstance(command["caption_ids"], list):
        raise ValueError("ApplyCaptionStyleのcaption_idsは配列で指定してください。")
    for field in ("boundary_word_id", "after_word_id"):
        if field in command and (not isinstance(command[field], int) or command[field] < 0):
            raise ValueError(f"{field}は0以上の整数で指定してください。")
    return dict(command)
