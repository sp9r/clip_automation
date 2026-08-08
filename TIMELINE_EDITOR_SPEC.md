# Clip Automation Unified Editor 実装仕様書

- 仕様版: 1.0
- 基準日時: 2026-08-08 18:52 JST
- 対象ブランチ／監査HEAD: `dev` / `337b1fd`
- 対象: 次担当AI、実装者、受入確認者
- 正本: 本ファイル。進捗と証拠は`HANDOFF.md`へ追記する。

> [!IMPORTANT]
> この仕様の目的は「Timeline Editorの画面が表示される」ことではない。新しい動画または既存runを、利用者が一つのアプリから開き、字幕境界と誤字を安全に直し、保存・再読込・Undo・最終書き出しまで完了できることを完成条件とする。

## 1. 現状監査と問題定義

### 1.1 監査済み事実

- `.venv`でPython自動テスト53件はPASSした。
- `npm --prefix editor_frontend run build`は成功した。
- Timeline Editorで編集可能なのは`timeline_editor_fixture`だけだった。
- 調査時点の実runは`caption_project.v2.json`と`transcript_words.json`を持たず、画面ではすべて「v2未準備」になる。
- `20260806_163921`はメモリ内の厳密migrationが成功する。20,124 words／1,477 captions。
- 一部runは厳密migrationに失敗する。例: `20260808_181039`は字幕44、`20260808_172414`は字幕1で本文とword列が一致しない。
- 現UIの境界変更はボタンまたは`Alt+左右`の1 word移動だけで、字幕block端のdragではない。
- 30秒preview renderはあるが、編集revisionを正式な完成動画へ反映するexport経路がない。
- `start_gui.bat`と`start_editor.bat`が分かれ、GradioとReactで編集正本も異なる。
- React実装は1 componentへ集中し、loading／empty／migration／conflict／exportなどの画面状態が分離されていない。

### 1.2 根本原因

1. **実run準備経路がない**: v2 schemaはあるが、pipelineからのネイティブ生成と既存runの安全な準備操作が接続されていない。
2. **二つのアプリが併存**: 処理はGradio、編集は別portのReactで、利用者の作業単位が分断されている。
3. **編集から成果物まで閉じていない**: command保存と30秒previewだけで、正式exportと検証がない。
4. **タイムライン操作が見た目だけ**: block表示はあるが、edge handle、drag preview、snap、ruler、選択範囲、waveformがない。
5. **fixture合格を製品合格と誤認**: 実動画、長尺、大量字幕、再起動、異常系のrelease gateがない。

## 2. 製品ゴールと非ゴール

### 2.1 ゴール

利用者は`start_app.bat`を1回起動し、ブラウザ1画面で次を完了できる。

1. 動画を新規処理する、または既存runを選ぶ。
2. 必要なら安全なTimeline準備を行う。
3. 動画を見ながら字幕を選択する。
4. 字幕の誤字を修正する。
5. 字幕境界をblock端のdrag、split、mergeで修正する。
6. Undo／Redo、保存、終了、再起動、再読込を行う。
7. 指定範囲previewで完成見た目を確認する。
8. 現在revisionを正式な完成動画へ書き出す。
9. 成功または回復可能な失敗理由を画面で確認する。

### 2.2 今回の非ゴール

- BGM、複数映像トラック、トランジション、速度変更、カラー補正。
- Premiere Pro等の完全再現。
- source wordと無関係な自由な字幕時刻編集。
- YouTube自動投稿。

MVPトラックは`V1: 映像参照`、`C1: 字幕編集`の2本とする。音声waveformは表示補助であり編集対象ではない。

## 3. 用語と正本

