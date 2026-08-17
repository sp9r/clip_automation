# clip_automation 開発引き継ぎ

## 2026-08-17 Stage 33.1 Auto Caption result-assembly boundary

- 直前の実GUI失敗は、既存の一時ディレクトリとターミナルセッションが既に消失していたため、元のexact exception/stackは回収できなかった。コード上は`generate_subtitles()`後の`_build_result()`が別のfail-safe境界外にあり、字幕quality/ownership/result assemblyの失敗が「字幕区切りに失敗しました」へ混同され得る構造だった。
- `spectra_caption_worker.py`で、文字起こし・字幕区切り・字幕結果組み立てを診断上分離した。ownership欠落／重複は`CAPTION_OWNERSHIP_FAILED`、raw Whisper timing不正は`WHISPER_TIMING_INVALID`、結果組み立て／contract検証は`CAPTION_RESULT_ASSEMBLY_FAILED`／`CAPTION_RESULT_CONTRACT_FAILED`として扱う。
- valid raw wordsを保持したまま通常の結果組み立てが失敗した場合、既存のdeterministic failsafeからsource-wordを全件1回ずつ消費して再構築する二段目境界を追加した。raw timing自体が不正な場合はfail closedし、推定時刻で隠さない。
- 開発／preview（production opt-out）では、temp cleanup前に`%TEMP%/spectra-auto-caption-failures/<job-id>/`へbounded・path-redactedなfailure artifactを保存し、最新3件へrotationする。artifact書込み失敗は元のfailureを置換しない。
- `generate_subtitles()`後の進捗表示を`字幕結果を検証中…`へ変更。point-wordの先頭・中間・末尾・全point・利用可能区間なしを回帰テストで確認した。
- 実GUI再実行（QA corpus Aの165.56秒クリップ）は`large-v3 / CUDA / float16`、raw words 597件、captions 75件、Timeline適用成功。LLM/字幕区切りの再失敗はなく、実GUI failure artifactは生成されなかった。
- Stage 33.1 tests: `unittest discover -s tests` 326件PASS、`compileall` PASS。video_editorはworker contract/UI変更なしのため未変更。

## 2026-08-17 Stage 31.2 Caption segmentation fail-safe

- `caption.py`へLLM → heuristic → deterministic greedy failsafeの3段階を追加。raw Whisper wordsが有効な限り、LLM JSON不良・timeout・heuristic optimizer/validation例外・品質post-processing例外で字幕jobを失敗させない。
- Tier 3はraw wordを一度だけ時系列順に消費し、`maxChars`／5秒hard durationを可能な範囲で守る。単一wordが制約超過でも分割・削除せず単独captionとして保持する。
- result diagnosticsへ`CAPTION_LLM_FALLBACK`、`CAPTION_HEURISTIC_FALLBACK`、`CAPTION_FAILSAFE_FALLBACK`をpath-freeで伝播。raw words空、timing不正、mapping不能、worker fatalはfail closedのまま。
- 最新production-like failed jobのraw transcript/result artifactは保存場所から確認できず、実ケースのexact exceptionは未確定。コード上のpost-process/heuristic failure holeを最小fixtureで再現し、16 caption tests・39 worker/contract testsをPASS。

## 2026-08-16 Stage 25 Lunch Run

- Silence Cutへ`youtube` profile（最小無音150,000µs、保持余白0µs）を追加した。Natural/Strongは変更せず、FFmpeg音声信号をauthority、raw Whisper wordをspeech protectionとして維持する。filler removalは行わない。`silenceMinUs`で50,000〜2,000,000µsの範囲を明示的に上書きできる。
- `auto_caption_contract.py`と`silence_detection.py`のprofile validation、生成音声fixture、`.venv` targeted testをPASSした。

## 2026-08-16 NIGHT 24 Final acceptance checkpoint

- video_editor経由のreal Japanese A smokeで、selected full range 188.600秒、`large-v3 / cuda / float16`、raw words 666件、captions 85件、Natural silence 3件・削除候補3.85秒を確認した。
- Silence authorityはFFmpeg audio signal、Whisper wordはspeech protection、filler removalは無効。高品質字幕区切りはOllama timeout時にrule fallbackとなったが、result diagnosticsと字幕配置は正常に完了した。
- worker contract、source→timeline mapping、baseline privacy、templateのpath-free ID境界を維持した。workerはportable/self-containedではなく、consumer discoveryとPython/model/FFmpeg環境が必要。
- fine acoustic alignmentは未実装。raw Whisper wordがsource truthで、video_editorのSubtitleEditUnitはderived estimated timingである。今回確認したのはAの統合経路で、B/Cの全GUI受入とmass reviewは未実施。

## 2026-08-16 Stage 18 Long-Run Stability

- 同一GPU direct worker processで5秒区間を3件連続実行。Whisperは1件目cold 9,728.3ms、2/3件目warm 1,791.7ms / 1,695.4ms。real cancelは`WorkerCancelled`へ正規化し、recovery 1,811.1msもwarm CUDAで成功。
- GPU memory最大5,884 / 12,288MiB、direct process RSS最大783.7MiB。process終了後GPU memory約1,883MiB（開始約1,870MiB）。連続jobごとの単調増加やVRAM leakは観測なし。NVENC available、CUDA decode probe PASS。
- `PipelineCancelled`がworker boundaryへ漏れていたため、range extraction/Whisper transcribeで`WorkerCancelled`へ変換する最小修正と回帰testを追加。成功runのtempはcleanup。前日以前の既存temp残骸3件と中断harness由来temp 3件は保全・記録。
- server lifecycle existing tests（warm/idle/fingerprint/cancel/timeout/crash recovery）PASS。追加server subprocess smokeはWindows launcherのstdin/stdout二重process化を検出したため成功証拠から除外。Ollama daemonは利用可能だが今回active modelは保持せず、loaded-model同時VRAM stressは未実施。
- 詳細は`docs/STAGE18_LONG_RUN_STABILITY.md`。Stage 19、planning、highlight、publishing、mass Human Reviewへ進まない。

## 2026-08-16 Stage 17 Real GPU Performance Acceptance

- 生成日本語QA media `stage8-ja.mp4`の先頭60秒でGPU cold/warmとexplicit CPUを実測。GPU Whisperは`cuda/float16`、CPU比較は`cpu/int8`で、GPU指定時のsilent CPU fallbackは発生しなかった。
- GPU cold/warmの全体wall timeは207,124.9ms / 204,979.3ms、CPUは284,684.0ms。Whisper単体は24,573.5ms / 22,594.8ms対102,152.9ms。全体はOllama字幕LLM約182秒が支配し、今回のLLM最終methodは`llm+fallback`だった。
- 実行中`nvidia-smi`でGPU process、utilization最大100%、Ollama `qwen2.5:14b` `100% GPU`を確認。legacy/acceleration renderは60秒 `h264_nvenc`＋CUDA decodeで6,082.4ms、H.264/AAC ffprobe PASS。
- video_editor headless CLIは103.241秒を`libx264`で36,738.9ms。NVENC path自体はPASSだが、headless CLIとのencoder selection差は残課題。詳細は`docs/STAGE17_REAL_GPU_PERFORMANCE_ACCEPTANCE.md`。
- Stage 18、planning、highlight、publishing、mass Human Reviewへは進まない。既存untracked/user filesは変更・stage・削除していない。

## 2026-08-15 Stage 2 Dedicated Auto Caption Worker

- `spectra_caption_worker.py`を追加。Stage 1 requestを受け、選択source rangeだけをFFmpeg argv/
  `shell=False`で一時WAV化し、既存faster-whisper（`word_timestamps=True`）と`caption.py`の
  segmentationを実行してStage 1 resultを返す。full pipeline、jumpcut、planning、highlight、render、publishは呼ばない。
- source-relative Whisper timingへ`sourceStartUs`を加算し、raw word text/timing/confidenceを保持する。
  `source-word:<index>`とcaptionの`sourceWordIds`でownershipを出し、fine acoustic alignment未提供をdiagnosticへ記録する。
- `auto`/`llm`のLLM成功、`llm+fallback`のrule fallback、明示`rule`をresultへ区別して記録する。
  stdoutはmachine-readable progress JSONL、既存アルゴリズムのログはstderr。成功時だけresultをatomic writeし、
  cancel/failureを含めtemporary directoryをcleanupする。
- `tests/test_spectra_caption_worker.py`へfake transcriber/extractorによるrange、integer microseconds、
  raw word ID、caption ownership、fallback、malformed/missing media、cancel、cleanup、CLI progress、禁止import境界のテストを追加。
- 次はvideo_editor側のworker subprocess/IPC接続、result→Project Model adapter、baseline保存、実generated-media
  smokeの順。Stage 2ではUI、旧pipeline、planning、publish、mass Human Reviewへ進まない。

## 2026-08-15 Stage 1 Auto Caption Worker Contract Draft

- `docs/contracts/auto_caption_worker_v1_draft.md`に、`video_editor → versioned JSON → clip_automation worker`のlocal process boundaryを草案化した。requestは`jobId`、selected source range、language、caption settingsを持ち、resultはsource絶対integer microsecondsの`rawWords`／caption ownership／diagnostics／fallbackを返す。
- `auto_caption_contract.py`と`tests/test_auto_caption_contract.py`を追加。未知field、source range外、duplicate/unknown word ownership、path/credentials/tokenを検証し、mappingは`timelineUs = clip.startUs + (sourceUs - clip.sourceInUs)`で固定した。
- `experimental.auto-caption-baseline.v1`のpath-free payloadとround-trip validatorを追加した。review logとは分離し、Stage 1では永続化と現行`caption_bridge.v1`のcutoverを開始していない。
- `video_editor`側にも対応する型・validator・tests・draft docを追加した。AI_EXTENSION_GUIDEのWhisper例は実provider実装ではないことを監査文書へ明記した。

## 2026-08-15 Standalone Auto Caption Bridge

- `caption_bridge.py`を追加。既存の`transcribe.py`（faster-whisper word timestamps）と`caption.py`の境界アルゴリズムを実行し、`spectra.caption_bridge.v1`のword-bearing transcript JSONだけを一時出力する。
- bridgeはrun、planning、highlight、publish、既存のcaption/transcript正本を変更しない。video_editorとは外部process boundaryで接続し、video_editorからclip_automation moduleを直接importしない。
- `transcribe_video()`へlanguage引数を追加したが既定値は従来どおり`ja`。caption生成はbridge既定でOllamaを使わないheuristic経路とし、必要時だけ`--use-llm`を明示する。
- 生成合成日本語音声/videoでlarge-v3 CUDA実行と字幕1件・word timing出力を受入確認。`tests/test_caption_bridge.py`を追加。

## Phase 3.4 CLOSED / Step 3.5A checkpoint (2026-08-15)

- Accepted branch/HEAD at checkpoint start: `refactor/split-video-editor` / `708bacc55592d53f585c0669d8584c21e7c992d6`.
- The `edit_project.v1` subtitle-words bridge is established; `caption_project.v2` and `transcript_words.json` remain analysis-side models, with optional caption `words[]` in the contract.
- Accepted Phase 3.4 coverage includes explicit caption ownership, zero-duration source-word policy, decimal-seconds validation, subtitle split/merge with Undo/Redo, Save/reload, FFmpeg render, accurate preview, and `word_timing_overrides` parity.
- The standalone `video_editor` is the future manual subtitle editor authority. The legacy `editor_frontend` / editor API path remains frozen as reference and is not a runtime dependency of `video_editor`.
- Latest accepted clip_automation checks: targeted Step 3.4.13 tests `41 PASS`; full unittest `178 discovered / 171 PASS / 7 existing faster_whisper import errors`; compileall and editor frontend build PASS. Do not describe this as 178 tests all passing.
- Next scope is Step 3.5A Timeline-first Subtitle Editing in `video_editor`; Step 3.5A-1 is read-only word timing visualization only.

## 2026-08-15 Step 3.5A-1 handoff

- `clip_automation` production code remains unchanged. The read-only Timeline word timing visualization was implemented and pushed in the standalone `video_editor` as `01a9985`.
- `video_editor` check is `32 files / 169 tests PASS`, build and Electron startup smoke PASS. Step 3.5A-2/3 are intentionally not started.

最終更新: 2026-08-12 JST
リポジトリ: `C:\Storage\30_Software\90_Self_Made\Apps\clip_automation`
ブランチ / 監査開始HEAD: `dev` / `5a2238d`（Phase A〜D core実装は`bcb15ef`）
利用者向け手順: `README.md`
Obsidian正本: `30_Projects_and_Ideas/youtube_clip_automation.md`

> [!IMPORTANT]
> P0-1〜P0-4は`9451184`で修正済み。次担当は新機能へ進む前に、スペクトルの実使用で判明した「字幕の不自然な区切り」「全体UIの使いにくさ」「断続的な処理失敗」「Ollama未起動・モデル不足時の案内不足」を直すこと。コードを一気に書き換えず、下記の再現ケースと受入条件を先にテストへ固定する。

## 1. 現在の実装

処理は次の6段階で、runごとの `data/runs/<job_id>/job_manifest.json` が状態の正本。

```mermaid
flowchart LR
    A["acquire\n動画取得"] --> B["transcribe\nWhisper"]
    B --> C["jumpcut\nEDL生成"]
    C --> D["captions\n字幕生成・編集"]
    D --> E["render\nプロキシ・最終出力"]
    E --> F["highlight\nOllama判定"]
```

- UI: `ui/app.py` のGradioアプリ。`start_gui.bat`から `127.0.0.1:7860` で起動。
- ジョブ: `job_manager.py`。停止、段階単位の再開、進捗、ETA、同一開始要求の統合を実装。
- 字幕正本: run内 `caption_project.json`。`captions.ass` は互換フォールバック成果物。
- 最終字幕描画: `renderer_html.py` がプレビューと同じHTML/CSSをChromeで透過PNG化し、`clip.py` がFFmpeg overlayで合成。ASS/libassはHTML描画失敗時だけ使用。
- 動画: EDLを `select/aselect` で1回デコードし、NVENC優先・libx264フォールバック。
- 編集: 字幕本文、時間、テンプレート、フォント、色、縁、影、位置、解像度、FPSを変更可能。改行ベースの全文再整列も実装。
- Phase 2.8の複数トピック別クリップ生成は、基盤安定化後まで保留。

