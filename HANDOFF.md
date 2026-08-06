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
- `feedback.py`: UI上の採用・不採用・区間修正・編集メモを `data/feedback_log.json` へ保存し、次回のOllamaプロンプトへ注入
- `runtime.py`: Windows仮想環境内のCUDA 12 cuBLAS/cuDNN DLLを自動検出
- `ui/app.py`: GradioベースのWeb UI。動画処理とハイライト評価・修正に対応

## ✅ 完了済みの実装 (Phase 1〜2)
- [x] CLIからのパイプライン実行（ジャンプカット＋スマート字幕の自動付与）
- [x] ディレクトリのタイムスタンプ管理対応
- [x] ローカル動画ファイルへの対応
- [x] Gradioを用いたWebアプリUIの実装
- [x] Windows CUDA 12ランタイムの自動探索と依存関係の再現可能化
- [x] ハイライト候補の採用・不採用・区間修正・編集メモの保存
- [x] 保存済みフィードバックの次回Ollama推論への注入
- [x] 同一秒の複数実行でもrunディレクトリが衝突しない処理

## 🧪 2026-08-06 実動作検証

- 元データ: `data/runs/20260806_144133/video_9jP4gg_JL4I.mp4`（約35分26秒）
- 短縮サンプル: 元動画の60秒地点から45秒を抽出。冒頭固定ではなく、Whisperで **5セグメント・119語・188文字** の連続発話を確認して採用。
- E2E実行: `data/runs/20260806_152026/`
  - Whisper `large-v3` / CUDA: 成功
  - EDL: 5区間
  - 字幕: 12ブロック
  - 完成動画: 25.54秒 / H.264 1280x720 + AAC / 全フレーム復号成功
  - Ollama `gemma3`: 7.1〜15.6秒の候補をJSON出力
  - 字幕焼き込み: 接触シートで目視確認
- 自動テスト: `python -m unittest discover -s tests -v` で6件成功
- Web UI: `http://127.0.0.1:7860/` がHTTP 200を返すことを確認後、検証プロセスを停止
- 修正した不具合: RTX 3060は認識されていたが `cublas64_12.dll` 不足でWhisperが停止していた。`requirements.txt` にCUDA 12向けcuBLAS/cuDNNを追加し、`runtime.py` でDLL探索パスを設定して解消。

## 🚀 次のタスク (Next Actions)
引き継いだAIは、以下のタスク（Phase 2以降）に着手してください：

1. **サムネイル生成 (Phase 3)**:
   `thumbnail.py` を実装し、Pillowを用いてハイライトシーンのフレーム画像にタイトル文字を合成する機能。
2. **YouTube 自動投稿 (Phase 4)**:
   `upload.py` を実装し、YouTube Data API v3 OAuthを用いて生成結果をアップロードする機能。
3. **UIの拡張**:
   Phase 3・4の機能を `ui/app.py` に組み込む。
4. **フィードバック品質改善**:
   サンプルを蓄積し、動画ジャンルや話題が異なる過去評価をどこまでプロンプトへ含めるか評価する。

## ⚠️ 実行・開発環境の注意事項
- GPU: **RTX 3060 12GB** (`faster-whisper` CUDA実行可能、`Ollama` 動作可能)
- Windowsでは `uv pip install -r requirements.txt` でCUDA 12向けcuBLAS/cuDNNも導入する。GPU列挙だけで完了扱いにせず、短い発話動画で文字起こし完走まで確認する。
- テスト用区間は先頭固定にしない。Whisper結果に発話語がない区間は明示エラーとし、発話密度を確認してからE2Eへ使う。
- ログ記録: Obsidian側にも進捗を記録する運用です (`C:\Storage\10_Documents\50_AI\obsidian\30_Projects_and_Ideas\development_log.md` 等)
