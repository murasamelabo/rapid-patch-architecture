# ADR-0006：IaC は、クラウドごとの標準か Terraform を使う

- 状態：Proposed
- 日付：2026-12-31

## 背景

クラウドごとの標準を使えば、そのクラウドの利用者が読みやすく、自分の環境に取り込みやすい。Terraform を使えば、複数のクラウドで書き方と検査をそろえられる。

どちらか一方に限ると、もう一方を使い慣れた組織は、道具と検査を捨てるか、このアーキテクチャの採用を見送ることになる。守りたいのは書き方ではなく、不変条件である。

## 決定

IaC には、クラウドごとの標準か、Terraform のどちらかを使う。どちらを選んでも、同じ不変条件を守り、同じ項目を検査する。

| クラウド | 標準 | Terraform |
|---|---|---|
| Azure | Bicep | 使える |
| AWS | CloudFormation か CDK | 使える |
| Google Cloud | Infrastructure Manager（中身は Terraform） | 使える |

選ぶときの目安は次のとおりとする。

- 組織で使い慣れているものがあれば、それを使う。
- 複数のクラウドを使うなら、書き方と検査をそろえやすい Terraform を選ぶ。
- 1 つのクラウドだけで、慣れたものもなければ、標準を選ぶ。状態ファイルの管理が要らないものは、運用の手間が少ない。

1 つのシステムでは、同じ資源を 2 つの道具で管理しない。どちらが正しいかが分からなくなり、片方の適用で、もう片方の変更が戻るためである。

## 影響

- Google Cloud では、どちらを選んでも Terraform の構成を書くことになる。Infrastructure Manager が、Terraform の構成を実行するサービスのためである（2026-12-29 確認、[Infrastructure Manager の概要](https://docs.cloud.google.com/infrastructure-manager/docs/overview)）。
- 検査は、標準と Terraform の両方に用意する。[準拠検証ツール](../../tools/conformance-check/README.md) は、Bicep と Terraform に対応している。CloudFormation と CDK には、まだ対応していない。
- Terraform では、状態ファイルの守りが要る。シークレットが入ることがあるため、暗号化した保管先に置き、読める人と実行 ID を絞る。同時に適用しないように、ロックも使う。
- どちらの道具でも、適用すると、書いてある配分で上書きする。カナリアの途中で配分が戻らないように、[ADR-0017](0017-traffic-weights-owned-by-delivery.md) の分け方を守る。
- AI に IaC を書かせるための [スキル](../../skills/rapid-patch-iac/SKILL.md) は、どちらを使うかを、導入する担当者に聞いてから書く。
