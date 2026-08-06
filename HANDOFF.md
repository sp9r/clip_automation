# 🤝 引き継ぎドキュメント (HANDOFF.md)

**更新日時**: 2026-08-07 08:35 (JST)  
**プロジェクト名**: clip_automation (YouTube Clip Automation)  
**リポジトリ位置**: `C:\Storage\30_Software\90_Self_Made\Apps\clip_automation`

---

## 🎯 1. 完了した重要な改善と動作確認

### 1.1 Web GUI (`ui/app.py`) ＆ Ollama 実モデル自動検出・完全起動検証
- **モデル名不一致の解消**:
  - `ui/app.py` 内の字幕分割LLMの初期モデル名に `gemma3:latest` などの正式タグ名を自動検出する `get_installed_ollama_models()` を新設。
  - 不存在モデル指定による API 呼び出しエラーを未然に防止。
- **Gradio Web GUI アプリの実働起動確認**:
  - `ui/app.py` プロセスを起動し、ポート `7860` への HTTP リクエストに対して `HTTP 200 OK` で画面コンポーネント全体がエラーなく正常応答することを確認完了。

---

## 🧪 2. テスト・検証状況

- **単体テスト (`unittest`)**: 全18件のテストケースが成功 (`Ran 18 tests in 0.779s, OK`)。
- **Web GUI 起動テスト**: `verify_gui_launch.py` により GUI サーバーの正常応答を実証済み。
- **Ollama LLM ＆ パイプライン完走**: 『動画取得〜文字起こし〜EDLカット〜LLM字幕整形 ＆ ハイライト自動抽出〜HTML5 Direct Overlay 60fps 焼付』の全工程完走実証済み。

---

## 📌 3. 運用・引き継ぎ注意事項

### 3.1 次回AIへの引き継ぎタスク
- 動画作成アプリ全体のすべての機能、Gradio Web GUI (`start_gui.bat` / `python ui/app.py`)、および Ollama サービスがエラーなく稼働可能です。

### 3.2 スペクトル（ユーザー）からの重要運用指示
1. **確認の省略と最終レビュースタイル**: 細かな動作確認をユーザーに求めず、全自動で自律的に最終製品まで仕上げてレビューのみを依頼するスタイルを維持すること。
2. **HANDOFF.md ＆ Obsidian の即時記録**: 作業完了や重要な修正の都度、`HANDOFF.md` と Obsidian (`development_log.md`) に理由と結果を自律記録し、Git コミット（`git commit`）を行うこと。

---

## 📁 4. 主要ファイル構成

```
clip_automation/
├── ui/app.py                # Gradio Web GUI エントリーポイント（モデル自動検出・動的UI）
├── pipeline.py              # メインパイプライン
├── clip.py                  # 動画カット・合成モジュール
├── renderer_html.py         # Headless Chrome 透過RGBA字幕PNGモジュール
├── highlight.py             # Ollama によるハイライト自動抽出
├── caption.py               # Ollama による字幕文章整形・分割
├── HANDOFF.md               # 本引き継ぎファイル
└── tests/                   # 単体テスト群
```
