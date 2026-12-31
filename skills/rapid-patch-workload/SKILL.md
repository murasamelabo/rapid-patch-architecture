---
name: rapid-patch-workload
description: "合意した構成案をもとに、即時パッチ適用リファレンスアーキテクチャに沿って、アプリ、Containerfile、CI のワークフロー、設定ファイルを作り、準拠検証ツールで確かめる。構成案がまだないときは rapid-patch-design、IaC は rapid-patch-iac、できたものの評価は rapid-patch-review を使う。"
---

# 即時パッチ適用ワークロードの構築

新規に設計・構築するワークロードを、即時パッチ適用リファレンスアーキテクチャの基準に合わせるための手順を示す。特定の業務機能に依存しない、ワークロード全般を対象とする。API のみの構成に画面向けの要件を課さない。

もとにするリファレンスアーキテクチャは、構想と検討の段階にあり、実機ではまだ確かめていない。値と手順は初期値として使い、自分の環境で確かめる。

ほかのスキルとの分担は次のとおりである。

| 段階 | スキル |
|---|---|
| ヒアリングと構成案 | [rapid-patch-design](../rapid-patch-design/SKILL.md) |
| Bicep、Terraform など | [rapid-patch-iac](../rapid-patch-iac/SKILL.md) |
| アプリ、Containerfile、CI、設定ファイル | このスキル |
| 評価 | [rapid-patch-review](../rapid-patch-review/SKILL.md) |

## 適用手順

1. **特性とプロファイルを確定する。**
   [templates/rapid-patch.yaml](templates/rapid-patch.yaml) を対象リポジトリのルートへ複製する。[profile-and-schema.md](references/profile-and-schema.md) に従い、`workload.profile`、`features`、`components` を記入する。
2. **見送る推奨項目を記録する。**
   規模や制約により推奨（Should）項目を見送る場合は、`rapid-patch.yaml` の `waivers` に `id`・`reason`・`lost_effect`・`alternative` をすべて記入する。必須の `B-4` を満たせない場合も、代わりの方法を同じ形で記録する。不変条件 `I-01`〜`I-11` は、採用した仕組みの範囲で常に守る。
3. **ひな形と設計チェックリストに沿って構築する。**
   [design-checklist.md](references/design-checklist.md) を順に確認し、必要に応じて次のひな形を複製して差し替える。
   - 権限と外向き通信の単一許可表：[templates/permissions.yaml](templates/permissions.yaml)（`policy/permissions.yaml` に置く）
   - 縮退段階とコンポーネント定義：[templates/degradation.yaml](templates/degradation.yaml)（`policy/degradation.yaml` に置く）
   - 修正版を適用する時期の基準：[policy/update-schedule.yaml](../../policy/update-schedule.yaml)（`policy/update-schedule.yaml` に置き、`workload_rules` をワークロードに合わせて書き直す）
   - 緊急とみなす条件：[policy/triage.yaml](../../policy/triage.yaml)（`policy/triage.yaml` に置く）
   - カナリアの判定と、外れたあとの動き：[policy/canary-defaults.yaml](../../policy/canary-defaults.yaml)（`policy/canary-defaults.yaml` に置く。コアを止める承認の欄は、承認を得てから埋める）
   - メンテナンス時間：[policy/maintenance.yaml](../../policy/maintenance.yaml)（`policy/maintenance.yaml` に置く。新旧の版を同時に動かせないコアがあるときと、カナリアで外れた修正版をこの時間に適用するときだけ）
   - セキュリティレーンの骨格：[templates/github-actions-security-lane.yml](templates/github-actions-security-lane.yml)（全 0 のプレースホルダーを実コミット SHA へ差し替える）
   - クラウド別 Infrastructure as Code（IaC）の実装指針（[Azure](references/azure-bicep-guide.md)）
