import json
import os
import sys

import gradio as gr


sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from clip import create_clip
from feedback import record_feedback
from pipeline import run_pipeline
from subtitle_project import (
    delete_user_template,
    load_caption_project,
    load_templates,
    project_to_rows,
    save_caption_project,
    save_user_template,
    update_project_from_rows,
    write_ass_subtitles,
)


CAPTION_HEADERS = ["ID", "開始秒", "終了秒", "字幕本文", "テンプレートID"]
ALIGNMENT_CHOICES = [
    ("左下", 1),
    ("中央下", 2),
    ("右下", 3),
    ("左中央", 4),
    ("中央", 5),
    ("右中央", 6),
    ("左上", 7),
    ("中央上", 8),
    ("右上", 9),
]


def _template_choices(include_default=False):
    choices = []
    if include_default:
        choices.append(("デフォルトを使用", ""))
    for template_id, template in load_templates().items():
        choices.append((f"{template['name']} [{template_id}]", template_id))
    return choices


def _processing_error(message):
    return None, None, "処理できませんでした。", message, None, [], gr.update(choices=[])


def _format_results(results):
    highlight_text = "ハイライト情報が生成されませんでした。"
    highlight_path = results["highlight_json_path"]
    if os.path.exists(highlight_path):
        with open(highlight_path, "r", encoding="utf-8") as file:
            highlight = json.load(file)
        highlight_text = (
            f"【推論結果】\n時間: {highlight.get('start')}s 〜 {highlight.get('end')}s\n"
            f"理由: {highlight.get('reason')}"
        )

    project = load_caption_project(results["caption_project_path"])
    rows = project_to_rows(project)
    caption_ids = [row[0] for row in rows]
    caption_method = (results.get("caption_result") or {}).get("method", "不明")
    output = project["output"]
    status = (
        f"処理完了。字幕区切り: {caption_method} / "
        f"出力: {output['width']}×{output['height']} {output['fps']}fps"
    )
    return (
        results["final_video_path"],
        results["srt_path"],
        highlight_text,
        status,
        results,
        rows,
        gr.update(
            choices=caption_ids,
            value=caption_ids[0] if caption_ids else None,
        ),
    )


def _run(
    source,
    is_local,
    width,
    height,
    fps,
    max_chars,
    segmentation_mode,
    caption_model,
    default_template_id,
):
    if not source:
        return _processing_error("動画またはURLを指定してください。")
    try:
        results = run_pipeline(
            source,
            is_local_file=is_local,
            output_width=int(width),
            output_height=int(height),
            output_fps=int(fps),
            max_chars=int(max_chars),
            use_llm_captions=segmentation_mode == "llm",
            caption_model=caption_model,
            default_template_id=default_template_id,
        )
        return _format_results(results)
    except Exception as exc:
        return _processing_error(f"Error: {exc}")


def process_youtube(
    url,
    width,
    height,
    fps,
    max_chars,
    segmentation_mode,
    caption_model,
    default_template_id,
):
    return _run(
        url,
        False,
        width,
        height,
        fps,
        max_chars,
        segmentation_mode,
        caption_model,
        default_template_id,
    )


def process_local_file(
    file_path,
    width,
    height,
    fps,
    max_chars,
    segmentation_mode,
    caption_model,
    default_template_id,
):
    return _run(
        file_path,
        True,
        width,
        height,
        fps,
        max_chars,
        segmentation_mode,
        caption_model,
        default_template_id,
    )


def save_highlight_feedback(
    results,
    verdict,
    corrected_start,
    corrected_end,
    comment,
):
    if not results:
        return "先に動画処理を実行してください。"
    if verdict not in {"good", "bad", "corrected"}:
        return "評価を選択してください。"
    highlight_path = results.get("highlight_json_path")
    if not highlight_path or not os.path.exists(highlight_path):
        return "保存対象のハイライト結果がありません。"
    with open(highlight_path, "r", encoding="utf-8") as file:
        original_highlight = json.load(file)
    try:
        entry = record_feedback(
            run_dir=results["run_dir"],
            original_highlight=original_highlight,
            verdict=verdict,
            corrected_start=corrected_start,
            corrected_end=corrected_end,
            comment=comment,
        )
    except ValueError as exc:
        return f"保存できません: {exc}"
    labels = {"good": "良かった", "bad": "悪かった", "corrected": "区間を修正"}
    return f"保存しました: {labels[verdict]} / ID {entry['id'][:8]}"


