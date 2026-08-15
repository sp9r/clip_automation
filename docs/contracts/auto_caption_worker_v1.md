# Spectra Auto Caption Worker Contract v1

## Status

`auto_caption_worker_v1_draft.md`を基に実装・受入したlocal process contractです。将来の互換性を壊す変更はversionを上げます。これは`edit_project.v1`ではなく、video_editorとclip_automation workerの実行時境界です。

## Request

```json
{
  "version": "spectra.auto-caption.request.v1",
  "jobId": "job:example",
  "mediaPath": "runtime-only",
  "sourceStartUs": 20000000,
  "sourceEndUs": 35000000,
  "language": "ja",
  "maxChars": 32,
  "maxLines": 2,
  "segmentationMode": "auto"
}
```

`mediaPath`はmain processが解決するruntime-only inputです。source rangeは選択clipの`sourceInUs`から`sourceInUs + durationUs`で、時刻はinteger microsecondsです。

## Result

result versionは`spectra.auto-caption.result.v1`です。`jobId`、source range、language、provider/model、`rawWords[]`、`captions[]`、`diagnostics[]`、`fallback`を返します。raw wordはstable id、text、startUs、endUs、optional confidenceを持ち、captionはid、text、sourceWordIds、startUs、endUs、textStatus、provenanceを持ちます。

result、progress、baselineにabsolute media path、project path、credential、tokenを含めません。consumer側でunknown field、range、ownership、size、malformed JSONを拒否します。

## Processing

workerはFFmpeg argvで要求範囲だけをtemporary audioへ抽出し、faster-whisper `word_timestamps=True`を実行します。字幕区切りは既存`caption.py`を再利用し、LLM unavailable時はrule fallbackとdiagnosticsを記録します。jumpcut、planning、highlight、render、publishは非対象です。

## Whisper acceleration policy

worker CLIは`--acceleration-mode auto|gpu|cpu`を受け取ります。省略時は`auto`です。

- `auto`: CTranslate2のCUDA device availabilityを確認し、利用可能なら`device=cuda`、`compute_type=float16`でmodelをloadします。CUDAが利用できない、またはCUDA model loadに失敗した場合だけ、理由を記録してCPU `int8`へfallbackします。
- `gpu`: CUDA health checkまたはCUDA model loadが失敗した場合はerrorです。CPU fallbackを成功扱いにしません。
- `cpu`: CUDA availabilityに関係なく、明示的に`device=cpu`、`compute_type=int8`でloadします。

model construction自体をhealth checkとします。faster-whisper modelを実際にloadできた場合だけ、そのdeviceを成功とします。result/progressのdiagnosticsには、path-freeな`device`、`computeType`、`model`、`cudaAvailable`、`fallbackReason`を、`WHISPER_*` diagnostic entriesとして記録します。GPU指定失敗時もprogressへerror codeとruntime diagnosticsを残します。

## Truth and limitations

raw Whisper wordsは不変source truthです。character-level fine acoustic alignmentは実装していません。video_editorのSubtitleEditUnitは編集用derived metadataであり、推定時刻を音響truthとは扱いません。

## Failure and cleanup

missing media、cancel、timeout、nonzero exit、malformed resultではpartial outputを成功扱いにしません。temporary audio/resultはsuccess、failure、cancelの各経路でcleanupします。stdoutはmachine-readable progress JSONL、diagnostic logはstderrです。
