# ADR

設計の判断と理由の記録。1 つの判断を 1 つのファイルに書く。

## 状態

**初版では、すべての ADR を Proposed にしている。** 構想と検討の段階にあり、まだ実機で確かめていないためである。検証の結果と、寄せられた意見を踏まえて、採用すると決めたものから 1 件ずつ Accepted に変える。

| 状態 | 意味 |
|---|---|
| Proposed | 提案。いまの案として、ほかの文書と実装の前提にしている。検証や意見によって変わることがある |
| Accepted | 採用を決めた。決定の中身は、決めたときから変えていない |
| Updated | 採用を決めた。決めたあとで、本文を直した。いまの本文が有効であり、直した所は、その ADR の「更新の記録」に書いてある |
| Superseded | 全体が、新しい ADR に置き換えられた。いまは有効でない。置き換えた ADR の番号を書く |

## 書き方

- ファイル名は `<4 桁の番号>-<英小文字の名前>.md` とする。
- 見出しは「背景」「決定」「影響」とする。Proposed の「決定」は、いまの案を表す。案としてもまだ固まっていないものは、「決定」の代わりに「提案」とする。根拠が長いときは「根拠」を足す。本文を直したら、最後に「更新の記録」を足す。
- 都合の悪い影響も書く。

## 本文を変えるとき

ADR の本文は、いつも、いま有効な決定か案を表すように保つ。変えた所は、同じ ADR の「更新の記録」に残す。読む人が、1 つの ADR を読めば、いまの決定と、変わった経緯の両方が分かるようにするためである。変えるときは、必ず確認を取る。決定の中身が変わらない言い回しの直しと、合意済みの別の ADR に合わせる直しは、記録しなくてよい。

Proposed の ADR も同じように本文を直し、「更新の記録」に残す。状態は Proposed のままにする。Accepted にしたあとは、次のように変える。

| 変え方 | すること |
|---|---|
| 値や範囲を直す。理由は、短く書ける | その ADR の本文を直し、Updated にする |
| 例外や新しい考え方を足す。または、背景や案の比較を残したい | 背景と理由を新しい ADR に書く。もとの ADR にも、変わる所と新しい ADR へのリンクを書き、Updated にする |
| 決定の全体を置き換える | 新しい ADR を作る。もとの ADR は残し、Superseded にする |

「更新の記録」には、変えると決めた日、更新した所、更新前、更新後、もとになった決定を書く。新しい ADR を作らなかったときは、もとになった決定の欄に理由を書く。下の一覧の Updated には、もとになった ADR の番号を添える。背景は、決めた当時の事情なので、直さない。

ADR は消さない。番号も、詰めたり使い回したりしない。ただし、初版を公開するまでは、公開しない ADR を末尾に置いて公開版の番号を連続させるために、番号を移すことがある。語をそろえるための直しと、誤りの訂正は、下の「用語の置き換え」と「決定の食い違いの訂正」にまとめて記録し、Updated にはしない。

## 一覧

