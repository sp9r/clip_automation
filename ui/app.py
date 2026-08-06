import html
import json
import os
import sys
from pathlib import Path

import gradio as gr


sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from feedback import record_feedback
from job_manager import JOB_MANAGER
from pipeline import PROJECT_ROOT, STAGE_DEFINITIONS, video_is_valid
from preview import (
    PREVIEW_CSS_TEMPLATE,
    PREVIEW_HTML_TEMPLATE,
    PREVIEW_JS_ON_LOAD,
    get_preview_payload,
    save_preview_caption,
)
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


RUNS_DIR = (PROJECT_ROOT / "data" / "runs").resolve()
CAPTION_HEADERS = ["ID", "開始秒", "終了秒", "字幕本文", "テンプレートID"]
STAGE_HEADERS = ["段階", "状態", "進捗", "メッセージ"]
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
STATUS_LABELS = {
    "pending": "待機",
    "running": "実行中",
    "cancel_requested": "停止処理中",
    "canceled": "停止済み",
    "failed": "失敗",
    "completed": "完了",
}


def _template_choices(include_default=False):
    choices = [("デフォルトを使用", "")] if include_default else []
    for template_id, template in load_templates().items():
        choices.append((f"{template['name']} [{template_id}]", template_id))
    return choices


def _format_seconds(value):
    if value is None:
        return "--"
    value = max(0, int(float(value)))
    hours, remainder = divmod(value, 3600)
    minutes, seconds = divmod(remainder, 60)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d}"


def _progress_card(manifest: dict | None) -> str:
    if not manifest:
        return "<div class='job-card'><b>ジョブ未選択</b><p>新規処理または既存runを選択してください。</p></div>"
    overall = float(manifest.get("overall_progress", 0))
    stage = manifest.get("current_stage")
    stage_label = manifest.get("stages", {}).get(stage, {}).get("label", "待機")
    status = STATUS_LABELS.get(manifest.get("status"), manifest.get("status", "不明"))
    message = html.escape(str(manifest.get("message", "")))
    return f"""
    <div class="job-card">
      <div class="job-card-head"><b>{html.escape(manifest['job_id'])}</b><span>{status}</span></div>
      <div class="job-stage">{manifest.get('stage_number', 0)}/{manifest.get('stage_count', 6)} {html.escape(stage_label)} — 段階内 {float(manifest.get('stage_progress', 0)):.1f}%</div>
      <div class="job-progress"><div style="width:{overall:.2f}%"></div></div>
      <div class="job-overall">全体 {overall:.1f}%</div>
      <div class="job-times">経過 {_format_seconds(manifest.get('elapsed_seconds'))} ／ 残り目安 {_format_seconds(manifest.get('eta_seconds'))}</div>
      <p>{message}</p>
    </div>
    """


def _stage_rows(manifest: dict | None) -> list[list]:
    if not manifest:
        return []
    rows = []
    for stage_id, label, _ in STAGE_DEFINITIONS:
        stage = manifest["stages"][stage_id]
        rows.append(
            [
                f"{_stage_index(stage_id)}/6 {label}",
                STATUS_LABELS.get(stage["status"], stage["status"]),
                f"{float(stage['progress']) * 100:.1f}%",
                stage.get("message", ""),
            ]
        )
    return rows


def _stage_index(stage_id):
    return [item[0] for item in STAGE_DEFINITIONS].index(stage_id) + 1


def _job_choices():
    return [
        (
            f"{item['job_id']} | {STATUS_LABELS.get(item['status'], item['status'])} | {item['overall_progress']:.1f}%",
            item["job_id"],
        )
        for item in JOB_MANAGER.list_jobs()
    ]


def _settings(width, height, fps, max_chars, segmentation_mode, caption_model, default_template_id, encoder):
    return {
        "output_width": int(width),
        "output_height": int(height),
        "output_fps": int(fps),
        "max_chars": int(max_chars),
        "use_llm_captions": segmentation_mode == "llm",
        "caption_model": str(caption_model),
        "default_template_id": str(default_template_id),
        "video_encoder": str(encoder),
    }