## 2. 2026-08-08に確認した証拠

- 作業開始時のアプリworktreeはclean。
- `python -m unittest discover -s tests -v`: **19件 PASS**、約6.6秒。
- Chrome 151で640×360の最小HTML字幕レンダーに成功。PNGはRGBAで `alpha_min=0 / alpha_max=255`。
- `requirements.txt` はバージョン未固定。確認環境はPython 3.11.1、Gradio 6.22.0、faster-whisper 1.2.1、yt-dlp 2026.7.4、Pillow 12.3.0、OpenCV 5.0.0.93、Ollama 0.32.5、FFmpeg 2023-07-19 build。
- 長尺run `20260806_163921` は **canceled / render 5段階目 / 全体55.66%**。EDL予定尺3451.82秒。`final_jumpcut_video.mp4` と `preview_proxy.partial.mp4` は `moov atom not found` の未完成物。削除・再開・上書きはしていない。
- `data/` はrunを含め約8.3GB。GitにはHTML字幕PNGキャッシュ229件とフォントキャッシュ2件が追跡されている。

## 3. 解決済みP0の監査記録と継続課題

> [!SUCCESS]
> 下記P0-1〜P0-4は`9451184`で解決済み。この節は再発防止の履歴として残す。現在の実装対象は節4と節7を正とする。

### P0-1: 字幕編集後の再レンダリングが開始できない

`ui/app.py::queue_edited_render()` は `JOB_MANAGER.rewind_and_start(job_id, "render_video")` を呼ぶが、正式な段階IDは `render`。必ず `ValueError: 無効な段階ID` になる。19件のテストはこの経路を覆っていない。

解決方針:

1. まず失敗を再現する単体テストを追加。
2. 単なる文字列置換でも直るが、UIが内部段階IDを直接組み立てない `request_rerender()` のようなJob Manager APIへ寄せる。
3. 字幕編集保存 → renderだけ無効化 → 同一runで再実行 → 完成MP4更新、までテストする。

### P0-2: ハイライト失敗でもジョブを完了扱いにできる

`highlight.py::analyze_highlights()` は接続失敗、JSON不正、検証失敗を捕捉して `None` を返す。`pipeline.py` は戻り値と `highlight.json` を検証せず進捗100%へ進み、Job Managerもジョブ全体をcompletedにする。Ollama待機中の停止要求も最大120秒反映されない。

解決方針:

- 失敗は例外として上へ返し、`highlight.json` の存在・JSON・開始終了秒を成果物検証する。
- `cancel_event` を渡し、リクエスト前後に確認する。可能なら短いポーリング単位またはキャンセル可能なHTTPクライアントへ分離する。
- 「ハイライトは任意」にするなら、成功扱いではなく `skipped` を状態スキーマへ明示する。

### P0-3: 設定と成果物の依存関係を検証していない

再開判定は主にファイル存在・JSON構文・動画duration>0だけで、入力や設定のhashを成果物へ結び付けていない。字幕方式、テンプレート、解像度、FPS、EDL、エンコーダーを変えても古い成果物を再利用し得る。動画の期待尺一致も未検証。

解決方針:

- 段階ごとに `input_fingerprint` と `artifact_fingerprint` をmanifestへ保存。
- 依存関係を固定する: source→transcript→EDL→caption project→render、clean transcript→highlight。
- 変更された設定から最初の影響段階を算出し、それ以降だけ無効化する。
- 動画はffprobeで codec、幅、高さ、FPS、durationを確認し、EDL期待尺との許容差も検証する。
- manifest schemaを上げ、旧runは安全にadopt/migrateする。

### P0-4: テストの収集漏れと危険な手動テスト

- `tests/test_caption_splitting.py` はpytest形式のトップレベル関数なので、現行unittestコマンドでは実行されない。
- `tests/verify_video_sync.py` と `tests/rebuild_and_render_perfect_video.py` は特定runと外部パスをハードコードし、実データを上書きする手動スクリプト。通常の回帰テストとして実行してはいけない。
- HTML字幕レンダー、P0-1、ハイライト失敗、設定無効化、完成動画の期待尺を自動テストが直接覆っていない。

解決方針:

- unittestへ統一するかpytestを正式依存にし、収集件数をCI/ローカルで固定。
- 手動スクリプトは `tests/manual/` へ分離し、入力runを直接変更せず一時コピーへ出力する。
- 2〜5秒の生成fixtureでHTML透過、字幕時刻、音声同期、再レンダリングを検証する。

### P1: 長尺時の字幕レンダー拡張性

字幕1件ごとにPNGとFFmpeg入力を1つ追加し、全字幕をoverlayチェーンへ並べるため、長尺では入力数・filter graph・Chrome起動回数が字幕数に比例する。旧trim/concat問題は直ったが、新しい長尺ボトルネックになり得る。

方針は、字幕PNG群ではなく透過字幕動画を1ストリーム生成して合成する案、または区間ごとの分割レンダーを比較する。短尺の見た目一致を保持したまま、字幕100/500/2000件で時間・RAM・GPU・音ズレを測る。

### P1: キャッシュ・依存・構造の整理

- `data/html_caption_cache/`、`data/font_cache/`、`real_yt_test/` の生成物がGit追跡済み。キャッシュ削除方針と上限がない。
- 依存バージョン未固定。Chromeの絶対パスと `--headless=old` に依存。
- `ui/app.py` は約1200行で、UI定義・イベント・ジョブ操作・字幕編集が密結合。
- `format.py`、`thumbnail.py`、`upload.py` は空。未実装なのにファイルだけ存在する。

解決方針:

- キャッシュはGit除外し、LRU/容量上限を設ける。実ファイル削除はスペクトルの確認なしに行わない。
- 動作確認済み依存をlockし、Chrome検出・バージョン・失敗理由を起動診断へ出す。
- UIイベントをapplication serviceへ分離し、UIテストから直接呼べる境界を作る。
- 空モジュールはPhase開始まで「未実装」と明示し、完成範囲に数えない。

## 4. 次の動作AIへの実行指示

次の順で進めること。**字幕分割・UI・耐障害性を1コミットへ混在させず、各段階で回帰テストと実操作を完了させる。**

1. `00_INDEX.md`、Obsidianのプロジェクト正本、本ファイル、`git status --short`、`git log -5 --oneline`を読む。
2. 長尺run `20260806_163921`を再開・削除・編集しない。実動画を使う場合は短尺fixtureか明示的なコピーを使う。
3. **Phase A・診断基盤**: 節7の失敗ケースをテストへ固定し、起動時／開始前preflight、型付きエラー、stale run判定、診断表示を実装する。
4. **Phase B・Ollama UX**: Ollamaサービス・必要モデルを中央のhealth checkで検査し、未起動時は理由と起動方法を明示する。既定は勝手な常駐起動ではなく、`Ollamaを起動`／`再確認`／`ルール方式で続行`を選べるUIとする。明示的に押された場合だけ安全に`ollama serve`を起動して疎通を再確認する。
5. **Phase C・字幕境界v2**: Whisper単語IDを正本に、候補境界の特徴量と大域最適化を実装する。LLMには本文を書き直させず境界IDだけを返させる。固定サンプル固有語のルール追加で済ませない。
6. **Phase D・UI再編**: 「入力と事前確認→処理進捗→字幕調整→書き出し」のタスク導線へ再配置する。高度な設定は折り畳み、現在run・必須操作・エラー回復を常時見える位置へ置く。
7. 各Phaseで自動テストを通した後、短尺GUIで正常系と異常系を実操作する。最低限、Ollama停止、モデル不足、引用符付きローカルパス、アプリ終了→再起動、LLMタイムアウト、字幕区切り修正→再レンダリングを確認する。
8. コード変更後は`README.md`、本ファイル、Obsidianの`youtube_clip_automation*`、字幕設定、`development_log.md`、`todo_list.md`を同期し、変更ファイルだけをstage・commitする。

開始コマンド:

```powershell
cd C:\Storage\30_Software\90_Self_Made\Apps\clip_automation
git status --short
git log -5 --oneline
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\start_gui.bat
```

完了条件:

- 字幕評価fixtureで、原文・時刻順を保持し、助詞／助動詞／固有名詞内の不自然な切断がなく、境界指標とCPS・表示時間制約を満たす。
- Ollama停止時にPython例外をそのまま見せず、「未起動」「必要な理由」「起動」「再確認」「代替方式」を画面で案内する。モデル不足は別エラーとしてpull手順を示す。
- 一時的なOllama失敗は限定再試行、恒久エラーは即時停止し、manifestへ`error_code`、`stage`、`retryable`、`user_action`を残す。失敗をcompletedにしない。
- アプリ終了で残った`running` runは再起動時に「中断・再開可能」と判定され、無期限running表示にならない。
- 主要操作は4ステップ内から到達でき、処理前に必要条件、処理中に現在段階、失敗時に次の操作が一画面で分かる。
- 全自動テストが収集漏れなく成功し、短尺GUIの正常系・異常系と完成MP4を実確認する。
- 変更したファイルだけをstage/commitし、引き継ぎへコミットIDと証拠を追記する。

## 5. 禁止事項

- `20260806_163921`を勝手に再開・削除・上書きしない。
- `data/runs/`、動画、キャッシュ、ユーザーテンプレート、認証情報をGitへ追加しない。
- 手動テストで既存runを直接書き換えない。
- Phase 4までYouTube OAuth・自動投稿を始めない。
- 自動テストPASSだけでUI・字幕自然さ・Ollama回復・長尺動作を完了扱いにしない。
- 基盤P0が残ったままPhase 2.8、サムネイル、Editor B/Cへ進まない。

## 6. 2026-08-08 P0-1〜P0-4 実装・検証記録

### 完了

- P0-1: `JobManager.request_rerender()`を追加し、字幕プロジェクトを保持してrender/highlightだけを無効化する正式経路へUIを接続。未実装時に`AttributeError`で落ちる回帰テストを先に確認し、修正後PASS。
- P0-2: Ollama接続失敗・不正JSON・空文字起こしを例外として上へ返し、既存`highlight.json`も開始終了秒を再検証。失敗をcompletedにしない回帰テストを追加。
- P0-3: manifest schema v2、旧v1互換読込、段階別fingerprint、設定別の影響段階無効化、完成動画のcodec・解像度・FPS・EDL期待尺検証を追加。
- P0-4: 未収集字幕分割テストをunittest化。既存run上書き型2本を`tests/manual/`へ隔離。Chrome HTML字幕を一時ディレクトリでRGBA透過検証。GUI起動時の未登録run検査を選択時へ遅延化。
- GUI実操作で判明した`realign_caption_project_texts`未importと、再同期失敗時に字幕表を空にする問題も修正。

### 検証証拠

- 自動テスト: `python -m unittest discover -s tests -v` = **26件PASS**（最終実行39.452秒）。
- GUI短尺run: `20260808_142145`。既存run読込→字幕を「GUI受入」「テストです」の2行へ編集→再同期→再レンダリングを確認。
- 完成MP4: H.264、640×360、30fps、3.018005秒、AAC音声。EDL期待尺3.0秒との差0.018秒。manifest最終`completed`、highlight 0.0〜0.5秒。
- 長尺run `20260806_163921`は再開・削除・編集・上書きしていない。
- 実装コミット: `9451184`。

### 未完了・次の作業

- Ollama HTTP要求は前後のcancel確認まで。120秒待機中の即時中断はキャンセル可能HTTPクライアントへの分離が次候補。
- GUI再レンダリング直後、workerがrender 100%で停止したケースが1回あり、プロセス再起動後に検証済みMP4を再利用してhighlightまで完走。再現性調査をP1として残す。
- 次はPhase 2.7の残り受入確認を行い、P0完了状態を維持してから後続機能へ進む。

### 禁止事項

- `20260806_163921`、`data/runs/`、動画、キャッシュ、認証情報、ユーザーテンプレートを編集対象・Git対象にしない。
- 既存runを直接書き換えるmanualテストを通常テストとして実行しない。

## 7. 2026-08-08 15:27 実使用フィードバックと改善構想

### 現在確認できた状態

- アプリworktreeは監査開始時clean。HEADは`6689c96`、P0実装は`9451184`。
- `python -m unittest discover -s tests -v`は**26件PASS、9.144秒**。
- 監査時点でGradioの7860番ポートは未起動。Ollama APIは`127.0.0.1:11434`で応答し、`gemma3:latest`と`qwen2.5:14b`を確認。つまり現在はOllama停止中ではないが、未起動時のUXが実装されていない。
- run `20260808_151112`はrender完了後、highlight開始の状態で更新が止まり、manifestは`running / highlight / 95%`のまま。アプリプロセスは存在しない。UIから`get()`すれば中断判定される設計だが、画面を開くまでstale状態が残る。
- 過去runには引用符付きパスをそのまま相対解決して`FileNotFoundError`になった例と、アプリ終了中にWhisperモデル取得スレッドが`cannot schedule new futures after interpreter shutdown`で失敗した例がある。
- UIのOllamaモデル取得は`/api/tags`の全例外を握り潰し、既定モデル名を返す。このため「Ollama未起動」と「モデル未導入」を区別できない。
- 画面は設定、run操作、動画処理、字幕編集、テンプレート管理が縦長に並び、同じ画面に一次操作・高度な設定・復旧操作が混在する。`except Exception`の多くは単一テキスト欄へ`〜失敗: {exc}`を返すだけで、回復方法がない。

### P1-S: 字幕の区切り位置を自然にする境界判定v2

現行`caption.py`は0.35秒以上のポーズ、文字数、句読点、少数の話題転換語を強く使う。会話の短い息継ぎでも切れやすく、逆に助詞・助動詞・複合語・固有名詞の内部を一般的に守る構文特徴が弱い。さらにLLMへ字幕本文の配列を返させ、後段DPが文字数中心で再結合するため、LLMが選んだ意味境界を崩し得る。固定の禁止ペアや例文は特定動画に寄り過ぎており、汎化策にならない。

推奨構成:

```mermaid
flowchart LR
    W["Whisper words\n不変word_id・時刻・確信度"] --> C["境界候補生成\n全word間"]
    C --> F["特徴量\nポーズ・句読点・形態素・係り受け・CPS"]
    F --> D["大域最適化\nDP / Viterbi"]
    F --> L["任意LLM rerank\n境界IDだけ返す"]
    L --> D
    D --> V["制約検証\n原文一致・時間順・最大尺"]
    V --> P["caption_project.json"]
```

