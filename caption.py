import json
import os
import datetime

MAX_CHARS = 20
BREAK_CHARS = ['。', '！', '？', '、', '!', '?']
MAX_GAP_SECONDS = 0.5

def format_srt_time(seconds: float) -> str:
    td = datetime.timedelta(seconds=seconds)
    # timedelta string is like "0:00:01.234000"
    # we need "00:00:01,234"
    hours, remainder = divmod(td.seconds, 3600)
    minutes, seconds_int = divmod(remainder, 60)
    milliseconds = td.microseconds // 1000
    return f"{hours:02d}:{minutes:02d}:{seconds_int:02d},{milliseconds:03d}"

def generate_subtitles(clean_transcript_json: str, output_srt: str):
    """
    クリーンな文字起こしデータからスマートに分割されたSRT字幕ファイルを生成する。
    """
    with open(clean_transcript_json, 'r', encoding='utf-8') as f:
        segments = json.load(f)
        
    subtitles = []
    
    current_block = []
    current_text = ""
    
    def finalize_block():
        nonlocal current_block, current_text
        if current_block:
            start_time = current_block[0]['start']
            end_time = current_block[-1]['end']
            subtitles.append({
                "start": start_time,
                "end": end_time,
                "text": current_text
            })
            current_block = []
            current_text = ""

    for seg in segments:
        words = seg.get('words', [])
        for w in words:
            word_text = w['word']
            
            # ギャップ判定（前の単語から間が空いている場合は強制分割）
            if current_block:
                if w['start'] - current_block[-1]['end'] > MAX_GAP_SECONDS:
                    finalize_block()
            
            # 文字数オーバー判定
            if len(current_text) + len(word_text) > MAX_CHARS:
                # 区切りが悪いかもしれないが、文字数オーバーなので強制分割
                finalize_block()
                
            current_block.append(w)
            current_text += word_text
            
            # 句読点判定
            if any(bc in word_text for bc in BREAK_CHARS):
                finalize_block()
                
    finalize_block() # 残りのブロックを出力
    
    # SRTファイルの書き出し
    os.makedirs(os.path.dirname(output_srt) or '.', exist_ok=True)
    with open(output_srt, 'w', encoding='utf-8') as f:
        for i, sub in enumerate(subtitles, 1):
            start_str = format_srt_time(sub['start'])
            end_str = format_srt_time(sub['end'])
            f.write(f"{i}\n")
            f.write(f"{start_str} --> {end_str}\n")
            f.write(f"{sub['text']}\n\n")
            
    print(f"スマート字幕(SRT)生成完了: 計 {len(subtitles)} ブロック")
    print(f" - 保存先: {output_srt}")

if __name__ == "__main__":
    import sys
    if len(sys.argv) > 2:
        generate_subtitles(sys.argv[1], sys.argv[2])
    else:
        print("Usage: python caption.py <clean_transcript.json> <output.srt>")
