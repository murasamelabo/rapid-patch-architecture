# 準拠検証ツール（conformance-check）

即時パッチ適用リファレンスアーキテクチャに従って設計・構築したワークロードを、クラウド非接続の静的検査と実行時プローブで検証する Python 3 ツールである。外部パッケージに依存せず、標準ライブラリだけで動作する。

## まず試す

ひな形をそのまま検査すると、出力の形が分かる。

```bash
mkdir -p /tmp/sample/policy && cp skills/rapid-patch-workload/templates/rapid-patch.yaml /tmp/sample/ && cp skills/rapid-patch-workload/templates/{permissions,degradation}.yaml /tmp/sample/policy/
```

```bash
python3 tools/conformance-check/check.py static /tmp/sample
```

自分のシステムを調べるときは、`rapid-patch.yaml` をリポジトリの根に、`permissions.yaml` と `degradation.yaml` を `policy/` に置き、中身を書き換える。共通の [`policy/triage.yaml`](../../policy/triage.yaml) と [`policy/canary-defaults.yaml`](../../policy/canary-defaults.yaml) も `policy/` に写す。ないと、`PL-06` と `PL-07` は検査されない。

## 使い方

### 層 1（静的検査）と層 3（要人手確認リスト）

```bash
python3 tools/conformance-check/check.py static <対象ディレクトリ> [--manifest rapid-patch.yaml] [--format markdown|json] [--output <出力先>] [--strict-warnings]
```

`--manifest` 省略時は `<対象ディレクトリ>/rapid-patch.yaml` を読む。明示指定時は現在の作業ディレクトリ基準、次に `<対象ディレクトリ>` 基準で探し、どちらも存在しなければ終了コード `2` を返す。

### 層 2（実行時 HTTP プローブ検査）

読み取り専用または試験用のエンドポイントだけを YAML 設定ファイルに書いて実行する。ひな形は [probe-config.yaml](../../skills/rapid-patch-workload/templates/probe-config.yaml) にある。

```bash
python3 tools/conformance-check/check.py probe --config <probe-config.yaml> [--manifest rapid-patch.yaml] [--format markdown|json] [--output <出力先>] [--strict-warnings]
```

`probe` で `--manifest` を明示指定した場合も、現在の作業ディレクトリ基準、次に設定ファイルの親ディレクトリ基準で探し、どちらも存在しなければ終了コード `2` を返す。

### 終了コード

| コード | 意味 |
|---|---|
| `0` | `ERROR` が 0 件（`--strict-warnings` 指定時は `WARN` も 0 件） |
| `1` | `ERROR` が 1 件以上（`--strict-warnings` 指定時は `WARN` が 1 件以上） |
| `2` | 引数エラー、明示指定ファイルの未存在、または YAML 解析エラー |

## 検査ルール一覧

### 層 1：静的検査

