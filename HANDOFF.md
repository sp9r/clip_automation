# 🎬 YouTube Clip Automation - Handoff Guide

> **【次期AI担当者へ】**
> プロジェクトを引き継ぐ際は、まずこの `HANDOFF.md` を読み、現在の状態と次のタスクを把握してください。
> （コード変更を行った場合は、必ずこのファイルも最新の状態に更新してください）

## 📂 プロジェクト構成と現状のアーキテクチャ
- `pipeline.py`: コアの処理フロー。実行ごとに `data/runs/YYYYMMDD_HHMMSS/` フォルダを生成し、動画・文字起こし・字幕ファイルが上書きされない設計になっています。ローカル動画ファイルとYouTube URLの両方に対応済み。
- `download.py`: yt-dlp による動画取得
- `transcribe.py`: faster-whisper による音声認識（単語レベルタイムスタンプ取得、VAD内蔵）
- `jumpcut.py`: 無音区間とフィラー（「あー」「えー」等）を除去した Edit Decision List (EDL) と、タイムスタンプ再計算済みのクリーンな文字起こしを生成
- `caption.py`: 最大20文字・句読点ベースで分割されるスマート字幕（SRT）を生成
- `clip.py`: FFmpeg (`filter_complex_script`) を用いた高速ジャンプカットと字幕焼き込み
- `highlight.py`: Ollama (`gemma3`) にクリーン文字起こしデータを渡し、最も盛り上がる区間（最大60秒）を推論
- `ui/app.py`: Gradioベースの使いやすいWeb UI

## ✅ 完了済みの実装 (Phase 1 & Phase 1.5)
- [x] CLIからのパイプライン実行（ジャンプカット＋スマート字幕の自動付与）
- [x] ディレクトリのタイムスタンプ管理対応
- [x] ローカル動画ファイルへの対応
- [x] Gradioを用いたWebアプリUIの実装

## 🚀 次のタスク (Next Actions)
引き継いだAIは、以下のタスク（Phase 2以降）に着手してください：

1. **フィードバックループ (Phase 2)**: 
   Ollamaが推論したハイライト結果に対して、ユーザーがUI上で「良かった/悪かった/修正した」情報を `data/feedback_log.json` に保存し、次回のLLMプロンプトに動的注入して精度を上げる機能の実装。
2. **サムネイル生成 (Phase 3)**:
   `thumbnail.py` を実装し、Pillowを用いてハイライトシーンのフレーム画像にタイトル文字を合成する機能。
3. **YouTube 自動投稿 (Phase 4)**:
   `upload.py` を実装し、YouTube Data API v3 OAuthを用いて生成結果をアップロードする機能。
4. **UIの拡張**:
   上記2, 3の機能を `ui/app.py` に組み込む。

## ⚠️ 実行・開発環境の注意事項
- GPU: **RTX 3060 12GB** (`faster-whisper` CUDA実行可能、`Ollama` 動作可能)
- ログ記録: Obsidian側にも進捗を記録する運用です (`C:\Storage\10_Documents\50_AI\obsidian\30_Projects_and_Ideas\development_log.md` 等)