| 用語 | 定義／正本 |
|---|---|
| run | `data/runs/<run_id>/`に保存された一つの処理単位 |
| word正本 | `transcript_words.json`。word ID、原文、source時刻、timeline時刻を保持し編集しない |
| project正本 | `caption_project.v2.json`。現在revisionと字幕word範囲、表示文字、styleを保持 |
| source text | word正本から導出する変更禁止の文字列 |
| display text | 誤字修正可能な表示文字列 |
| draft | drag中または文字入力中の未確定UI状態。ディスクへ保存しない |
| command | 1回の確定編集。`base_revision`付きでserverへ送る |
| export snapshot | 書き出し開始時revisionの読み取り専用snapshot |

## 4. 必須アーキテクチャ

```mermaid
flowchart LR
    U["Unified React UI"] --> A["FastAPI Application Service"]
    A --> P["Existing Pipeline / Job Manager"]
    A --> C["Caption Command Service"]
    A --> M["Migration and Preparation Service"]
    C --> V2["caption_project.v2.json"]
    M --> W["transcript_words.json"]
    P --> R["Validated Export"]
    A --> E["SSE Job Events"]
    E --> U
```

### 4.1 配置

- FastAPIがproduction build済みfrontendを同一originで配信する。
- 開発時だけVite dev serverを使用する。
- production起動は`start_app.bat`一つ、URLは`http://127.0.0.1:8766/`一つにする。
- Gradioは移行中のみ`/legacy`または別の診断用起動へ隔離し、字幕を書き込ませない。
- frontendは最低でも`AppShell / ProjectBrowser / PreviewMonitor / CaptionInspector / Timeline / ExportPanel / ErrorRecovery`へ分割する。

### 4.2 書き込み所有権

- `caption_project.v2.json`へ書けるのは`CaptionCommandService`だけ。
- frontend、Gradio、migration、rendererはproject JSON全体を直接上書きしない。
- runごとに編集lockを一つ持つ。別sessionが開いた場合はread-only表示し、「編集権を取得」を明示操作にする。
- exportは開始revisionのsnapshotを使う。編集中にrevisionが増えても、実行中exportの入力は変えない。

## 5. run準備仕様

### 5.1 新規run

字幕生成stageの完了条件へ次を追加する。

- `clean_transcript.json`
- `transcript_words.json`
- `caption_project.v2.json`
- v2全体validation PASS

新規runではv1を経由せず、clean transcriptの連続word IDからv2をネイティブ生成する。互換用v1が必要ならv2から派生生成する。

### 5.2 既存run

project状態は以下のenumに限定する。

`not_ready | preparing | ready | needs_review | invalid | locked`

「Timelineを準備」操作は次をtransactionとして実行する。

1. 元runを変更せず、入力ファイルのhashと検証結果を取得する。
2. `clean_transcript.json`からword正本をmemory上で生成する。
3. v1 captionsを先頭から連続wordへ厳密対応付けする。
4. 全件一致時だけtemporaryへwords／v2／migration reportを書き、fsync後にatomic replaceする。
5. 不一致時は`migration_report.json`だけを保存し、状態を`needs_review`にする。v2は作らない。
6. 既存`caption_project.json`、動画、transcriptは上書きしない。

`migration_report.json`は最低限次を持つ。

```json
{
  "schema_version": 1,
  "run_id": "20260808_181039",
  "state": "needs_review",
  "source_hashes": {},
  "word_count": 0,
  "caption_count": 0,
  "first_mismatch": {
    "caption_index": 44,
    "caption_text": "...",
    "word_text": "...",
    "reason": "text_mismatch"
  }
}
```

対応不能runを文字数比例で強制移行してはならない。後続Phaseで「v1時刻に最も近いword境界候補」と差分を利用者へ提示し、確認済み対応だけをcommandとして確定する。

## 6. 画面仕様

### 6.1 一つの作業導線

```text
ホーム／run選択 → 必要ならTimeline準備 → 字幕編集 → Preview確認 → 書き出し
```

上部barには常に以下を表示する。

