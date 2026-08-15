import os
import json

from runtime import configure_cuda_dll_paths

configure_cuda_dll_paths()

from faster_whisper import WhisperModel

from job_control import raise_if_cancelled


def transcribe_video(
    video_path: str,
    model_size: str = "large-v3",
    output_json: str = None,
    *,
    language: str = "ja",
    progress_callback=None,
    cancel_event=None,
) -> list:
    """
    Transcribes the video using faster-whisper.
    Returns a list of segment data with word-level timestamps and saves to JSON if path provided.
    """
    print(f"Loading faster-whisper model '{model_size}' on CUDA...")
    # Use GPU and float16 for performance
    model = WhisperModel(model_size, device="cuda", compute_type="float16")
    
    print(f"Transcribing {video_path}...")
    # Set word_timestamps=True to get exact timings for jumpcuts and captions
    # Set vad_filter=True to ignore long silences internally
    segments, info = model.transcribe(
        video_path, 
        beam_size=5, 
        word_timestamps=True, 
        language=language,
        vad_filter=True,
        vad_parameters=dict(min_silence_duration_ms=500)
    )
    
    print(f"Detected language '{info.language}' with probability {info.language_probability}")
    
    result_segments = []
    for segment in segments:
        raise_if_cancelled(cancel_event)
        words = []
        if segment.words:
            for word in segment.words:
                words.append({
                    "start": word.start,
                    "end": word.end,
                    "word": word.word,
                    "probability": word.probability
                })
        
        result_segments.append({
            "start": segment.start,
            "end": segment.end,
            "text": segment.text,
            "words": words
        })
        if progress_callback:
            duration = max(float(getattr(info, "duration", 0) or 0), 0.001)
            fraction = min(1.0, float(segment.end) / duration)
            progress_callback(fraction, f"文字起こし {fraction * 100:.1f}%")

    if not any(segment["words"] for segment in result_segments):
        raise ValueError(
            "発話を検出できませんでした。発話のある区間を選ぶか、入力動画を確認してください。"
        )
        
    if output_json:
        os.makedirs(os.path.dirname(output_json) or '.', exist_ok=True)
        with open(output_json, 'w', encoding='utf-8') as f:
            json.dump(result_segments, f, ensure_ascii=False, indent=2)
        print(f"Saved transcription to {output_json}")
    if progress_callback:
        progress_callback(1.0, "文字起こし完了")
        
    return result_segments

if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1:
        video_path = sys.argv[1]
        out_json = sys.argv[2] if len(sys.argv) > 2 else "data/temp/transcript.json"
        transcribe_video(video_path, output_json=out_json)
    else:
        print("Usage: python transcribe.py <video_path> [output_json]")
