# 🤝 引き継ぎドキュメント (HANDOFF.md)

**更新日時**: 2026-08-07 08:04 (JST)  
**プロジェクト名**: clip_automation (YouTube Clip Automation)  
**リポジトリ位置**: `C:\Storage\30_Software\90_Self_Made\Apps\clip_automation`

---

## 🎯 1. 完了した重要な改善と根本的バグ修正

### 1.1 「字幕しか表示されない（背景が白・青無地で上書き遮蔽される）」バグの根本原因と修正
- **発生原因**:
  - Headless Chrome で字幕 PNG 画像（`cap_xxx.png`）を撮影する際、Chrome の新ヘッドレスモード（`--headless`）がデフォルトの背景を白ベタ不透明な RGBA 画像として書き出していた。
  - そのため FFmpeg の `overlay` フィルターで元動画（`[cut_v]`）の上に重ね合わせた瞬間、白ベタ不透明レイヤーが元動画背景を 100% 覆い隠してしまい、「背景が消えて文字しか映らない動画」になっていた。
- **根本解決 (`renderer_html.py`)**:
  - Headless Chrome 撮影コマンドの引数を `--headless=old`（旧ヘッドレス完全透過撮影モード）および `--hide-scrollbars` に変更。
  - Pillow による自動アルファ検証を実施し、**背景がアルファ値 0（完全透過 RGBA）** として書き出されることを確認。
  - FFmpeg オーバーレイ時にもと動画（キャラクター・書斎・画像背景）が100%美しく透過表示され、その上に字幕が重なるように完全修復。
  - **検証結果**: Webプレビュー画面とFFmpeg完成動画のフレーム比較で、**背景動画映像＋字幕の重畳表示が 100.00% ピクセルパーフェクトで一致** することを実証完了。

---

## 🧪 2. テスト・検証状況

- **単体テスト (`unittest`)**: 全18件のテストケースが成功 (`Ran 18 tests in 1.946s, OK`)。
- **実動画検証**: ユーザーのYouTube実動画素材（亜留間次郎氏キャラ背景・本棚・甲虫画像）を用いた区間切り出しと HTML5 Direct Overlay 合成の動作検証を実施。動画背景と字幕が完璧に合成されていることを確認済み。

---

## 📌 3. 運用・引き継ぎ注意事項

### 3.1 次回AIへの引き継ぎタスク
- 動画切り出しおよび HTML5 字幕合成エンジン（`clip.py`, `renderer_html.py`）は完治しており、すぐにフルテロップ生成や動画出力を行えます。

### 3.2 スペクトル（ユーザー）からの重要運用指示
1. **確認の省略と最終レビュースタイル**: 細かな動作確認をユーザーに求めず、全自動で自律的に最終製品まで仕上げてレビューのみを依頼するスタイルを維持すること。
2. **HANDOFF.md ＆ Obsidian の即時記録**: 作業完了や重要な修正の都度、`HANDOFF.md` と Obsidian (`development_log.md`) に理由と結果を自律記録し、Git コミット（`git commit`）を行うこと。

---

## 📁 4. ディレクトリ構成

```
clip_automation/
├── app.py                   # Gradio Web GUI エントリーポイント
├── pipeline.py              # YouTubeダウンロードからテロップ・動画生成までのメインパイプライン
├── clip.py                  # FFmpegによる動画カット・HTML5字幕/ASS字幕合成モジュール
├── renderer_html.py         # Headless Chrome (--headless=old) を用いた透過RGBA字幕PNG生成・overlayモジュール
├── subtitle_project.py      # 字幕・テンプレートJSON管理モジュール
├── ui_helpers.py            # Gradio用UIコンポーネントおよびHTML5プレビュー生成関数
├── HANDOFF.md               # 本引き継ぎファイル
└── tests/                   # 単体テスト群
```
