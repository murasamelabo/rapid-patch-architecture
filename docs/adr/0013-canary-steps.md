# ADR-0013：カナリアの配分は 5% → 25% → 50% → 100% とする

- 状態：Proposed
- 日付：2026-12-29

## 背景

最初の配分が小さいほど影響は小さいが、判定に要る件数が集まりにくい。

## 決定

5% → 25% → 50% → 100% の順に増やす。これを標準のカナリアとする。

次の場合は、この配分を使わない。

- 緊急のときのコア、補助の定期更新、公開が予告された修正版の予約した適用では、25% を 2 分だけ流す短いカナリアを使う（[ADR-0015](0015-emergency-mode.md)、[ADR-0027](0027-order-and-preemption.md)、[ADR-0063](0063-reserve-announced-updates.md)）。
- 画面側は、割合で分けずに一度で切り替える（[ADR-0042](0042-frontend-atomic-swap-and-cache-strategy.md)）。
- ワーカーは、台数の比で切り替える（[ADR-0052](0052-decouple-canary-wait-from-ci.md)）。

## 影響

- Azure Container Apps と Cloud Run では、そのまま実現できる。
- Amazon ECS の標準機能では再現できない。canary は少量のあと残りを一度に切り替え、linear は等間隔で増やす（2026-12-29 確認、[canary](https://docs.aws.amazon.com/AmazonECS/latest/developerguide/canary-deployment.html)）。AWS 版は、段階を変えるか、配分を独自に制御する。

## 更新の記録

| 決めた日 | 更新した所 | 更新前 | 更新後 | もとになった決定 |
|---|---|---|---|---|
| 2026-12-29 | 決定の例外の 1 つ目 | なし | 緊急のときのコア | [ADR-0015](0015-emergency-mode.md) |
| 2026-12-29 | 同上 | なし | 補助の定期更新 | [ADR-0027](0027-order-and-preemption.md) |
| 2026-12-29 | 決定の例外の 2 つ目 | なし | 画面側 | [ADR-0042](0042-frontend-atomic-swap-and-cache-strategy.md) |
| 2026-12-29 | 決定の例外の 3 つ目 | なし | ワーカー | [ADR-0052](0052-decouple-canary-wait-from-ci.md) |
| 2026-12-31 | 決定の例外の 1 つ目 | なし | 予約した適用 | [ADR-0063](0063-reserve-announced-updates.md) |