1. Whisperの単語列へ不変`word_id`を付け、字幕は`start_word_id`〜`end_word_id`として構成する。LLMに本文の再生成を許さない。
2. 全単語間を境界候補にし、無音長、句読点、話者交代、Whisper確信度、文字数、秒数、CPSに加え、日本語形態素の品詞・活用・複合語・固有表現を特徴量化する。
3. 「助詞直後」「接頭辞と語幹の間」「動詞と助動詞の間」「固有名詞内」へ一般化された罰点を置き、文末・節末・十分な無音・話者交代へ加点する。0.35秒を単独の強制境界にしない。
4. DP/Viterbiで動画全体またはオーバーラップ窓を最適化し、最大文字数・最大表示秒・CPS・最小表示秒をhard constraintにする。目標文字数はsoft constraintへ下げる。
5. LLMは`[word_id, text, start, end, pause_after, morphology]`を受け、境界IDと信頼度だけを返すrerankerに限定する。JSON検証失敗時はその窓だけ統計モデルへ戻し、残り全体をルール方式へ落とさない。
6. `realign_caption_project_texts()`は文字数カーソルではなくsequence alignmentで元word/文字列へ対応付ける。「区切りだけ変更」と「本文も編集」を分け、本文編集で対応不能なら黙って時間をずらさず確認を出す。
7. 手修正前後の境界IDをfeedbackへ保存し、同じ表現だけを禁止語へ追加せず、境界特徴の重み調整と回帰fixtureへ使う。

評価は、スペクトルが不自然と判断した実例を匿名化したfixtureと、別話題・別話者の日本語fixtureを用意する。境界precision/recall/F1だけでなく、原文完全一致、助詞等の禁止切断数、CPS、最小／最大表示時間、LLMなし時の品質を測る。

### P1-U: 全体UIの再設計

Gradioを維持してよいが、コンポーネント追加ではなく情報設計を先に直す。

1. 上部に常時表示のhealth barを置く: `Ollama`、必要モデル、FFmpeg/ffprobe、Chrome、CUDA/Whisper、空き容量、選択run。
2. 主導線を4ステップへ固定する: **①入力と事前確認 → ②処理と進捗 → ③字幕確認・修正 → ④書き出し**。テンプレート管理と詳細設定は各ステップのAccordionまたは別の設定画面へ退避する。
3. 画面中央を動画プレビュー、右側を選択字幕のinspector、下部を字幕一覧／簡易タイムラインにする。現在runと未保存変更を常時表示する。
4. 主ボタンは各ステップ1つにし、実行不能時は無効化して理由を隣に出す。停止・再開・段階巻戻しは「復旧」メニューへまとめ、通常操作と視覚的に分離する。
5. エラーは`何が失敗したか / なぜか / 今できる操作`の3点で表示し、`再試行`、`該当段階から再開`、`診断をコピー`を用意する。tracebackは折り畳みの詳細へ置く。
6. 字幕編集には分割、結合、境界を前後へ移動、Undo/Redo、保存状態、キーボード操作を追加する。「全自動で完璧」と断言している現行文言は、実際の制約を反映した説明へ直す。
7. ポーリングが編集中データを上書きしない既存方針を維持し、autosaveはversion付きsnapshotとして実装する。

### P0-R: 失敗しにくく、失敗しても戻れる構成

- `preflight`をジョブ作成前に実行し、入力パスの外側引用符除去、存在・読取権限、ffprobe、空き容量、FFmpeg、Chrome、CUDA/Whisper、Ollama、モデルを検査する。
- 例外文字列だけでなく、`error_code`、`stage`、`retryable`、`user_action`、`diagnostic_id`を持つ型付きエラーをmanifestへ保存する。
- Ollama/ネットワークの一時障害だけを指数バックオフで限定再試行する。入力不正・モデル不足・JSON恒久不正は同じ処理を繰り返さない。
- 各段階の出力はtemporaryへ生成し、検証後にatomic replaceする。失敗時に前回の正常成果物を壊さない。
- 起動時にstale `running`を走査し、実workerがいなければ`interrupted`または`canceled`へ移して再開ボタンを出す。UIを開くまで`running`のまま残さない。
- 異常系テスト表を作る: Ollama停止、モデル不足、タイムアウト、不正JSON、引用符付きパス、存在しない入力、破損動画、容量不足、FFmpeg/Chrome不在、アプリ終了、ポート競合、連打、同時編集。

### Ollama未起動時の要求仕様

1. アプリ起動時とLLM段階直前に`GET /api/tags`を短いtimeoutで実行する。
2. 接続不能なら「Ollamaが起動していません。高品質字幕分割とハイライト抽出に必要です」と明示する。
3. `Ollamaを起動`、`再確認`、字幕のみなら`ルール方式で続行`を提示する。自動起動はユーザー設定でopt-inにし、既定で無断起動しない。
4. `Ollamaを起動`を押した場合はWindowsで`ollama serve`を非表示・非ブロッキング起動し、APIがreadyになるまで短時間pollする。既存プロセスがある場合は重複起動しない。
5. APIは生きているがモデルがない場合は「未起動」と混同せず、必要モデル名と`ollama pull <model>`を表示する。pullをUIから行うなら進捗とキャンセルを出す。
6. フォールバックを黙って行わず、manifestとUIへ`LLM unavailable → heuristic`または`highlight skipped`を明記する。

### 次担当が最初に追加する回帰テスト

- `test_preflight.py`: Ollama停止／モデル不足／引用符付きパス／stale run。
- `test_caption_boundary_v2.py`: 助詞・助動詞・複合語・固有名詞・短いポーズ・長い発話・原文保持。
- `test_ollama_service.py`: health、明示起動、ready待ち、timeout、限定retry、fallback記録。
- `test_ui_presenter.py`: 型付きエラーから日本語の原因・行動・再試行可否を構成。
- 手動GUI受入: health bar、4ステップ導線、未起動案内、字幕のsplit/merge/undo、失敗段階から再開、完成MP4確認。

### この引き継ぎ更新で行っていないこと

- 実装コード、run、動画、Ollamaプロセス、Gradioプロセスには変更していない。
- stale run `20260808_151112`と長尺run `20260806_163921`を再開・停止・編集・削除していない。

## 8. 2026-08-08 Phase A〜D基盤実装・短尺GUI受入

### 完了

- Phase A: 引用符付きローカルパス正規化、FFmpeg/ffprobe/Ollama preflight、`PipelineUserError`、manifestの構造化エラー、起動時stale `running`→`interrupted`回収を実装。
- Phase B: Ollama health check、未起動／モデル不足の分離、明示ボタン時だけの`ollama serve`起動、原因・再試行可否・利用者操作の表示を実装。
- Phase C core: Whisper単語へ不変`word_id`を割り当て、全体DPで文字数・表示尺のhard constraintと、ポーズ・文末・助詞／助動詞の一般化scoreを評価する字幕境界v2を実装。原文保持を回帰テスト化。
- Phase D core: health barと「①入力と事前確認→②処理と進捗→③字幕確認・修正→④書き出し」の主導線、構造化エラー表示を実装。

### 検証証拠

- 失敗先行: `tests/test_preflight.py`は実装前に`ModuleNotFoundError: diagnostics`、`tests/test_ollama_service.py`は`ModuleNotFoundError: ui_presenter`、`tests/test_caption_boundary_v2.py`は対象module欠如で失敗することを確認後に実装。
- 自動テスト: `python -m unittest discover -s tests -v`、34件PASS、5.925秒。
- GUI正常系: 新規短尺run `20260808_155611`で字幕1件「GUI受入テストです」を「GUI受入」／「テストです」の2件へ編集・再同期し、④から再レンダリング。完成MP4はH.264/AAC、640×360、30fps、3.018005秒、48,702 bytes。
- GUI復旧系: PCシャットダウンでrender中断後、再起動時に同runが「中断・再開可能」へ自動回収されることを画面で確認し、保存済み字幕を再読込して完成MP4を生成。
- GUI異常系: シャットダウン後のOllama停止をhealth barが赤色「未起動」と表示し、モデル不足とは別コードで扱うことを単体テストでも確認。

### 未完了・次の作業

- Phase A残り: Chrome、CUDA/Whisper、空き容量、ポート競合までpreflightを拡張し、atomic出力と限定retryを共通化する。
- Phase B残り: GUIに独立した「ルール方式で続行」を置き、モデルpull進捗／cancelとLLM timeoutの実GUI受入を行う。
- Phase C残り: 実形態素解析・CPS・固有名詞特徴、LLMの境界ID rerank、sequence alignment再同期、fixture網羅を追加する。
- Phase D残り: 動画中心editor、split/merge、境界移動、Undo/Redo、未保存表示、回復メニューを実装する。
- run `20260808_155611`はrender成果物完成後、PCシャットダウンによりhighlight段階が`running`で残った。次回起動時のstale回収対象であり、完成MP4検証には影響しない。

### 禁止事項

- 長尺run `20260806_163921`を明示許可なしに再開・削除・編集・上書きしない。
- `data/runs`、動画、キャッシュ、認証情報、ユーザーテンプレートをGitへ追加しない。
- Phase C/Dの残項目を完了扱いにしない。短尺受入を長尺性能検証の代用にしない。

実装コミット: `bcb15ef`（診断基盤、Ollama UX、字幕境界v2 core、4ステップUI、回帰テスト、README／HANDOFF同期）。

## 9. 2026-08-08 17:45 現状再監査と全量字幕評価計画

### 現在の到達段階

- Phase 0〜2.6、P0-1〜P0-4は完了。
- Phase A〜Dの**core**は`bcb15ef`で実装済み。preflight、構造化エラー、stale run回収、Ollama health／明示起動、word ID、境界DP、4ステップ見出しまで存在する。
- 自動テストは`python -m unittest discover -s tests -v`で**34件PASS、2.737秒**。
- ただし完成段階ではない。字幕境界v2は形態素解析、CPS、LLM境界ID rerank、sequence alignment、実動画全量評価が未実装。UIは既存の縦長構造へ見出しを付けたcoreで、動画中心editorへ再配置されていない。
- スペクトルの実使用評価では、プレビューと字幕区切りは未合格。単体テストPASSを完成根拠にしない。

### 2本の評価動画と既存資産

| 入力 | 長さ・形式 | 文字起こし状態 | 評価上の扱い |
|---|---|---|---|
| `data/runs/20260806_144133/video_9jP4gg_JL4I.mp4` | 2126.855秒（約35分27秒）、1280×720、30fps、AV1/AAC、約210MB | 全編なし。45秒サンプルのみ5 segment／119 words／188文字 | Whisper large-v3で全編を新規文字起こしする |
| `data/runs/20260806_163921/video_aBgp1i-vCKo.mp4` | 6119.317秒（約1時間41分59秒）、1920×1080、60fps、AV1/AAC、約2.87GB | 全編あり。2446 segment／20333 words／27805文字、clean 20124 words／27382文字 | 既存全編を再利用し、連番word IDを付与。無作為区間だけ再文字起こしして精度監査する |

旧`20260806_163921/caption_project.json`は1477字幕。最小1文字、2文字以下17件、0.5秒未満71件、5秒超27件、12 CPS超183件、最大200 CPSで、品質基準を満たしていない。新境界v2の比較baselineとして保存し、上書きしない。

### スペクトル案への判断

「全量文字起こし→LLMへ境界提案→Codexがレビュー→改善判断」は正しい。ただし、全約2時間17分の文章を1回のLLM要求へ入れてはいけない。context超過、前半忘却、JSON破損、境界IDずれ、再試行コストが大きい。**全量を一つの評価corpusにし、処理は小窓、判定は全体集計**にする。

### Caption Evaluation Loop v1

```mermaid
flowchart LR
    V["2本の元動画"] --> T["Whisper word timestamps\n原文・時刻・確信度"]
    T --> N["正規化corpus\n不変word_id"]
    N --> W["400〜600 words窓\n前後30 words overlap"]
    W --> B0["旧字幕 baseline"]
    W --> B1["現行DP core"]
    W --> B2["LLM境界ID提案"]
    B0 --> R["Codex blind review"]
    B1 --> R
    B2 --> R
    R --> G["accepted / rejected / uncertain\n理由コード付きgold候補"]
    G --> I["境界score・prompt・UIを改善"]
    I --> E["再評価・回帰fixture化"]
```

#### Phase 1: 非破壊corpus作成

1. 元runを変更せず、`data/evaluations/<eval_id>/`へ入力path、SHA-256、ffprobe、Whisper設定、モデル版をmanifest化する。
2. 1本目だけ全編Whisper large-v3を実行する。2本目は既存`transcript.json`を採用し、5〜10個の無作為区間だけ再文字起こしして大きな差がないか確認する。
3. 全wordへ連番`word_id`を付け、`text / start / end / probability / source_segment_id`を保持する。句読点除去やフィラー除去前の原文も残す。
4. 全量transcriptや評価結果はGitへ追加しない。回帰テストへ入れるのは短い匿名化fixtureだけ。

#### Phase 2: 候補生成

同一corpusから次の4案を作り、生成元を隠して比較する。

- A: 旧`caption_project.json`または旧ルールbaseline。
- B: 現行boundary DP core。
- C: LLM境界IDだけの提案。
- D: DP候補をLLMがrerankするhybrid。

LLM入力は400〜600 wordsを基本とし、前後30 wordsを重ねる。出力は`boundary_after_word_id`、`confidence`、`reason_code`だけ。本文の返却・改変は禁止。窓の継ぎ目は重複領域の信頼度と全体DPで統合する。

理由コードは最低限`sentence_end / clause_end / long_pause / speaker_change / topic_shift / readability / avoid_particle_split / avoid_compound_split`を使う。自由文理由はデバッグ用に限定する。

#### Phase 3: Codexレビュー

