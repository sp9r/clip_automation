# Stage 18 Long-Run Stability

更新日: 2026-08-16

## 実worker連続job

生成日本語QA media `stage8-ja.mp4`（103.240998秒）から、同一process・同一`WhisperModelCache`・GPU明示で5秒区間を3件連続処理した。

| job | wall time | cache | raw words | captions | backend |
|---|---:|---|---:|---:|---|
| stage18-real-1 | 9,728.3ms | cold | 21 | 3 | CUDA / float16 |
| stage18-real-2 | 1,791.7ms | warm | 15 | 2 | CUDA / float16 |
| stage18-real-3 | 1,695.4ms | warm | 10 | 1 | CUDA / float16 |
| cancel | cancelled | warm model retained | — | — | WorkerCancelled |
| recovery | 1,811.1ms | warm | 15 | 2 | CUDA / float16 |

全jobのWhisper diagnosticsは`device=cuda`、`cudaAvailable=true`、`fallbackReason=none`。GPU指定からCPUへのsilent transitionは発生しなかった。

## Memory / GPU

- GPU memoryは実測中最大5,884MiB / 12,288MiB。明示的なVRAM不足やOOMは発生しなかった。
- direct worker process RSSは初期約64.2MiB、model warm後最大783.7MiB。cache clear直後は約776.2MiBだった。
- process終了後のGPU memoryは約1,883MiB（開始約1,870MiB）まで戻った。CUDA context等の約13MiB差は残ったが、連続jobごとの単調増加やpersistent VRAM leakの証拠はない。
- `nvidia-smi`のWDDM process memory attributionは限定的なため、Whisper runtime diagnostics、GPU utilization、memory、process終了を組み合わせて判定した。

## Cancel / recovery / cleanup

- `PipelineCancelled`がworker boundaryから漏れる実bugを検出し、`WorkerCancelled`へ正規化した。range extractionとWhisper transcribeの双方でtemporary directory cleanupを維持する。
- real cancelは`WorkerCancelled`として終了し、partial resultを返さず、直後のrecovery jobがwarm CUDAで成功した。
- 成功したreal worker runsでは今回生成した`source-range.wav`等はcleanupされた。
- TEMPには前日以前の既存`spectra-caption-worker-*`残骸3件と、途中終了した計測harness由来の3件が存在した。これはworker成功runの残存ではない。既存・harness残骸はユーザーデータ保全のため削除していない。

## Worker lifecycle

既存`tests/test_worker_lifecycle.py`で以下を継続確認した。

- warm model reuse
- idle timeout release
- GPU fingerprint change reinitialize
- sequential server jobs
- cancel forwarding
- timeout safe error
- crash isolation / next job recovery

実server subprocessの追加smokeは、Windowsの`.venv` launcherがstdin/stdout付き起動で二重process化する計測環境問題により、受入証拠から除外した。server lifecycleの製品コード失敗とは扱っていない。

## Ollama / NVENC

- Ollama daemonは利用可能だったが、今回の連続worker中にactive modelは保持されていなかった。Stage 17で`qwen2.5:14b`の`100% GPU`は確認済み。loaded Ollama modelとの同時VRAM stressは、RTX 3060 12GBでのOOMリスクを避けるため今回実施していない。
- `h264_nvenc` probe: available=true。
- hardware decode probe: CUDA、fallback=false。

## 判定

```text
GPU VRAM leak: NOT OBSERVED
Whisper stale state: PASS (warm cache and recovery)
Worker zombie: NOT OBSERVED after direct worker completion / harness cleanup
Cancel recovery: PASS
Ollama coexistence: DAEMON AVAILABLE; LOADED-MODEL CONCURRENCY NOT STRESSED
NVENC availability: PASS
Temp cleanup: PASS for successful worker runs; pre-existing/orphan temp remains documented
GPU mode silent CPU fallback: NO
```

Stage 18ではplanning、highlight、publishing、mass Human Reviewへ進まない。