- プロジェクト名／run ID
- project状態
- 保存状態: `未保存 / 保存中 / 保存済み revision N / 競合 / 保存失敗`
- Undo／Redo
- Preview
- 書き出し
- health（FFmpeg、Ollama、GPU、disk）

### 6.2 workspace

- 左: run一覧、検索、状態filter、処理進捗。
- 中央: 16:9 preview、transport、timecode、字幕overlay。
- 右: 選択字幕のdisplay text、source text、時間、style、validation。
- 下: ruler、V1参照track、C1字幕track、playhead、zoom、横scroll。
- 初回起動時は3項目以内のonboardingを表示し、サンプルfixtureを実runのように見せない。

### 6.3 必須empty／error状態

| 状態 | 表示 | 主操作 |
|---|---|---|
| runなし | 動画を追加する説明 | `新しい動画` |
| not_ready | Timeline準備が必要 | `安全に準備` |
| preparing | 進捗と対象ファイル | `キャンセル` |
| needs_review | 最初の不一致と保全説明 | `差分を確認` / `旧画面で開く` |
| ready | 編集workspace | 編集操作 |
| conflict | 他更新を検出 | `再読込` / `自分のdraftをコピー` |
| export失敗 | stage、原因、ログ要約 | `再試行` / `診断を開く` |

生の例外文字列だけを表示してはならない。errorは`code / title / cause / user_action / retryable / details`を持つ。

## 7. 字幕編集仕様

### 7.1 誤字修正

- textareaは`display_text`だけを編集する。
- `source_text`、word ID範囲、start/endは変更しない。
- 空文字、改行数上限超過、禁止制御文字はserverで拒否する。
- 入力中はdraft。800ms停止、focus離脱、`Ctrl+Enter`のいずれかで`UpdateCaptionText`を送る。
- 保存中に字幕を切り替えてもdraftを失わない。
- `Esc`で最後の保存値へ戻す。
- 修正済み字幕にはbadgeを表示し、原文との差分表示と「原文へ戻す」を提供する。

### 7.2 境界drag

字幕blockの左右端に8px以上のhandleを表示する。Pointer Eventsを使用する。

1. `pointerdown`: 対象境界、開始revision、隣接captionを固定しpointer captureする。
2. `pointermove`: x座標をtimeline秒へ変換し、最も近い有効word境界へsnapする。local draftだけ更新する。
3. 隣接字幕を0 wordにする候補、非隣接移動、timeline外は赤表示し確定不可。
4. `pointerup`: 候補が変化した時だけ`MoveBoundary`を1回送る。
5. `Esc`またはpointer cancel: draft破棄。
6. server成功後にprojectを置換。失敗時は元位置へ戻し、型付き回復案内を出す。

drag中にAPIやファイル保存を連打してはならない。標準snapはword境界、`Shift`でplayhead、`Alt`でframe補助を将来追加してよいが、word ownershipは常に連続させる。

### 7.3 split／merge

- `S`: playheadに最も近いcaption内word境界でsplit previewを出し、確定後`SplitCaption`。
- `Backspace`またはtoolbar: 選択captionを次の隣接captionとmerge。
- 手動修正済みcaptionのsplitは、display文字とwordの対応を利用者が確認できるUIを実装するまで拒否し、理由を表示する。
- split→mergeでword範囲、source text、display textを復元できること。

### 7.4 Undo／Redo

- 最低100操作を再起動後も保持する。
- command履歴とproject snapshotの不整合を起動時に検出する。
- Undo／Redoも新しいrevisionを返し、画面の選択字幕を可能な限り維持する。
- export開始、migration、run削除は字幕Undo対象外。

## 8. Previewと書き出し

### 8.1 即時preview

- 再生mediaはジャンプカット後timelineと同じ0秒起点を使う。
- overlayは保存済みproject＋現在draftを表示する。
- caption選択→seek、playhead→active caption選択を双方向同期する。
- style計算はCSS独自値を持たず、rendererと共有するstyle tokenから生成する。

### 8.2 正確preview

