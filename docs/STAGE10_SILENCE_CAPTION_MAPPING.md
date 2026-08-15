# Stage 10: Silence Cut + Caption Time Mapping

clip_automationはsource absolute integer microsecondsのraw Whisper words、captions、`silence_analysis.keepRanges`を生成する。source wordがremoved rangeに入る場合のcut plan invalidationとpost-cut timeline mappingはvideo_editor側の共有mapperが担当する。

字幕を先に作成してから後付けshiftする経路は作らない。raw wordはsource truthのまま保持し、video_editorが同一source mapperでcaption、SubtitleWord、SubtitleEditUnitを変換する。発話wordを削除してsilence cutを成功扱いにしてはならない。
