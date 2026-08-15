# Stage 8: Parallel Auto Processing

2026-08-16時点のAuto Captionでは、`spectra_auto_processing_worker.py`をparallel-capable orchestratorとして追加した。既存の`spectra_caption_worker.py`のStage 2責務と`edit_project.v1`境界は変更していない。

## 実行順序

1. 選択clipのsource rangeをFFmpegでmono/16kHz WAVへ一度だけ抽出する。
2. 同じ準備済みWAVに対して、Whisper文字起こしとFFmpeg `silencedetect`の無音信号解析を`ThreadPoolExecutor(max_workers=2)`で開始する。
3. 無音解析はWhisper word gapを使わず先に音声信号だけを検出する。
4. Whisper完了後、raw word intervalをspeech protectionとして後段適用する。
5. caption resultは`auto-caption.result.v1`のまま、silence resultは別のpath-free `silence_analysis.json`へ保存する。

parallel orchestratorが見つからない環境では、video_editorは従来のcaption workerへfallbackし、字幕生成を止めない。

## cancel / failure

- 親のAbortはcaption workerとsilence FFmpeg処理へ同じcancel eventとして伝播する。
- 一時WAV、transcript、caption result、silence resultは成功時だけatomic publishする。
- 途中失敗・cancelではpartial resultをsuccess扱いにしない。
- silence解析失敗はAuto Caption全体の結果を公開せず、Timeline apply前に停止する。
- `silence_analysis.json`のsettings・integer microseconds・diagnosticsはvideo_editor側で再検証する。

## Progress

worker progressには`preparing`、`transcribing`、`silence_analyzing`、`segmenting`、`completed`を使用する。video_editor UIはそれぞれ「音声準備」「文字起こし」「無音解析」「字幕区切り」「字幕配置」と表示する。Timeline適用はworker成功後の既存atomic history transactionで行う。

## Benchmark

生成済み日本語QA media `stage8-ja.mp4`の先頭10秒、rule segmentation、GPU `large-v3`で同一range extractionを含めて測定した。

| mode | wall time |
|---|---:|
| serial: extract → Whisper/caption → silence | 9,430.9 ms |
| parallel: one extract → Whisper/caption ∥ silence | 8,081.4 ms |

parallelは約14.3%短縮し、採用条件を満たした。測定結果はGPU使用率やモデル品質の合否ではなく、wall time短縮の判断にのみ使用する。

## 非対象

- filler removal
- Whisper word gapをsilence authorityにすること
- planning、highlight、render、publish
- video_editorからclip_automation Python moduleをimportすること
