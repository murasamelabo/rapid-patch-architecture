# Azure Bicep 実装ガイドと自動検査の対応

Azure を対象に IaC（Bicep）を書くときの実装要点と、準拠検証ツール（`AZ-01`〜`AZ-08`）の検査内容を示す。クラウド非依存の設計方針は [design-checklist.md](design-checklist.md)、3 クラウドの比較は [対応表](../../../docs/cloud-mapping.md) にある。

## ディレクトリ分離（ADR-0017）

トラフィック配分の競合を避けるため、Bicep は基盤用とアプリ用に分ける。

- `templates/azure/platform/`：ネットワーク、エッジ（Front Door Premium など）、コンテナレジストリ（Container Registry）、静的ストレージ、監視、実行 ID。
- `templates/azure/app/`：Container Apps および Container Apps Jobs。ダイジェストと配信制御の配分を受け取る。

基盤 Bicep に `traffic:` や `trafficWeight` を含めない（`AZ-07`）。

## 自動検査項目との対応

| ルール | 関連不変条件・ADR | Bicep で守ること |
|---|---|---|
| `AZ-01` | `I-06` | `Microsoft.App/containerApps` と `Microsoft.App/jobs` の `image` に `@sha256:<64 桁 hex>` を付与する |
| `AZ-02` | `I-07` | 対象リソースに 6 タグ（`service`、`component`、`tier`、`exposure`、`data-class`、`owner`）を付与し、値を `^[a-z0-9_-]{1,63}$` にそろえる |
| `AZ-03` | `I-08` | `managedEnvironments` の `publicNetworkAccess` を `'Disabled'` と明示する（省略時は `WARN`）。`containerApps` で `ingress.external: true` にする場合は `ipSecurityRestrictions` でエッジ送信元のみに限定する（`0.0.0.0/0` や `::/0` 許可は `ERROR`） |
| `AZ-04` | ADR-0049 | Container Registry で `adminUserEnabled: false`・`anonymousPullEnabled: false` を明示する（省略時は `WARN`）。`uses_private_registry: true` の場合は `publicNetworkAccess: 'Disabled'` を設定する |
| `AZ-05` | ADR-0050、`I-11` | `containerApps` と `jobs` はコンポーネント専用の `UserAssigned` マネージド ID を割り当てる。複数アプリでの ID 共有、`listKeys()`、接続文字列パスワード直書きを禁止する |
| `AZ-06` | ADR-0047、`I-11` | 静的ストレージを使う場合、`storageAccounts` で `allowBlobPublicAccess: false`・`allowSharedKeyAccess: false` を明示し（省略時は `WARN`）、プレフィックス単位の Role-Based Access Control（RBAC）で権限を分ける |
| `AZ-07` | ADR-0017 | `platform` や `infra` 配下の Bicep にトラフィック配分設定を書かない |
| `AZ-08` | ADR-0051 | `federatedIdentityCredentials` の `subject` にワイルドカード `*` を含めず、不変識別子と `environment` クレームで厳密一致させる |

## 確認コマンド

Bicep ファイルを用意したら、`bicep build`（導入済みの場合）と準拠検証ツールを実行する。

```bash
python3 <本リポジトリのパス>/tools/conformance-check/check.py static <対象ディレクトリ> --format markdown --strict-warnings
```

このツールは、コメントを取り除き、`${ ... }` の補間を区別しながら字句を読み取り、ループ定義（`[for ...]`）や条件付き定義（`if (...)`）を含む `resource` ブロックを解析する。タグを変数で共通化する場合は、同一ファイル内の `var <名前> = { ... }` または `union(<変数>, { ... })` 形式にすると静的に 6 タグを検証できる。外部パラメーターを含む場合は `WARN` を出す。
