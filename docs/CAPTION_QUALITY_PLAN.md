# Caption Quality Plan（Step 1）

## 目的と範囲

この文書は、横画面の自動字幕品質を測定可能にし、次の改善を比較できる状態を定義する。対象は `clip_automation` の字幕生成・成果物・設定伝播であり、`video_editor` のrendererや字幕アルゴリズムを今回書き換えるものではない。

Step 1 の優先方向は 16:9 / 1920x1080 である。Shorts向けの縦画面最適化、全文字起こしの再解析、LLMプロンプトの全面改修、phrase-specificな新しい例外規則は対象外とする。

水平字幕の目標は、fixtureで定義した許容境界の hit rate 80% 以上を一つの目安にする。ただし、hit rate 単独で合格にせず、原文完全一致、語順、時刻、文字数、保護境界を同時に確認する。80%は品質目標であり、既存の実データを改変して達成するための強制閾値ではない。

## 現在の意味と責務

### `max_chars`

既存の `max_chars` は、字幕ブロック全体の文字数上限である。1行のピクセル幅やrendererの折返し幅ではない。現行の `caption.py` では次の用途に使われる。

- heuristic boundaryのコスト・上限
- LLMへ渡す字幕ブロック長の指示と応答検証
- LLM失敗時のfallback
- 既存後処理で隣接字幕を結合できるかの判定

したがって、今回 `max_chars` の名称や意味を「1行文字数」へ変更しない。既存値も維持する。

| 画面プリセット | 既存 `max_chars` | Step 1の既定 `max_lines` |
|---|---:|---:|
| FHD landscape 1920x1080 | 32 | 2 |
| FHD portrait 1080x1920 | 20 | 2 |
| HD landscape 1280x720 | 32 | 2 |

`max_chars` は 8〜80、`max_lines` は 1〜16 の整数を受け付ける。boolは整数として扱わない。0以下、範囲外、極端な値は設定段階で拒否する。

### `max_lines`

`max_lines` は字幕成果物に保存する表示行数制約である。Step 1 の `caption.py` は字幕ブロックの意味境界と時刻を生成するだけで、表示行を改めて分割しない。

現時点の責務は次のとおり。

```text
user/project settings
  → job_manifest.settings.max_lines
  → caption generation metadata
  → caption_project.json.caption_settings
  → caption_project.v2.json.caption_settings
  → downstream renderer-owned layout constraint
```

最終的な視覚行数は ASS/libass または `video_editor` rendererの責務である。`clip_automation` と `video_editor` が同じ折返し処理を二重に持つこと、生成時に改行を追加して見かけ上の `max_lines` を満たすことは禁止する。現状では「renderer-owned / deferred」と成果物へ明示する。

## 変更した基盤

- `caption_settings.py`: `max_chars` / `max_lines` の共通検証と既定値。
- `job_manager.py`: `max_lines` を設定、request key、stage invalidation、pipeline呼出しへ追加。caption stage変更として扱う。
- `project_settings.py` / `ui/app.py`: project preset、開始、再実行、字幕編集後の再render、API返却値へ追加。
- `caption.py`: 生成APIへ `max_lines` を受け付け、caption metadataへ保存。字幕本文の折返し処理は追加していない。
- `subtitle_project.py` / `timeline_preparation.py`: caption v1互換成果物と caption v2成果物へ同じ設定を保存。

既存runの `max_lines` 欠落は、読み込み時に既定値2として互換扱いする。既存run、動画、transcript、字幕本文を上書きして移行しない。

## 評価fixture

`tests/fixtures/caption_quality_horizontal_v1.json` を横画面評価用の正本とする。

- 1920x1080 / 30fps
- 30 utterances
- 133 Whisper-like words
- 日本語、英語混在、数値、長い語、renderer用語を含む
- 全wordにstart/end timestamp
- utteranceごとの許容境界と保護境界を記録

fixtureは実runではなく評価用copyである。テストから本番runやユーザー動画を変更しない。

## 機械的メトリクス

`caption_quality.py` の `evaluate_caption_quality()` で次を測定する。

### Hard constraints

- `max_chars` 違反数
- `max_lines` 違反数（現在は明示改行の機械チェック。表示行適用はrenderer-owned）
- 空字幕数
- 原文の omission / duplication
- 字幕の語順・連結順序
- captionとsource wordの開始・終了時刻一致

### Boundary quality

- 許容境界数と、実際の境界が許容境界に一致した数・hit rate
- 許容集合外の bad boundary 数
- particle、補助動詞、数値、英単語などの保護境界違反数

### Fidelity

- `exact_source_fidelity`
- `order_preserved`
- `timestamp_preserved`

行数がrendererに委譲されている間は、line-countの視覚的PASSをこのfixtureだけで宣言しない。最終rendererのgeometry評価はrenderer側のcontract compliance testで追加する。

## Step 1 baseline

baselineは、現行のheuristic caption generator、`max_chars=32`、`max_lines=2`で生成した比較値である。結果は `tests/fixtures/caption_quality_horizontal_baseline.v1.json` に保存する。

| 指標 | baseline |
|---|---:|
| caption count | 43 |
| source word count | 133 |
| empty caption | 0 |
| max_chars violation | 0 |
| explicit max_lines violation | 0 |
| omitted / duplicated character | 0 / 0 |
| order / exact fidelity / timestamp | true / true / true |
| allowed boundary hit rate | 78.57% |
| bad boundary | 9 |
| protected boundary violation | 9 |
| max_lines application | renderer-owned |

代表的な9件は baseline JSON に word index、出力文字列、分類を含める。現在のfixtureから機械的に再現できるものだけを記録し、未計測の失敗を追加で捏造しない。

## Step 1で解決していない問題

- `max_lines=2` の視覚結果は、現時点では `clip_automation` のSRT本文だけでは保証しない。
- ASS/libassでの日本語・英単語の最終折返し位置は、renderer側の実測が必要。
- LLM経路とheuristic経路の意味境界品質は同一fixtureで別々に測定する必要がある。
- 既存 `caption.py` には過去に追加された phrase-specific な後処理規則が残る。Step 1では削除・追加・拡張せず、次Stepの比較対象として扱う。
- 句読点除去後のsource fidelityをどう定義するかは、実Whisperデータでの方針決定が必要。
- font、pixel幅、ASS/libassの視覚line countは `video_editor` のrenderer acceptanceで評価する。

## Step 2候補

Step 2以降は、baselineとの差分を先に確認してから、次の候補を小さく比較する。

1. 単語・形態素境界を使った保護境界の一般化。特定フレーズの追加表ではなく、語・助詞・補助動詞・数値の構造を対象にする。
2. 日本語・英語混在と長い英単語の boundary policy。
3. LLM提案境界の検証と、許容境界へ戻す失敗診断。
4. renderer-owned `max_lines` の実装責務を `video_editor` contractと合意し、同一fixtureで視覚line-countを測る。
5. 実データから匿名化した評価copyを追加し、fixture overfitを避ける。

Step 2は本コミットでは開始しない。phrase-specificな新しい例外規則、字幕本文の書換え、rendererの二重実装は行わない。