- 選択字幕を中心に最大30秒を書き出す。
- requestへ`revision / start / end`を必須化する。
- 出力名はrevisionと範囲を含め、古いcacheを誤表示しない。
- ffprobe検証に成功した後だけ完成扱いにする。

### 8.3 正式export

`POST /api/projects/{run_id}/exports`で開始し、Job Managerへ接続する。

```json
{
  "revision": 12,
  "output": {"width": 1920, "height": 1080, "fps": 60},
  "encoder": "auto"
}
```

- v2をrenderer入力形式へmemory上で変換し、v1を上書きしない。
- `.partial.mp4`へ出力し、codec、duration、resolution、fps、audio stream、全frame decodeを検証する。
- 検証後だけatomicに完成ファイルへ昇格する。
- UIはstage進捗、経過、ETA、停止、再試行、出力場所を表示する。
- export中に編集してrevisionが増えた場合、「書き出しはrevision 12、現在は13」と明示する。

## 9. API契約

| Method | Path | 目的 |
|---|---|---|
| GET | `/api/app-state` | health、active jobs、設定 |
| GET | `/api/runs` | run一覧とproject状態 |
| POST | `/api/runs/{id}/prepare-timeline` | 非破壊v2準備 |
| GET | `/api/runs/{id}/migration-report` | 準備結果／不一致 |
| GET | `/api/projects/{id}` | projectとmedia、lock |
| GET | `/api/projects/{id}/timeline?start=&end=` | 可視caption／word |
| POST | `/api/projects/{id}/commands` | command 1件またはtransaction |
| POST | `/api/projects/{id}/undo` | Undo |
| POST | `/api/projects/{id}/redo` | Redo |
| POST | `/api/projects/{id}/preview-renders` | 正確preview job |
| POST | `/api/projects/{id}/exports` | 正式export job |
| GET | `/api/jobs/{job_id}` | job snapshot |
| POST | `/api/jobs/{job_id}/cancel` | 安全停止 |
| GET | `/api/events` | SSE progress／health／conflict |

すべての更新APIは`request_id`を受け、同じrequestの再送を二重適用しない。validation errorはHTTP 422、revision／lock conflictは409、依存未準備は412、予期しない失敗は500とする。

## 10. 性能・品質要件

- 1,477 caption／20,124 wordで初期表示3秒以内。
- timeline scroll中の目標55fps、最低30fps。全caption DOM描画は禁止しvirtualizeする。
- drag応答はpointermoveから16ms目標、50msを超える処理をmain threadで行わない。
- project保存は1 commandごとにatomic。10,000回の連続編集でword欠落／重複0。
- crash、電源断相当、disk full、共有違反後も最後の正常snapshotを読める。
- APIとmedia配信はrun allowlist外へアクセスさせない。
- frontend console error 0、未処理Promise rejection 0。

## 11. 自動テスト仕様

### 11.1 Unit

- migration成功、本文不一致、空word、時刻逆行、既存v2、途中保存失敗。
- 全commandの正常系と境界値。
- 誤字修正でsource／word／timeが不変。
- boundary drag変換関数のpixel→time→word snap。
- export snapshotのrevision固定。

### 11.2 API integration

- 実run相当fixtureを`not_ready→ready`へ準備。
- `needs_review`時にv2を書かない。
- request再送の冪等性、revision conflict、lock conflict。
- preview／export jobの成功、cancel、FFmpeg失敗、probe失敗。

### 11.3 React E2E

- 初回起動からrun選択、準備、編集workspace表示。
- textarea誤字修正→保存→reload。
- block右端drag→1 word移動→Undo→Redo。
- split→merge。
- zoom／scroll／keyboard／選択同期。
- 競合、network切断、export失敗の回復。
- 1,477字幕でvirtualizationが効き、操作が停止しない。

### 11.4 Visual／media

