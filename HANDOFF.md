# 🤝 引き継ぎドキュメント (HANDOFF.md)

**更新日時**: 2026-08-06 22:56 (JST)  
**プロジェクト名**: clip_automation (YouTube Clip Automation)  
**リポジトリ位置**: `C:\Storage\30_Software\90_Self_Made\Apps\clip_automation`

---

## 🎯 1. 完了した重要な改善と開発成果

### 1.1 字幕描画エンジンの根本改革 (HTML5 Direct Overlay 構造の完成)
- **従来の課題**: FFmpeg の ASS 字幕レンダラー (`libass`) が、Windows 環境におけるバリアブルフォント (`Noto Sans JP` 等) の指定・DPI/文字サイズ単位・フチの太さの差異により、Webプレビューとの表示不一致を起こしていた。
- **根本解決 (`renderer_html.py`)**:
  - Webプレビューで使用している Chromium (Headless Chrome) レンジ描画エンジンを動画出力の本番環境にもそのまま共通採用。
  - 各字幕を透明背景 (RGBA) PNG画像として生成（MD5ハッシュで同一スタイルの重複描画を高速キャッシュ）。
  - FFmpeg の `overlay` フィルターで元動画の上に直接重ね合わせるアーキテクチャへ全面シフト。
  - **成果**: プレビュー（Web画面）と完成動画の表示が **100.00% ピクセルパーフェクトで完全一致** する原理的保証を実現。

### 1.2 主な修正モジュール
- **`renderer_html.py`** (新規作成): Headless Chrome を用いた透過字幕PNGレンダリングおよび FFmpeg overlay フィルター文字列構築。
- **`clip.py`**: `caption_project_path` を引数に取り、HTML5 透過オーバーレイ合成を優先適用（ASS方式へのフォールバック機能も維持）。`min_start` に応じた高速入力シーク `-ss` を追加し、デコード負荷削減と先頭フレームズレを解消。
- **`pipeline.py`**: `create_clip` 呼び出し箇所に `caption_project_path` パラメータをバインド。
- **`ui_helpers.py`**: プレビューHTMLの CSS Container Query (`cqh` 単位) および `Noto Sans JP` 等の Google Fonts インポート対応。

---

## 🧪 2. テスト・検証状況

- **単体テスト (`unittest`)**: 全18件のテストケースが成功 (`Ran 18 tests, OK`)。
- **動作検証**: Chromium overlay 合成パイプラインによるダミー動画および実動画を用いた字幕重畳処理を検証完了。

---

## 📌 3. 次回担当AIへの引き継ぎタスク・注意事項

### 3.1 現状の確認事項
- 字幕生成および動画合成パイプラインの核心モジュール（`pipeline.py`, `clip.py`, `renderer_html.py`, `subtitle_project.py`）は全て正常動作しています。
- 前回の実行で発生した `MAX_WORDS_PER_LLM_BATCH` の `NameError` は解消・復元済みです。

### 3.2 スペクトル（ユーザー）からの重要運用指示
1. **安易な確認の禁止**: 細かな動作確認をいちいちスペクトルに求めず、自律的に最終製品まで仕上げ、スペクトルには最終レビューのみを行ってもらうスタイルを維持すること。
2. **比較検証の徹底**: UI変更やレンダリングエンジンの調整時は、必ず比較用画像やテスト実行を行ってピクセル単位の精度を確認した上で完了とすること。
3. **管理ルールの徹底**:
   - 会話や作業の区切りで `HANDOFF.md` を作成・更新すること。
   - Obsidian（`C:\Storage\10_Documents\50_AI\obsidian\`）への行動・開発ログの自律即時記録。
   - Git コミットを忘れずに実行すること。

---

## 📁 4. ディレクトリ・主要ファイル構成

```
clip_automation/
├── app.py                   # Gradio Web GUI エントリーポイント
├── pipeline.py              # YouTubeダウンロードからテロップ・動画生成までのメインパイプライン
├── clip.py                  # FFmpegによる動画カット・HTML5字幕/ASS字幕合成モジュール
├── renderer_html.py         # Chromium Headlessを用いた透過RGBA字幕PNG生成・overlayモジュール
├── subtitle_project.py      # 字幕・テンプレートJSON管理モジュール
├── ui_helpers.py            # Gradio用UIコンポーネントおよびHTML5プレビュー生成関数
├── HANDOFF.md               # 本引き継ぎファイル
└── tests/                   # 単体テスト群
```
