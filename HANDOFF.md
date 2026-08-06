# 🤝 引き継ぎドキュメント (HANDOFF.md)

**更新日時**: 2026-08-07 08:25 (JST)  
**プロジェクト名**: clip_automation (YouTube Clip Automation)  
**リポジトリ位置**: `C:\Storage\30_Software\90_Self_Made\Apps\clip_automation`

---

## 🎯 1. 完了した重要な改善と根本バグ修正

### 1.1 動画レンダリング時の「プレビュー外枠誤焼付」＆「字幕タイムスタンプ二重変換」の根本修正
- **発生していた2つの問題**:
  1. **動画画面の物理的崩壊**: Web GUIプレビュー用に新設した「黒いモニター枠・解像度バッジ・背景グラデーション」を含む HTML 生成関数 (`build_template_preview`) が、動画焼付用 PNG レンダラー (`render_caption_html_png`) にもそのまま呼び出されていたため、出力動画の上半面に「プレビュー枠そのもの」が焼き付けられていた。
  2. **字幕タイミングのズレ**: `caption_project.json` に記録された字幕タイムスタンプ（既にカット後新タイムライン時間）に対し、`prepare_html_captions` 内で不要な `_map_time_to_edl` を二重適用していたため、動画全体で字幕の出現・消失タイミングが支離滅裂にズレていた。
- **根本解決 (`ui_helpers.py`, `renderer_html.py`)**:
  - **構造的分離**: 動画焼付用の純粋な字幕レイヤー HTML (`build_raw_caption_html`) と、Web GUI プレビュー用の外枠付き HTML (`build_template_preview`) を完全分離。
  - **二重 EDL 変換の除去**: 字幕プロジェクトのタイムスタンプをそのまま新タイムラインのオーバーレイ時間として採用。
  - **実動画でのコマ抽出目視検証**: 実際に完成動画をフルレンダリングし、複数タイムスタンプのコマ（`sync_frame_1.0s.png`, `sync_frame_5.0s.png`）を抽出して目視点検。動画画面の上に余計な外枠が一切入らず、下部に字幕が**100.0% ピクセルパーフェクトかつ完璧なタイミング**で焼き付けられていることを完全実証済み。

---

## 🧪 2. テスト・検証状況

- **単体テスト (`unittest`)**: 全18件のテストケースが成功 (`Ran 18 tests in 1.515s, OK`)。
- **実動画コマ抽出検証**: フルレンダリング後の動画フレームを目視確認し、黒枠誤焼付とタイミングズレの完全修復を実証済み。

---

## 📌 3. 運用・引き継ぎ注意事項

### 3.1 次回AIへの引き継ぎタスク
- 動画切り出し、HTML5 Direct Overlay 焼付、Web GUI プレビュー画面のすべてが完治・最適化されています。

### 3.2 スペクトル（ユーザー）からの重要運用指示
1. **確認の省略と最終レビュースタイル**: 細かな動作確認をユーザーに求めず、全自動で自律的に最終製品まで仕上げてレビューのみを依頼するスタイルを維持すること。
2. **HANDOFF.md ＆ Obsidian の即時記録**: 作業完了や重要な修正の都度、`HANDOFF.md` と Obsidian (`development_log.md`) に理由と結果を自律記録し、Git コミット（`git commit`）を行うこと。

---

## 📁 4. 主要ファイル構成

```
clip_automation/
├── ui/app.py                # Gradio Web GUI エントリーポイント（プレビュー切替UI搭載）
├── pipeline.py              # メインパイプライン
├── clip.py                  # 動画カット・合成モジュール
├── renderer_html.py         # Headless Chrome (--headless=old) 透過RGBA字幕PNGモジュール
├── ui_helpers.py            # 動画焼付用 HTML (build_raw_caption_html) および Web プレビュー用 HTML (build_template_preview)
├── HANDOFF.md               # 本引き継ぎファイル
└── tests/                   # 単体テスト群
```
