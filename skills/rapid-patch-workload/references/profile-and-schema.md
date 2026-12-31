# プロファイルと rapid-patch.yaml の仕様

`rapid-patch.yaml` は、適用先ワークロードのプロファイルと特性フラグを宣言するファイルである。準拠検証ツールは、この宣言を読み込んで必要な検査だけを有効化し、該当しない機能の要件をスキップする。

## 最上位フィールド

| フィールド | 必須 | 型 | 説明 |
|---|---|---|---|
| `version` | 必須 | 整数 | スキーマ版。現在は `1` を指定する |
| `workload` | 必須 | オブジェクト | `name`、`cloud`、`profile` を指定する |
| `features` | 任意 | オブジェクト | 採用する構成の特性フラグ。省略した項目は `false` 扱いになる |
| `paths` | 任意 | オブジェクト | 既定の探索パスと異なる場合に上書きする |
| `components` | 必須 | 配列 | ワークロードを構成するコンポーネントを 1 件以上列挙する |
| `waivers` | 任意 | 配列 | 推奨項目と、代わりの方法で補う B-4 を見送る場合の記録 |

## workload

- `name`：英小文字・数字・`-`・`_` の 63 文字以内で指定する（`I-07` の `service` タグ値に合わせる）。
- `cloud`：`azure`、`aws`、`gcp`、`multi`、`unspecified` のいずれかを指定する。
- `profile`：[ADR-0055](../../../docs/adr/0055-adoption-levels-and-profiles.md) の 3 区分から選ぶ。
  - `minimal`（最小構成）：必須項目中心。小規模な業務システムや分割しにくいアプリ向けである。
  - `standard`（標準構成）：最小構成に加え、コンポーネント分割と縮退運転、非同期書き込みと読み取りモデルの分離などの該当する推奨項目を採る。
  - `hardened`（強化構成）：標準構成に加え、サンドボックス隔離、静的書き出しジョブ、閉域レジストリ、L3 縮退、Cloud-Native Application Protection Platform（CNAPP）や Cloud Security Posture Management（CSPM）による設定の逸脱の監視などの該当する任意項目を選ぶ。

## features（特性フラグ）

| フラグ | `true` にする条件 | 連動して有効になる検査・要件 |
|---|---|---|
| `has_ui` | ブラウザーへ配信する画面を持つ | `FE-01`、`FE-03`、`PR-03`、`MC-08` |
| `has_browser_signin` | ブラウザーからのサインイン機能を持つ | `FE-02`（`has_ui: true` 時のみ実行）、`PR-04`、`MC-09`（`has_ui: true` が推奨） |
| `uses_static_storage` | 静的ストレージを使う | `PM-05`、`AZ-06`（オンライン API・ワーカーの書き込み禁止と用途別分離） |
| `uses_static_export` | 独立した静的書き出しジョブを使う | `PM-05` の書き出しジョブ確認、`MC-12`（`uses_static_storage: true` が必須） |
| `uses_async_writes` | キューとワーカーによる非同期書き込みを使う | `MC-10`（ワーカー余力 1.5 倍以上と DB 再接続） |
| `uses_read_models` | 読み取りモデルの分離を使う | `MC-11`（Blue-Green 方式の全量再構築） |
| `parses_user_files` | 利用者が作成したファイルを解析する | `MF-02` で `role: sandbox` 必須、`PM-04`、`MC-13` |
| `uses_l3_degradation` | 利用者限定の縮退（L3）を使う | `PL-03` で `L3-a`・`L3-b`・`L3-c` の全定義必須、`MC-14` |
| `uses_private_registry` | コンテナレジストリの閉域プロファイルを使う | `AZ-04` で公開ネットワーク遮断必須、`MC-15` |

## paths（既定パスの上書き）

省略した場合は次の既定パスを使う。

| キー | 既定パス |
|---|---|
| `dockerfiles` | リポジトリ内の `Dockerfile`、`Dockerfile.*`、`*.Dockerfile` と、`Containerfile`、`Containerfile.*`、`*.Containerfile` |
| `workflows` | `.github/workflows/*.yml`、`*.yaml` |
| `degradation_policy` | `policy/degradation.yaml` |
| `triage_policy` | `policy/triage.yaml` |
| `update_schedule` | `policy/update-schedule.yaml` |
| `canary_policy` | `policy/canary-defaults.yaml` |
| `maintenance` | `policy/maintenance.yaml` |
| `permissions_matrix` | `policy/permissions.yaml` |
| `bicep_dir` | `templates/azure` |
| `frontend_dirs` | `frontend`、`web`、`ui`、`src`、`public`、`static` |

## components

各要素は次のフィールドを持つ。タグ値に使う識別子は `^[a-z0-9_-]{1,63}$` を満たす必要がある（`I-07`）。

- `name`（必須）：コンポーネント名（一意）。
- `tier`（必須）：`core`（コア コンポーネント）または `aux`（補助コンポーネント）。
- `exposure`（必須）：`public` または `internal`。
- `owner`（必須）：担当チーム識別子（個人名やメールアドレスは書かない）。
- `data_class`（必須）：扱うデータの重要度区分（例：`confidential`、`public`）。
- `role`（任意）：`api`、`worker`、`sandbox`、`relay`、`projection`、`job`、`static-exporter`、`auth`。
- `runtime_family`（任意）：言語とベースイメージの系列名（例：`node-22-distroless`）。同一言語で複数系列が混在すると `CT-05` が警告を出す。
- `versions_can_overlap`（任意）：新旧の版を同時に動かせないコアには `false` と書く。省略すると、動かせるものとして扱う。`false` と書いたコアには、カナリアで外れたときの停止の承認を求めない（`PL-07`）。代わりに、`waivers` の B-4 と `policy/maintenance.yaml` が要る（`MF-03`、`PL-08`）。緊急のときに前もっての承認で止める場合は、`policy/maintenance.yaml` の `emergency.preapproved.approvals` に書く（`ADR-0069`）。値は `true` か `false` に限る（`MF-01`）。

## waivers（見送りの記録）

推奨項目を見送る場合は、次の 4 項目すべてを非空文字列で記録する。コアを止める承認を前もって取らないと決めた場合は、`id: E-3` で記録すると、`PL-07` は承認の書き忘れを警告しない。必須項目や不変条件の見送りは原則として行わない。例外として、新旧の版を同時に動かせず B-4 を満たせない場合は、メンテナンス時間での自動適用で代え、同じ 4 項目を記録する（[メンテナンス時間での自動適用](../../../docs/scheduled-maintenance.md)）。

B-4 を見送る場合は、該当するコアの `components` に `versions_can_overlap: false` も書く。

```yaml
waivers:
  - id: component-split
    reason: 単一の整合性境界を持つ小規模な業務 API である
    lost_effect: 機能単位の自動停止（L2）ができない
    alternative: L1（WAF 強化）と迅速な全体パッチ適用、手動停止で補う
  - id: B-4
    reason: セッションをメモリに持ち、新旧の版を同時に動かせない
    lost_effect: 止めずに置き換えられず、適用は次のメンテナンス時間まで待つ
    alternative: 毎日のメンテナンス時間に、掲示から再開までを自動で進める（policy/maintenance.yaml）
```
