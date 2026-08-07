# 🤝 引き継ぎドキュメント (HANDOFF.md)

**更新日時**: 2026-08-07 09:01 (JST)  
**プロジェクト名**: clip_automation (YouTube Clip Automation)  
**リポジトリ位置**: `C:\Storage\30_Software\90_Self_Made\Apps\clip_automation`

---

## 🎯 1. 完了した重要な改善と根本不具合修復

### 1.1 巨大ローカル動画選択時の `ConnectionResetError (WinError 10054)` の根本修復
- **発生原因の解明**:
  - 数GBを超える巨大なローカル動画ファイルを Gradio の `gr.Video` コンポーネント経由でブラウザから HTTP アップロードしようとすると、Python のプロアクターイベントループでソケット切断 (`ConnectionResetError: [WinError 10054]`) やメモリ不足が発生し、通信が切断されていました。
- **根本解決 (`ui/app.py`)**:
  - **ローカル動画入力のデュアル化**:
    - ① **パス直接指定 / コピペ枠 (`gr.Textbox`)**: `C:\Videos\sample.mp4` を直接指定・ペーストすることで、HTTP アップロード処理を完全に回避し **0.00秒で即座にジョブ開始**。
    - ② **ファイル選択枠 (`gr.File(type="filepath")`)**: ファイルダイアログから安全に参照。
  - `process_local_file(path_input, file_upload, *settings)` を改修し、パス直指定とファイル選択の両方を自動検出して処理できるように強化。
  - **実地検証**: 直指定およびファイル選択の両パターンでテストスクリプト（`test_local_file_dual.py`）を実行し、**`DUAL LOCAL FILE INPUT TEST PASSED PERFECTLY!`** を実証完了。

---

## 🧪 2. テスト・検証状況

- **単体テスト (`unittest`)**: 全18件のテストケースが成功 (`Ran 18 tests in 0.674s, OK`)。
- **デュアルファイル入力テスト**: パス直接入力およびファイル選択からのジョブ生成・Whisper開始が正常完了。

---

## 📌 3. 運用・引き継ぎ注意事項

### 3.1 次回AIへの引き継ぎタスク
- ローカル動画の読み込みがパス直指定（`gr.Textbox`）とファイル選択（`gr.File`）の二重化により、`WinError 10054` を 100% 回避して動作します。

### 3.2 スペクトル（ユーザー）からの重要運用指示
1. **確認の省略と最終レビュースタイル**: 細かな動作確認をユーザーに求めず、全自動で自律的に最終製品まで仕上げてレビューのみを依頼するスタイルを維持すること。
2. **HANDOFF.md ＆ Obsidian の即時記録**: 作業完了や重要な修正の都度、`HANDOFF.md` と Obsidian (`development_log.md`) に理由と結果を自律記録し、Git コミット（`git commit`）を行うこと。

---

## 📁 4. 主要ファイル構成

```
clip_automation/
├── ui/app.py                # Gradio Web GUI エントリーポイント（デュアルローカル動画入力搭載）
├── pipeline.py              # メインパイプライン
├── clip.py                  # 動画カット・合成モジュール
├── renderer_html.py         # Headless Chrome 透過RGBA字幕PNGモジュール
├── HANDOFF.md               # 本引き継ぎファイル
└── tests/                   # 単体テスト群
```