4. **準拠検証ツールを実行する（層 1・層 2）。**
   本リポジトリのルート（外部リポジトリでは `<本リポジトリのパス>/tools/conformance-check/check.py`）から次を実行し、`ERROR` を 0 件にする。実ワークロードでは、プレースホルダー SHA の残存などを失敗させるため `--strict-warnings` の併用を推奨する。

   ```bash
   python3 <本リポジトリのパス>/tools/conformance-check/check.py static <対象ディレクトリ> --format markdown --strict-warnings
   ```

   `--manifest` を省略した場合、`static` は `<対象ディレクトリ>/rapid-patch.yaml` を読む。明示指定時は現在の作業ディレクトリ基準、次に `<対象ディレクトリ>` 基準で解決し、見つからなければ終了コード `2` を返す。

   実行環境がある場合は、[templates/probe-config.yaml](templates/probe-config.yaml) を複製し、読み取り専用または試験用のエンドポイントだけを指定して層 2 のプローブ検査も実行する。`probe` で `--manifest` を明示指定した場合、現在の作業ディレクトリ基準、次に設定ファイルの親ディレクトリ基準で解決する。

   ```bash
   python3 <本リポジトリのパス>/tools/conformance-check/check.py probe --config probe-config.yaml --manifest rapid-patch.yaml --format markdown
   ```

5. **要人手確認リスト（層 3）と独立レビューを通す。**
   層 1 のレポートに含まれる要人手確認リストを確認したうえで、書き手とは別の担当または別セッションへ [review-brief.md](references/review-brief.md) を渡してレビューを受ける。

## 守るべき不変条件

不変条件の正本は `docs/delivery.md` の「不変条件を強制する場所」にある。設計・実装・検証のいずれでも破らない。

- `I-01`：セキュリティレーンは本番で稼働中のコミットから再ビルドする。
- `I-02`：セキュリティレーンではアプリのコードと DB スキーマを変更しない。
- `I-03`：機能レーンは適用済みのパッチを巻き戻さない。
- `I-04`：ライブラリは脆弱性が直る最小のバージョンだけ上げる。悪意のある版だけは、前の版に戻す。
- `I-05`：スキーマ変更は新旧どちらのバージョンでも動く形に限る。
- `I-06`：デプロイはタグではなくイメージのダイジェストで指定する。
- `I-07`：台帳タグ（`service`、`component`、`tier`、`exposure`、`data-class`、`owner`）がなければデプロイを失敗させる。
- `I-08`：WAF を迂回してアプリに到達できる経路を作らない。
- `I-09`：合成リクエストの書き込みは試験用の区画に閉じ、本番データの変更・集計混入・外部送信を起こさせない。
- `I-10`：SNS の情報だけで縮退や停止を発動しない。
- `I-11`：クラウドへの認証に、長期のシークレットを使わない。CI は OIDC、コンポーネントは実行 ID で認証する。認証プロキシの署名鍵などは「管理対象のシークレット」の要件に従う（ADR-0068）。

## 参照資料

| ファイル | 内容 |
|---|---|
| [references/profile-and-schema.md](references/profile-and-schema.md) | `rapid-patch.yaml` の仕様、プロファイルと特性フラグの対応、`waivers` の記述規則 |
| [references/design-checklist.md](references/design-checklist.md) | クラウド非依存のレイヤー別設計チェックリスト |
| [references/azure-bicep-guide.md](references/azure-bicep-guide.md) | クラウド別 IaC の実装指針（Azure）と自動検査（`AZ-01`〜`AZ-08`） |
| [references/review-brief.md](references/review-brief.md) | 書き手とは別の担当へ渡すレビュー依頼文 |
| [../../tools/conformance-check/README.md](../../tools/conformance-check/README.md) | 準拠検証ツールの使い方と検査ルール一覧 |
| [../../README.md](../../README.md) | 5 つのレイヤーと推奨事項の正本。レイヤーごとの設計は `docs/layers/` にある |
| [../../docs/admission-criteria.md](../../docs/admission-criteria.md) | 要件レベル別の設計要件一覧 |
