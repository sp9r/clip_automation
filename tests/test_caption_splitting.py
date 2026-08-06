import sys, os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from caption import _heuristic_break_indices

def test_heuristic_break_indices_with_pause_and_topic_shift():
    # テスト用ダミーデータ
    words = [
        {"word": "こんにちは", "start": 0.0, "end": 1.0},
        {"word": "今日は", "start": 1.0, "end": 1.5},
        {"word": "晴れですね", "start": 1.5, "end": 2.0},
        # 0.6秒のポーズ
        {"word": "ところで", "start": 2.6, "end": 3.0},
        {"word": "明日の", "start": 3.0, "end": 3.5},
        {"word": "予定ですが", "start": 3.5, "end": 4.0},
        {"word": "雨が降るそうです", "start": 4.0, "end": 5.0},
    ]

    breaks = _heuristic_break_indices(words, max_chars=28)
    # 区切りインデックスの確認
    # 0,1,2 ("晴れですね") の後にポーズ & "ところで" が続くので、2 で分割されるべき
    assert 2 in breaks
    print("Breaks:", breaks)

if __name__ == "__main__":
    test_heuristic_break_indices_with_pause_and_topic_shift()
