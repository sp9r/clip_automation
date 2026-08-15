# Stage 17 Real GPU Performance Acceptance

更新日: 2026-08-16

## Fixture

既存の安全な生成日本語QA media `stage8-ja.mp4`を使用した。全体は103.240998秒、今回の比較区間は先頭60秒、1280×720、H.264/AAC、22.05kHz monoである。個人動画、credentials、既存production runは使用していない。

## Auto Caption runtime

parallel auto-processing（bounded audio extraction → Whisperとsignal silence analysisの並列 → caption segmentation）を、同一60秒区間でGPU cold、GPU warm、CPUの順に実行した。

| mode | total | audio prep | Whisper | silence | caption LLM call | caption segmentation | result |
|---|---:|---:|---:|---:|---:|---:|---|
| GPU cold | 207,124.9 ms | 118.9 ms | 24,573.5 ms | 194.2 ms | 182,039.5 ms | 182,162.6 ms | 192 raw words / 21 captions |
| GPU warm | 204,979.3 ms | 217.1 ms | 22,594.8 ms | 299.3 ms | 182,036.2 ms | 182,144.9 ms | 192 raw words / 21 captions |
| CPU explicit | 284,684.0 ms | 321.3 ms | 102,152.9 ms | 198.3 ms | 182,053.4 ms | 182,185.3 ms | 192 raw words / 21 captions |

GPU Whisper diagnostics:

```text
device=cuda
computeType=float16
model=large-v3
cudaAvailable=true
fallbackReason=none
cacheHit=false (cold) / true (warm)
```

CPU comparison diagnostics:

```text
device=cpu
computeType=int8
model=large-v3
cudaAvailable=true
fallbackReason=explicit_cpu
```

GPU Whisperのwall timeはCPU explicitよりcoldで約4.16倍、warmで約4.52倍速かった。全体差はGPU warmで約1.39倍に留まる。これはcaption LLMが約182秒を占めるためであり、絶対速度目標や線形な改善率は主張しない。GPU cold→warmの全体差も約1%で、LLMが支配的なためである。

## Runtime evidence

- NVIDIA GeForce RTX 3060、driver 610.47。
- GPU Whisper実行中の`nvidia-smi` utilizationは最大100%、memoryは約11.7〜11.8GiBまで観測した。
- `nvidia-smi --query-compute-apps`でworker Python processが実行中に見えることを確認した。WDDM制約により一部processのmemory欄は`[N/A]`であり、process memory値だけを成功根拠にはしていない。
- GPU指定時のWhisperは`cuda/float16`で完了し、CPUへのsilent fallbackはなかった。
- Ollama `qwen2.5:14b`は実行中`100% GPU`、約9.5GBとして`ollama ps`で確認した。字幕AIのplacementはGPUである。
- caption segmentationの最終methodは今回`llm+fallback`だった。LLM call自体は実行されたが、今回の性能harnessではfallback reasonの個別保存まで行っていないため、高品質字幕品質のacceptanceとは別に扱う。

## Render evidence

### NVENC path

clip_automationの既存hardware render pathで、同じQA mediaの60秒範囲を実renderした。

- wall time: 6,082.4 ms
- selected encoder: `h264_nvenc`
- encoder class: GPU
- encoder fallback: false
- hardware decode: CUDA
- output: H.264/AAC、1280×720、60.033333秒、ffprobe PASS

したがって、NVIDIA環境でNVENCが利用可能なlegacy/acceleration render pathの実GPU acceptanceはPASSである。

### video_editor headless CLI

video_editorの現行headless `edit_project.v1` renderも再確認した。

- wall time: 36,738.9 ms
- output: H.264/AAC、1920×1080、103.241000秒、ffprobe PASS
- selected encoder: `libx264`

これは今回のCLI実行がCPU encoderを選んだ事実であり、NVENCのruntime不成立を意味しない。video_editor headless CLIとlegacy GPU render pathでencoder selectionが一致していない点は、今後の統合課題として残す。

## Conclusion

```text
Whisper actual CUDA: YES
GPU process visible: YES (WDDM memory attribution is partial)
GPU指定時 silent CPU fallback: NO
NVENC actual render: YES (supported acceleration path)
Ollama GPU state: 100% GPU
CPU mode comparison: PASS (explicit cpu/int8, no fallback)
```

Stage 17では大規模architecture変更、model変更、undocumented option追加、video_editorへの変更を行っていない。