def _start_job(source, is_local, width, height, fps, max_chars, segmentation_mode, caption_model, default_template_id, encoder):
    if not source:
        payload = get_preview_payload("")
        return None, gr.update(), _progress_card(None), "動画またはURLを指定してください。", payload, payload
    try:
        manifest = JOB_MANAGER.create_job(
            str(source),
            is_local=is_local,
            settings=_settings(
                width,
                height,
                fps,
                max_chars,
                segmentation_mode,
                caption_model,
                default_template_id,
                encoder,
            ),
        )
        payload = get_preview_payload(manifest["job_id"])
        return (
            manifest["job_id"],
            gr.update(choices=_job_choices(), value=manifest["job_id"]),
            _progress_card(manifest),
            "バックグラウンド処理を開始しました。画面を閉じてもrun状態は保存されます。",
            payload,
            payload,
        )
    except Exception as exc:
        payload = get_preview_payload("")
        return None, gr.update(), _progress_card(None), f"開始失敗: {exc}", payload, payload


def process_youtube(url, *settings):
    return _start_job(url, False, *settings)


def process_local_file(file_path, *settings):
    return _start_job(file_path, True, *settings)


def refresh_job_list(current_job):
    choices = _job_choices()
    values = [value for _, value in choices]
    value = current_job if current_job in values else (values[0] if values else None)
    return gr.update(choices=choices, value=value)


def select_existing_job(job_id):
    if not job_id:
        payload = get_preview_payload("")
        return None, _progress_card(None), "runを選択してください。", payload, payload
    try:
        manifest = JOB_MANAGER.get(job_id)
        payload = get_preview_payload(job_id)
        return job_id, _progress_card(manifest), manifest["message"], payload, payload
    except Exception as exc:
        payload = get_preview_payload("")
        return None, _progress_card(None), f"読込失敗: {exc}", payload, payload


def stop_job(job_id):
    if not job_id:
        return _progress_card(None), "停止するrunを選択してください。"
    try:
        manifest = JOB_MANAGER.cancel(job_id)
        return _progress_card(manifest), manifest["message"]
    except Exception as exc:
        return _progress_card(None), f"停止失敗: {exc}"


def resume_job(job_id):
    if not job_id:
        return _progress_card(None), "再開するrunを選択してください。"
    try:
        manifest = JOB_MANAGER.start(job_id, resume=True)
        return _progress_card(manifest), "完成済み段階を検証し、未完了段階から再開しました。"
    except Exception as exc:
        return _progress_card(None), f"再開失敗: {exc}"


def _manifest_results(manifest):
    run_dir = Path(manifest["run_dir"])
    project_path = run_dir / "caption_project.json"
    if not project_path.is_file():
        return None
    return {
        "run_dir": str(run_dir),
        "final_video_path": str(run_dir / "final_jumpcut_video.mp4"),
        "preview_proxy_path": str(run_dir / "preview_proxy.mp4"),
        "srt_path": str(run_dir / "captions.srt"),
        "ass_path": str(run_dir / "captions.ass"),
        "caption_project_path": str(project_path),
        "highlight_json_path": str(run_dir / "highlight.json"),
        "source_path": manifest.get("source"),
    }


def _highlight_text(path):
    if not path or not Path(path).is_file():
        return "ハイライト情報はまだありません。"
    try:
        with Path(path).open("r", encoding="utf-8") as file:
            highlight = json.load(file)
        return (
            f"【推論結果】\n時間: {highlight.get('start')}s 〜 {highlight.get('end')}s\n"
            f"理由: {highlight.get('reason')}"
        )
    except (OSError, json.JSONDecodeError):
        return "ハイライト情報を読み込めません。"


def poll_job(job_id, previous_preview_payload):
    if not job_id:
        payload = get_preview_payload("")
        return (
            _progress_card(None),
            [],
            "runを選択してください。",
            gr.update(interactive=False),
            gr.update(interactive=False),
            None,
            None,
            "ハイライト情報はまだありません。",
            None,
            payload,
            payload if payload != previous_preview_payload else gr.skip(),
        )
    try:
        manifest = JOB_MANAGER.get(job_id)
        results = _manifest_results(manifest)
        video_path = None
        srt_path = None
        highlight = "ハイライト情報はまだありません。"
        if results:
            if video_is_valid(results["final_video_path"]):
                video_path = results["final_video_path"]
            if Path(results["srt_path"]).is_file():
                srt_path = results["srt_path"]
            highlight = _highlight_text(results["highlight_json_path"])
        payload = get_preview_payload(job_id)
        return (
            _progress_card(manifest),
            _stage_rows(manifest),
            manifest["message"],
            gr.update(interactive=manifest.get("can_stop", False)),
            gr.update(interactive=manifest.get("can_resume", False)),
            video_path,
            srt_path,
            highlight,
            results,
            payload,
            payload if payload != previous_preview_payload else gr.skip(),
        )
    except Exception as exc:
        payload = get_preview_payload("")
        return (
            _progress_card(None),
            [],
            f"状態取得失敗: {exc}",
            gr.update(interactive=False),
            gr.update(interactive=False),
            None,
            None,
            "ハイライト情報はまだありません。",
            None,
            payload,
            payload if payload != previous_preview_payload else gr.skip(),
        )