| 区分 | ルール | 検査内容 |
|---|---|---|
| マニフェスト | `MF-01`〜`MF-04` | スキーマ（`version` 整数検証含む）、台帳タグ形式（`I-07`）、特性フラグ整合、`waivers` 必須項目、プロファイルとの整合 |
| コンテナ | `CT-01`〜`CT-05` | `FROM` の `@sha256:` 固定（`I-06`）、最終ステージのパッケージ追加導入禁止（`A-4`）、非 root `USER`、`org.opencontainers.image.revision` ラベル（`I-01`）、ロックファイルとベース系列統一（`A-4`・`A-5`） |
| CI ワークフロー | `CI-01`〜`CI-06` | 外部 Action と再利用可能ワークフローの 40 桁コミット SHA 固定、長期シークレット禁止（`I-11`）、`write-all` 禁止・OIDC `id-token: write`、`build`、`sign`、`prod-deploy` の分離（ADR-0051、ADR-0066）、セキュリティレーンの有無と検査マーカー、デプロイのコマンドのダイジェスト指定（`I-06`） |
| ポリシー YAML | `PL-01`〜`PL-09` | SNS 単独発動禁止と情報源必須化（`I-10`）、L4 自動発動禁止・コア自動停止禁止、`L3-c` 不在時自動適用禁止、L1 自動解除ガードレール、コンポーネント網羅と属性一致、`triage.yaml` の制約（攻撃コードの公開を含めているか、通知専用の情報源を引き金にしていないか。除外ルールの承認、試験用の情報源の範囲、侵害の兆候の確認。ADR-0065、ADR-0067、ADR-0068）、`canary-defaults.yaml` の制約（切り替えたあとの見守り、カナリアで 2 回外れたあとの動き、コアごとの停止の承認と期限、1 度に止める数。ADR-0064、ADR-0069）、`B-4` を見送った場合と、外れた修正版をメンテナンス時間に適用する場合の `maintenance.yaml` の有無と承認（混在できないコアの緊急の停止の、前もっての承認を含む。ADR-0069） |
| 権限と通信許可表 | `PM-01`〜`PM-05` | コンポーネント網羅、専用実行 ID・共有禁止、長期シークレット記述禁止、ワイルドカード外向き禁止・サンドボックス完全隔離（`D-3`）、`role: static-exporter` のみに限った静的ストレージの用途別プレフィックス分離（ADR-0047） |
| 画面側のコード | `FE-01`〜`FE-03` | `has_ui: true` 時のみ実行。外部 CDN スクリプト（`//` や引用符なし含む）禁止・Subresource Integrity（SRI）、`has_browser_signin: true` 時の Web Storage トークン保管禁止、Content Security Policy（CSP）の危険ディレクティブ検査（`templates/`・`infra/` 含む） |
| Azure Bicep | `AZ-01`〜`AZ-08` | ダイジェスト指定（`I-06`）、台帳 6 タグ（`I-07`）、WAF 迂回防止（`I-08`）、レジストリ設定（ADR-0049）、専用 `UserAssigned` ID と長期シークレット禁止（ADR-0050・`I-11`）、静的ストレージ非公開化（ADR-0047）、基盤 Bicep の配分上書き検出（ADR-0017）、OIDC 信頼条件のワイルドカード禁止（ADR-0051） |
| Terraform | `TF-01`〜`TF-06` | Azure、AWS、Google Cloud のコンテナのサービスを対象に、ダイジェスト指定（`I-06`）、台帳 6 タグ（`I-07`）、WAF を迂回する経路（`I-08`）、レジストリ設定（ADR-0049）、長期シークレット（`I-11`）、コンポーネントごとの実行 ID（ADR-0050）を調べる。モジュールの中身と、変数で渡す値までは追わない |

### 層 2：実行時プローブ検査

リダイレクトの自動追従を無効化し、`http`・`https` スキームのみを受け付ける。同名ヘッダーが複数返る場合も全件検査する。

| ルール | 検査内容 |
|---|---|
| `PR-01` | ヘルスチェックが HTTP 200 かつ上限時間内に応答する（`B-5`） |
| `PR-02` | エッジを経由しない直接アクセスが 2xx を返さない（`I-08`） |
| `PR-03` | 画面あり時の CSP（`script-src-elem`・`script-src-attr` 含む）と、`index.html`・稼働状態ファイルの `Cache-Control` `max-age`・`s-maxage <= 10` |
| `PR-04` | ブラウザーサインイン時の不正・欠落 `Origin` 拒否（既定 401/403）と、`ADR-0048`・`ADR-0056` の Cookie 属性（条件は表の下） |
| `PR-05` | 同一 `Idempotency-Key` での 2 回連続送信が HTTP 2xx かつ同じ結果を返す（`B-3`） |
| `PR-06` | 代替表示・代替の応答が上限時間（既定 2 秒）内に期待応答を返す（`D-6`・`B-9`） |

`PR-04` で調べる Cookie の条件は、次のとおりである。`cookie_check_url` には、`__Host-session` と `__Secure-refresh` を発行する URL を書く。サインインの途中だけで使う一時的な Cookie は対象にしない。

- どの Cookie にも、値のない `HttpOnly` と `Secure`、`SameSite=Lax` か `SameSite=Strict` が要る。
- `__Host-` で始まる Cookie は、`Domain` を付けず、`Path=/` にする。
- `__Secure-` で始まる Cookie は、`Domain` を付けない。`Path` を絞ることを勧める。
- `__Secure-refresh` は、`SameSite=Strict` と `Path=/auth/refresh` にする。

## YAML 解析仕様と制約

環境差をなくすため、`PyYAML` の有無にかかわらず同梱の `conformance_check/yaml_lite.py`（YAML 1.2 サブセット）を常に使用する。`on`・`off`・`yes`・`no` は真偽値ではなく文字列として扱う。アンカー／エイリアス（`&`・`*`）、複数文書ストリーム、`- - 1` や `[x: 1]` のようなネスト記法には対応しない。

## 単体テストと End-to-End（E2E）テスト

```bash
python3 -m unittest discover -s tools/conformance-check/tests -v
```
