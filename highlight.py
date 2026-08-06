import json
import urllib.request
import urllib.error
import re
import os

def analyze_highlights(clean_transcript_json: str, output_highlight_json: str):
    """
    クリーンな文字起こしをOllama (gemma3) に送信し、
    最も盛り上がる・切り抜きに適した区間（最大60秒）を推論させる。
    """
    with open(clean_transcript_json, 'r', encoding='utf-8') as f:
        segments = json.load(f)
        
    if not segments:
        print("文字起こしデータが空です。")
        return
        
    # 文字起こしデータをLLM用に整形
    transcript_text = ""
    for seg in segments:
        start_str = f"{seg['start']:.1f}s"
        transcript_text += f"[{start_str}] {seg['text']}\n"
        
    # トークン制限対策: 最初の数千文字に切り詰める等が必要な場合があるが、
    # 今回はローカルモデルなので一旦そのまま送信する。
    # あまりに長い場合はクリップ処理に失敗するため、適宜カットする。
    max_chars = 4000
    if len(transcript_text) > max_chars:
        print(f"文字起こしが長いため、最初の{max_chars}文字のみで判定します。")
        transcript_text = transcript_text[:max_chars]
        
    prompt = f"""
あなたはプロのYouTube動画編集者です。
以下の動画の文字起こしデータ（タイムスタンプ付き）を読み、最も視聴者の興味を引く、
面白くて盛り上がっているシーンを「1つだけ（最大60秒以内）」選んでください。

出力フォーマット（必ず以下のJSON形式のみを出力してください。それ以外の文章は不要です）:
{{
  "start": 開始秒数（数値）,
  "end": 終了秒数（数値）,
  "reason": "選んだ理由（日本語で）"
}}

文字起こしデータ:
{transcript_text}
"""

    data = {
        "model": "gemma3",
        "prompt": prompt,
        "stream": False,
        "format": "json" 
    }
    
    req = urllib.request.Request(
        "http://localhost:11434/api/generate",
        data=json.dumps(data).encode('utf-8'),
        headers={'Content-Type': 'application/json'}
    )
    
    print("Ollama (gemma3) によるハイライト抽出を実行中...")
    try:
        with urllib.request.urlopen(req) as response:
            result = json.loads(response.read().decode('utf-8'))
            response_text = result.get("response", "")
            
            # JSON部分を抽出
            json_match = re.search(r'\{.*\}', response_text, re.DOTALL)
            if json_match:
                highlight_data = json.loads(json_match.group(0))
                
                os.makedirs(os.path.dirname(output_highlight_json) or '.', exist_ok=True)
                with open(output_highlight_json, 'w', encoding='utf-8') as f:
                    json.dump(highlight_data, f, ensure_ascii=False, indent=2)
                    
                print(f"ハイライト抽出完了: {highlight_data.get('start')}s - {highlight_data.get('end')}s")
                print(f"理由: {highlight_data.get('reason')}")
                print(f"保存先: {output_highlight_json}")
            else:
                print("JSONフォーマットで回答を取得できませんでした。")
                print("生の回答:", response_text)
                
    except urllib.error.URLError as e:
        print(f"Ollamaサーバーへの接続に失敗しました: {e}")
        print("Ollamaが起動しているか確認してください。")
    except Exception as e:
        print(f"エラーが発生しました: {e}")

if __name__ == "__main__":
    import sys
    if len(sys.argv) > 2:
        analyze_highlights(sys.argv[1], sys.argv[2])
    else:
        print("Usage: python highlight.py <clean_transcript.json> <output_highlight.json>")