def apply_template_to_caption(rows, caption_id, template_id):
    if not rows or caption_id is None:
        return rows, "字幕行を選択してください。"
    updated = [list(row) for row in rows]
    for row in updated:
        if int(row[0]) == int(caption_id):
            row[4] = template_id or ""
            label = template_id or "デフォルト"
            return updated, f"字幕{caption_id}へ {label} を設定しました。再レンダリングで反映されます。"
    return updated, "指定した字幕IDが見つかりません。"


def render_edited_video(
    results,
    rows,
    default_template_id,
    width,
    height,
    fps,
    max_chars,
):
    if not results:
        return None, "先に動画を処理してください。", results, rows
    try:
        project_path = results["caption_project_path"]
        project = load_caption_project(project_path)
        project = update_project_from_rows(
            project,
            rows,
            default_template_id=default_template_id,
            width=width,
            height=height,
            fps=fps,
            max_chars=max_chars,
        )
        save_caption_project(project, project_path)
        edited_ass = os.path.join(results["run_dir"], "captions_edited.ass")
        edited_video = os.path.join(results["run_dir"], "final_edited_video.mp4")
        write_ass_subtitles(project, edited_ass)
        create_clip(
            project["source_path"],
            project["edl_path"],
            edited_ass,
            edited_video,
            output_width=project["output"]["width"],
            output_height=project["output"]["height"],
            output_fps=project["output"]["fps"],
        )
        results["final_video_path"] = edited_video
        results["ass_path"] = edited_ass
        return (
            edited_video,
            "字幕本文・時刻・テンプレート・出力設定を反映して再レンダリングしました。",
            results,
            project_to_rows(project),
        )
    except Exception as exc:
        return None, f"再レンダリング失敗: {exc}", results, rows


def load_template_for_edit(template_id):
    template = load_templates().get(template_id)
    if not template:
        return (None,) * 15 + ("テンプレートが見つかりません。",)
    use_custom_position = (
        template["position_x"] is not None and template["position_y"] is not None
    )
    return (
        template["id"],
        template["name"],
        template["font_name"],
        template["font_size"],
        template["primary_color"],
        template["outline_color"],
        template["bold"],
        template["italic"],
        template["outline"],
        template["shadow"],
        template["alignment"],
        template["margin_v"],
        use_custom_position,
        template["position_x"],
        template["position_y"],
        "読み込みました。組み込みテンプレートを保存すると複製されます。",
    )


def save_template_from_ui(
    template_id,
    name,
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
):
    try:
        saved = save_user_template(
            {
                "id": template_id,
                "name": name,
                "font_name": font_name,
                "font_size": font_size,
                "primary_color": primary_color,
                "outline_color": outline_color,
                "bold": bold,
                "italic": italic,
                "outline": outline,
                "shadow": shadow,
                "alignment": alignment,
                "margin_v": margin_v,
                "position_x": position_x if use_custom_position else None,
                "position_y": position_y if use_custom_position else None,
            }
        )
        standard_choices = _template_choices()
        individual_choices = _template_choices(include_default=True)
        return (
            gr.update(choices=standard_choices, value=saved["id"]),
            gr.update(choices=standard_choices, value=saved["id"]),
            gr.update(choices=individual_choices, value=saved["id"]),
            saved["id"],
            f"テンプレート「{saved['name']}」を保存しました。",
        )
    except Exception as exc:
        return gr.update(), gr.update(), gr.update(), template_id, f"保存失敗: {exc}"


def delete_template_from_ui(template_id):
    try:
        deleted = delete_user_template(template_id)
        if not deleted:
            return gr.update(), gr.update(), gr.update(), "対象が見つかりません。"
        standard_choices = _template_choices()
        individual_choices = _template_choices(include_default=True)
        return (
            gr.update(choices=standard_choices, value="standard"),
            gr.update(choices=standard_choices, value="standard"),
            gr.update(choices=individual_choices, value=""),
            "削除しました。",
        )
    except Exception as exc:
        return gr.update(), gr.update(), gr.update(), f"削除失敗: {exc}"