| 番号 | 判断 | 状態 |
|---|---|---|
| [0001](0001-roles-not-products.md) | 本体は役割で定義し、製品名は対応表に置く | Proposed |
| [0002](0002-two-lanes.md) | 機能レーンとセキュリティレーンを分ける | Proposed |
| [0003](0003-library-updates-in-security-lane.md) | ライブラリの脆弱性更新もセキュリティレーンで扱う | Proposed |
| [0004](0004-canary-defaults-and-exceptions.md) | カナリアの判定は共通の初期値を使い、例外は理由付きで認める | Proposed |
| [0005](0005-relative-comparison.md) | 判定は絶対値ではなく、旧版との相対比較で行う | Proposed |
| [0006](0006-iac-native-or-terraform.md) | IaC は、クラウドごとの標準か Terraform を使う | Proposed |
| [0007](0007-github-actions.md) | CI/CD は GitHub Actions を使う | Proposed |
| [0008](0008-canary-initial-thresholds.md) | カナリア判定の初期値を決める | Proposed |
| [0009](0009-language-neutral-pipeline.md) | パイプラインは言語に依存させず、アプリ側の要件を設計要件にまとめる | Proposed |
| [0010](0010-serverless-containers.md) | 実行基盤はサーバーレスコンテナを標準とし、Kubernetes は例外とする | Proposed |
| [0011](0011-opentelemetry-metrics.md) | 指標は OpenTelemetry で出す | Proposed |
| [0012](0012-update-tiers.md) | 更新を 3 段階に分け、人の関与を変える | Proposed |
| [0013](0013-canary-steps.md) | カナリアの配分は 5% → 25% → 50% → 100% とする | Proposed |
| [0014](0014-degradation-levels.md) | 縮退を L0 から L4 の段階で定義する | Proposed |
| [0015](0015-emergency-mode.md) | 緊急時は、止めて直すか、短いカナリアで当てる | Proposed |
| [0016](0016-sbom.md) | SBOM を作り、稼働中のイメージと照合する | Proposed |
| [0017](0017-traffic-weights-owned-by-delivery.md) | トラフィックの配分は配信制御が持ち、IaC では上書きしない | Proposed |
| [0018](0018-patch-floor-by-ancestry.md) | パッチの巻き戻しは、コミットの祖先関係で防ぐ | Proposed |
| [0019](0019-scope.md) | 対象にする脆弱性の範囲を決める | Proposed |
| [0020](0020-scheduled-updates.md) | 修正版は選ばず、決まった時刻にまとめて当てる | Proposed |
| [0021](0021-queue-writes-and-read-copy.md) | 書き込みはキューで受け、読み取りは読み取りモデルから返す | Proposed |
| [0022](0022-synthetic-requests.md) | 判定に要る件数を、合成リクエストで補う | Proposed |
| [0023](0023-dependencies.md) | ベースイメージの系列を絞り、ライブラリは直し方で選ぶ | Proposed |
| [0024](0024-closed-egress-and-isolation.md) | 外への通信は既定で閉じ、危険な入力の処理を隔離する | Proposed |
| [0025](0025-fix-own-code-from-running-commit.md) | 自社コードの脆弱性は、機能レーンで稼働中のコミットから直す | Proposed |
| [0026](0026-acceptance-of-updates.md) | 修正版の受け入れ条件を決める | Proposed |
| [0027](0027-order-and-preemption.md) | 更新の順番と、重なったときの優先順位を決める | Proposed |
| [0028](0028-static-only-when-shared-part-is-exposed.md) | 共通の部品に脆弱性があり防ぐ手段もないときは、静的な画面だけを残して止める | Proposed |
| [0029](0029-speed-first.md) | 迅速に当てることを最優先とし、アプリの作りを合わせる | Proposed |
| [0030](0030-page-components.md) | ページをコンポーネントに分け、1 つずつ当て、1 つずつ停止できるようにする | Proposed |
| [0031](0031-hourly-updates.md) | 定期更新を 1 時間ごとにする | Proposed |
| [0032](0032-ledger-and-posture-tools.md) | 台帳は自分で持ち、CNAPP や CSPM と併用する | Proposed |
| [0033](0033-close-by-stopping.md) | 停止するときは、入口の設定を変えず、動いている版を止める | Proposed |
| [0034](0034-reopen-against-recorded-baseline.md) | 停止したコンポーネントは、停止する前の記録と比べて再開する | Proposed |
| [0035](0035-matching-sources-and-triggers.md) | 照合は手元のコピーで 5 分ごとに行い、公的機関の情報だけを自動の引き金にする | Proposed |
| [0036](0036-exclusion-with-reopen.md) | 条件がそろったまま再開するときは、除外ルールを同時に作る | Proposed |
| [0037](0037-auto-stop-shared-parts.md) | 共通の部品に脆弱性があるときも、補助は自動で停止し、核だけを人が決める | Proposed |
| [0038](0038-no-traffic-mirroring-isolate-synthetic-writes.md) | トラフィックのミラーリングは採らず、合成リクエストの書き込みを隔離する | Proposed |
| [0039](0039-worker-stop-and-resume.md) | ワーカーの停止と再開はテスト用のキューを使い、未修正での再開では滞留メッセージを退避する | Proposed |
| [0040](0040-frontend-single-release-lazy-chunks.md) | 画面側のコードはページ単位でまとめ、実行時にコンポーネント別チャンクを遅延読み込みする | Proposed |
| [0041](0041-frontend-release-manifest-and-runtime-sbom.md) | 画面側の台帳は署名付きリリースマニフェストと実行時 SBOM で管理する | Proposed |
| [0042](0042-frontend-atomic-swap-and-cache-strategy.md) | 画面側の置き換えはハッシュ付き追記と index.html の原子的な置換で行う | Proposed |
| [0043](0043-frontend-minimal-deps-and-browser-egress-control.md) | 画面側の外部 CDN 読み込みを禁止し、エッジの Content Security Policy（CSP）で通信先を制限する | Proposed |
| [0044](0044-read-model-isolation-and-synthetic-partition.md) | 読み取りモデルはコンポーネント別に永続 NoSQL へ分離し、試験用区画を構造的に分ける | Proposed |
| [0045](0045-transactional-outbox-and-projection-workers.md) | 書き込み用の DB から読み取りモデルへの反映は Transactional Outbox と投影ワーカーで行う | Proposed |
| [0046](0046-blue-green-read-model-rebuild.md) | 読み取りモデルの全量再構築は新旧 2 世代の並行構築と検証後の切り替えで行う | Proposed |
| [0047](0047-isolated-static-export-job.md) | 静的データと代替表示の書き出しは独立した内部ジョブに限定し、書き込み先プレフィックスを分離する | Proposed |
| [0048](0048-auth-token-handler-httponly-cookie.md) | 認証トークンの受け渡しは薄い認証プロキシと HttpOnly Cookie に限定し、API はローカル検証する | Proposed |
| [0049](0049-container-registry-access-and-private-runners.md) | コンテナレジストリは短命な認証と署名検証を標準とし、公開アクセスの遮断は閉域実行環境と組で選ぶ | Proposed |
| [0050](0050-component-permission-and-egress-matrix.md) | コンポーネント別の権限と外向き通信を単一の許可表で宣言し、専用の実行 ID で強制する | Proposed |
| [0051](0051-separate-build-and-deploy-identities.md) | ビルドと本番デプロイの実行主体と OIDC 信頼条件を分離する | Proposed |
| [0052](0052-decouple-canary-wait-from-ci.md) | カナリアの待機と段階移行を CI から分離し、クラウド側のワークフロー制御に任せる | Proposed |
| [0053](0053-oncall-escalation-and-fallback-governance.md) | 人の判断が要る場面の当番・エスカレーション体制と不在時の安全側フォールバックを定める | Proposed |
| [0054](0054-degradation-policy-and-l1-l3-triggers.md) | L1（WAF 強化）と L3（利用者限定）の発動条件と policy/degradation.yaml の構造を定める | Proposed |
| [0055](0055-adoption-levels-and-profiles.md) | 推奨事項と設計要素に要件レベル（必須・推奨・任意）とプロファイルを設ける | Proposed |
| [0056](0056-cookie-prefixes-host-session-and-secure-refresh.md) | セッション Cookie は __Host-（Path=/）、リフレッシュ Cookie は __Secure-（Path=/auth/refresh）に分離する | Proposed |
| [0057](0057-five-layers-infra-and-operations-first.md) | 構成を 5 つのレイヤーに分け、中心をインフラとオペレーションに置く | Proposed |
| [0058](0058-operations-recommendations.md) | オペレーションの推奨事項を区分 E として加える | Proposed |
| [0059](0059-edge-controller-for-l1-l3.md) | L1 と L3 の切り替えは専用の役割に持たせ、すぐに直せないコアには 30 分応答がないときに L1 を適用する | Proposed |
| [0060](0060-managed-scan-and-supported-stack.md) | マネージドなスキャンが対応する技術だけを使い、自前の台帳と併用する | Proposed |
| [0061](0061-build-on-signed-images.md) | 署名のあるイメージだけを使い、足りない実行環境は公式の配布物から組み立てる | Proposed |
| [0062](0062-scheduled-maintenance-when-app-cannot-overlap.md) | アプリを合わせきれない部分は、合意したメンテナンス時間に自動で適用する | Proposed |
| [0063](0063-reserve-announced-updates.md) | 予告された修正版には、人が適用を予約する | Proposed |
| [0064](0064-canary-failure-policy.md) | カナリアで外れたあとの動きを、前もって決める | Proposed |
| [0065](0065-exploit-code-counts-as-exploited.md) | 攻撃コードの公開も、悪用の確認に含めることを推奨する | Proposed |
| [0066](0066-check-fix-contents-and-isolate-signing.md) | 修正版の中身がふだんと違えば自動の適用を止め、署名をビルドから分ける | Proposed |
| [0067](0067-separate-feed-import-and-check-for-compromise.md) | 情報の取り込みと停止の判断を分け、侵害の兆候がないときだけ自動で再開する | Proposed |
| [0068](0068-authenticated-operations-and-managed-secrets.md) | 人の操作に強い認証と消せない記録を求め、長期のシークレットの決まりをクラウドへの認証に絞る | Proposed |
| [0069](0069-preapprove-core-stop-one-at-a-time.md) | 混在できないコアの緊急の停止も前もって承認でき、コアは 1 つずつ止める | Proposed |
| [0070](0070-update-timing-per-workload.md) | 至急は待たず、そのほかは 24 時間以内で、ワークロードごとに適用の時期を決める | Proposed |
| [0071](0071-revert-malicious-version.md) | 悪意のある版と分かったものだけは、前の版に戻す | Proposed |

