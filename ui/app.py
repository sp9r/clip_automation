import gradio as gr
import os
import sys

# 親ディレクトリをパスに追加して pipeline をインポートできるようにする
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from pipeline import run_pipeline
from feedback import record_feedback

def process_youtube(url):
    if not url:
        return None, None, "URLが入力されていません。", None, None
    try:
        results = run_pipeline(url, is_local_file=False)
        return format_results(results)
    except Exception as e:
        return None, None, "エラーが発生しました", f"Error: {str(e)}", None

def process_local_file(file_path):
    if not file_path:
        return None, None, "ファイルが選択されていません。", None, None
    try:
        results = run_pipeline(file_path, is_local_file=True)
        return format_results(results)
    except Exception as e:
        return None, None, "エラーが発生しました", f"Error: {str(e)}", None

def format_results(results):
    video_path = results["final_video_path"]
    srt_path = results["srt_path"]
    
    # ハイライト情報を読み込んでUIに表示する
    highlight_text = "ハイライト情報が生成されませんでした。"
    if os.path.exists(results["highlight_json_path"]):
        import json
        with open(results["highlight_json_path"], 'r', encoding='utf-8') as f:
            try:
                hl = json.load(f)
                highlight_text = f"【推論結果】\n時間: {hl.get('start')}s 〜 {hl.get('end')}s\n理由: {hl.get('reason')}"
            except json.JSONDecodeError:
                highlight_text = "ハイライト情報の解析に失敗しました。"
            
    return video_path, srt_path, highlight_text, "処理が正常に完了しました。", results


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

    import json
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

# Gradio インターフェースの構築
with gr.Blocks(title="YouTube Clip Automation") as app:
    run_state = gr.State(value=None)
    gr.Markdown("# 🎬 YouTube 切り抜き自動化システム")
    gr.Markdown("動画から無音とフィラー（あー、えー等）を自動でカットし、読みやすい字幕（テロップ）を付けた動画を生成します。")
    
    with gr.Tabs():
        with gr.Tab("YouTubeから取得"):
            yt_url = gr.Textbox(label="YouTube URL", placeholder="https://www.youtube.com/watch?v=...")
            yt_btn = gr.Button("自動カット＆字幕生成を開始", variant="primary")
            
        with gr.Tab("ローカル動画を選択"):
            local_file = gr.Video(label="動画ファイルをアップロード", sources=["upload"])
            local_btn = gr.Button("自動カット＆字幕生成を開始", variant="primary")

    gr.Markdown("---")
    gr.Markdown("## プレビュー・出力")
    with gr.Row():
        with gr.Column(scale=2):
            out_video = gr.Video(label="完成動画 (ジャンプカット＋字幕)", interactive=False)
        with gr.Column(scale=1):
            out_highlight = gr.Textbox(label="🤖 Ollama ハイライト提案", lines=5, interactive=False)
            out_srt_file = gr.File(label="生成された字幕 (SRT) のダウンロード", interactive=False)
            out_log = gr.Textbox(label="実行ログ/ステータス", interactive=False)

    gr.Markdown("## ハイライト提案へのフィードバック")
    gr.Markdown("評価は次回以降のOllamaハイライト推論へ自動反映されます。")
    with gr.Row():
        feedback_verdict = gr.Radio(
            choices=[
                ("良かった", "good"),
                ("悪かった", "bad"),
                ("区間を修正", "corrected"),
            ],
            label="評価",
        )
        corrected_start = gr.Number(label="修正後の開始秒", minimum=0)
        corrected_end = gr.Number(label="修正後の終了秒", minimum=0)
    feedback_comment = gr.Textbox(
        label="編集メモ",
        placeholder="例: 話題の導入を3秒長く残す",
        lines=2,
    )
    feedback_btn = gr.Button("フィードバックを保存")
    feedback_status = gr.Textbox(label="保存結果", interactive=False)

    # ボタンのイベント紐付け
    yt_btn.click(
        fn=process_youtube,
        inputs=yt_url,
        outputs=[out_video, out_srt_file, out_highlight, out_log, run_state]
    )
    
    local_btn.click(
        fn=process_local_file,
        inputs=local_file,
        outputs=[out_video, out_srt_file, out_highlight, out_log, run_state]
    )

    feedback_btn.click(
        fn=save_highlight_feedback,
        inputs=[
            run_state,
            feedback_verdict,
            corrected_start,
            corrected_end,
            feedback_comment,
        ],
        outputs=feedback_status,
    )

if __name__ == "__main__":
    app.launch(server_name="127.0.0.1", server_port=7860)
