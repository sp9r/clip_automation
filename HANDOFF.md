# clip_automation 開発引き継ぎ

最終更新: 2026-08-08 14:45 JST
リポジトリ: `C:\Storage\30_Software\90_Self_Made\Apps\clip_automation`
ブランチ / 監査対象コードHEAD: `dev` / `2b3f328`
利用者向け手順: `README.md`
Obsidian正本: `30_Projects_and_Ideas/youtube_clip_automation.md`

> [!IMPORTANT]
> 次担当は新機能へ進む前に、下記P0の「完成判定の信頼性」を直すこと。現状は自動テスト19件が通る一方、字幕編集後の再レンダリングが開始できず、ハイライト失敗を成功扱いにできる経路がある。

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

## 3. 現状の課題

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

次の順で進めること。

1. `00_INDEX.md`、Obsidianのプロジェクト正本・本ファイル、`git status --short`、`git log -5 --oneline`を読む。
2. 長尺run `20260806_163921`を再開・削除・編集しない。実動画を使う場合は短尺fixtureか明示的なコピーを使う。
3. P0-1の失敗テストを追加し、再レンダリングAPIを修正する。
4. P0-2の失敗・停止・skipped semanticsを決め、少なくとも失敗をcompletedにしないテストを追加する。
5. P0-3の段階fingerprintと動画期待尺検証を実装する。旧manifest互換を壊さない。
6. 未収集テストを正式テストへ直し、HTMLレンダーを一時ディレクトリで自動検証する。
7. 自動テスト後、GUIで「既存の短尺run読込→字幕1行編集→再レンダリング→出力確認」を操作する。単体テストだけで完了扱いにしない。
8. コード変更後は `README.md`、本ファイル、Obsidianの `youtube_clip_automation*`、`youtube_clip_encoding_settings.md`、`development_log.md`、`todo_list.md` を同期する。

開始コマンド:

```powershell
cd C:\Storage\30_Software\90_Self_Made\Apps\clip_automation
git status --short
git log -5 --oneline
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\start_gui.bat
```

完了条件:

- 再レンダリング経路の回帰テストが先に失敗し、修正後に成功する。
- Ollama失敗時にジョブがcompletedにならない。
- 設定変更時に影響段階以降だけが再生成される。
- 全自動テストが収集漏れなく成功し、件数が記録される。
- 短尺GUI操作と最終MP4の解像度・FPS・期待尺・音声・字幕位置を実確認する。
- 変更したファイルだけをstage/commitし、引き継ぎへコミットIDと証拠を追記する。

## 5. 禁止事項

- `20260806_163921`を勝手に再開・削除・上書きしない。
- `data/runs/`、動画、キャッシュ、ユーザーテンプレート、認証情報をGitへ追加しない。
- 手動テストで既存runを直接書き換えない。
- Phase 4までYouTube OAuth・自動投稿を始めない。
- 19件PASSだけでUI・再レンダリング・長尺動作を完了扱いにしない。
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