- 即時overlayと正確preview frameをpixel比較する。
- 正確previewと正式exportの同一時刻frameを比較する。
- 音声と映像のduration差、字幕出現時刻、frame decodeを検証する。

## 12. 実装順とrelease gate

### P0: 実runを開ける

1. 新規runのv2ネイティブ生成。
2. 既存runの`prepare-timeline`とmigration report。
3. `20260806_163921`の複製で1,477字幕を読み込む。

**Gate**: fixtureではなく評価copyの実runを開けなければ次へ進まない。

### P1: 字幕編集を完成させる

1. React component分割と状態model。
2. text draft保存。
3. edge drag、split、merge、Undo／Redo。
4. reload／conflict／lock。

**Gate**: 操作後のword不変条件と再起動復元がE2Eで通る。

### P2: Previewと正式export

1. shared style token。
2. revision指定preview。
3. v2 snapshotから正式export。
4. ffprobe／decode検証と失敗回復。

**Gate**: 同一revisionのpreviewと完成frameが許容差内で一致する。

### P3: 一つの製品へ統合

1. FastAPIからproduction frontend配信。
2. `start_app.bat`一本化。
3. 処理、編集、exportを同一navigationへ接続。
4. Gradio字幕書込をread-only化。

**Gate**: 新規動画→字幕修正→正式exportをREADMEだけで完了できる。

## 13. 最終受け入れシナリオ

以下をすべて満たすまで「動画編集ソフト」「Timeline Editor完成」と記録しない。

1. Windows再起動後、`start_app.bat`をダブルクリックする。
2. 新規短尺動画を処理し、自動でreadyになる。
3. `20260806_163921`の評価copyを準備し、1,477字幕を開く。
4. previewを再生し、active captionが追従する。
5. 誤字を修正してreload後も残る。
6. block端をdragし、境界がword単位で変わる。
7. split、merge、Undo、Redoを行う。
8. 30秒正確previewを作り見た目を確認する。
9. revisionを正式exportし、検証済みMP4を開く。
10. Ollama停止、FFmpeg失敗、保存競合を発生させ、画面の回復操作で戻れる。

さらにスペクトル本人が操作説明なしで上記3〜9を完了できることをUX受入条件とする。

## 14. 次担当AIへの作業指示

1. `git status --short`、本仕様、`HANDOFF.md`、`editor_api.py`、`timeline_project.py`、`caption_commands.py`、frontendを読む。
2. P0以外へ手を広げず、まず新規runのv2生成と既存run準備APIを失敗先行テストで実装する。
3. 実runを直接変更せず、評価copyまたはtemporary fixtureだけで検証する。
4. 各Gateでテスト、実画面、生成mediaの3種類の証拠を残す。単体テストだけで完成扱いにしない。
5. 1 Phaseを1〜3 commitへ分け、コード、テスト、文書を同期する。
6. 完了報告には「実装」「証拠」「未完了」「次」「禁止」を必ず書く。

### 最初の具体的タスク

- `TimelinePreparationService`を追加する。
- `clean_transcript.json`→`transcript_words.json`の時刻契約をtestへ固定する。
- `POST /api/runs/{id}/prepare-timeline`を追加する。
- 成功fixture、本文不一致fixture、保存中断fixtureを追加する。
- frontendの`v2未準備`行へ`安全に準備`ボタンと状態表示を追加する。
- `20260806_163921`の複製で準備成功と1,477字幕読込を確認する。

## 15. 禁止事項

- fixtureだけで製品完成を宣言しない。
- 実run、v1、元動画、transcriptを直接上書きしない。
- 字幕本文の文字数比例でword時刻を作らない。
- drag中に保存APIを呼ばない。
- previewとfinalに別々のstyle／座標計算を持たせない。
- frontendから任意ローカルパスを要求・配信しない。
- 2つの編集UIを同時に書込可能なまま残さない。
- `data/runs`、動画、proxy、history、`node_modules`、`dist`、認証情報をGitへ追加しない。
