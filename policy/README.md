# policy

判定と発動の基準を、設定ファイルとして置く。

| ファイル | 内容 | 状態 |
|---|---|---|
| [`canary-defaults.yaml`](canary-defaults.yaml) | カナリア判定の共通の初期値と、カナリアで外れたあとの動き | 提案 |
| [`degradation.yaml`](degradation.yaml) | 機能と縮退段階の対応、当番エスカレーション | 提案 |
| [`triage.yaml`](triage.yaml) | 緊急とみなす条件と、除外ルールの共通の値 | 提案 |
| [`update-schedule.yaml`](update-schedule.yaml) | 修正版をいつ適用するかの基準。至急と 24 時間の上限は共通で、あいだの時間はワークロードごとに書き直す | 提案 |
| [`maintenance.yaml`](maintenance.yaml) | メンテナンス時間での自動適用。新旧の版を同時に動かせないアプリと、カナリアで外れた修正版の適用に使う | 提案 |
| [`reservation.yaml`](reservation.yaml) | 予告された修正版の適用を、人が予約するときの書式と例 | 提案 |
