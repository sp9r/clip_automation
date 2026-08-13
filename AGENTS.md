# clip_automation 開発ルール

このリポジトリは、動画の取得・解析・候補選定・編集計画生成・ジョブ管理・投稿処理を担当する。汎用的な動画編集アプリケーションではない。

## 必須方針

- 大規模な変更、責務追加、ファイル移動の前に [`docs/ARCHITECTURE_V2.md`](docs/ARCHITECTURE_V2.md) を読む。
- 動画編集UI、汎用タイムラインエンジン、Undo/Redo、Preview、headless renderなどの汎用Editor機能を `clip_automation` へ追加しない。
- `clip_automation` と `video_editor` は内部モジュールへ直接依存させず、version付きの `edit_project` contractを介して接続する。
- 依存方向は原則として `clip_automation → edit_project.json → video_editor` とする。`video_editor`から`clip_automation`をimportしない。
- `caption_project.v2.json` と `transcript_words.json` は字幕・transcript専用モデルとして維持し、汎用Editor Projectへ拡張しない。
- 既存run、動画、transcript、字幕project、履歴などの既存データを破壊・上書きしない。移行はcopy、atomic write、hash検証を優先する。
- 実run、実ユーザーデータ、production状態をテストで直接変更しない。fixtureまたは評価copyを使う。
- 変更前後で自動テストと必要なbuildを実行する。失敗したテストを理由なく無視しない。
- 変更は小さく分け、責務の異なる変更を一つのcommitへ混ぜない。
- 正常なcommitは `origin` が設定されている場合に対応するremoteへpushする。remoteがない場合は、push不能の事実を記録してから停止する。
- force push、history rewrite、既存branchの破壊的な書き換えを禁止する。
- 未追跡ファイルを勝手に削除・一括追加しない。commit対象は今回の変更ファイルだけに限定する。

## 変更前チェック

1. `git status --short --branch` とremoteを確認する。
2. `docs/ARCHITECTURE_V2.md`、`docs/EDITOR_SPLIT_PLAN.md`、対象コード、関連テストを読む。
3. `caption_project.v2.json`、`transcript_words.json`、`edit_project`の責務を混同しない。
4. 既存のbaselineテストを実行し、作業後に同じテストを再実行する。

## 移行時の原則

- 旧editorは、新`video_editor`が実動画で置換可能と確認されるまで削除しない。
- 新しい連携は必ず [`docs/contracts/edit_project_v1.md`](docs/contracts/edit_project_v1.md) に適合させる。
- contract変更はschema versionを上げ、旧versionの読込可否と移行方法を明記する。
- 解析成果物と編集計画を分離し、どのファイルが正本かをドキュメントへ反映する。
