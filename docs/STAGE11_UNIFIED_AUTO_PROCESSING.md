# Stage 11: Unified Auto Processing

clip_automation側のworker contractへ、video_editorのUnified Auto Processing dialogが選択した処理設定を受け渡せるようにした。

## Request additions

`auto-caption.request.v1`の既存schema versionは維持し、optional fieldを追加した。

- `silenceCut`: `off`, `natural`, `strong`, `youtube`（YouTubeジャンプカット）
- `silenceMinUs`: optional integer microseconds (`50,000`〜`2,000,000`)でprofileの推奨最小無音時間を上書き
- `accelerationMode`: `auto`, `gpu`, `cpu`
- `subtitleTemplate`: `default`, `high-contrast`, `minimal`

`subtitleTemplate`はworkerがstyleを直接解釈するためのものではなく、Project Model側で生成字幕へ適用するためのmetadataである。workerは既存のWhisper + caption algorithmの責務を維持する。

## Runtime behavior

- `silenceCut=off`: bounded audio extractionとWhisper/caption生成だけを行い、silence artifactを作らない。
- `natural` / `strong` / `youtube`: signal-authoritative silence analysisを既存parallel workerで実行し、指定profileを解析へ渡す。
- profile推奨値は`natural=600,000µs`、`strong=400,000µs`、`youtube=150,000µs`。`silenceMinUs`指定時だけ選択profileの最小無音時間を上書きする。youtubeは保持pause `0µs`、noise threshold `-35dB`、speech protection `80,000µs`、filler removal false。
- `accelerationMode`: request valueをtranscriberへ伝播する。`gpu`指定時のCUDA failureは既存policyで成功扱いにしない。
- raw Whisper wordsとcaption algorithmの出力は従来どおり保持し、filler removalやjumpcutは行わない。

既存requestで追加fieldがない場合は、`silenceCut=natural`相当、`accelerationMode=auto`相当として後方互換に動作する。path、credential、media本体はresultへ出さない。

## Tests

contract enum validation、template metadataのbaseline validation、silence OFFでの解析skip、指定accelerationのtranscriber伝播を回帰対象にする。大規模pipeline、planning、highlight、render、publishは本Stageの対象外。