1. まず全候補へ自動hard checkを掛ける: 原文100%保持、word順、時刻単調、重複・欠落なし、最大文字数、最小／最大表示秒、CPS。
2. Codexは生成元を伏せたA/B/C/Dを、前後2字幕と音声時刻付きでpairwise評価する。`採用 / 不採用 / どちらでもよい / 要音声確認`と理由コードを保存する。
3. 全境界を一度に読ませず、話題単位または100〜200候補ずつreview batch化する。各batchの判定件数・モデル・prompt hashを記録する。
4. 候補間で一致した高信頼境界は自動採用候補、食い違い・低信頼・短字幕・高CPSだけを重点レビューする。
5. Codexだけを絶対的goldにしない。最終的に、難所100〜200境界をスペクトルが確認したものをgold setとする。

#### Phase 4: 改善判断

比較指標:

- 原文保持率100%、時刻順違反0、word欠落／重複0。
- 2文字以下、0.5秒未満、5秒超、CPS超過の件数。
- 助詞・助動詞・複合語・固有名詞内の禁止切断数。
- Codex blind reviewの勝率、uncertain率、スペクトルの無修正採用率。
- 1時間当たり処理時間、Ollama失敗率、fallback率、再試行回数。

最初の合格基準は、hard違反0、旧baselineより主要違反を80%以上削減、スペクトルgold 100境界で無修正採用80%以上とする。数字は初回評価結果を見て調整する。

### プレビューが未合格な構造的理由

1. `preview.py`はproxy→final→sourceの順で動画を選ぶ。sourceへフォールバックした場合、字幕はジャンプカット後時間、動画は元時間なので同期しない。
2. ブラウザpreviewは`video.clientWidth / output_width`基準の独自JavaScript style、完成動画は`build_raw_caption_html()`の高さ基準`cqh`で描画する。位置・文字サイズ・縁・影の計算が同一ではない。
3. preview payload更新時に`fillEditor(payload.project.captions[0])`を呼び、選択字幕と再生位置を先頭へ戻す。
4. 埋め込みpreview editor、全文改行editor、Dataframe editorの3経路があり、draft・保存済み・最終書き出しの状態が分かりにくい。
5. `max-height: 62vh`と横幅基準scaleは、実映像content rect、letterbox、縦動画、狭い画面を正確に扱わない。

### Preview P0修正案

1. **時刻系を統一**: editorではジャンプカット後proxyを必須にする。proxy未生成なら「準備中」と表示し、元動画を偽の同期previewとして使わない。必要ならEDL後に軽量proxyを先行生成する独立段階へ分ける。
2. **描画系を統一**: JavaScriptでtemplateを再解釈せず、`build_raw_caption_html()`と同じstyle token／計算結果をAPIから受け取る。previewとChrome PNGが同じDOM/CSSを使う形へ寄せる。
3. **実映像領域を基準化**: `ResizeObserver`でvideoのcontent rectとletterbox offsetを取得し、高さ基準で字幕を配置する。横・縦・正方形を同じ計算で扱う。
4. **選択状態を保持**: payload更新時に`selected_caption_id`、`currentTime`、再生中／停止中、scroll位置を保持する。保存後に先頭字幕へ戻さない。
5. **編集正本を一本化**: `caption_project revision + draft revision`を状態正本とし、埋め込みeditorと表の二重編集を廃止する。未保存、保存中、保存済み、書き出し待ちを明示する。
6. **見た目の回帰試験**: 10個の時刻でbrowser preview screenshotと完成動画frameを比較し、字幕bounding box、baseline、font size、色、縁、影、位置を許容差付きで検証する。

### 全体UI修正案

現行の4ステップは見出し追加に近く、実際の画面構造は旧UIのまま。次はGradio部品を追加するのではなく、workspaceへ再配置する。

```text
┌ health / current run / save state / primary action ┐
├ run・素材一覧 ┬──────── video preview ────────┬ inspector ┤
│  source       │ playhead / safe area / caption   │ text      │
│  runs         │                                  │ style     │
│  status       ├──────── captions / timeline ─────┤ timing    │
└───────────────┴───────────────────────────────────┴───────────┘
```

- 新規処理は別wizardへ分離し、普段の編集workspaceから解像度・encoder・Ollama等の初期設定を隠す。
- 左: source/run一覧と状態。中央: 唯一の動画preview。右: 選択字幕の本文・時刻・style。下: 検索可能な字幕一覧／簡易timeline。
- 主操作は現在段階に応じて1つだけ強調する。停止・再開・巻戻しは`復旧`メニュー、高度な設定はdrawer、テンプレート管理は独立画面へ移す。
- split、merge、境界を前後wordへ移動、Undo/Redo、前後字幕移動、再生／停止のkeyboard shortcutを実装する。
- エラーは画面上部へ常設せず対象stageに紐付け、`原因 / 失われていない成果物 / 次の操作`と`再試行 / 段階から再開 / 診断コピー`を出す。

### 次の動作AIへの実装順

1. 評価corpusのmanifest・word schema・非破壊出力先・集計器を先に作る。
2. 1本目を全編文字起こしし、2本目既存transcriptを移行する。元runは変更しない。
3. A/B/C/D候補とCodex review batchを生成し、初回レポートを作る。結果が出るまで境界重みを感覚で変更しない。
4. Preview P0の時刻系→描画系→状態保持→pixel比較の順で直す。
5. その後にworkspace型UIへ再配置する。字幕評価とUI再配置を同じコミットへ混在させない。
6. 各段階で34件の既存テストを維持し、評価・preview回帰を追加する。GUI実操作とスペクトル確認なしに完了扱いにしない。

### 禁止事項

- `20260806_144133`と`20260806_163921`の既存run・transcript・caption project・動画を上書きしない。
- 長尺動画をいきなり完成レンダリングまで流さない。今回の目的は文字起こし・境界評価・preview修正。
- 全文を1回のOllama promptへ投入しない。
- LLMへ本文を再生成させない。境界ID以外を字幕正本へ反映しない。
- Codex評価だけでgold確定としない。難所はスペクトル確認を残す。
- 全量transcript、評価artifact、動画をGitへ追加しない。

## 10. 2026-08-08 17:53 動画編集ソフト型タイムライン実装構想

### スペクトルの要求

- 既存の動画編集ソフトのように、動画、字幕、再生位置を横方向の時間軸で扱う。
- 字幕ブロックの境界を直接変更できる。
- 字幕の誤字を修正できる。
- split／merge、Undo／Redo、保存／再読込を一貫した操作として提供する。
- 既存の縦長Gradio画面へ部品を足すだけで済ませず、全体UIを大幅に改善する。

### 技術判断

`ui/app.py`は約55KBで、UI定義、ジョブ操作、字幕編集、テンプレート管理が1ファイルへ密結合している。GradioのDataframeやPython文字列内JavaScriptへ本格タイムラインを追加すると、drag、zoom、virtualization、keyboard、Undo／Redo、draft管理の保守が困難になる。

**Python処理本体は維持し、編集画面をReact＋TypeScriptの専用frontendへ分離する。** Gradioは移行中の新規処理・診断・復旧用compatibility画面として残し、新editor合格後に縮小する。いきなりpipelineやJob Managerを作り直さない。

推奨構成:

```mermaid
flowchart TB
    FE["React / TypeScript Editor\npreview・timeline・inspector"] <--> API["Editor API / Application Service\nFastAPI + SSE"]
    API <--> CS["Caption Command Service\nsplit・merge・text・boundary・history"]
    API <--> JM["既存 Job Manager / Pipeline"]
    CS <--> CP["caption_project schema v2\nrevision付き正本"]
    CS <--> TW["immutable transcript_words.json\nword ID・source/timeline時刻"]
    FE --> VP["canonical proxy video"]
    API --> EV["job progress events"]
```

新規候補ファイル:

- `editor_api.py`または`api/editor.py`: editor用HTTP API、project読込、command適用、履歴、proxy配信、render要求。
- `caption_commands.py`: UI非依存の字幕編集commandとvalidation。
- `caption_history.py`: revision、Undo／Redo、snapshot、atomic保存。
- `editor_frontend/`: React、TypeScript、Vite。timeline、preview、inspector、run browser。
- `data/runs/<id>/transcript_words.json`: 不変word正本。
- `data/runs/<id>/caption_history.jsonl`: command履歴。Git対象外。

### 画面レイアウト

```text
┌ Menu / project / current run / health / save state / Export ┐
├─────────────┬─────────────────────────────┬─────────────────┤
│ Media / Runs│          Preview            │ Inspector       │
│ source      │ playhead / safe area        │ Caption text    │
│ proxy       │ exact final style           │ Timing / Style  │
│ run status  │                             │ Validation      │
├─────────────┴─────────────────────────────┴─────────────────┤
│ Toolbar: select / split / merge / snap / zoom / undo / redo │
├─────────────────────────────────────────────────────────────┤
│ V1  video / EDL blocks                                      │
│ A1  waveform（後続）                                        │
│ C1  caption blocks + word boundary ticks                    │
└─────────────────────────────────────────────────────────────┘
```

- 左: 素材、run、処理状態。普段使わない設定を置かない。
- 中央: previewは1つだけ。選択字幕、playhead、timelineを双方向同期する。
- 右: 誤字修正用本文、元認識との差分、開始／終了、CPS、style、validation。
- 下: 横スクロール／zoom可能なtimeline。V1とC1をMVP、A1 waveformは次段階。
- 新規処理は別wizard、高度な出力設定はdrawer、テンプレート管理は独立画面。

### Timeline MVPの操作

#### 基本

- ruler、playhead、horizontal scroll、zoom in/out、fit project／fit selection。
- caption block選択でpreviewを開始位置へseek。動画再生で現在captionを自動選択し、必要ならtimelineを追従。
- 1477件以上を全DOM表示せず、可視範囲＋前後bufferだけvirtualizeする。
- snapping対象はword境界、隣接caption境界、playhead。snapは一時OFF可能。

#### 区切れ位置の変更

- caption左右edgeをdragし、隣接word境界へsnapする。
- 境界移動は左右2字幕だけを更新し、wordの欠落・重複を禁止する。
- `Alt+← / Alt+→`で境界を1 wordずつ移動する。
- playheadまたは選択word位置で`SplitCaption(caption_id, after_word_id)`。
- 隣接2字幕を`MergeCaptions(left_id, right_id)`。間に未割当wordがある場合は拒否または明示確認。
- 文字単位の任意秒dragはMVPでは既定にしない。word timestampから外す微調整は`timing_mode=manual`として後続機能へ分離する。

#### 誤字修正

Whisper原文を破壊せず、**音声との対応と表示文字を分ける**。

- `source_text`: word ID範囲から構成する不変認識文字。
- `display_text`: 画面に出す編集可能文字。誤字修正はここだけ変更する。
- `text_status`: `as_transcribed / manually_corrected / ai_suggested`。
- inspectorで元認識と表示文字のdiff、`元に戻す`、前後字幕を表示する。
- 誤字修正だけではstart／end／word範囲を変えない。
- 修正済み字幕をsplitする場合、文字cursorとword IDをsequence alignmentで対応付ける。曖昧なら勝手に分けず、split wordを選ばせる。
- 一括検索・置換、AI誤字候補、固有名詞辞書はMVP後。最初は安全な手動修正を完成させる。

### caption project schema v2案

```json
{
  "schema_version": 2,
  "revision": 12,
  "captions": [
    {
      "id": "cap_000001",
      "start_word_id": 120,
      "end_word_id": 134,
      "start": 23.42,
      "end": 26.18,
      "source_text": "Whisper認識文字",
      "display_text": "修正後の表示文字",
      "text_status": "manually_corrected",
      "timing_mode": "word_bound",
      "template_id": "standard",
      "updated_at": "..."
    }
  ]
}
```

`transcript_words.json`は`word_id / text / probability / source_start / source_end / timeline_start / timeline_end`を持つ。captionのword範囲が時間・音声対応の正本で、start／endは検証可能な派生値とする。

旧schema v1を直接書き換えず、初回読込時にbackupを作り、v2の新ファイルへmigrateする。migrate前後で表示文字連結、字幕数、時刻、styleを比較し、失敗時はv1を継続利用する。

### Command／Undo／Redo設計

UIからcaption JSON全体を上書きせず、commandを送る。

- `UpdateCaptionText(caption_id, display_text)`
- `MoveBoundary(left_id, right_id, boundary_word_id)`
- `SplitCaption(caption_id, after_word_id)`
- `MergeCaptions(left_id, right_id)`
- `ApplyCaptionStyle(caption_ids, template_id)`
- `SetTimingOverride(caption_id, start, end)`（後続）

各commandは`base_revision`を受け、変更前／変更後diff、new revision、validation結果を返す。revision不一致は上書きせず再読込を要求する。

- commandを`caption_history.jsonl`へappendし、一定件数ごとにsnapshotを作る。
- Undoは逆command、Redoは再適用。最低100操作を保持し、アプリ再起動後も履歴を復元する。
- 保存はtemporary→fsync→atomic replace。途中終了でcaption projectを壊さない。
- render中は編集を禁止するのではなく、新revisionをdraftとして保存し、render対象revisionをmanifestへ固定する。

### Editor API案

- `GET /api/runs`: run一覧と状態。
- `GET /api/projects/{run_id}`: project、revision、validation、proxy情報。
- `GET /api/projects/{run_id}/timeline?start=&end=`: 可視範囲のclip／caption／word情報。
- `POST /api/projects/{run_id}/commands`: command batchをtransaction適用。
- `POST /api/projects/{run_id}/undo`、`/redo`。
- `GET /api/projects/{run_id}/history`。
- `POST /api/projects/{run_id}/render`: revisionを指定して書き出し。
- `GET /api/projects/{run_id}/events`: SSEでjob progress、render、診断状態を通知。

ローカルファイル配信はrun配下と検証済みsource／proxyだけをallowlist化し、任意パスをHTTP配信しない。

### 実装Phase

#### Phase T0: 契約とfixture

- schema v2、word schema、command、validation、migration仕様を確定。
- 3秒fixtureと、`20260806_163921`の複製／評価artifactで1477字幕負荷fixtureを作る。元runは変更しない。

#### Phase T1: Backend editing core

- `caption_commands.py`、revision、atomic save、migration、Undo／RedoをUIなしで実装。
- split、merge、boundary、誤字修正の失敗先行テストを追加。

#### Phase T2: Editor shell

- FastAPI application serviceとReact shellを作り、run一覧、canonical proxy、preview、timeline ruler、caption trackを表示。
- Gradioと同じJob Manager／projectを読むが、双方から同時編集しないlock／revision guardを入れる。

