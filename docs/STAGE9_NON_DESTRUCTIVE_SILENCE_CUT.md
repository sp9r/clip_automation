# Stage 9: Non-Destructive Silence Cut Apply

clip_automation側の責務は、音声信号をauthorityとするStage 7/8の`silence_analysis`を生成し、整数microsecondsの`keepRanges`をversioned local boundaryでvideo_editorへ渡すことまでである。media fileの書換え、timeline ripple、history、linked A/V編集は担当しない。

video_editor側は`keepRanges`を検証し、選択media clipをsource rangeごとのsegmentへ置換する。詳細な適用仕様はvideo_editorの`docs/PHASE_9_NON_DESTRUCTIVE_SILENCE_CUT.md`を参照する。filler removalは引き続き行わず、raw Whisper word intervalはspeech protectionに限定する。
