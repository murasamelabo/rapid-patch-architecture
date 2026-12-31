# ADR-0055：推奨事項と設計要素に要件レベル（必須・推奨・任意）とプロファイルを設ける

- 状態：Proposed
- 日付：2026-12-29

## 背景

[ADR-0029](0029-speed-first.md) では迅速なパッチ適用を最優先とし、[ADR-0030](0030-page-components.md) ではページをコンポーネントに分割する構成を採った。しかし、すべての推奨事項と設計要素を同じ強さで求めると、小規模なシステムや画面を分割しにくい業務アプリケーションへの導入のハードルが上がる。

個別システムに適用する際、サーバーレスコンテナによる迅速な置き換えという中核と、アプリの特性や規模に応じて選べる要素を区別できる必要がある。

## 決定

- 本 ADR で、推奨事項と設計要素に次の 3 段階の要件レベルを設ける。
  - **必須（Must）：** 迅速で安全なパッチ適用を成り立たせる土台である。原則として見送らない。やむを得ず外す場合はリスク受容と代替策を記録する。
  - **推奨（Should）：** 効果が大きいため標準で採用する。画面を分割しにくい、即時整合性が必須である、規模が小さいといった制約がある場合は、理由・失う効果・代替策を記録して見送れる。
  - **任意（Optional）：** 特定の機能、規模、規制要件を持つシステムだけで選ぶ。該当する要件がなければ採用不要である。ただし、該当する機能を持つ場合に条件付きで必須となる項目がある。