def load_caption_editor(job_id):
    if not job_id:
        payload = get_preview_payload("")
        return [], gr.update(choices=[], value=None), payload, payload, "先にrunを選択してください。"
    try:
        manifest = JOB_MANAGER.get(job_id)
        results = _manifest_results(manifest)
        if not results:
            payload = get_preview_payload(job_id)
            return (
                [],
                gr.update(choices=[], value=None),
                payload,
                payload,
                "字幕プロジェクトの生成を待っています。",
            )
        project = load_caption_project(results["caption_project_path"])
        rows = project_to_rows(project)
        caption_ids = [row[0] for row in rows]
        payload = get_preview_payload(job_id)
        return (
            rows,
            gr.update(choices=caption_ids, value=caption_ids[0] if caption_ids else None),
            payload,
            payload,
            f"字幕{len(rows)}件を読み込みました。",
        )
    except Exception as exc:
        payload = get_preview_payload("")
        return [], gr.update(choices=[], value=None), payload, payload, f"字幕読込失敗: {exc}"


def save_highlight_feedback(results, verdict, corrected_start, corrected_end, comment):
    if not results:
        return "先に処理済みrunを選択してください。"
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
            return updated, f"字幕{caption_id}へ {template_id or 'デフォルト'} を設定しました。"
    return updated, "指定した字幕IDが見つかりません。"


def queue_edited_render(job_id, rows, default_template_id, width, height, fps, max_chars, encoder):
    if not job_id:
        return "先にrunを選択してください。"
    try:
        manifest = JOB_MANAGER.get(job_id)
        if manifest.get("can_stop"):
            return "処理中です。字幕を保存する前に停止してください。"
        run_dir = Path(manifest["run_dir"])
        project_path = run_dir / "caption_project.json"
        project = update_project_from_rows(
            load_caption_project(project_path),
            rows,
            default_template_id=default_template_id,
            width=width,
            height=height,
            fps=fps,
            max_chars=max_chars,
        )
        save_caption_project(project, project_path)
        write_ass_subtitles(project, run_dir / "captions.ass")
        JOB_MANAGER.update_settings(
            job_id,
            {
                "output_width": int(width),
                "output_height": int(height),
                "output_fps": int(fps),
                "max_chars": int(max_chars),
                "default_template_id": default_template_id,
                "video_encoder": encoder,
            },
        )
        JOB_MANAGER.start(job_id, resume=True, force_render=True)
        return "字幕編集を保存し、停止・再開可能な最終書き出しを開始しました。"
    except Exception as exc:
        return f"再レンダリング開始失敗: {exc}"


def load_template_for_edit(template_id):
    template = load_templates().get(template_id)
    if not template:
        return (None,) * 15 + ("テンプレートが見つかりません。",)
    use_custom_position = template["position_x"] is not None and template["position_y"] is not None
    return (
        template["id"], template["name"], template["font_name"], template["font_size"],
        template["primary_color"], template["outline_color"], template["bold"],
        template["italic"], template["outline"], template["shadow"], template["alignment"],
        template["margin_v"], use_custom_position, template["position_x"], template["position_y"],
        "読み込みました。組み込みテンプレートを保存すると複製されます。",
    )