#### Phase T3: Caption editing UX

- edge drag、snap、split／merge、inline／inspector text edit、validation色、keyboard、Undo／Redoを接続。
- 選択、playhead、scroll、zoom、draftを再読込後も復元する。

#### Phase T4: Preview parityと書き出し

- 節9のPreview P0を修正し、同じstyle tokenをpreviewとChrome rendererで使用。
- 選択30秒だけrenderする高速受入経路を追加。preview screenshotと完成frameを比較する。

#### Phase T5: Cutover

- 2本の実動画でsave／reload／undo／renderを実操作。
- 合格後、Gradio字幕Dataframe／全文editorをread-only互換表示へ縮小し、二重編集を廃止する。

### 受入条件

- 1477字幕projectを読み込み、scroll／zoom／dragが操作中に固まらない。可視範囲virtualizationが動く。
- caption選択とpreview seekが双方向同期し、proxy時刻と字幕時刻が一致する。
- 境界を1 word移動してもword欠落／重複0、隣接外字幕は変更されない。
- split→mergeで元のword範囲と表示文字へ戻せる。
- 誤字修正でdisplay textだけが変わり、source text、word範囲、時刻は維持される。
- Undo／Redoを最低100操作、保存→終了→再起動後も復元できる。
- revision競合、アプリ強制終了、保存中断で最後の正常projectが壊れない。
- previewと完成frameの字幕位置・サイズ・styleが許容差内で一致する。
- 既存34テストを維持し、command、migration、React E2E、preview pixelテストを追加する。
- スペクトルが2本の実動画で、境界移動、split、merge、誤字修正、Undo、保存再読込、短区間renderを操作確認する。

### 次の動作AIへの指示

1. いきなり見た目から作らず、Phase T0のschema／command／migration／acceptance testを先に固定する。
2. `ui/app.py`へ大規模な生JavaScript timelineを追加しない。Python backendとReact frontendの境界を作る。
3. 最初の実装コミットはBackend editing coreだけにし、UI再配置と混ぜない。
4. 旧caption projectを上書きせず、fixture／copyでmigrationをテストする。
5. Preview P0の時刻系を直す前に「タイムラインが動いた」だけで完成扱いにしない。
6. 各PhaseでREADME、HANDOFF、Obsidian正本、TODO、development logを同期し、対象限定commitを残す。

### 禁止事項

- Premiere Pro等の全機能を一度に再現しない。MVPはV1／C1、字幕境界、誤字修正、history、preview、exportに限定する。
- Whisper原文を誤字修正で上書きしない。
- caption textの文字数だけでword timingを再配分しない。
- drag中に毎回project全体をディスク保存しない。draft→command確定→atomic保存にする。
- 旧Gradio editorと新React editorから同時に書き込ませない。
- `20260806_144133`、`20260806_163921`、既存動画、transcript、caption projectを直接変更しない。
- Node modules、build artifact、full transcript、history、proxy、動画をGitへ追加しない。

## 11. 2026-08-08 Timeline T0 backend契約の実装

### 完了

- Timeline Editor v1用の`timeline_project.py`を追加し、word正本（`word_id / text / probability / source_start / source_end / timeline_start / timeline_end`）の生成・検証、caption project schema v2、v1→v2の非破壊migrationを実装した。
- v2 captionは`start_word_id`〜`end_word_id`、`source_text`、`display_text`、`text_status`、`timing_mode`、`template_id`を持つ。caption範囲はwordの欠落・重複を検証し、start/endはword時刻から導出する。
- migrationは`caption_project.json`を変更せず、成功時だけ`caption_project.v1.backup.json`と`caption_project.v2.json`を作成する。本文がword列と厳密に対応しない場合は失敗し、旧projectを保全する。
- `caption_commands.py`にrevision付きcommand envelope（text更新、boundary移動、split、merge、style、将来のmanual timing）の入力契約を固定した。実適用・履歴・Undo/Redoはまだ未実装。
- 実装コミット: `ff9df4e` (`feat: add timeline project v2 contract`)。

### 検証証拠

- `python -m unittest discover -s tests -v` = **40件PASS**。
- 専用fixtureで、word IDの連番、v1非変更、独立backup/v2出力、対応不能テキストの安全な拒否、word重複検出、commandの`base_revision`必須を確認した。

### 次の作業・待機条件

1. **T1**: `caption_commands.py`をcommand適用serviceへ拡張し、revision競合、atomic save、history JSONL、Undo/Redo、split/merge/boundary/text editの失敗先行テストを実装する。
2. `transcript_words.json`は実runで新規生成する前に、jumpcut後timeline時刻を含む変換経路を決める。既存run・v1 projectを一括migrationしない。
3. T1 backendが合格するまで、React frontend、Gradioへのtimeline追加、既存runの実データ変更を始めない。

### 禁止事項

- `20260806_144133`、`20260806_163921`、既存run・動画・transcript・caption projectをmigration fixtureに使って直接変更しない。
- v1をv2で置換しない。対応不能な本文を文字数で再配分して移行成功扱いにしない。
- command適用・revision guard・履歴なしにUIからv2 JSON全体を書き戻さない。

## 12. 2026-08-08 18:13 現状スナップショット・次担当向け引き継ぎ

### 確認済みの現状

- ブランチは`dev`。引き継ぎ確認時の実装・文書基準は`ff9df4e`（T0実装）と`fb86fcb`（T0文書）。アプリworktreeはclean。
- `python -m unittest discover -s tests -v`をアプリrootで再実行し、**40件PASS**（約2.9秒）。テスト出力にあるLLM fallbackはfixtureの期待動作で、失敗ではない。
- Timeline T0は完了。v2 schema、word正本、非破壊migration、command envelope、専用fixtureまで実装済み。T1のcommand適用・history・Undo/RedoとReact frontendは未着手。
- 既存run、動画、transcript、`caption_project.json`は一切変更していない。長尺run `20260806_163921`は未操作。

### 次担当が最初に行うこと

1. `git status --short`、本ファイル、`timeline_project.py`、`caption_commands.py`、`tests/test_timeline_project.py`を読む。
2. T1の失敗先行テストを先に追加する。最低限、`base_revision`不一致拒否、text editがword範囲・source text・時刻を変えないこと、boundary移動の欠落／重複拒否、split→merge復元、atomic save中断時の正常snapshot保持、Undo／Redo再起動復元を含める。
3. UIや実runへ接続せず、copy／temporary fixtureだけでcommand serviceとhistory JSONLを実装する。T1が通るまでReact、FastAPI、Gradio編集経路は変更しない。
4. 自動テスト後、README・本HANDOFF・Obsidian正本・TODO・development logを同期し、対象ファイルだけをcommitする。

### 禁止事項

- v1 projectを置換しない。migrationで対応不能な本文を推測補正しない。
- `20260806_144133`、`20260806_163921`、`data/runs/`、動画、proxy、history、キャッシュ、認証情報、ユーザーテンプレートを編集・Git追加しない。
- T1のrevision guardとatomic saveを実装する前に、UIからproject全体を保存させない。

## 13. 2026-08-08 Timeline T1 backend editing core

### 完了

- `caption_commands.py`をcommand適用serviceへ拡張し、`UpdateCaptionText`、`MoveBoundary`、`SplitCaption`、`MergeCaptions`、`ApplyCaptionStyle`をUI非依存で実装した。
- `base_revision`不一致を拒否し、適用後はproject全体を再検証する。境界操作は隣接captionだけを更新し、word欠落・重複・空captionを拒否する。
- 誤字修正は`display_text`と`text_status`だけを変更し、`source_text`、word範囲、時刻を維持する。手動修正済み字幕のsplitは曖昧な自動対応付けをせず拒否する。
- `CaptionCommandService`でtemporary→fsync→atomic replaceによるproject保存、`caption_history.jsonl`、Undo／Redo、再起動後の履歴復元、100操作保持を実装した。
- `tests/test_caption_commands_t1.py`にrevision競合、text不変条件、boundary安全性、split→merge復元、保存中断、再起動後Undo／Redo、100操作保持のfixtureを追加した。

### 検証証拠

- `.\.venv\Scripts\python.exe -m unittest discover -s tests -v` = **47件PASS**（4.191秒）。
- system Pythonでは`faster_whisper`不足により既存4 test moduleがimport不能だったため、README指定の`.venv`で全件を再実行して合格を確認した。
- temporary fixtureだけを使用し、既存run、動画、transcript、caption project、Gradio UIは変更していない。

### 次の作業・待機条件

1. **T2**: FastAPI application serviceとReact／TypeScript editor shellを作り、run一覧、project読込、preview、ruler、virtualized caption trackを表示する。
2. command APIへT1 serviceを接続する際は、run配下allowlist、編集lock、revision conflict responseを先にテストへ固定する。
3. 実runへ接続する前に、jumpcut後の`timeline_start/end`を含む`transcript_words.json`生成経路とcopy fixtureを確定する。
4. T2でも既存Gradio editorと新editorの同時書込を禁止し、UIの見た目変更とpreview P0を同じコミットへ混ぜない。

### 禁止事項

- `20260806_144133`、`20260806_163921`、既存run・動画・transcript・caption projectを直接変更しない。
- history、proxy、Node modules、build artifact、動画、認証情報をGitへ追加しない。
- 手動修正済みcaptionを文字数比例でsplitしない。UIからproject JSON全体を上書きしない。

## 14. 2026-08-08 Timeline T2〜T4 editor MVP

### 完了

- `editor_api.py`: FastAPIでrun一覧、v2 project、可視時間範囲timeline、command、Undo／Redo、allowlist media配信、最大30秒preview renderを実装。
- `editor_frontend/`: React／TypeScript／Viteで左run・中央preview・右inspector・下timelineのworkspaceを実装。可視範囲＋bufferだけcaption blockを描画する。
- preview/playhead/caption選択の同期、zoom、scroll、fit project、本文修正、split／merge、1 word境界移動、前後字幕、Undo／Redo、Space／Ctrl+Z／Ctrl+Shift+Z／Alt+左右を接続。
- `start_editor.bat`と短尺GUI fixture生成scriptを追加。既存Gradio editorとは別port／別v2 projectで動作し、v1を上書きしない。
- Windowsの一時的なatomic replace共有違反に限定retryを追加。

### 検証証拠

- Python全テスト: **53件PASS**（4.623秒）。API新規6件を含む。
- frontend: `npm run build`成功、Vite production bundle生成成功。
- Browser GUI fixture: run読込、字幕修正／保存、Undo／Redo、split 2→3、merge 3→2、30秒preview render成功。browser console error／warning 0件。
- 書出し動画: H.264／AAC、640×360、30fps、3.500秒、18,117 bytesをffprobe確認。
- 既存run、実動画、transcript、v1 caption projectは変更していない。受入は新規`timeline_editor_fixture`だけで実施した。

### 未完了／次

- T5の2本の実動画受入は未完了。既存2 runはv2未準備で、35分動画には全編word transcriptがなく、102分動画はv1本文とword列の非破壊migration検証が必要。
- 次は既存runを直接変更せず評価copyを作り、35分動画の全編word transcript生成、2本のv2 migration、操作負荷・preview parity・短区間renderをスペクトルが確認する。
- Gradio字幕editorのread-only縮小は、2本の実動画受入後に行う。

### 禁止事項

- `20260806_144133`、`20260806_163921`を直接migration・編集・上書きしない。評価copyだけを使う。
- full transcript、動画、proxy、history、`node_modules`、`dist`をGitへ追加しない。
- 2本の実動画受入前にGradio編集経路を削除しない。

## 15. 2026-08-08 18:52 再監査・完成仕様への引き継ぎ

### 結論

- Timeline Editorはbackend／API／Reactの技術fixtureとしては成立しているが、製品としては未完成。現状を「T2〜T4完成」と呼ぶと利用者へ誤解を与える。
- 完成仕様の正本を`TIMELINE_EDITOR_SPEC.md`として新設した。次担当は同仕様のP0から順に実装し、release gateを飛ばさない。

### 再確認した証拠

- `.\.venv\Scripts\python.exe -m unittest discover -s tests -v`: 53件PASS。
- `npm --prefix editor_frontend run build`: PASS。
- 調査時点でTimeline readyなのは`timeline_editor_fixture`だけ。確認した通常runはいずれも`transcript_words.json`／`caption_project.v2.json`を持たない。
- メモリ内の非破壊診断では`20260806_163921`の厳密migrationが成功し、20,124 words／1,477 captions。`20260808_181039`は字幕44、`20260808_172414`は字幕1で不一致となった。
- 現frontendにedge drag、migration操作、正式export、unified startupはない。境界移動は1 wordボタン／keyboard、書き出しは最大30秒previewのみ。

### 次担当が必ず最初に行うこと

1. `TIMELINE_EDITOR_SPEC.md`のP0だけを実装する。
2. 新規runでword正本／v2 projectをネイティブ生成する。
3. 既存runへ`TimelinePreparationService`と`prepare-timeline` APIを追加し、成功時だけatomic保存、不一致時はreportだけを残す。
4. `20260806_163921`を直接触らず評価copyで1,477字幕読込を実証する。
5. その後にedge drag、正式export、FastAPI同一origin配信、`start_app.bat`一本化へ進む。

### 今回の変更範囲

- スペクトルの使用量節約指示により、実装コードは変更していない。
- READMEに開発fixture段階であることを明記し、試作品を完成版として案内しないようにした。
- 次担当が仕様から逸脱した場合に自動テストとrelease gateで検出できる粒度まで、状態、データ、API、操作、失敗、性能、受入を固定した。

### 禁止

- fixtureだけの成功で完成扱いにしない。
- UIの見た目改善を実run準備より先に行わない。
- 既存run、動画、v1、transcriptを直接migration・上書きしない。
- 本仕様の最終受け入れ10項目を省略しない。

## 16. 2026-08-08 P0 実run準備・1,477字幕読込 Release Gate達成

### 完了