initial_template_choices = _template_choices()

with gr.Blocks(title="YouTube Clip Automation") as app:
    run_state = gr.State(value=None)
    template_edit_id = gr.State(value=None)

    gr.Markdown("# 🎬 YouTube 切り抜き自動化・字幕エディタ")
    gr.Markdown("自動ジャンプカット後に、字幕本文・時刻・装飾テンプレート・出力形式をGUIで編集できます。")

    with gr.Accordion("出力・自動字幕設定", open=True):
        with gr.Row():
            output_width = gr.Number(value=1920, label="横解像度", minimum=320, maximum=7680)
            output_height = gr.Number(value=1080, label="縦解像度", minimum=240, maximum=4320)
            output_fps = gr.Number(value=60, label="FPS", minimum=1, maximum=240)
            max_chars = gr.Number(value=32, label="字幕の文字数上限", minimum=8, maximum=80)
        with gr.Row():
            segmentation_mode = gr.Dropdown(
                choices=[
                    ("高品質LLM自動分割（低速）", "llm"),
                    ("ルールベース（高速）", "heuristic"),
                ],
                value="llm",
                label="字幕区切り方式",
            )
            caption_model = gr.Dropdown(
                choices=["qwen2.5:14b", "gemma3"],
                value="qwen2.5:14b",
                allow_custom_value=True,
                label="字幕分割LLM",
            )
            default_template = gr.Dropdown(
                choices=initial_template_choices,
                value="standard",
                label="デフォルト字幕テンプレート",
            )

    with gr.Tabs():
        with gr.Tab("動画処理"):
            with gr.Tabs():
                with gr.Tab("YouTubeから取得"):
                    yt_url = gr.Textbox(label="YouTube URL")
                    yt_btn = gr.Button("自動処理を開始", variant="primary")
                with gr.Tab("ローカル動画"):
                    local_file = gr.Video(label="動画ファイル", sources=["upload"])
                    local_btn = gr.Button("自動処理を開始", variant="primary")

            with gr.Row():
                out_video = gr.Video(label="自動生成動画", interactive=False)
                with gr.Column():
                    out_highlight = gr.Textbox(label="Ollama ハイライト提案", lines=6)
                    out_srt_file = gr.File(label="字幕SRT")
                    out_log = gr.Textbox(label="実行状態")

            gr.Markdown("### ハイライト提案へのフィードバック")
            feedback_verdict = gr.Radio(
                choices=[("良かった", "good"), ("悪かった", "bad"), ("区間を修正", "corrected")],
                label="評価",
            )
            with gr.Row():
                corrected_start = gr.Number(label="修正後の開始秒", minimum=0)
                corrected_end = gr.Number(label="修正後の終了秒", minimum=0)
            feedback_comment = gr.Textbox(label="編集メモ")
            feedback_btn = gr.Button("フィードバックを保存")
            feedback_status = gr.Textbox(label="保存結果")

        with gr.Tab("字幕編集"):
            gr.Markdown("字幕本文・開始秒・終了秒・テンプレートIDを直接編集できます。空のテンプレートIDはデフォルトを使用します。")
            caption_table = gr.Dataframe(
                headers=CAPTION_HEADERS,
                datatype=["number", "number", "number", "str", "str"],
                type="array",
                interactive=True,
                wrap=True,
                max_height=520,
            )
            with gr.Row():
                caption_selector = gr.Dropdown(label="字幕ID")
                individual_template = gr.Dropdown(
                    choices=_template_choices(include_default=True),
                    value="",
                    label="個別テンプレート",
                )
                apply_template_btn = gr.Button("選択字幕へ適用")
            editor_status = gr.Textbox(label="編集状態")
            render_btn = gr.Button("編集内容を保存して再レンダリング", variant="primary")
            edited_video = gr.Video(label="編集後動画", interactive=False)

        with gr.Tab("テンプレート管理"):
            template_selector = gr.Dropdown(
                choices=initial_template_choices,
                value="standard",
                label="読み込むテンプレート",
            )
            load_template_btn = gr.Button("テンプレートを読み込む")
            with gr.Row():
                template_name = gr.Textbox(label="テンプレート名", value="新規テンプレート")
                font_name = gr.Textbox(label="フォント", value="Meiryo")
                font_size = gr.Number(label="文字サイズ", value=54, minimum=8, maximum=300)
            with gr.Row():
                primary_color = gr.ColorPicker(label="文字色", value="#FFFFFF")
                outline_color = gr.ColorPicker(label="縁取り色", value="#000000")
                bold = gr.Checkbox(label="太字", value=True)
                italic = gr.Checkbox(label="斜体", value=False)
            with gr.Row():
                outline_width = gr.Number(label="縁取り幅", value=3, minimum=0, maximum=20)
                shadow = gr.Number(label="影", value=1, minimum=0, maximum=20)
                alignment = gr.Dropdown(choices=ALIGNMENT_CHOICES, value=2, label="基準位置")
                margin_v = gr.Number(label="上下余白", value=80, minimum=0)
            use_custom_position = gr.Checkbox(label="座標指定を使う", value=False)
            gr.Markdown("ONにするとX/Y座標を使い、OFFなら基準位置と上下余白で自動配置します。")
            with gr.Row():
                position_x = gr.Number(label="X座標（任意）", value=None)
                position_y = gr.Number(label="Y座標（任意）", value=None)
            with gr.Row():
                save_template_btn = gr.Button("新規保存／更新", variant="primary")
                delete_template_btn = gr.Button("ユーザーテンプレートを削除")
            template_status = gr.Textbox(label="テンプレート状態")

    common_settings = [
        output_width,
        output_height,
        output_fps,
        max_chars,
        segmentation_mode,
        caption_model,
        default_template,
    ]
    process_outputs = [
        out_video,
        out_srt_file,
        out_highlight,
        out_log,
        run_state,
        caption_table,
        caption_selector,
    ]
    yt_btn.click(
        process_youtube,
        inputs=[yt_url] + common_settings,
        outputs=process_outputs,
    )
    local_btn.click(
        process_local_file,
        inputs=[local_file] + common_settings,
        outputs=process_outputs,
    )
    feedback_btn.click(
        save_highlight_feedback,
        inputs=[run_state, feedback_verdict, corrected_start, corrected_end, feedback_comment],
        outputs=feedback_status,
    )
    apply_template_btn.click(
        apply_template_to_caption,
        inputs=[caption_table, caption_selector, individual_template],
        outputs=[caption_table, editor_status],
    )
    render_btn.click(
        render_edited_video,
        inputs=[
            run_state,
            caption_table,
            default_template,
            output_width,
            output_height,
            output_fps,
            max_chars,
        ],
        outputs=[edited_video, editor_status, run_state, caption_table],
    )
    template_field_outputs = [
        template_edit_id,
        template_name,
        font_name,
        font_size,
        primary_color,
        outline_color,
        bold,
        italic,
        outline_width,
        shadow,
        alignment,
        margin_v,
        use_custom_position,
        position_x,
        position_y,
        template_status,
    ]
    load_template_btn.click(
        load_template_for_edit,
        inputs=template_selector,
        outputs=template_field_outputs,
    )
    save_template_btn.click(
        save_template_from_ui,
        inputs=[
            template_edit_id,
            template_name,
            font_name,
            font_size,
            primary_color,
            outline_color,
            bold,
            italic,
            outline_width,
            shadow,
            alignment,
            margin_v,
            use_custom_position,
            position_x,
            position_y,
        ],
        outputs=[
            template_selector,
            default_template,
            individual_template,
            template_edit_id,
            template_status,
        ],
    )
    delete_template_btn.click(
        delete_template_from_ui,
        inputs=template_edit_id,
        outputs=[template_selector, default_template, individual_template, template_status],
    )


if __name__ == "__main__":
    app.launch(server_name="127.0.0.1", server_port=7860)