- **必須（Must）** の範囲は次のとおりとする。
  - `A-1`（サーバーレスコンテナ標準・マネージド基盤の採用）、`A-4`（ベースイメージ系列の絞り込みと最小化）、`A-5`（修正版提供方針での選定とロック固定）
  - `B-1`〜`B-7`（ステートレス、短時間応答と安全な終了、べき等性、新旧互換、高速なビルドと起動、並行稼働の余力、単体で完結するテスト）
  - `C-1` の中核（修正版を選別せず定期更新で自動適用する仕組み。[ADR-0020](0020-scheduled-updates.md)、[ADR-0026](0026-acceptance-of-updates.md)。間隔は 1 時間ごとを標準とし（[ADR-0031](0031-hourly-updates.md)）、規模により日次などへ緩める場合は、平常時の目標（3 時間以内。[時間の目標](../layers/operations.md#時間の目標)）を満たさない点を受け入れて記録する）
  - `D-1` のうち外部からの通信をすべてエッジ（入口）と WAF 経由に限定すること（`I-08`）
  - `D-2`・`D-4`（専用実行 ID・最小権限・OIDC 分離・サインイン機能がある場合の認証プロキシ・権限と許可する外向き通信先をまとめた単一の許可表。[ADR-0048](0048-auth-token-handler-httponly-cookie.md)、[ADR-0050](0050-component-permission-and-egress-matrix.md)、[ADR-0051](0051-separate-build-and-deploy-identities.md)）。日次の Cloud-Native Application Protection Platform（CNAPP）や Cloud Security Posture Management（CSPM）による、設定の逸脱の検知は任意である
  - `A-7`（マネージドなスキャンが対応する技術だけを使うこと）と、`D-8` のうち、スキャンの併用と、台帳との 1 日ごとの突き合わせ（[ADR-0060](0060-managed-scan-and-supported-stack.md)）
  - `E-1`（適用までの時間の目標と記録）、`E-5`（見送りと除外の理由と期限）（[ADR-0058](0058-operations-recommendations.md)）
  - 静的ストレージを使う場合のオンライン API・ワーカーへの書き込み禁止と採用用途ごとのプレフィックス分離（[ADR-0047](0047-isolated-static-export-job.md)）
  - `D-5`（不要なデータを保持しない）
  - `D-8` の基礎（SBOM 生成と署名検証、台帳タグ、稼働版からの部品特定）
  - コンテナレジストリの標準プロファイル（短命な認証、匿名取得・管理者アカウント禁止、署名検証。[ADR-0049](0049-container-registry-access-and-private-runners.md)）
  - 画面を持つ場合の厳格な Content Security Policy（CSP）の付与（`D-2`、[ADR-0043](0043-frontend-minimal-deps-and-browser-egress-control.md)）、外部 CDN スクリプトの禁止（`D-8`、[ADR-0043](0043-frontend-minimal-deps-and-browser-egress-control.md)）、リリースマニフェストの署名検証とダイジェスト一致（`D-8`・`I-06`、[ADR-0041](0041-frontend-release-manifest-and-runtime-sbom.md)）
  - 修正版の中身の比較（公開した主体と経路の比較は推奨）と、ビルドから分けた署名（[ADR-0066](0066-check-fix-contents-and-isolate-signing.md)）
  - 人の操作の経路の、多要素認証、期限のある権限、消せない記録と、管理対象のシークレットの要件（[ADR-0068](0068-authenticated-operations-and-managed-secrets.md)）
- **推奨（Should）** の要素は、相互の依存が分かるよう次の 3 つのまとまりで採否を判断する。
  - **ページ分割と縮退運転：** `A-2`、`A-3`、`A-6`、`B-9`、`B-10`（合成書き込みを伴う場合は `I-09` が必須）、`C-2`、`D-6`、`E-2`〜`E-4`（縮退を使う場合、`E-2` は必須。[ADR-0058](0058-operations-recommendations.md)）、`D-8` の自動照合と停止連携（採用する場合は、情報の取り込みと照合の分離と、侵害の兆候の確認が必須。[ADR-0067](0067-separate-feed-import-and-check-for-compromise.md)）（[ADR-0030](0030-page-components.md)、[ADR-0040](0040-frontend-single-release-lazy-chunks.md)、[ADR-0041](0041-frontend-release-manifest-and-runtime-sbom.md)（チャンク別の所属管理と実行時 SBOM）、[ADR-0042](0042-frontend-atomic-swap-and-cache-strategy.md)、[ADR-0053](0053-oncall-escalation-and-fallback-governance.md)、[ADR-0054](0054-degradation-policy-and-l1-l3-triggers.md) の L2 とコンポーネント区分）
  - **非同期書き込みと読み取りモデルの分離：** キュー書き込み、読み取りモデルの分離、`D-1` の受付とワーカー分離。非同期構成を採用した場合は `B-8`（デッドレター退避・再処理と DB 切断時の取り出し停止）、`B-6` のワーカー処理能力の余力、ワーカーの DB 再接続が必須となる。読み取りモデルの分離を採用した場合は Transactional Outbox、コンポーネント別 NoSQL 分離、Blue-Green 再構築が必須となる（[ADR-0021](0021-queue-writes-and-read-copy.md)、[ADR-0044](0044-read-model-isolation-and-synthetic-partition.md)〜[ADR-0046](0046-blue-green-read-model-rebuild.md)）。
  - **運用自動化と防御の強化：** `C-3`（合成リクエストによる件数補完。合成書き込みを伴う場合は `I-09` が必須）、配信オーケストレーターによる CI 待機分離（[ADR-0052](0052-decouple-canary-wait-from-ci.md)）、L1（WAF 強化）の自動発動・自動解除（[ADR-0054](0054-degradation-policy-and-l1-l3-triggers.md)。縮退を使う場合は `I-10` 順守と L4 自動発動禁止の検証が必須）、`D-2` のファイアウォールによる外向き許可リスト強制、`D-7`（拒否通信のアラート化）
- **任意（Optional）** の要素は次のとおりとする。
  - `D-3` のサンドボックス隔離（[ADR-0024](0024-closed-egress-and-isolation.md)。画像・文書・圧縮ファイルなど利用者が作成したファイルの解析がある場合は必須）
  - 独立した内部の静的書き出しジョブ（[ADR-0047](0047-isolated-static-export-job.md)。採用時は静的データ・代替表示プレフィックスの分離を適用する）
  - コンテナレジストリの閉域プロファイル（[ADR-0049](0049-container-registry-access-and-private-runners.md)）
  - L3 の利用者限定による縮退（[ADR-0054](0054-degradation-policy-and-l1-l3-triggers.md)。採用時は `L3-c` 自動適用禁止の検証が必須）
  - CNAPP や CSPM による、設定の逸脱の監視（[ADR-0032](0032-ledger-and-posture-tools.md)）
- 適用する組み合わせの目安として、[アーキテクチャ](../../README.md#要件レベルとプロファイル) に **最小構成**（必須項目中心）、**標準構成**（必須＋該当する推奨）、**強化構成**（必須＋推奨＋該当する任意）の 3 つのプロファイルを定義する。
- 不変条件 `I-01`〜`I-11` は、採用した仕組みの範囲で常に必須とする。

## 影響

- 分割しにくいシステムや小規模な業務アプリケーションでも、最小構成としてサーバーレスコンテナと自動パッチ適用の中核だけを採用できる。
- 推奨項目を見送った場合は、補助を 1 分ほどで自動で停止する、DB のメンテナンスによる瞬断を利用者に見せない、といった効果が得られない。見送る理由と代替策の記録が必要になる。
- [設計要件](../admission-criteria.md) の各表に `要件レベル` 列を設け、システムごとの確認項目を絞り込めるようにする。

## 更新の記録

| 決めた日 | 更新した所 | 更新前 | 更新後 | もとになった決定 |
|---|---|---|---|---|
| 2026-12-30 | 決定の「必須」と「推奨」 | なし | 区分 E の要件レベルを加える。E-2〜E-4 は「ページ分割と縮退運転」のまとまりに入れる | [ADR-0058](0058-operations-recommendations.md) |
| 2026-12-30 | 決定の「必須」 | なし | `A-7`、スキャンの併用、1 日ごとの突き合わせを加える | [ADR-0060](0060-managed-scan-and-supported-stack.md) |
| 2026-12-30 | 決定の「任意」 | CNAPP や CSPM の併用 | 設定の逸脱の監視だけを任意に残す | [ADR-0060](0060-managed-scan-and-supported-stack.md) |
| 2026-12-31 | 決定の「必須」の `C-1` | 24 時間目標 | 平常時の目標（3 時間以内） | 新しい ADR は作らない。目標を 3 時間に縮めたときの直し漏れ |
| 2026-12-31 | 決定の「必須」 | なし | 修正版の中身の比較と署名の分離、人の操作の認証と記録、管理対象のシークレットの要件を加える | [ADR-0066](0066-check-fix-contents-and-isolate-signing.md)、[ADR-0068](0068-authenticated-operations-and-managed-secrets.md) |
| 2026-12-31 | 決定の「推奨」の `D-8` | なし | 情報の取り込みと照合の分離と、侵害の兆候の確認を条件に加える | [ADR-0067](0067-separate-feed-import-and-check-for-compromise.md) |
| 2026-12-31 | 決定の最後の項目 | 不変条件は変更しない | I-11 の文を変えたため、「変更しない」を除く | [ADR-0068](0068-authenticated-operations-and-managed-secrets.md) |