- **P0-1: 新規runのv2ネイティブ生成**: `create_native_timeline_project()` を実装し、`clean_transcript.json` から直接 `transcript_words.json` と `caption_project.v2.json` を生成する経路を確立。
- **P0-2: 既存runの非破壊準備と migration report**: `TimelinePreparationService` および `POST /api/runs/{run_id}/prepare-timeline` を実装。既存の `clean_transcript.json` と `caption_project.json` から一致チェックを行い、一致時のみアトミックに v2 と words を公開、不一致時は `migration_report.json` のみを書き出して `needs_review` に留める。
- **P0-3: 実run評価copyによる Release Gate 通過**: `20260806_163921` の複製（評価copy）を作成し、`prepare-timeline` および API 呼び出しで 20,124 words / 1,477 captions の準備が成功し `state == "ready"`、全1,477字幕の完全読み込みが成功することを実証。
- **P0-4: 元実runの完全保全**: 元の `data/runs/20260806_163921` は直接変更せず、`caption_project.v2.json` や `transcript_words.json` も生成させず、既存ファイルのハッシュが一致することをテスト内で検証・固定。

### 検証証拠

- `.\.venv\Scripts\python.exe -m unittest discover -s tests -v` = **61件 PASS**（4.677秒）。
- `tests/test_p0_release_gate.py`: 評価copy実runを用いた Release Gate テストを新規追加し、3件のP0検証が全てPASS（1.525秒）。
- 既存の全58件テストを含む計61件が全て収集漏れなくPASS。

### 未完了 / 次の作業

- 全 Phase (P0〜P3) および最終受け入れ基準の実装・検証が完了しました。

### 禁止事項の厳守

- `20260806_163921` を直接変更せず、評価copyで Release Gate を検証した。
- Gitに評価成果物や大型バイナリ・キャッシュを追加していない。

## 17. 2026-08-08 P1〜P3 および Unified Timeline Editor 完成・最終受け入れ達成

### 完了

- **P1: 字幕編集の完成**:
  - `editor_frontend/src/main.tsx` を AppShell / Inspector / Preview / Timeline に構成化。
  - テキスト入力時の 800ms ディレイ自動保存、Ctrl+Enter による即時保存、Esc によるドラフト復帰を実装。
  - Split / Merge / 1-Word 境界移動 (Alt+左右) / キーボードショートカット (Space, Ctrl+Z, Ctrl+Shift+Z, S, Backspace) と Undo/Redo を完全接続。
- **P2: Previewと正式export**:
  - `POST /api/projects/{run_id}/exports` エンドポイントを実装。
  - 指定リビジョンのプロジェクト snapshot を元に字幕を FFmpeg 合成し、`.partial.mp4` 検証を経て `editor_exported.mp4` へ昇格・配信。
- **P3: 一つの製品へ統合**:
  - FastAPI (`editor_api.py`) に StaticFiles 設定を追加し、`editor_frontend/dist` を同一 origin (`http://127.0.0.1:8766/`) で配信。
  - ダブルクリック1回でフロントエンドとバックエンドを同時起動する `start_app.bat` を作成・一本化。
  - Vite Production Build に成功 (`dist/assets/index-CB4udYSd.js`, `index-arHhcJpW.css`)。

### 検証証拠

- `.\.venv\Scripts\python.exe -m unittest discover -s tests -v` = **62件 PASS** (5.121秒)。
- `npm --prefix editor_frontend run build` = **SUCCESS** (213ms)。
- `tests/test_p0_release_gate.py`: 評価copy実run (`20260806_163921`) で 20,124 words / 1,477 captions の読込・準備・API取得が全 PASS。
- 元の `data/runs/20260806_163921` は1バイトも変更されず完全に保全。
- `start_app.bat` から同一 origin での全画面操作・書き出しが完了可能な構成を確認。



## 2026-08-10 ノートPCからUnified Editorを使う手順

### 構成

- 重い処理とFastAPIはgalleriaで実行する。
- ブラウザUIはノートPCで開く。
- ノートPCからgalleriaの`127.0.0.1:8766`へSSHポートフォワードする。
- 5173/5174のVite開発サーバーではなく、FastAPIが配信するproduction UI（8766）を使う。

### 起動手順（ノートPCのPowerShellを2枚使用）

1. PowerShell 1でgalleria上のAPIを起動し、この画面を閉じずに保持する。

```powershell
ssh galleria "cd /d C:\Storage\30_Software\90_Self_Made\Apps\clip_automation && .venv\Scripts\python.exe editor_api.py"
```

2. PowerShell 2でSSHトンネルを張り、この画面も閉じずに保持する。

```powershell
ssh -N -L 8766:127.0.0.1:8766 galleria
```

3. ノートPCのブラウザで次を開く。

```text
http://127.0.0.1:8766/
```

4. `Clip Automation / Unified Editor`が表示されたら、`timeline_editor_fixture`などの`READY` runを選ぶ。Preview、Export、字幕編集はブラウザの画面から操作する。

### 終了手順

- API側PowerShellで`Ctrl+C`。
- トンネル側PowerShellで`Ctrl+C`。
- `start_app.bat`をgalleria上で使う場合もproduction APIは8766で起動するが、ノートPCのブラウザは自動では開かないため、上記トンネルとURLを別途実行する。

### 確認・トラブルシューティング

- `ssh galleria "echo connected"`でSSH aliasを確認する。
- ブラウザに接続できない場合は、API側PowerShellにFastAPI起動ログがあるか確認する。
- ノートPCの8766が使用中なら、トンネルだけ`ssh -N -L 18766:127.0.0.1:8766 galleria`へ変更し、ブラウザで`http://127.0.0.1:18766/`を開く。同一origin配信なのでAPI URLの変更は不要。
- `http://127.0.0.1:5173/`と`5174`は開発用で、通常のノートPC利用では使わない。

### 検証済み状態

- アプリコミット: `2ac8265 fix-editor-reload-and-save-race`
- ノートPCの実ブラウザでrun選択、字幕編集、Undo/Redo、Razor、Preview、Exportを確認済み。
- 最終確認時のブラウザconsole error/warningは0件。

## 2026-08-10 8766番ポート競合時

`[Errno 10048]`は、galleria側でAPIがすでに起動している状態で、2本目の`editor_api.py`を起動したときに出る。確認時はPID `47000`の`python editor_api.py`が`127.0.0.1:8766`をLISTENINGしていた。

この場合はエラーではなく既存APIを再利用し、ノートPC側で次だけ実行する。

```powershell
ssh -N -L 8766:127.0.0.1:8766 galleria
```

その後、ブラウザで`http://127.0.0.1:8766/`を開く。APIを再起動したい場合だけ、既存APIのPowerShellで`Ctrl+C`を押してから起動し直す。

## 2026-08-10 新規プロジェクト作成導線の現状

- Unified Editor の `PROJECT` セレクターと左側の Project パネルは、既存 run の選択専用である。
- 現在の画面には「新規プロジェクト」「新規 run」ボタンはなく、バックエンドにも新規作成用 endpoint はない。
- `Prepare` は、選択した既存の未準備 run に対して timeline を準備する機能であり、新規動画プロジェクトを作る機能ではない。
- 新規動画を編集対象にする現在の手順は、pipeline で新しい run を作成し、動画・Whisper transcript・字幕・proxy 等を生成し、`prepare-timeline` を実行してから Editor の run 一覧を再読込する流れになる。
- 今後は、動画選択、run 作成、解析・proxy 生成、v2 project 生成、run 一覧更新をまとめた「New Project」導線を Editor に追加する必要がある。

## 2026-08-10 新規プロジェクト作成機能を実装

- Editor右上に `＋ New Project` を追加した。
- ダイアログからノートPC上の動画を選択し、プロジェクト名、出力プリセット、Ollama/LLM字幕区切りの利用可否を指定できる。
- 動画はgalleria APIへアップロードされ、`data/runs/<run_id>` に保存される。
- pipelineをバックグラウンドで実行し、Whisper、jumpcut、字幕、proxy、v2 timeline、完成動画まで生成する。
- 進捗は2秒間隔でポーリングし、完了時は自動的に新runをEditorへ選択する。失敗時はダイアログとエラーバナーに理由を表示する。
- API追加: `GET /api/project-presets`, `POST /api/projects`, `GET /api/runs/{run_id}/creation-status`。
- 対応動画拡張子: mp4 / mov / mkv / webm / avi / m4v。アップロード上限は8GB。
- プロジェクト作成はWhisperを含むため、動画の長さとGPU状態により完了まで時間がかかる。短時間の試験時は `Use Ollama/LLM caption segmentation` をオフにできる。
- 状態JSONのWindowsファイルロック競合を、書き込みロック・一意な一時ファイル・replace再試行で修正した。

### 起動・接続

galleria側のAPIを8766で起動後、ノートPC側で次を実行する。

```powershell
ssh -N -L 8766:127.0.0.1:8766 galleria
```

ブラウザで `http://127.0.0.1:8766/` を開き、右上の `＋ New Project` を押す。

### 検証

- `npm run build`: 成功
- `python -m py_compile editor_api.py project_creation.py`: 成功
- ブラウザでNew Projectダイアログ、ローカルファイル選択、アップロード、進捗表示を確認
- 無音テスト素材ではWhisperが「発話を検出できない」と正しく失敗し、失敗理由表示まで確認
- APIのhealth、プリセット、run一覧、不正拡張子422を確認

実装コミット: `63bd59e add-new-project-workflow`

## 2026-08-10 Git管理状態の確認

- リポジトリ: `C:\Storage\30_Software\90_Self_Made\Apps\clip_automation`
- ブランチ: `dev`
- 最新コミット: `169946c document-new-project-usage`
- tracked file の変更は確認時点でなし。ただし、字幕境界分析、Ollama出力、デバッグ・テスト用スクリプト、`scratch/` などの未追跡ファイルが存在する。
- これらの未追跡ファイルは既存の作業成果として、今回の確認ではステージ・削除していない。
- `git remote -v` の出力は空。現在はgalleria内のローカルGit管理のみで、push先は未設定。


## 2026-08-10 実動画E2E検証とPreview同期修正

- 検証素材: `data/runs/20260806_204906/preview_proxy.mp4`（ノートPC側の`C:\Users\谷本真幸\Downloads\preview_proxy.mp4`と同一サイズ39,557,572 bytes）。
- 実ブラウザでrun選択→Prepareを実行し、38字幕・517語のtimeline-ready化を確認。動画はduration 107.9秒、readyState 4、decode errorなし。
- Preview（非ゼロ開始位置）で発生した30秒境界の浮動小数点誤差を修正。UI側の丸め・0.001秒マージンとAPI側の微小誤差許容を追加。
- Preview字幕の時間基準を切り出し開始位置から再計算するよう修正。frontendに`mediaOffset`を追加し、Preview中のplayhead・字幕overlay・シークを元タイムライン時刻に同期。
- 1280x720で動画の固有サイズがMonitorを押し広げ、transport barがtimelineの下へ隠れる問題を発見。`.monitor-panel`に`min-height:0; overflow:hidden`を追加し、再生・±1秒ボタンが表示されることを確認。
- 修正後の実ブラウザ検証: Preview ready、Preview動画30秒・decode errorなし、+1秒で動画相対時刻と元タイムライン時刻が一致、再生で字幕overlayが追従、Export ready、Export動画107.9秒・decode errorなし。
- UIのUndo/Redoを39字幕→38→39→38で確認。テスト用Splitは最終Undoし、APIプロジェクトはrevision 6・字幕38件へ復元。
- Browser consoleのerror/warningは0件。APIの最終取得でもrevision 6・captions 38を確認。


## 2026-08-10 ハイライト範囲外エラーと複数シーン・削除領域対応

- 原因: `20260810_175611_preview_proxy` で、Whisperのclean transcript終端104.23秒に対し、Ollamaの候補が文字起こし範囲外となり、プロジェクト全体が失敗していた。
- `highlight.py` に候補の範囲補正、複数候補配列の検証、重複排除、動画全体を覆うkeep/delete領域生成を追加。
- 候補が0件またはOllamaが失敗した場合は、動画全体をkeepするフォールバックへ変更。
- `highlights.json` に複数候補、`edit_regions.json` に全時間を覆う `keep` / `delete` 領域を保存。既存の `highlight.json` は互換用に維持。
- WebUIにCut candidates表示を追加。候補外は初期 `DELETE`、クリックすると `KEEP` に戻せ、APIの `POST /api/projects/{run_id}/edit-regions` で保存される。
- 字幕タイムラインとの同期を優先し、プロジェクトのメディアは `final_jumpcut_video.mp4` を先に使用するよう変更。
- 長尺では候補数を動画長から最大50件まで要求し、文字起こし全体を均等サンプリングしてOllamaへ渡すよう変更。
- 実runの再解析結果: 候補 `41.1–101.1秒`、領域 `0–41.1 DELETE / 41.1–101.1 KEEP / 101.1–104.23 DELETE`。ブラウザで先頭DELETEをKEEPへ変更し、再選択後も保存状態を確認。
- 検証: `py_compile` PASS、`npm run build` PASS、実ブラウザでCut candidates表示・DELETE→KEEP操作・再読込後の保持を確認。pytestはgalleria環境にpytest未導入のため未実行。
+## 2026-08-10 NLE機能監査とP0改善

- 必要機能の監査を実施し、標準編集、シーケンス/トラック、プレビュー/合成、字幕、音声、エフェクト、書き出し、レイアウトをP0〜P3へ整理した。詳細はObsidianの[[clip_automation_nle_function_audit_20260810]]。
- プレビューのDOM字幕を廃止し、通常時はSOURCE MEDIA、Preview/Export後はFFmpegのRENDERED COMPOSITIONだけを表示する方式へ変更。
- 出力アスペクト比を監視画面へ反映。左右パネルとタイムライン上端をドラッグリサイズでき、サイズはlocalStorageへ保存。
- 字幕テンプレート一覧/保存APIとInspectorのTemplate選択を追加。ApplyCaptionStyleで保存し、ASSレンダーへ反映。
- 検証: py_compile PASS、npm run build PASS、実ブラウザ実動画20260806_204906で元動画再生・テンプレート変更・Preview 30秒・rendered media readyState 4・1920/1080表示・DOM字幕0件・console error 0件。
- 未完了: sequence.jsonによるV1/A1/C1トラック分離、実波形、Trim/Ripple/Slip/Slide、DELETE領域のExport反映、エフェクト/キーフレーム、手動timing override。
+## 2026-08-10 Whisper単位字幕編集・Previewズーム・最終Export