ADR に出てくる「検証用アプリ」は、このアーキテクチャを確かめるために作っている、公開していないアプリを指す。`I-01` のような番号は [不変条件](../delivery.md#不変条件を強制する場所)、`A-1` のように A〜E で始まる番号は [推奨事項](../../README.md#推奨事項)、`S1` のような番号は [シナリオ](../scenarios.md) を指す。

次の番号は、検証の進め方だけに関わる判断なので載せていない：0072（最初の検証に使うクラウド）、0073（検証用アプリの決め方）、0074（成果物の範囲）、0075（検証用アプリの題材）。

## 用語の置き換え

2026-12-29 に、承認を得て、ADR の語を次のとおり置き換えた。文書全体で同じ語を使うためで、決定の中身は変えていない。ファイル名は元のままにしている。

| 元の語 | 置き換えた語 | 理由 |
|---|---|---|
| 閉じる、開ける、開け閉め | 停止する、再開する、停止と再開 | サーキットブレーカーの「オープン（遮断中）」「クローズ（正常）」と向きが逆で、反対の意味に読まれるため。通信を閉じる意味のものは変えていない |
| 閉じて直す、閉じる場所 | 止めて直す、止める場所 | 「閉じる」を使わないため。動いている版を止めることを指す |
| 開閉の状態 | 稼働状態 | 「開く」「閉じる」を使わないため |
| 控え、控えの表示 | 代替表示 | 「控え」は書類の写しの意味が強いため |
| 写し、読み取り用の写し | 読み取りモデル | 読み取りと書き込みでデータを分ける設計（CQRS）の用語に合わせるため |
| 利用者の道、確認の道 | 本番用の経路、テスト用の経路 | 「本番トラフィック」「テストトラフィック」という呼び分けに合わせるため |
| 閉じる役 | 停止・再開の制御 | 「配信制御」と呼び方をそろえるため |
| 穴 | 脆弱性 | 同じものを 2 つの語で呼んでいたため |
| 定時更新、臨時更新 | 定期更新、緊急パッチ | どちらも、用例の多い語に合わせるため |
| 仕事（キューに入るもの） | メッセージ | キューの製品の呼び方に合わせるため |
| 処理（キューから取り出して動くプログラム） | ワーカー | 動作を指す「処理」と見分けるため |
| 隔離処理 | サンドボックス | 広く通じる語にするため。外への通信と DB の権限を与えずに動かすことを指す |
| 統合セキュリティ製品 | CNAPP や CSPM | 製品の分類名で呼ぶため |
| 管理する秘密、秘密 | 管理対象のシークレット、シークレット | 業務上の秘密と読まれないようにし、ほかの箇所の語にそろえるため（2026-12-31） |

どの語を選んだかの記録と用例の件数は、[`.japanese-writing/`](../../.japanese-writing/) にある。

2026-12-29 に、説明文書の語を Microsoft Learn の参照アーキテクチャに合わせて見直した。それより前に書いた ADR の本文では、これらの語を置き換えていない。あとから書いた ADR と、あとから直した所では、説明文書の語を使っている。1 つの ADR に両方の語があっても、同じものを指す。対応を次に記す。

| ADR の語 | 説明文書の語 |
|---|---|
| 当てる、当て直す | 適用する、再適用する |
| 入れ替える | 置き換える（文脈によりデプロイ） |
| 止血、治療 | 軽減策、修正 |
| 入口 | エッジ（初出は「エッジ（入口）」） |
| 正本の DB | 書き込み用の DB（初出は「書き込み用の DB（正本）」） |
| 核、補助 | コア コンポーネント、補助コンポーネント（表や図では「コア」「補助」） |
| 実行基盤（コンテナを動かすサービスを指すもの） | コンテナ実行環境。「実行基盤」はレイヤーの名前に使う（2026-12-30 に追加、[ADR-0057](0057-five-layers-infra-and-operations-first.md)） |
| イベント配信基盤 | イベント配信（2026-12-30 に追加） |

## 決定の食い違いの訂正

2026-12-29 に、承認を得て直した。

| ADR | 直した内容 | 理由 |
|---|---|---|
| [0003](0003-library-updates-in-security-lane.md) | 修正版がマイナー更新にしかない場合の扱いを、ADR-0012 の段階 3 から段階 2 に直した | [ADR-0012](0012-update-tiers.md) は、マイナー更新を段階 2（全テストの通過で自動）と決めている。後から決めた ADR-0012 に合わせた |
| [0062](0062-scheduled-maintenance-when-app-cannot-overlap.md) | 「緊急時の決まりは変えない」を、新旧の版を同時に動かせないコアでの実際の動作に直した（2026-12-31 に追加） | 短いカナリアを使えず、応答がないときの動作が変わるため。決定の中身は変えていない |
| [0063](0063-reserve-announced-updates.md) | 「採用すると、次の決定に追加が加わる」を「次の決定に、内容を足す」に直した（2026-12-31 に追加） | 提案から決定に変わったため。決定の中身は変えていない |