def save_template_from_ui(template_id, name, font_name, font_size, primary_color, outline_color, bold, italic, outline, shadow, alignment, margin_v, use_custom_position, position_x, position_y):
    try:
        saved = save_user_template(
            {
                "id": template_id, "name": name, "font_name": font_name, "font_size": font_size,
                "primary_color": primary_color, "outline_color": outline_color, "bold": bold,
                "italic": italic, "outline": outline, "shadow": shadow, "alignment": alignment,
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
            f"テンプレート「{saved['name']}」を保存しました。プレビューで再読込してください。",
        )
    except Exception as exc:
        return gr.update(), gr.update(), gr.update(), template_id, f"保存失敗: {exc}"


def delete_template_from_ui(template_id):
    try:
        deleted = delete_user_template(template_id)
        if not deleted:
            return gr.update(), gr.update(), gr.update(), "対象が見つかりません。"
        return (
            gr.update(choices=_template_choices(), value="standard"),
            gr.update(choices=_template_choices(), value="standard"),
            gr.update(choices=_template_choices(include_default=True), value=""),
            "削除しました。",
        )
    except Exception as exc:
        return gr.update(), gr.update(), gr.update(), f"削除失敗: {exc}"


initial_template_choices = _template_choices()
initial_job_choices = _job_choices()

CSS = """
.job-card { border: 1px solid #444; border-radius: 10px; padding: 14px; background: #171717; }
.job-card-head { display:flex; justify-content:space-between; gap:12px; }
.job-stage,.job-overall,.job-times { margin-top:8px; }
.job-progress { height:14px; background:#333; border-radius:8px; overflow:hidden; margin-top:10px; }
.job-progress > div { height:100%; background:linear-gradient(90deg,#f05a24,#ff9b4a); transition:width .3s; }
"""

with gr.Blocks(title="YouTube Clip Automation") as app:
    active_job_id = gr.State(value=None)
    run_state = gr.State(value=None)
    template_edit_id = gr.State(value=None)
    preview_payload_state = gr.State(value=get_preview_payload(""))
    poll_timer = gr.Timer(1.0, active=True)

    gr.Markdown("# 🎬 YouTube 切り抜き自動化・字幕エディタ")
    gr.Markdown("処理はバックグラウンドジョブとして保存され、停止・再開・段階別進捗に対応します。")

    with gr.Accordion("出力・自動字幕設定", open=True):
        with gr.Row():
            output_width = gr.Number(value=1920, label="横解像度", minimum=320, maximum=7680)
            output_height = gr.Number(value=1080, label="縦解像度", minimum=240, maximum=4320)
            output_fps = gr.Number(value=60, label="FPS", minimum=1, maximum=240)
            max_chars = gr.Number(value=32, label="字幕の文字数上限", minimum=8, maximum=80)
        with gr.Row():
            segmentation_mode = gr.Dropdown(
                choices=[("高品質LLM自動分割（低速）", "llm"), ("ルールベース（高速）", "heuristic")],
                value="llm", label="字幕区切り方式",
            )
            caption_model = gr.Dropdown(
                choices=["qwen2.5:14b", "gemma3"], value="qwen2.5:14b",
                allow_custom_value=True, label="字幕分割LLM",
            )
            default_template = gr.Dropdown(
                choices=initial_template_choices, value="standard", label="デフォルト字幕テンプレート",
            )
            video_encoder = gr.Dropdown(
                choices=[("自動（NVENC優先）", "auto"), ("GPU NVENC", "h264_nvenc"), ("CPU libx264", "libx264")],
                value="auto", label="動画エンコーダー",
            )

    with gr.Row():
        job_selector = gr.Dropdown(choices=initial_job_choices, label="既存run")
        load_job_btn = gr.Button("runを読み込む")
        refresh_jobs_btn = gr.Button("一覧更新")
    progress_card = gr.HTML(value=_progress_card(None))
    with gr.Row():
        stop_btn = gr.Button("安全に停止", variant="stop", interactive=False)
        resume_btn = gr.Button("未完了段階から再開", variant="primary", interactive=False)
    stage_table = gr.Dataframe(
        headers=STAGE_HEADERS, datatype=["str"] * 4, type="array", interactive=False, value=[]
    )
    out_log = gr.Textbox(label="現在の状態", interactive=False)

    with gr.Tabs():
        with gr.Tab("動画処理"):
            with gr.Tabs():
                with gr.Tab("YouTubeから取得"):
                    yt_url = gr.Textbox(label="YouTube URL")
                    yt_btn = gr.Button("バックグラウンド処理を開始", variant="primary")
                with gr.Tab("ローカル動画"):
                    local_file = gr.Video(label="動画ファイル", sources=["upload"])
                    local_btn = gr.Button("バックグラウンド処理を開始", variant="primary")
            with gr.Row():
                out_video = gr.Video(label="完成動画", interactive=False)
                with gr.Column():
                    out_highlight = gr.Textbox(label="Ollama ハイライト提案", lines=6, interactive=False)
                    out_srt_file = gr.File(label="字幕SRT")

            gr.Markdown("### ハイライト提案へのフィードバック")
            feedback_verdict = gr.Radio(
                choices=[("良かった", "good"), ("悪かった", "bad"), ("区間を修正", "corrected")], label="評価"
            )
            with gr.Row():
                corrected_start = gr.Number(label="修正後の開始秒", minimum=0)
                corrected_end = gr.Number(label="修正後の終了秒", minimum=0)
            feedback_comment = gr.Textbox(label="編集メモ")
            feedback_btn = gr.Button("フィードバックを保存")
            feedback_status = gr.Textbox(label="保存結果")

        with gr.Tab("字幕編集・リアルタイムプレビュー"):
            gr.Markdown("プロキシ再生中に字幕・時刻・テンプレートを変更すると、再エンコードなしで表示へ反映されます。")
            load_captions_btn = gr.Button("字幕データとプレビューを読み込む／更新")
            realtime_preview = gr.HTML(
                value=get_preview_payload(""),
                html_template=PREVIEW_HTML_TEMPLATE,
                css_template=PREVIEW_CSS_TEMPLATE,
                js_on_load=PREVIEW_JS_ON_LOAD,
                server_functions=[get_preview_payload, save_preview_caption],
            )
            caption_table = gr.Dataframe(
                headers=CAPTION_HEADERS,
                datatype=["number", "number", "number", "str", "str"],
                type="array", interactive=True, wrap=True, max_height=520,
            )
            with gr.Row():
                caption_selector = gr.Dropdown(label="字幕ID")
                individual_template = gr.Dropdown(
                    choices=_template_choices(include_default=True), value="", label="個別テンプレート"
                )
                apply_template_btn = gr.Button("選択字幕へ適用")
            editor_status = gr.Textbox(label="編集状態")
            render_btn = gr.Button("表の編集を保存して最終書き出し", variant="primary")

        with gr.Tab("テンプレート管理"):
            template_selector = gr.Dropdown(
                choices=initial_template_choices, value="standard", label="読み込むテンプレート"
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
            with gr.Row():
                position_x = gr.Number(label="X座標（任意）", value=None)
                position_y = gr.Number(label="Y座標（任意）", value=None)
            with gr.Row():
                save_template_btn = gr.Button("新規保存／更新", variant="primary")
                delete_template_btn = gr.Button("ユーザーテンプレートを削除")
            template_status = gr.Textbox(label="テンプレート状態")

    common_settings = [
        output_width, output_height, output_fps, max_chars, segmentation_mode,
        caption_model, default_template, video_encoder,
    ]
    start_outputs = [
        active_job_id,
        job_selector,
        progress_card,
        out_log,
        preview_payload_state,
        realtime_preview,
    ]
    yt_btn.click(process_youtube, inputs=[yt_url] + common_settings, outputs=start_outputs)
    local_btn.click(process_local_file, inputs=[local_file] + common_settings, outputs=start_outputs)
    refresh_jobs_btn.click(refresh_job_list, inputs=active_job_id, outputs=job_selector)
    load_job_btn.click(
        select_existing_job,
        inputs=job_selector,
        outputs=[active_job_id, progress_card, out_log, preview_payload_state, realtime_preview],
    )
    stop_btn.click(stop_job, inputs=active_job_id, outputs=[progress_card, out_log])
    resume_btn.click(resume_job, inputs=active_job_id, outputs=[progress_card, out_log])

    poll_timer.tick(
        poll_job,
        inputs=[active_job_id, preview_payload_state],
        outputs=[
            progress_card, stage_table, out_log, stop_btn, resume_btn, out_video,
            out_srt_file, out_highlight, run_state, preview_payload_state, realtime_preview,
        ],
        show_progress="hidden",
    )
    load_captions_btn.click(
        load_caption_editor,
        inputs=active_job_id,
        outputs=[
            caption_table,
            caption_selector,
            preview_payload_state,
            realtime_preview,
            editor_status,
        ],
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
        queue_edited_render,
        inputs=[
            active_job_id, caption_table, default_template, output_width,
            output_height, output_fps, max_chars, video_encoder,
        ],
        outputs=editor_status,
    )

    template_field_outputs = [
        template_edit_id, template_name, font_name, font_size, primary_color,
        outline_color, bold, italic, outline_width, shadow, alignment, margin_v,
        use_custom_position, position_x, position_y, template_status,
    ]
    load_template_btn.click(
        load_template_for_edit, inputs=template_selector, outputs=template_field_outputs
    )
    save_template_btn.click(
        save_template_from_ui,
        inputs=[
            template_edit_id, template_name, font_name, font_size, primary_color,
            outline_color, bold, italic, outline_width, shadow, alignment, margin_v,
            use_custom_position, position_x, position_y,
        ],
        outputs=[template_selector, default_template, individual_template, template_edit_id, template_status],
    )
    delete_template_btn.click(
        delete_template_from_ui,
        inputs=template_edit_id,
        outputs=[template_selector, default_template, individual_template, template_status],
    )


if __name__ == "__main__":
    app.queue(default_concurrency_limit=8).launch(
        server_name="127.0.0.1",
        server_port=7860,
        allowed_paths=[str(RUNS_DIR)],
        css=CSS,
    )