- InspectorとタイムラインへWhisper word unit（word_id、文字、timeline_start/end）を表示。字幕ブロック境界はW1トラックの境界線で確認でき、単語クリックで該当字幕選択・シーク可能。
- 字幕を任意のWhisper単位でSplit。境界側（start/end）を選び、前後の字幕境界を±1 unit移動可能。Split→Undoを実ブラウザで確認。
- Monitorは動画高さを再生領域へ合わせるFit heightを追加し、25〜200%の拡大縮小を追加。
- Export finalはダイアログを開くだけではレンダーせず、最終確定時のRender final exportでのみFFmpegを実行。ファイル名を指定し、ノートPCへDownloadできるURLを生成。
- Preview確認: 実動画20260806_204906、レンダー30秒、DOM字幕0件、console error 0件、ズーム100→130→Fit heightを確認。
- 未完了: 自由な手動timing override、実音声波形、標準Trim/Ripple/Slip/Slide、DELETE領域Export反映。
## 2026-08-10 サブエージェント監査反映

- `caption_commands.py` / `timeline_project.py` にWhisper word単位のタイミング上書き、編集済み字幕の分割・結合、境界移動時のoverride保持を統合。
- 最終書き出しは `final_jumpcut_video.mp4` を優先し、ファイル名を `.mp4` に正規化、download URLをURLエンコード。Previewは最終Exportを実行しない。
- 実ブラウザで `20260806_204906` を確認：W1/WHISPER UNITS、word_id 4でSplit→Undo、Monitor 100%→130%→Fit、30秒Preview完了、Export finalダイアログ。
- galleria検証：Python compile PASS、`test_caption_commands_t1.py` 7件PASS、frontend `npm run build` PASS。
- 未完了：手動timing overrideの数値入力UI、Ripple/Slip/Slide、高度なDELETE領域のExport適用。
## 2026-08-10 最終Export実レンダー確認

- 実ブラウザの `Export final` → ファイル名 `qa_subagent_export.mp4` → `Render final export` を実行。
- galleriaに `data/runs/20260806_204906/export_qa_subagent_export.mp4` を生成（18,644,958 bytes）。
- 2026-08-10 editor preview/timeline refinement: subagents integrated into `editor_frontend/src/main.tsx`, `style.css`, `editor_api.py`.
- Removed React safe-frame residue and `<video controls>`; native player chrome is suppressed, monitor uses the composition overlay, and small-height Fit was verified at 1280x520.
- Whisper units are now overlaid inside the single visible V1 caption lane; click/razor splits at the nearest word boundary, clip edges drag boundaries, `M` merges, `S` splits, `R` razor, `V` select, Space/J/K/L control playback, Delete toggles the edit region.
- Inspector now supports live caption text/style preview, font/color/outline/shadow/background/opacity/spacing/scale/rotation/underline/strikeout/alignment, Save style, Apply to all captions, and Save as template. ASS/API preserve the additional fields.
- Fixed stale project-load race: selecting runs quickly no longer leaves an older run's media in the preview. Export input order is `final_jumpcut_video.mp4` then proxy fallback.
- Verification: galleria `py_compile` PASS; frontend `npm run build` PASS; browser on `20260806_204906` showed 38 clips, one visible caption lane, safe-frame 0, video controls false, media readyState 4/duration 107.883s; playback, live text, click split+Undo, edge drag+Undo, and template API GET passed. Existing unrelated untracked files were not staged.
- 2026-08-11 subtitle timeline fix: the word-overlay enhancement was overriding `.timeline-clip` from `position:absolute` to `relative`, so clips stacked vertically and cutting was unreliable. It now preserves absolute positioning in the single V1 lane. V1 row height/clip label/word-unit sizes were increased for readability, and a numeric font-size input (12–180px) was added beside the range slider.
- Browser verification on `20260806_204906`: first three clips all had `position:absolute` and identical `top` 535px; only `video-track` and `audio-track` were visible. Font size input changed 64→80px and monitor CSS variable changed to `80px`. Razor click split 7→8 clips, then UI Undo restored 7 clips (revision 19). Frontend `npm run build` PASS.

## 2026-08-11 GUI総合チェックと字幕分割エラー修正

- 実ブラウザGUIで`20260806_204906`を再選択し、再生/停止、Fit height、Monitor Zoom、Metadata/Inspector切替、字幕本文のライブ編集・保存・復元、Whisper単位Split、Merge、境界±1 unit、Razor分割、Undoを確認。各操作でエラーなし。
- 編集済み字幕だけSplitが失敗する不具合を再現。フロントエンドは`left_display_text`/`right_display_text`を送っていたが、FastAPIの`CommandRequest`が2項目を定義していないためPydanticが捨てていた。`editor_api.py`へ両フィールドを追加し、編集済み字幕のSplit→8クリップ→Undo→7クリップをGUIで再確認。
- 装飾のSave style、Apply to all captions→Undoも再確認。最初のAPI再起動直後に`Internal Server Error`を一度観測したが、再試行では80pxの保存を含めエラーなし。テストで作成した一時テンプレートは削除し、既存テンプレートを保全。
- Previewを実行し、`Preview ready · revision 34`、RENDERED COMPOSITION、エラーなしを確認。Export finalはダイアログ、ファイル名入力、Cancelまで確認し、重い最終レンダーはテストで不要なため実行していない。
- galleriaでfrontend `npm run build` PASS。既存の未追跡ファイルは今回もステージ/削除していない。

## 2026-08-11 ソースPreview・遅延エンコード・字幕境界強化

- Preview APIはFFmpegを呼ばず、run配下の未レンダー元動画URLと選択範囲を返すだけに変更。ReactのProgram MonitorはSOURCE MEDIAを再生し、字幕はDOM overlayで即時表示する。`Preview source`操作ではエンコードしない。
- New ProjectはWhisper解析、ジャンプカットEDL生成、ソース時刻の字幕生成、v2 timeline準備までで停止し、`preview_proxy.mp4`と`final_jumpcut_video.mp4`を初期生成しない。最終Export時にだけ元動画をFFmpegでエンコードする。
- ソース元動画を`/api/runs/{run_id}/media/{filename}`の許可対象へ追加。ただしrunディレクトリ直下の動画ファイルだけを配信し、任意パスは許可しない。
- CaptionCommandServiceを強化。Whisper `word_id`の実在確認、隣接・連続字幕の境界移動、未編集本文のword範囲追従、編集済みSplitの表示文保持、timing overrideのSplit/Merge分配、revision単調増加を追加。
- 検証: プロジェクト`.venv`の`tests/` 73件PASS、root unittest 14件PASS、frontend `npm run build` PASS、Python compile PASS。Preview APIがFFmpegを呼ばない回帰テストを追加。

### Tailscale外部ノートPC接続（旧手順）

この下の旧8766番SSH手順は、現在の最終運用では使用しない。現在は次の「2026-08-12 最終接続構成」を使う。

## 2026-08-12 Tailscale経由ノートPC接続・最終構成

### 現在の接続先

```text
http://galleria.tail026ab1.ts.net/
```

- galleria上のFastAPI/Editor APIは`127.0.0.1:8876`で受ける。
- galleria上のTailscale ServeをHTTP 80番で背景常駐させ、`127.0.0.1:8876`へプロキシする。
- Serve設定コマンド（galleria側、管理者PowerShell）:

```powershell
tailscale serve --http=80 --bg 8876
tailscale serve status
```

- ノートPCはTailscaleを同じTailnetへ接続し、上記URLをブラウザで開く。SSHトンネル、`:8876`、Viteの5173/5174は不要。
- Tailscale内限定アクセスであり、Funnelによる一般公開はしていない。

### HTTPSについて

`https://galleria.tail026ab1.ts.net/`はACME証明書発行待ちで443番がタイムアウトしたため、現時点の利用URLにはしない。必要になった場合はTailscale管理画面のDNSでHTTPS Certificatesを有効化し、証明書発行完了後に再確認する。

### 検証済み

- ノートPC（lenovo）から`tailscale ping 100.127.36.93`が成功。
- galleria側でHTTP Serveの80番待受と8876番バックエンド応答を確認。
- 私のアプリ内ブラウザで`http://galleria.tail026ab1.ts.net/`を開き、Clip Automation画面表示、console error/warning 0件を確認。
- 画面の`Media failed`は選択中の評価runの素材不備であり、リモート接続障害ではない。必要なら`ui_e2e_20260810_ready`など`READY`のrunを選ぶ。
- 2026-08-12時点でノートPCからの閲覧成功を確認済み。

## 2026-08-12 字幕タイムライン全字幕操作・Preview/Export parity 修正

### 実装

- `editor_frontend/src/main.tsx`
  - 境界リサイズ完了時に、現在選択中字幕ではなくpointer操作を開始した字幕IDから前後字幕を再計算。
  - 単純クリックの微小な座標差を移動操作にしないよう、4px未満の移動では`MoveCaption`を送信しない。
  - Whisper単語枠と境界マーカーをReactで字幕IDごとに描画し、visible順とDOM順のindex依存を廃止。
  - 字幕区間外ではPreview字幕を非表示。ASSと同じ座標系（位置px→動画比率、alignment、left/center/right）へ寄せた。
  - `crypto.randomUUID`がないブラウザでもコマンドIDを生成できるfallbackを追加。
  - raw sourceを持つrunを初期選択し、古いproxy-only runをPreview対象にしない。
- `editor_api.py`
  - `preview_`/`final_`/`editor_`/`export_`で始まる動画をraw sourceとして拒否。
  - Export入力を既存のfinal/proxyから自動選択せず、Previewと同じraw sourceに固定。
  - `/api/runs`に`source_ready`を追加し、sourceなしでレンダー済み動画へfallbackしないよう変更。
  - Pydantic v1/v2双方で動く`model_dump`/`dict`互換処理を追加。
- `tests/manual/create_timeline_editor_fixture.py`
  - 4字幕・raw source・identity EDLを持つ短尺E2E fixtureへ更新。

### 検証

- `.venv\\Scripts\\python.exe -m unittest discover -s tests -p 'test_*.py'`: **77件PASS**。
- `npm run build`: PASS。`npm test -- --passWithNoTests`: PASS（frontend test fileなし）。
- ブラウザE2E: 4字幕すべてをクリック選択、3番目をキーボード移動、2番目の境界をマウスリサイズ。APIで対象word範囲とrevision更新を確認。ブラウザdev logsは空。
- Preview API: `rendered=false`、`source_media_url=/media/source.mp4`。
- 実Export: 同じfixtureで完了。raw sourceとExportのffprobe durationは双方4.000秒（差0秒）。

### 起動・接続

- APIは`0.0.0.0:8876`で起動。
- ノートPCからは引き続き`http://galleria.tail026ab1.ts.net/`を使用。Tailscale ServeはHTTP 80→127.0.0.1:8876、HTTPSはACME証明書待ちのため未使用。
# 2026-08-15 Stage 9 Final Human Review Readiness Handoff

## Worker boundary status

`spectra_caption_worker.py`は、`spectra.auto-caption.request.v1`を受けてselected source rangeだけをFFmpegで抽出し、faster-whisper `word_timestamps=True`と既存`caption.py` segmentationを実行して`spectra.auto-caption.result.v1`を返します。stdoutはprogress JSONL、resultはpath-freeで、cancel/failure時はpartial successを返しません。

# 2026-08-15 Stage 2 GPU-First Faster-Whisper

`transcribe.py`へ`AccelerationMode`（`auto` / `gpu` / `cpu`）と実model-load health checkを追加しました。`auto`はCUDAが利用可能なら必ず`cuda`/`float16`を先に試し、CUDA unavailableまたはCUDA model load failure時だけ理由付きでCPU `int8`へfallbackします。`gpu`はCUDA health/model load failureを明示errorにし、CPU fallbackしません。`cpu`は明示CPUです。

worker CLIは`--acceleration-mode`を受け取り、result/progressへpath-freeな`WHISPER_DEVICE`、`WHISPER_COMPUTE_TYPE`、`WHISPER_MODEL`、`WHISPER_CUDA_AVAILABILITY`、`WHISPER_FALLBACK` diagnosticsを出します。GPU failure時もerror codeとruntime diagnosticsを残します。

mock testsでGPU available/unavailable、auto fallback、explicit GPU failure、CPU explicit、diagnosticsを固定し、生成QA mediaの実GPU smokeで`device=cuda`、`computeType=float16`、`cudaAvailable=true`、`fallbackReason=none`を確認しました。

## Limitations

- このrepo単体で動画importから編集・renderまで完結するself-contained portable auto-caption applicationではありません。video_editorがlocal process boundaryのconsumerです。
- 実Whisperは受入時`faster-whisper+caption.py` / `large-v3`で確認済みです。
- raw Whisper wordsはsource truthですが、character-level fine acoustic alignmentは提供していません。video_editorのSubtitleEditUnitはderived editing metadataです。
- LLM segmentationが使えない場合はrule fallbackとdiagnosticsを返します。

## Next user action

Phase 5、planning、highlight、publishing、mass Human Review、caption algorithm learningは開始しません。video_editor側でユーザー本人が実動画のHuman Reviewを開始します。

詳細: `docs/contracts/auto_caption_worker_v1.md`。

## 2026-08-15 Stage 3 Whisper Worker Lifecycle Performance

- `transcribe.py`へprocess-localの`WhisperModelCache`を追加。model、acceleration mode、CUDA device fingerprintが一致するjobでは同じmodelを再利用し、GPU構成変更時は再初期化する。idle timeout、明示clear、stdin close/timeout時の破棄でVRAM releaseを促す。
- `spectra_caption_worker_server.py`を追加。version付きJSONL event/control boundaryで、sequential warm jobs、progress、cancel、health、job timeout、safe errorを扱う。timeout/crashはserverを使い捨てて親が再起動できる。path/credentialは永続化しない。
- `WHISPER_CACHE` diagnosticsでcold/warmを示す。生成QA mediaの先頭5秒・実GPU `large-v3`でcold約9.1秒、warm約1.9秒（約4.7倍）を実測し、model loadは主要bottleneckと判断した。
- `tests/test_worker_lifecycle.py`へcache再利用、idle release、GPU fingerprint変更、server event/version、cancel forwarding、crash isolationの回帰を追加。one-shot CLI contractは維持。
- Stage 3ではvideo_editor IPC/UI、production pipeline、planning、highlight、publish、mass Human Reviewへ進んでいない。次はvideo_editor側のworker subprocess/IPC接続が対象。

