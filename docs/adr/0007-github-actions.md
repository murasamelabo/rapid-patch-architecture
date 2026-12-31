# ADR-0007：CI/CD は GitHub Actions を使う

- 状態：Proposed
- 日付：2026-12-29

## 背景

リポジトリは GitHub にあり、公開後も GitHub で配る。利用者がそのまま動かせることが望ましい。

## 決定

GitHub Actions を使う。クラウドへの認証は OIDC で行い、長期のシークレットを置かない。

## 影響

確認日はいずれも 2026-12-29。

- 定期実行は既定のブランチでしか動かず、混雑時は遅れる。公開リポジトリでは、60 日間動きがないと自動で止まる（[出典](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows)）。更新の検知を定期実行だけに頼るなら、止まったことに気づく手段が要る。
- 環境の「必須の承認者」は、Free、Pro、Team プランでは公開リポジトリでしか使えない（[出典](https://docs.github.com/en/actions/reference/workflows-and-actions/deployments-and-environments)）。非公開のあいだ、人の確認はプルリクエストのマージで行う。
- 外部の Action はコミット SHA で指定する。2026 年 3 月には、脆弱性の検査に使う `trivy-action` のタグが、悪意あるコミットに書き換えられた（[GHSA-69fq-xp46-6x23](https://github.com/aquasecurity/trivy/security/advisories/GHSA-69fq-xp46-6x23)）。
