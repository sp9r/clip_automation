import gradio as gr
import os
import sys

# 親ディレクトリをパスに追加して pipeline をインポートできるようにする
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from pipeline import run_pipeline

def process_youtube(url):
    if not url:
        return None, None, "URLが入力されていません。", None
    try:
        results = run_pipeline(url, is_local_file=False)
        return format_results(results)
    except Exception as e:
        return None, None, "エラーが発生しました", f"Error: {str(e)}"

def process_local_file(file_path):
    if not file_path:
        return None, None, "ファイルが選択されていません。", None
    try:
        results = run_pipeline(file_path, is_local_file=True)
        return format_results(results)
    except Exception as e:
        return None, None, "エラーが発生しました", f"Error: {str(e)}"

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
            
    return video_path, srt_path, highlight_text, "処理が正常に完了しました。"

# Gradio インターフェースの構築
with gr.Blocks(title="YouTube Clip Automation") as app:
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

    # ボタンのイベント紐付け
    yt_btn.click(
        fn=process_youtube,
        inputs=yt_url,
        outputs=[out_video, out_srt_file, out_highlight, out_log]
    )
    
    local_btn.click(
        fn=process_local_file,
        inputs=local_file,
        outputs=[out_video, out_srt_file, out_highlight, out_log]
    )

if __name__ == "__main__":
    app.launch(server_name="127.0.0.1", server_port=7860)