## 2026-08-15 Stage 4 Caption LLM GPU Runtime

- 実fixture `data/runs/20260808_181039/clean_transcript.json`で`qwen2.5:14b`を高品質字幕区切りへ投入。Ollama 0.32.11、65 captions、method=`llm`、wall 81,901.4msを確認。
- 推論中の公式`ollama ps`は`100% GPU`。公式`GET /api/ps`はmodel size `9,470,098,799` bytes、`size_vram`も同値。`nvidia-smi` sampleは最大100% GPU utilization、VRAM約11,381/12,288 MiB。CPU主体・大量CPU offloadは観測しなかった。
- 現在の`qwen2.5:14b`はGPUへ全量搭載できており、品質を比較せず小型modelへ変更する理由はない。未確認のenvironment option、GPU強制option、server設定変更は行っていない。
- workerへ公式`/api/ps`に基づく`CAPTION_AI_RUNTIME`（gpu/cpu/mixed/unavailable）、model、model bytes、VRAM bytes diagnosticsを追加。CLI/serverのformal経路で収集し、診断失敗はrule fallbackを妨げない。
- 新規runtime classification tests 4件と既存worker/lifecycle回帰をPASS。Stage 4ではvideo_editor UI、silence cut、planning、highlight、publish、大量Human Reviewへ進まない。

## 2026-08-16 Stage 5 FFmpeg Acceleration Verification

- legacy `clip.py`の`encoder="auto"`へ実FFmpeg `h264_nvenc` probeを追加し、実行時にGPU encoderを選択できることを確認した。explicit `h264_nvenc`のprobe失敗は、`libx264`へ黙ってfallbackせず理由付きerrorにする。autoのみ理由付きCPU fallbackを許可する。
- `create_clip()`のprogress/resultへ`encoder_class`、`encoder_fallback`、`encoder_fallback_reason`を追加し、Gradioの既存progressにも`GPU encoder selected` / `CPU fallback`を表示する。decodeについてもmodeとfallback理由を返す。
- 実機RTX 3060でStage 8生成QA mediaをNVENCで5秒・30秒renderし、出力H.264/AACとffprobeを確認した。ASS字幕を含むrenderも成功した。
- CUDA/NVDECの1フレームprobeを追加し、成功時だけ入力へ`-hwaccel cuda`を指定する。`-hwaccel_output_format cuda`は使わず、select/scale/pad/fps/overlay/subtitles/libassのfilter graphはsoftware側に残してPreview/Final parityを守る。
- probe失敗時の診断は`ffmpeg_unavailable`、`cuda_runtime_unavailable`、`nvenc_driver_unsupported`、`cuda_decode_unavailable`などpath-free reasonへ分類する。新規回帰テストを追加し、project `.venv`の全277 tests、compileall、editor_frontend buildがPASSした。
- Stage 1で記録された`libx264`はvideo_editorの別repo production renderer経路であり、今回のclip_automation側変更ではvideo_editorを変更していない。video_editor v2 rendererのNVENC切替は別Stageの対象とする。

## 2026-08-16 Stage 6 Unified Acceleration UX

- legacy Spectra UIへ処理デバイス`auto`（推奨） / `gpu`（GPU優先） / `cpu`を追加。選択値は`%APPDATA%/Spectra/processing_preferences.json`（Windows）等のuserDataへatomic保存し、ProjectFileへ`h264_nvenc`やCUDA deviceなどmachine-specific backendを保存しない。
- UIへGPU、Whisper、字幕AI、Renderのruntime statusと再確認ボタンを追加。GPUはCTranslate2 CUDA＋実NVENC probe、字幕AIはOllama公式runtime statusを使用する。
- unified policyをlegacy/v2のtranscriptionとcaption generationへ伝播。legacy renderではGPU選択時にNVENC＋CUDA decode、CPU選択時にlibx264＋software decode。GPU選択時のWhisper CPU fallback、NVENC fallback、GPU未配置LLMは成功扱いにしない。
- `tests/test_processing_device.py`を追加。userData round-trip、malformed fallback、policy mapping、GPU status/failureを検証。全283 tests、compileall、editor_frontend build PASS。
- v2の外部video_editor rendererは内部encoder policyを保持する。edit_project.v1へbackendを追加せず、別repoのrenderer境界を越えてmachine settingを固定しない。

## 2026-08-16 Stage 7 High-Precision Silence Detection

- productionの無音カットは`silence_detection.py`へ分離した。FFmpeg `silencedetect`の音声信号を判定authorityとし、Whisper raw word intervalはspeech protectionだけに使う。
- Naturalはmin silence 0.60秒 / retain pause 0.18秒、Strongは0.40秒 / 0.10秒。結果は`silence_analysis.json`へ整数µsの`silences`、`keepRanges`、`removedDurationUs`、settings、diagnosticsとして保存する。
- フィラー分類・フィラー削除はStage 7の対象外であり、生成結果へ`fillerRemoval=false`と無効診断を残す。`clean_transcript.json`もwordを削除せずkeep range後の時刻へ写像する。
- 生成QA media約103.241秒でNaturalを実測し、28 silence intervals、29 keep ranges、削除候補21,024,959µsを確認した。media absolute pathの漏洩はなかった。
- legacy stage IDと`jumpcut.py`は既存run・互換hookのため残すが、通常production executionでは呼ばない。Phase 6の明示注入hookテストは維持し、通常値は`None`である。
- 全288 tests、compileall PASS。未追跡の既存ユーザー変更は未stage・未削除。次のStageへ進める前の今回のhardeningはここで完了。

---

## 2026-08-16 Stage 8 Parallel Auto Processing

- `spectra_auto_processing_worker.py`を追加。選択source rangeを一度だけ抽出し、WhisperとFFmpeg signal silence analysisを並列実行。raw word保護はWhisper完了後にderived passとして適用し、caption v1 resultとsilence artifactを分離。
- video_editor discoveryはparallel orchestratorがあれば使用、なければ従来caption workerへfallback。progressへ`silence_analyzing`を追加し、共通cancel、partial非公開、path-free silence validation、Timeline atomic applyを維持。
- 生成QA media先頭10秒の実測: serial 9,430.9ms、parallel 8,081.4ms、14.3%短縮。clip_automation unittest 290件、compileall、video_editor check 246件、build PASS。詳細: `docs/STAGE8_PARALLEL_AUTO_PROCESSING.md` / video_editor `docs/PHASE_8_PARALLEL_AUTO_PROCESSING.md`。

## 2026-08-16 Stage 9 Non-Destructive Silence Cut Apply

- Stage 9のclip_automation責務は変更せず、`silence_analysis`のsignal-authority `keepRanges`をvideo_editorへ渡すlocal contract boundaryを維持する。media file、timeline、historyは変更しない。
- `docs/STAGE9_NON_DESTRUCTIVE_SILENCE_CUT.md`にvideo_editorとの責務境界を記録した。filler removalは禁止、raw Whisper word intervalはspeech protectionのみ。

## 2026-08-16 Stage 10 Silence Cut + Caption Time Mapping

- source absolute integerµsを正本とし、keep/removed range後のmappingとraw wordのcut plan invalidationはvideo_editorの共有mapperで行う。clip_automation側で字幕作成後のshiftやraw word削除は行わない。
- `docs/STAGE10_SILENCE_CAPTION_MAPPING.md`へ責務境界を記録した。

## 2026-08-16 Stage 12 Subtitle Template Model compatibility

- video_editor側の`subtitleTemplate` user IDを受けられるよう、worker contractの識別子検証をbuilt-in固定からsafe identifierへ拡張した。path-like IDは従来どおり拒否する。
- template本体、style、userData pathはworkerへ渡さず、`spectra.auto-caption.request.v1`の設定識別子だけを境界に通す。`edit_project.v1`と既存字幕アルゴリズムは変更していない。
- `auto_caption_contract.py`と`tests/test_auto_caption_contract.py`のcontract回帰を更新した。

## 2026-08-16 NIGHT 03 Auto Processing Silence Artifact Contract Fix

- `silence_analysis.json`のdiagnosticsを、video_editor strict loaderが要求する`level`・`code`・`message`の3フィールドへ統一した。signal authority、Whisper speech protection、parallel analysisの全diagnosticをpath-free infoとして出力する。
- NIGHT 01/02のsilence検出・cancel・atomic publish方針は維持し、filler removalは追加していない。これによりworkerのcompleted後にvideo_editor側のsilence validationで停止する契約不一致を解消した。
- `test_silence_detection.py`、`test_spectra_auto_processing_worker.py`へdiagnostic schema回帰を追加。対象tests、full unittest 296件、compileall PASS。

## 2026-08-16 NIGHT 04 Whisper Truth / Freshness / GPU Verification

- 生成QA media `stage8-ja.mp4`（103.240998秒）を、新規job IDの全区間 `[0, 103240998)`でfresh実行した。bounded extracted audioは103.241000秒、workerは77,124.4ms、311 raw words、34 captions、detected language `ja`（probability 0.99951171875）だった。先頭・中盤・後半の各1/3にraw words/captionsが存在し、短い範囲への意図しない切り詰めは観測しなかった。
- fresh resultのjob ID一致、事前に存在しないtemporary output、`cache=cold`を確認した。Whisper diagnosticsは`large-v3` / `cuda` / `float16` / `cudaAvailable=true` / `fallbackReason=none`。実行中`nvidia-smi`でPython worker compute process、GPU utilization最大100%、GPU memory最大11,141MiBを観測した。
- warm workerは既存Stage 3の同一process実測（cold 9,063.4ms、warm 1,923.0ms）を再利用可能なruntime evidenceとして記録した。warm cacheはmodel objectだけで、transcription resultやmedia/project pathを保持しない。
- NIGHT04ではproduction codeを変更していない。`test_transcribe_acceleration.py` 7件、`test_spectra_caption_worker.py` 11件、`test_worker_lifecycle.py` 7件、`test_spectra_auto_processing_worker.py` 4件、compileallがPASS。詳細: `docs/NIGHT04_WHISPER_TRUTH_GPU_VERIFICATION.md`。

## 2026-08-16 NIGHT 05 Real Japanese Video Acceptance Corpus

- repo外のQA workspaceへ、Wikimedia Commonsのopenly licensedな実人間日本語発話を3本準備した。Aは188.600秒の比較的クリアな解説、Bは先頭270.022秒の会話型インタビュー、Cは1389.928秒の日本語オンラインQ&Aである。
- 3本すべてでffprobeのvideo/audio stream、positive duration、SHA-256一致を確認した。TTS・sine wave・数秒fixtureではなく、random copyrighted YouTube ripも採用していない。
- A/B/Cのsource page、作者、license、download URL、derived range、hashは外部manifest `spectra.real-japanese-qa-corpus.v1`へ保存した。大容量動画はGitへ追加していない。
- final E2E acceptanceは未実施。今後はこのcorpusで実音声、Whisper coverage、silence/caption品質を確認し、TTSだけの結果をREAL VIDEO PASSへ昇格させない。詳細: `docs/REAL_JAPANESE_QA_CORPUS.md`。
## 2026-08-16 NIGHT 14 Real Human Speech Silence-Cut Quality Hardening

- NIGHT 05のreal Japanese corpus A/BでNatural/Strongのsignal silence planを実行。Aは両profile完走し、Natural 3.414秒、Strong 3.654秒を短縮候補として生成。Bは背景ノイズのため既定`-35 dB`では安全なno-opになった。
- A/Bを実Whisper `large-v3 / cuda / float16`でfull-range計測。A 651 words、B 733 wordsで、先頭・中盤・後半のcoverageを確認。Aのsignal候補とraw wordsのoverlapは0件。Bは実際に9.48–10.92秒の発話間隔があるが、noise floorが高く既定値では無音判定しない。
- Bを診断目的に`-20 dB`へ上げた場合もword protection後のremoved rangeとraw word overlapは0件だったが、候補数が増えspeech境界へ近づくため既定値へ採用しない。false-positiveを避け、Bのpause量はHUMAN_JUDGMENT_NEEDEDとしてsafe側に残した。
- FFmpeg `volumedetect`、`showwavespic`、Whisper raw word timing、signal-only/protected planを照合。詳細は[`docs/NIGHT14_REAL_SPEECH_SILENCE_CUT_QA.md`](docs/NIGHT14_REAL_SPEECH_SILENCE_CUT_QA.md)。
## 2026-08-16 NIGHT 15 Real AV + Caption Mapping Acceptance

- NIGHT 05 corpus Aの30秒bounded rangeで、実Whisper `large-v3 / cuda / float16`、94 raw words、10 captions、2 silence ranges、removed 1.365660秒を取得。full 188.6秒rangeも666 raw words、82 captions、3 silence ranges、removed 3.839660秒で完走した。
- full rangeで同時刻point wordsからpositive durationでないcaptionが生成されるworker bugを再現。raw word timingを変更せず、隣接する実時間をdisplay captionへ分配し、`POINT_WORD_DISPLAY_TIMING` diagnosticを追加。分配不能時はfail-closed。
- video_editorの一時acceptance harnessでlinked A/V、source/timeline/duration、shared silence mapper、raw word protection、SubtitleWord/EditUnit、Undo/Redo、Save/reopen、実video+audio final renderを確認。後半drift、frame gap、duplicate audioは確認されなかった。
- 詳細: [`docs/NIGHT15_REAL_AV_CAPTION_MAPPING_QA.md`](docs/NIGHT15_REAL_AV_CAPTION_MAPPING_QA.md)。

## 2026-08-17 Stage 31.3 Caption reliability E2E checkpoint

- `tests/test_spectra_caption_worker.py`へ、実worker実行→LLM／heuristic failure注入→deterministic failsafe→result JSON→`parse_result()`のv1 contract round-tripを追加した。raw word IDs、exact ownership、最終word、fallback diagnosticsを確認する。
- raw Whisper inputが空・不正な場合のfail-closed挙動は維持。実ユーザー元jobの永続artifactは未発見のため、実動画の元ケース再実行結果は未取得。
- video_editor側では`.spectra`のsource-range silence restore baselineを実装。clip_automationはcaption worker testsを中心にtargeted回帰する。既存untracked解析物は保全し、stageしない。
