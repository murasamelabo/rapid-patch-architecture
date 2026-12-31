# クラウド別の対応表

[アーキテクチャ](../README.md) と各詳細設計（[画面側のコード](frontend.md)・[データと読み取りモデル](data-and-read-models.md)・[通信と権限](security-and-permissions.md)・[デプロイ基盤](layers/deployment.md)・[オペレーション](layers/operations.md)・[パッチの配信と適用](delivery.md)）に対する、クラウド別の製品対応をまとめる。

確認日は、本文か出典に別の日付を書いたものを除き、2026-12-29 である。公式ドキュメントで確認した内容であり、実環境での検証はまだ行っていない。実測は Azure から始め、AWS と Google Cloud はそのあとに行う。「未確認」はドキュメントでも未確認の項目を示す。

## 構成図

[アーキテクチャ](../README.md) の構成を各クラウドの製品で組んだ構成図である。各社の公式アイコンを使い、公式ドキュメントで確認した接続方式で描いた。コンポーネントは注文ページを例としている。候補の製品を含み、実環境では動かしていない。拡大表示には [SVG](diagrams/) を使う。

図の中の札は、囲んだ範囲がどのレイヤーにあたるかを示す（[5 つのレイヤー](../README.md#5-つのレイヤー)）。オペレーションは人の判断と取り決めなので、図には現れない。

### Azure

![Azure の構成図。利用者は Front Door Premium から入る。ページの骨組みは Storage から届く。認証プロキシ・注文履歴・おすすめやレビュー・注文の受付は Private Link 経由で Container Apps から届く。補助は Cosmos DB の読み取りモデルから返す。コアの注文は Service Bus Premium を経てワーカーが PostgreSQL の業務表とアウトボックス表を更新し、リレー・投影ワーカーがトピック経由で読み取りモデルを更新する。GitHub Actions は OIDC 分離で Container Registry と Logic Apps を呼ぶ。Logic Apps は CI 外で配分を変更し、Azure Monitor で指標を比べて待機する。エッジの制御が、WAF の設定を切り替える。](diagrams/azure.png)

### AWS

![AWS の構成図。利用者は CloudFront から入る。ページの骨組みは S3 から届く。認証プロキシ・注文履歴・レビューなど・注文の受付は VPC オリジンと内部 ALB を経て ECS から届く。補助は DynamoDB の読み取りモデルから返す。コアの注文は SQS を経てワーカーが Aurora の業務表とアウトボックス表を更新し、リレー・投影ワーカーが SNS と SQS を経て読み取りモデルを更新する。GitHub Actions は OIDC 分離で ECR と Step Functions を呼ぶ。Step Functions は CI 外で配分を変更し、CloudWatch で指標を比べて待機する。エッジの制御が、WAF の設定を切り替える。](diagrams/aws.png)

### Google Cloud

![Google Cloud の構成図。利用者は外部アプリケーションロードバランサから入る。ページの骨組みは Cloud Storage から届く。認証プロキシ・注文履歴・おすすめやレビュー・注文の受付はサーバーレス NEG 経由で Cloud Run から届く。補助は Firestore の読み取りモデルから返す。コアの注文は Pub/Sub を経てワーカーが Cloud SQL の業務表とアウトボックス表を更新し、リレー・投影ワーカーが Pub/Sub を経て読み取りモデルを更新する。GitHub Actions は OIDC 分離で Artifact Registry と Cloud Workflows を呼ぶ。Cloud Workflows は CI 外で配分を変更し、Monitoring で指標を比べて待機する。エッジの制御が、WAF の設定を切り替える。](diagrams/gcp.png)

### 図の番号

番号は 3 つの図で共通である。実線の矢印は呼び出し元から呼び出し先への通信、破線の矢印は、パッチ適用の経路（A〜D）、停止・再開の指示（E）、WAF の設定の切り替え（F）を示す。キュー・ワーカー・アウトボックスリレー・投影ワーカーによる書き込みと反映の構造は注文（5〜7、10）を代表として描いた。図の例にあるレビュー投稿のように書き込みを持つ補助コンポーネントも、同様にキューとワーカーを経てサンドボックス（8）を呼び出し、ドメイン別のアウトボックスリレーを経て読み取りモデルへ反映する。図中の「OB」はアウトボックス表を示す。「リレー・投影ワーカー」は構成を見やすくするため補助色の 1 枠にまとめたが、実際にはドメイン別のリレー（注文はコア、レビューは補助）と投影ワーカーに分ける（[ADR-0045](adr/0045-transactional-outbox-and-projection-workers.md)・[ADR-0050](adr/0050-component-permission-and-egress-matrix.md)）。また、認証プロキシから外部 IdP への接続線は省略している。

| 番号 | 処理の流れ | 関連する推奨事項 |
|---|---|---|
| 1 | 利用者のリクエストはすべてエッジ（入口）が受け、WAF の規則を適用する。合成リクエストも同じ経路を通る | D-1、C-3、I-08 |
| 2 | ページの骨組み（アプリケーションシェル）と代替表示は静的なファイルとして返す | A-2、B-9 |
| 3 | 認証プロキシ・各コンポーネントへのリクエストはエッジが振り分け、エッジからのみ到達できる接続で渡す | A-3、D-1、I-08、[ADR-0048](adr/0048-auth-token-handler-httponly-cookie.md) |
| 4 | 補助コンポーネントは読み取りモデルから結果を返す | D-4 |
| 5 | コアの受付は内容を検証してキューに投入し、受付番号を返す | A-6、B-2、D-4 |
| 6 | コアのワーカーがキューからメッセージを取り出す | B-1、B-3 |
| 7 | コアのワーカーが書き込み用の DB（正本）の業務表とアウトボックス表（OB）を同一トランザクションで更新する | B-3、B-4、[ADR-0045](adr/0045-transactional-outbox-and-projection-workers.md) |
| 8 | 利用者が作成したファイル（図の例では投稿画像）は、キューとワーカーを経てサンドボックスに渡し、解析させる | D-3 |
| 9 | 外部への通信は許可した宛先だけに通す | D-2 |
| 10 | ドメイン別のアウトボックスリレーがアウトボックス表を読み、イベント配信（トピックなど）へ発行する。各コンポーネントの投影ワーカーが購読して読み取りモデルをべき等に更新する | B-3、[ADR-0045](adr/0045-transactional-outbox-and-projection-workers.md) |
| A | クラウドの権限を持たないジョブで再ビルドしたイメージと SBOM を、ビルド用 OIDC 主体がコンテナレジストリに格納し、署名用 OIDC 主体が出どころを確かめて署名したあと、デプロイ用 OIDC 主体が検証済みダイジェストで配信オーケストレーターを起動する | I-01、I-11、[ADR-0051](adr/0051-separate-build-and-deploy-identities.md) |
| B | コンポーネントがダイジェストで指定したイメージを取得する | I-06 |
| C | 配信オーケストレーターが CI の外で待機しながら新旧のトラフィック配分を変更する。定期更新では、コアは 5%、補助は 25% から開始する。ワーカーは台数の比で分ける | B-4、C-2、[ADR-0052](adr/0052-decouple-canary-wait-from-ci.md) |
| D | 配信オーケストレーターが CI の外で新旧の指標を比較し、進行するか巻き戻すかを判定する | C-3、[ADR-0052](adr/0052-decouple-canary-wait-from-ci.md) |
| E | 照合が 5 分ごとに台帳と悪用情報を突き合わせ、緊急時は停止・再開の制御が稼働中の版を停止する。自動で停止するのは補助だけで、コアの停止には人の承認が要る。新版が準備できたら、テスト用の経路（ワーカーはテスト用のキュー）、本番用の経路（ワーカーは本番用のキュー）の順に接続する | B-10、D-6、D-8 |
| F | エッジの制御が、L1 と、事前に承認した L3-a、L3-b の設定に WAF を切り替え、元に戻す | D-6、I-10、[ADR-0059](adr/0059-edge-controller-for-l1-l3.md) |

推奨事項の番号は [アーキテクチャ](../README.md)、不変条件（I）の番号は [不変条件を強制する場所](delivery.md#不変条件を強制する場所) にある。

## 役割と製品

[5 つのレイヤー](../README.md#5-つのレイヤー) の順に並べた。オペレーションは人の判断と取り決めが中心で、対応する製品はない。通知と呼び出しに使う製品は選定していない。停止・再開の制御と、アプリの表の製品も、選定前の候補である。

### 管理基盤

| 役割 | Azure | AWS | Google Cloud |
|---|---|---|---|
| 台帳 | 自作（置き場は Cosmos DB が候補） | 自作（置き場は DynamoDB が候補） | 自作（置き場は Firestore が候補） |
| 照合 | 自作。Container Apps のジョブを定期実行する [A19] | 自作。ECS（Fargate）のタスクを EventBridge Scheduler で定期実行する [W13] | 自作。Cloud Run のジョブを Cloud Scheduler で定期実行する [G14] |
| 台帳タグ（I-07） | リソースのタグ | リソースのタグ | リソースのラベル（下の注を参照） |
| 観測 | Azure Monitor、Application Insights | CloudWatch | Cloud Monitoring |

Google Cloud のラベルはキーと値がいずれも 63 文字以内で、使用できる文字は英小文字・数字・`-`・`_`（および国際文字）に限られる。ポリシーの条件にも直接は使用できない [G15]。そのため I-07 は、3 つのクラウドで共通の識別子（英小文字・数字・`-`・`_`）にそろえる（[設計要件](admission-criteria.md#台帳タグ)）。Google Cloud でクラウド側のポリシーによる拒否まで行う場合は、Resource Manager のタグを併用するか IaC の検査で強制する。

マネージドなスキャンの候補は [台帳と CNAPP、CSPM](#台帳と-cnappcspm) にある。

### デプロイ基盤

| 役割 | Azure | AWS | Google Cloud |
|---|---|---|---|
| パイプライン | GitHub Actions | GitHub Actions | GitHub Actions |
| IaC（[ADR-0006](adr/0006-iac-native-or-terraform.md)） | Bicep か Terraform | CloudFormation、CDK、Terraform のどれか | Infrastructure Manager か Terraform |
| コンテナレジストリ | Container Registry | ECR | Artifact Registry |
| 配信オーケストレーター | Azure Logic Apps（Standard 等）[A32] | AWS Step Functions [W27] | Cloud Workflows [G31] |
| 配信制御 | リビジョンの配分を自作の制御で変更する | ECS の canary か linear、または独自の制御 | Cloud Deploy の canary、またはリビジョンの配分 |
| 判定 | 自作 | 自作、または CloudWatch アラーム | 自作、または Cloud Deploy の分析 |
| 停止・再開の制御 | Container Apps のジョブ | ECS（Fargate）のタスク | Cloud Run（サービスかジョブかは未決） |

### 実行基盤

認証から下の行は、選定前の候補である。構成図には候補が複数ある欄の先頭を描いた（AWS の DB のみ Aurora を描いた）。各製品の切り替えは、まだ実測していない。

| 役割 | Azure | AWS | Google Cloud |
|---|---|---|---|
| エッジ（WAF、経路の振り分け） | Front Door Premium、WAF ポリシー | CloudFront、AWS WAF | 外部アプリケーションロードバランサ、Cloud CDN、Cloud Armor |
| コンテナ実行環境 | Container Apps | ECS（Fargate） | Cloud Run |
| 外部通信の制御 | Azure Firewall | Network Firewall、NAT ゲートウェイ | Secure Web Proxy、Cloud NGFW |
| 認証 | Microsoft Entra External ID | Cognito | Identity Platform |
| シークレットの保管 | Key Vault | Secrets Manager | Secret Manager |
| 書き込み用の DB | Azure Database for PostgreSQL | RDS か Aurora | Cloud SQL |
| キュー | Service Bus（Premium） | SQS | Pub/Sub か Cloud Tasks |
| 読み取りモデル | Cosmos DB（前段キャッシュは任意） | DynamoDB（前段キャッシュは任意） | Firestore（前段キャッシュは任意） |
| イベント配信（アウトボックス連携） | Service Bus のトピック・サブスクリプション | SNS から SQS へのファンアウト | Pub/Sub のトピック・サブスクリプション |
| 稼働状態 | 画面を持つ場合はページの骨組みと同じ Storage に置くファイル | 画面を持つ場合は同じ S3 に置くファイル | 画面を持つ場合は同じ Cloud Storage に置くファイル |

Azure Database for PostgreSQL は、OS と DB エンジンの更新をサービス側で実施する。高可用性の構成では、待機側を先に更新してから切り替える。短い接続断が発生するため、再接続する実装が必要になる。実施時間帯は指定できる [A8]。Amazon Aurora の自動フェイルオーバーは通常 60 秒未満（多くの場合 30 秒未満）で復旧する [W20]。Cloud SQL for PostgreSQL のメンテナンス停止時間は Enterprise で 30 秒未満（計画操作は数分）である。Enterprise Plus では、計画操作も含めて 1 秒未満になる [G23]。Service Bus をプライベートエンドポイントで使うには、Premium が必要になる [A10]。

### アプリ

自社のコンテナは、すべて実行基盤のコンテナ実行環境で動かす。書き込みの反映と静的書き出しに使う役割は次のとおりである。

| 役割 | Azure | AWS | Google Cloud |
|---|---|---|---|
| アウトボックスリレー・投影ワーカー | Container Apps（内部のみ） | ECS（Fargate、内部のみ） | Cloud Run（サービスかワーカープールかは未確認、内部のみ） |
| 再構築ジョブ・静的書き出しジョブ | Container Apps のジョブ | ECS（Fargate）のタスク | Cloud Run のジョブ |

## 差異

### トラフィック配分の変更方法

| クラウド | 5% → 25% → 50% → 100% | 自動巻き戻し |
|---|---|---|
| Azure | 可能。リビジョンごとに百分率で指定する [A1] | 自作する |
| AWS | 標準では不可。canary は 2 段階 [W1]、linear は等間隔 [W2] | CloudWatch アラームで戻せる [W2] |
| Google Cloud | 可能。段階を百分率で指定する [G1] | Cloud Deploy の自動化で戻せる [G2] |

### ワーカーの新旧の分け方

ワーカーはキューからメッセージを取り出して動作し、HTTP リクエストを受けない。新旧を並行稼働させる方法がクラウドごとに異なる。

| クラウド | 分割方法 |
|---|---|
| Azure | 標準の配分は受信する HTTP リクエストだけに適用される [A1]。新旧のリビジョンを同時に稼働させ、それぞれの台数で比率を作る案になる。台数はキューの長さでも変動するため、比率を保てるかは未確認 |
| AWS | ECS の canary はロードバランサー、Service Connect、VPC Lattice のいずれかを使うサービスが対象である [W1]。ワーカーには使えないため、新旧を別のサービスとして稼働させる案になる。未確認 |
| Google Cloud | Cloud Run のワーカープールは、台数を新旧のリビジョンに割り振れる [G7] |

### サンドボックスの外部通信の遮断方法

| クラウド | 遮断方法 |
|---|---|
| Azure | 規則はサブネットごとに適用されるため、Container Apps の環境を分ける。基盤が使う宛先（Microsoft Artifact Registry など）は許可する必要があり、完全には閉じられない [A9] |
| AWS | サービスごとにサブネットとセキュリティグループを分ける。イメージの取得とログの送信には VPC エンドポイントが必要になる [W7] |
| Google Cloud | すべての通信を VPC に通し、ファイアウォールの規則で拒否する [G8]。イメージ取得への影響は未確認 |

### 停止と再開の手段

エッジの設定は変更せず、コンテナ実行環境側で停止する（[ADR-0033](adr/0033-close-by-stopping.md)、[コンポーネントの停止と再開](stop-and-resume.md)）。

| 項目 | Azure | AWS | Google Cloud |
|---|---|---|---|
| エッジ設定の反映時間 | Front Door の設定と WAF の変更は最長 15 分ほど。続けて変更するとさらに延びる [A14]。WAF の規則はほとんどが 20 分未満 [A15] | WAF の変更は数秒から数分 [W11] | WAF の規則変更は通常数分 [G12] |
| 稼働中の版の停止 | リビジョンを無効にすると、稼働中のインスタンスがすべて停止する [A16] | サービスのタスク数を 0 にし、ALB の規則を固定応答に切り替える [W12]。停止までの時間は未確認 | 台数を 0 にすると、サービスの URL へのリクエストは失敗を返す [G13] |
| テスト用の経路 | リビジョンのラベルごとに別の URL がある [A17]。Front Door にその URL へ向けた経路を作成しておく案。組み合わせは未確認 | ALB にテスト用の経路と新版用のターゲットグループを作成しておく案。未確認 | タグ付きのリビジョンは台数を 0 にしても影響を受けず、タグの URL で呼び出せる [G13]。既定の `run.app` の URL 無効化 [G3] やサービス単位の手動スケーリング 0 台 [G13] と干渉するおそれがある。サーバーレス NEG との組み合わせは未確認である |
| ワーカーのテスト用キューへのつなぎ替え | 未確認 | 未確認 | 未確認 |
| 滞留メッセージのうち、指定した時刻より前に投入されたものの退避 | 未確認 | 未確認 | 未確認 |
| 送信元の制限 | WAF の規則で指定の IP アドレス以外を拒否できる [A18] | ALB の規則条件に送信元 IP アドレスを指定できる [W12]。CloudFront の後ろではエッジの WAF で制限する必要がある | 未確認 |

Azure で停止したリビジョンに配分を残したままにした場合のリクエストの応答は未確認である。検証の最初に確認する。

### 台帳と CNAPP、CSPM

イメージの部品と脆弱性は、マネージドなスキャンで把握する。即座に参照する台帳は自前で持つ（[ADR-0032](adr/0032-ledger-and-posture-tools.md)、[ADR-0060](adr/0060-managed-scan-and-supported-stack.md)）。スキャンに使うのは Cloud-Native Application Protection Platform（CNAPP）や Cloud Security Posture Management（CSPM）である。Azure では Defender for Cloud を使う。実際の見え方は未確認である。ほかのクラウドの製品は選定していない。候補には脆弱性管理を中心とする製品も含む。

| 項目 | Azure | AWS | Google Cloud |
|---|---|---|---|
| 候補 | Defender for Cloud（Defender CSPM） | Amazon Inspector | Security Command Center、Artifact Analysis |
| サーバーレスコンテナへの対応 | Container Apps の資産、設定、イメージの脆弱性、攻撃パスを確認できる。稼働中のランタイム脅威検知は含まない [A12] | イメージを ECS で稼働中のタスクと結びつける。Fargate も対象 [W8] | Cloud Run のサービスとワーカープールの脆弱性を確認できる [G9] |
| 照合の間隔 | イメージは 1 日 1 回再スキャンする。新しいイメージは通常数時間以内 [A13] | 新しい脆弱性がイメージに関係すると再スキャンする。稼働中の情報の更新は少なくとも 1 日 1 回 [W8] [W9] | 上位プランで約 12 時間ごと。新しい脆弱性の反映に最大 24 時間 [G10] |
| スキャンが対応する OS | Alpine 3.12〜3.22、Debian 7〜12（これに基づく distroless を含む）、Ubuntu 12.04〜24.04、Azure Linux 1〜3、Red Hat Enterprise Linux 6〜9、Chainguard と Wolfi など [A38] | 未確認 | 未確認 |
| スキャンが対応する言語 | Python、Node.js、PHP、Ruby、Rust、.NET、Java、Go [A38] | 未確認 | 未確認 |
| SBOM | イメージに含まれるソフトウェアを画面で検索できる [A39]。コマンドラインの道具で、イメージから CycloneDX か SPDX の SBOM を作れる [A40] | CycloneDX か SPDX で出力できる [W10] | SPDX で生成し、保管できる [G11] |

- Defender CSPM は AWS の ECS（Fargate）も同じ画面で管理できる。Cloud Run は対象に含まれない [A12]。
- Defender for Cloud は、`scratch` を元にしたイメージと、複数のアーキテクチャをまとめた一覧（マニフェスト リスト）に対応しない [A38]。イメージは 1 つのアーキテクチャで登録する。
- Defender for Cloud の 1 日ごとの再スキャンは、30 日以内に登録か取得をしたイメージが対象になる [A13]。
- Defender for Cloud には、リポジトリを調べて SBOM を作る機能もある [A41]。プレビュー中で、既定のブランチだけを 1 日 1 回調べる。日本のリージョンは対象になく、SBOM は取り出せない [A42]。稼働中の版とベースイメージの部品を調べられないため、使わない。
- Defender CSPM は、対象のリソースごとに課金される。Container Apps は 2026-07-01 から課金の対象になった [A43]。単価は 1 時間 0.007 ドルである [A37]。
- サードパーティ製品は調査していない。

### 脆弱性と悪用の情報源

どのクラウドでも同じ情報源を使う（[ADR-0035](adr/0035-matching-sources-and-triggers.md)）。使い方は [台帳と照合](ledger.md#情報源) にある。

| 種類 | 候補 | 更新頻度・遅延 | 確認内容 |
|---|---|---|---|
| 公的な悪用の一覧 | CISA の Known Exploited Vulnerabilities（KEV） | 通常は平日の米国東部業務時間 [T1] | JSON を CISA のサイトと GitHub で配布している [T1]。GitHub 側は 1 時間ごとに取得する仕組みのため反映が遅れる（下の表）。取り込みは CISA のサイトから行う |
| 公的機関による悪用の評価 | CISA が CVE の記録に付ける Stakeholder-Specific Vulnerability Categorization（SSVC）の `Exploitation` [T17] | 公開から「攻撃コードあり」の評価までの中央値は、重大な CVE 全体で 21 時間、よく使われる部品で 46 時間（下の調べた結果）。評価から取り込めるまでの遅れは未確認 | 値は `none`、`poc`、`active` の 3 つ。`poc` は、Metasploit や ExploitDB などに公開された攻撃コードがあるか、悪用の方法がよく知られていることを示す [T18]。使っている定義の版によっては、公開されていない根拠による場合も含む [T18] |
| 攻撃コードへのリンク | CVE の記録の `exploit` の印 [T19] | 未確認 | 攻撃の手順の詳しい説明か、正当な PoC のコードへのリンクに付く [T19]。評価が `none` のものにも付いているため、自動実行のトリガーにはせず、人への通知に使う |
| 民間の悪用の一覧 | VulnCheck KEV | 未確認 | KEV の全件を含み、約 80% 多い。両方に掲載された項目では、KEV より平均 28 日、中央値で 3 日早い [T2]。いずれも提供元の説明である |
| 脆弱性情報 | OSV | 情報源からの遅延を 99.5% の時間で 15 分以内に収める目標 [T3] | 言語ごとの情報と、Debian、Ubuntu、Alpine、Red Hat などの配布元の情報を集約している。差分だけを一覧から取り込める [T4] |
| 番号ごとの公式の記録 | CVE の記録（cvelistV5）[T8] | 未確認 | 2026 年に KEV に掲載された項目のうち、記録を取得できた 385 件すべてに CVSS の点数があった |
| 攻撃の自動化と影響の評価 | CISA の SSVC の `Automatable` と `Technical Impact` [T17] | `Exploitation` と同じ記録に付く | `yes` かつ `total` のものを、[至急](planned-updates.md#至急とみなすもの) の判定に使う |
| 悪意のある版の一覧 | OpenSSF の Malicious Packages [T27] | 未確認 | OSV にも `MAL-` で始まる番号で載る。2026-12-31 の時点で、npm は 226,543 件、PyPI は 12,354 件あった |

次の情報源は採用しない。

| 情報源 | 採用しない理由 |
|---|---|
| NVD | 点数や製品の情報源として使わない。2026-04-15 から、点数や製品の情報を付与する対象を KEV 掲載項目などに絞った [T5] |
| Dependency-Track | 情報の取り込みが 1 日 1 回である [T6]。台帳の中身を画面で確認する用途には使える |
| Trivy の脆弱性データベース | 6 時間ごとに生成される [T7]。ビルド時の検査には使える |

#### 審査された勧告の掲載元

[取り込む条件](planned-updates.md#取り込む条件) の「公開者とは別の人が審査した勧告」に当たるかを、掲載元の説明で確かめた（2026-12-31）。

| 掲載元 | 対象 | 使い方 | 確認内容 |
|---|---|---|---|
| GitHub Advisory Database の GitHub-reviewed | npm、PyPI、Maven、NuGet、Go、RubyGems など | 取り込む条件にする | GitHub の担当チームが、妥当性、説明、部品の情報を審査する [T20] [T21]。部品の開発者が自分のリポジトリで公開した勧告も、審査を経てから載る。審査は最長 72 時間かかる [T22] |
| Go Vulnerability Database の `REVIEWED` | Go | 取り込む条件にする | 記録ごとに審査の状態が付く。`UNREVIEWED` と `NEEDS_REVIEW` は使わない [T23] |
| RustSec Advisory Database | Rust | 取り込む条件にする | 提案を審査したあとに、番号を付けて載せる [T24] |
| PyPA Advisory Database | PyPI | 人への通知だけに使う | 多くは、NVD などの情報を道具で変換したもので、人の確認は一部にとどまる [T25] |
| GitHub Advisory Database の Unreviewed | 上と同じ | 人への通知だけに使う | NVD の情報を自動で載せたものである [T20] |
| CVE や NVD への登録だけ | すべて | 人への通知だけに使う | 番号が付いたことは、修正版の情報が審査されたことを示さない |

取得には OSV を使う。OSV が GitHub から取り込むのは、審査済みの勧告だけである [T26]。ただし OSV には、PyPA などほかの掲載元の記録も入っているので、番号の種類で掲載元を見分ける。

#### 審査された勧告が出るまでの時間を調べた結果

2026 年に公開され、GitHub の審査を経た勧告を、2026-12-31 に OSV から取得して調べた。修正版の公開の時刻は、PyPI と npm の記録から取った。

| 項目 | PyPI | npm |
|---|---|---|
| 修正版の公開から審査まで（それぞれ約 300 件を抜き出した） | 中央値 390 時間。92% が 24 時間以上 | 中央値 294 時間。91% が 24 時間以上 |
| 勧告の公開から審査まで（PyPI 2,767 件、npm 3,845 件） | 中央値 0 時間。82% が 1 時間以内 | 中央値 0 時間。95% が 1 時間以内 |

多くの修正版では、審査された勧告が出たときに、公開から 24 時間がもう過ぎている。24 時間以内の待つ時間が働くのは、修正版と勧告がほぼ同時に出たときに限られる。

この結果には、次の限界がある。

- 古い脆弱性の勧告を、あとからまとめて載せたものが混ざる。中央値は、新しい脆弱性だけの場合より長く出ている可能性がある。
- 審査の時刻は、最後に審査した時刻の可能性がある。

#### 悪用の一覧を調べた結果

KEV に 2026 年に掲載された 386 件を 2026-12-29 に調査した。公開日は CVE の記録から取得した。「台帳に載りうる部品」は、Debian、Ubuntu、Alpine の脆弱性情報があるか、CVE の記録が GitHub の勧告を参照しているものとした。傾向を把握するための分類であり、厳密な分類ではない。

| 項目 | 結果 |
|---|---|
| 台帳に載りうる部品 | 81 件（21%）。残りはネットワーク機器や Windows などの製品が多い |
| 公開から一覧への掲載まで（81 件） | 中央値 15 日。1 日以内は 16%、7 日以内は 40% |
| 公開から一覧への掲載まで（81 件のうち 2026 年公開の 51 件） | 中央値 5 日。1 日以内は 25%、7 日以内は 63%。年末に近い時期に公開されたものは、調査日までの日数が短く、長い値になりえないため、中央値は短めに出る |
| 公開から一覧への掲載まで（記録のある 385 件） | 中央値 10 日。1 日以内は 30% |
| CVSS 7.0 以上かつ攻撃元区分がネットワーク（81 件のうち） | 61 件。残りの 20 件のうち 9 件は OS カーネル |
| 1 日に追加された件数 | 最多で 22 件。追加があったのは 155 日 |
| 一覧が生成された時間帯 | 227 回のうち 97% が日本時間の 22 時から 8 時 |
| 一覧の生成から GitHub への反映まで | 227 回の中央値は 74 分。最長は約 14 時間 |
| 追加の間隔（2025 年以降） | 最長 12 日 |

#### 攻撃コードの公開を調べた結果

2026 年に公開された CVE のうち、CISA の評価を配布しているリポジトリ [T17] にある 110,320 件を、2026-12-31 に調査した。「重大」は、CVSS 7.0 以上で攻撃元区分がネットワークのものとした。「よく使われる部品」は、OpenSSL、curl、Node.js、Spring、Django など約 60 種を製品名で選んだもので、厳密な分類ではない。

| 項目 | すべての CVE | よく使われる部品 |
|---|---|---|
| 重大なもの | 39,284 件 | 770 件 |
| そのうち、評価が「悪用中」（`active`） | 186 件 | 5 件 |
| そのうち、評価が「攻撃コードあり」（`poc`） | 7,497 件 | 169 件 |
| 公開から「攻撃コードあり」の評価まで | 中央値 21 時間。24 時間以内は 56% | 中央値 46 時間。3 時間以内は 23% |

よく使われる部品で緊急の候補になるものは、「悪用中」だけなら 5 件、「攻撃コードあり」も含めると 174 件である。実際に緊急になるのは、このうち台帳にある部品で、影響する版を使っているものに限られる。

多くは評価が付くまでに時間がかかる。修正版の適用が評価より先に終わるかは、審査された勧告が出る時期と、ワークロードごとの待つ時間による。

評価の記録には、ほとんどの場合、最後の値だけが残る。そのため、「なし」から「攻撃コードあり」に変わった件数は調べられなかった。

### WAF 迂回の防止方法

| クラウド | 防止方法 |
|---|---|
| Azure | Container Apps 環境の公開アクセスを無効にし、Front Door から Private Link で接続する [A2]。Premium が必要であり [A3]、接続の承認を 1 回行う。承認はコマンドで実行できる [A2] |
| AWS | ロードバランサーをプライベートサブネットに配置し、CloudFront の VPC オリジンで接続する [W3] |
| Google Cloud | Ingress を「内部と Cloud Load Balancing」に絞り、既定の `run.app` の URL を無効にする [G3] |

Azure のページの骨組みも、Front Door から Private Link で Storage に接続する [A11]。

### 版ごとの指標

| クラウド | リクエスト数とエラー率 | p95 遅延 |
|---|---|---|
| Azure | 標準の指標で取得できる [A4] | 標準の指標では取得できない。平均値のみでリビジョン別に分けられない [A4]。トレースから算出する |
| AWS | 未確認 | 未確認 |
| Google Cloud | 未確認 | 未確認 |

### クラウド事業者のパッチ適用範囲

どのクラウドでも、コンテナイメージの中身は利用者がパッチを適用する。

| クラウド | 事業者の更新範囲と扱い |
|---|---|
| AWS | Fargate の基盤は AWS が更新し、古い版で稼働するタスクは置き換えられる [W4] |
| Google Cloud | Cloud Run にはベースイメージの更新を Google に任せる機能がある [G4]。再ビルドも再デプロイも行わずに切り替わるためカナリアを通らない。この設計では使わない |
| Azure | Container Apps の基盤が更新されるときのアプリケーションへの影響は未確認 |

### イメージの指定

どのクラウドでも、この設計では最初からダイジェストでイメージを指定する（不変条件 I-06）。

| クラウド | プラットフォームの挙動と確認事項 |
|---|---|
| AWS | ECS はタグで指定してもデプロイごとにダイジェストへ固定する [W5] |
| Google Cloud | Cloud Run はタグをデプロイ時にダイジェストへ固定する [G5] |
| Azure | Container Apps がダイジェスト指定を受け付けるかは未確認 |

### 更新の検知

Azure Container Registry のタスクは、公開ベースイメージの更新を検知して自動で再ビルドできる。対象は Docker Hub または Microsoft Container Registry にあるイメージで、検知間隔は 10〜60 分である。同じレジストリにあるベースイメージが更新された場合は、タスクが即座に動作する [A5]。

ただし、タスクがビルドするのは指定したブランチの内容である。稼働中のコミットから再ビルドする不変条件（I-01）に合わないため、再ビルドには使わない。

### コンテナレジストリのアクセス制限範囲

匿名取得と管理者アカウント・長期キーは常に禁止し、短命な OIDC 認証・署名検証・ダイジェスト固定（I-06）を必須とする（[ADR-0049](adr/0049-container-registry-access-and-private-runners.md)）。既定の標準プロファイルでは、クラウドホスト型の標準ランナーから登録できるようにし、自前管理のランナー仮想マシンを持たない（A-1）。公開ネットワークアクセスを閉じる閉域プロファイルでは、マネージドな閉域接続型ランナーまたはクラウド内マネージドビルドを使う。前者の例は、GitHub Team と Enterprise Cloud の larger runners を、Azure の仮想ネットワーク（VNet）に接続する構成である。標準ランナーはこの接続に対応せず、静的 IP も持たない [T13]。

### 画面側の配信とヘッダー

[画面側のコード](frontend.md)（[ADR-0040](adr/0040-frontend-single-release-lazy-chunks.md)〜[ADR-0043](adr/0043-frontend-minimal-deps-and-browser-egress-control.md)）を実装する際の、クラウド別の仕様と注意点をまとめる。

| 項目 | Azure | AWS | Google Cloud |
|---|---|---|---|
| 非公開ストレージへの接続 | Storage の静的ウェブサイトは `$web` コンテナーを使う。Blob のプライベートエンドポイントを有効にする場合は、`$web` 専用のプライベートエンドポイントも必要になる [A11] [A20] | CloudFront の Origin Access Control（OAC）は通常の S3 バケットオリジンが対象で、静的ウェブサイトエンドポイント設定のバケットには使えない [W14] | Cloud CDN の Private Bucket Access（2026-07-03 一般提供）により、Identity and Access Management（IAM）権限で非公開 Cloud Storage バケットからの配信を Cloud CDN および Cloud Load Balancing のみに限定できる（Hash-based Message Authentication Code（HMAC）キー不要） [G16] |
| キャッシュの挙動とパージの注意 | オリジンの `Cache-Control` を尊重するが、未設定時は既定で 1〜3 日のランダムな期間キャッシュされる。Entity Tag（`ETag`）はサポートせず `Last-Modified` で検証する [A21]。パージの全拠点反映には最大 10 分かかることがある [A22] | 期限切れ前に除くには無効化またはファイル名バージョニングを使う（公式ガイドはバージョニングを推奨）[W15]。`Cache-Control` 未設定時の既定 Time to Live（TTL）と無効化の伝播時間の上限は未確認 | `Cache-Control` 未設定時の公開オブジェクト（Customer-Managed Encryption Keys（CMEK）・VPC Service Controls なし）は既定で `public, max-age=3600` になる [G17]。Private Bucket Access 有効時は非公開コンテンツのキャッシュに `FORCE_CACHE_ALL` が必要になり、オリジンの `Cache-Control` と `Expires` を上書きする [G18]。長期キャッシュ経路と短期キャッシュ経路を分ける構成は未確認である。無効化は 1 プロジェクトあたり毎分 500 リクエストまで、各約 10 秒で反映されるが例外時向けであり、通常は期限設定や別 URL が推奨される [G19] |
| セキュリティヘッダーの付与 | Storage の静的ウェブサイト機能単体では応答ヘッダーを設定できない [A20]。Front Door Standard/Premium のルールセットで Content Security Policy（CSP）などの応答ヘッダーを変更・付与できる [A23]。`Reporting-Endpoints` が制限対象に当たらないかは未確認である | CloudFront の Response Headers Policy で CSP などのセキュリティヘッダーを追加できる [W16]。`Reporting-Endpoints` 付与の可否は未確認である | 外部アプリケーションロードバランサのバックエンドバケットにカスタム応答ヘッダーを設定する（ロードバランサ経由時のみ付与）[G20] |
| テスト用の経路（プレビューパス）の制限 | 未確認 | 未確認 | 未確認 |

ブラウザー側の標準機能として、CSP の `report-to` ディレクティブと `Reporting-Endpoints` ヘッダーは 2026 年 3 月時点で各ブラウザーの最新版で利用できる。`report-to` ディレクティブは、`<meta>` 要素では機能しない [T9]。また Trusted Types API は 2026 年 2 月時点で各ブラウザーの最新版で利用できる [T10]。

### データと読み取りモデルの実装

[データと読み取りモデル](data-and-read-models.md)（[ADR-0044](adr/0044-read-model-isolation-and-synthetic-partition.md)〜[ADR-0047](adr/0047-isolated-static-export-job.md)）を実装する際の、クラウド別の仕様と注意点をまとめる。

| 項目 | Azure | AWS | Google Cloud |
|---|---|---|---|
| コンポーネント別の権限分離 | Cosmos DB for NoSQL のネイティブデータプレーン Role-Based Access Control（RBAC）を使い、`.../colls/<container-name>` スコープでコンテナ単位に割り当てる（`notDataActions` は非対応）[A24] | DynamoDB の IAM アイデンティティベースポリシーで、特定のテーブルとそのインデックス単位に参照専用または作成・読み取り・更新・削除の権限を限定する [W17] | Firestore Native は 1 プロジェクトあたり最大 100 個の名前付き DB を作成でき（削除した DB ID の再利用には 5 分待機）、IAM Conditions で DB 単位に制限する（Google Cloud コンソール上では評価されないため注意が必要）[G21] |
| 条件付き更新と TTL 削除の遅延 | `_etag` と `if-match` ヘッダーによる楽観的同時実行制御を使う（古い `_etag` は HTTP 412 で拒否される）[A29]。TTL 期限切れ項目はクエリ応答から直ちに除外される一方、物理削除はバックグラウンドで非同期に行われる（プロビジョニング済みでは余剰 Request Unit（RU）、サーバーレスでは削除と同量の RU を消費）[A25] | `ConditionExpression` で条件付きに書き込む [W18]。TTL は通常 2 日以内にベストエフォートで削除され、削除前の期限切れ項目も読み取り・クエリ・スキャンに現れる（TTL 設定変更の反映に最大 1 時間）[W19] | トランザクション（`get()` 後の更新・競合時自動再試行）を使う [G27]。TTL による期限切れデータの非同期削除は通常 24 時間以内に行われ、削除完了まではクエリや参照結果に現れる [G22] |
| イベント配信とデッドレター | Service Bus のキューおよびトピックサブスクリプションごとにセカンダリの Dead-Letter Queue（DLQ）が備わる [A26] | SNS トピックから複数の SQS キューへファンアウトし、DLQ を組み合わせる。標準キューは順序保証と重複排除を行わない（順序保証付きトピック・キューも選択可）[W21] | Pub/Sub は既定で「少なくとも 1 回」配信・順序保証なしである [G24]。デッドレタートピックの最大配信試行回数は 5〜100 回（既定 5 回・近似値）[G25] |
| 静的ストレージの 3 プレフィックス分離 | 共有キー認証を無効化し（`allowSharedKeyAccess = false`）、コンテナ単位 RBAC と一般提供済みの Azure Attribute-Based Access Control（ABAC）のパスプレフィックス条件（`blobs:prefix`）で制限する [A27] [A28]。`$web` 直下に `index.html` を置く場合の他プレフィックスとの排他境界は未確認 | IAM アイデンティティベースポリシーで `s3:PutObject` などの許可対象をバケットとプレフィックス単位に限定する [W22] | IAM Conditions の `resource.name.startsWith('projects/_/buckets/BUCKET_NAME/objects/OBJECT_PREFIX')` でオブジェクトプレフィックス単位に制限する [G26] |
| 書き込み用の DB（正本）のメンテナンス瞬断 | PostgreSQL 高可用性構成では待機側先行更新後に切り替え、短い接続断が発生する [A8] | Aurora の自動フェイルオーバーは通常 60 秒未満、多くの場合 30 秒未満で復旧する [W20]。RDS の瞬断時間は未確認 | Cloud SQL for PostgreSQL は Enterprise で 30 秒未満（計画操作は数分）、Enterprise Plus で、計画操作も含めて 1 秒未満である [G23] |

### 通信と権限の実装

[通信と権限](security-and-permissions.md)（[ADR-0048](adr/0048-auth-token-handler-httponly-cookie.md)〜[ADR-0050](adr/0050-component-permission-and-egress-matrix.md)、[ADR-0056](adr/0056-cookie-prefixes-host-session-and-secure-refresh.md)）を実装する際の、クラウド別の仕様と注意点をまとめる。

| 項目 | Azure | AWS | Google Cloud |
|---|---|---|---|
| コンポーネント別の実行 ID | Container Apps のシステム割り当て・ユーザー割り当てマネージド ID を使う。Azure Container Registry（ACR）からのイメージ取得にはユーザー割り当て ID と `ACRPull` ロールが推奨される [A30] | 基盤側操作（ECR 取得・ログ送信・シークレット注入）のタスク実行ロールと、アプリ実行時権限のタスク IAM ロールを分離してタスク定義単位に付与する [W23] [W24] | サービス・ジョブ・ワーカープールごとに専用のユーザー管理サービスアカウントを割り当て、既定の Compute Engine サービスアカウントや静的 JSON キーを使わず、デプロイ主体と実行主体を分離する [G28] |
| コンテナレジストリの閉域化 | `publicNetworkAccess: disabled` を設定すると、レジストリ操作を仮想ネットワーク（VNet）内に制限できる [A31]。GitHub ホスト型閉域ランナーの接続構成は未確認である [T13] | プライベートレジストリは既定で IAM 認証必須（匿名取得不可）[W25]。インターフェース VPC エンドポイント（AWS PrivateLink）で VPC と ECR 間の通信をインターネット非経由にする [W26]。CI から閉域接続する実行環境は未確認である | すべてのリポジトリは既定でプライベート（IAM 認証必須）[G29]。VPC Service Controls のサービス境界内に配置し、`restricted.googleapis.com`（`199.36.153.4/30`）経由で利用する [G30]。CI から境界内へ接続する実行環境は未確認である |

認証トークン受け渡しは、Backend For Frontend（BFF）の考え方に沿う。根拠は Internet Engineering Task Force（IETF）のブラウザーベースアプリ向けドラフト（`draft-ietf-oauth-browser-based-apps-27`、2026-07-06）である。機密 OAuth クライアントがアクセストークンとリフレッシュトークンを管理し、Cookie ベースのセッションで JavaScript への露出を防ぐ [T11]。Cookie 接頭辞は、IETF のドラフト（`draft-ietf-httpbis-rfc6265bis-22`、2025-12-01）と Mozilla Developer Network の `Set-Cookie` 仕様に規定される（2026-12-30 確認）[T14] [T15]。`__Host-` は `Secure` 属性・`Domain` 属性なし・`Path=/` が必須であり、`__Secure-` は `Secure` 属性が必須で `Path` を絞れる。

### デプロイ基盤と縮退の実装

[デプロイ基盤](layers/deployment.md)・[オペレーション](layers/operations.md)（[ADR-0051](adr/0051-separate-build-and-deploy-identities.md)〜[ADR-0054](adr/0054-degradation-policy-and-l1-l3-triggers.md)）を実装する際の、クラウド別の仕様と注意点をまとめる。

| 項目 | Azure | AWS | Google Cloud |
|---|---|---|---|
| カナリア待機のオーケストレーター | Azure Logic Apps の `Delay` / `Delay Until` 組み込みアクションと `Recurrence` / `Sliding Window` トリガーを使う（Standard プランは 1 リソースに複数ワークフローを配置可）[A32]。カナリア制御での実測は未実施 | AWS Step Functions の `Wait` ステートで CI ランナーを消費せずに待機する [W27] | Cloud Workflows は `sys.sleep` による最長 1 年の待機およびコールバックに対応する [G31] |
| L1 レート制限（WAF） | Front Door WAF のカスタム規則はソケット IP 単位で 1 分または 5 分の固定窓を用い、エッジ拠点ごとに評価する。国・自律システム番号（ASN）・TLS フィンガープリント（JA4）によるグルーピングは Premium でプレビューである [A33] | レートベースルールは IP アドレスやヘッダー等の集約キー単位で制限する [W28]。直近重視の概算で厳密一致ではなく、評価窓と伝播遅延で発動まで最大数分かかり得る。運用中のルールを変更すると、カウントが初期化され、そのルールのレート制限が最大 1 分間中断することがある [W29] | Cloud Armor は `throttle`（上限維持）と `rate_based_ban`（一時遮断）の 2 方式を持つ [G32]。しきい値はバックエンド配置リージョンごとに独立して適用される概算値であり [G32]、スロットル設定ではクライアント IP や複数キー単位で超過時に HTTP 429 を返す [G33] |
| L1 の切り替え権限（エッジの制御） | WAF ポリシーは、規則、モード、有効と無効を同じリソースに持つ。無効にすると検査を通らずに転送される [A34]。独自規則は、設定を残したまま個別に無効にできる [A35]。ロールは個々のリソースを範囲にして割り当てられる [A36]。切り替えの方式（ポリシーの更新か、関連付けの変更か）は決めていない | `wafv2:UpdateWebACL` は、対象の Web ACL の ARN に絞れる [W30]。規則の変更も同じ操作に含まれる | `compute.securityPolicies.update` は、ポリシーの更新と、規則の追加・変更・削除をまとめて許す [G34]。1 つのポリシーに絞れるかは未確認 |
| エッジの制御の実行場所 | Container Apps のジョブ（案） | ECS（Fargate）のタスク（案） | Cloud Run（案） |

GitHub Actions の OIDC 認証では、2026-07-15 以降に作成またはオプトインしたリポジトリで、所有者 ID とリポジトリ ID を含む不変な `sub` クレームを使用する。あわせて `environment` クレームでクラウド側の信頼ポリシーをジョブ環境単位に制限できる [T12]。

## サポートの終了と廃止の調べ方

考え方は [カバーしない運用と考慮点](uncovered-operations.md) にある。Azure は 2026-12-30 に確認した。AWS と Google Cloud は未確認である。

| 対象 | Azure での調べ方と期限の例 |
|---|---|
| サービスと機能の廃止 | Service Health の通知を受け、Azure Advisor の一覧で影響するリソースを調べる [A44]。一覧にリソースまで表示されるのは、廃止される予定のサービスの一部だけである [A45] |
| PostgreSQL の系列 | 標準のサポートは、14 が 2027-01-31、16 が 2028-11-09、17 が 2029-11-08、18 が 2030-11-14 に終わる [A46]。終わったあとは延長サポートに自動で移り、料金がかかる [A47] |
| WAF のマネージド規則 | 新しい順に 3 つの版をサポートする。それより 1 つ古い版は、新しい版が出てから 12 か月の間、重大なセキュリティの更新だけを受ける [A48] |
| 事業者が発行する TLS 証明書 | 2025 年から 2026 年にかけて、発行元の認証局が変わった。認証局の証明書を固定していると影響を受ける [A49] |
| GitHub Actions の実行環境 | 正式版のイメージは同時に 2 つまでで、新しい OS の版が正式版になると、最も古いものの廃止が始まる [T16] |
| 言語の実行環境とフレームワーク | 言語とフレームワークごとに、提供元が公開しているサポートの期限を確かめる |

## 費用の目安

エッジの固定費はクラウドごとに差がある。料金は変動するため、構築前に各社の料金ページで確認する。構成図に含めたファイアウォール製品とキューにも固定費がかかる。ファイアウォール製品とキューの金額は、Azure 以外では未確認である。

| クラウド | 固定費の目安 |
|---|---|
| Azure | Front Door Premium の基本料金は月 330 ドル。利用時間に応じて課金される [A6]。Container Apps 環境のプライベートエンドポイントにも、1 時間 0.1 ドルの追加料金がかかる [A7][A37]。Azure Firewall は Standard が 1 時間 1.25 ドル、Basic が 0.395 ドル。Service Bus Premium は 1 メッセージング ユニットにつき 1 時間 0.9275 ドル（どちらも東日本）[A37] |
| Google Cloud | Cloud Armor の標準プランは、ポリシー 1 つにつき 1 時間 0.0068 ドル、規則 1 つにつき 0.0014 ドルほど [G6]。ロードバランサーの料金は未確認 |
| AWS | AWS WAF は、ウェブ ACL 1 つにつき月 5 ドル、規則 1 つにつき月 1 ドル。2027-02-01 の利用分から保護するリソース単位の課金に変わる [W6]。CloudFront とロードバランサーの料金は未確認 |

## 出典

Azure

- [A1] https://learn.microsoft.com/azure/container-apps/traffic-splitting
- [A2] https://learn.microsoft.com/azure/container-apps/how-to-integrate-with-azure-front-door
- [A3] https://learn.microsoft.com/azure/frontdoor/private-link
- [A4] https://learn.microsoft.com/azure/container-apps/metrics
- [A5] https://learn.microsoft.com/azure/container-registry/container-registry-tasks-base-images
- [A6] https://azure.microsoft.com/pricing/details/frontdoor/
- [A7] https://learn.microsoft.com/azure/container-apps/private-endpoints-with-dns#billing
- [A8] https://learn.microsoft.com/azure/reliability/reliability-database-postgresql#resilience-to-service-maintenance
- [A9] https://learn.microsoft.com/azure/container-apps/firewall-integration
- [A10] https://learn.microsoft.com/azure/service-bus-messaging/private-link-service
- [A11] https://learn.microsoft.com/azure/frontdoor/how-to-enable-private-link-storage-static-website
- [A12] https://learn.microsoft.com/azure/defender-for-cloud/posture-for-serverless-containers
- [A13] https://learn.microsoft.com/azure/defender-for-cloud/agentless-vulnerability-assessment-azure
- [A14] https://learn.microsoft.com/azure/frontdoor/front-door-faq
- [A15] https://learn.microsoft.com/azure/web-application-firewall/afds/waf-faq
- [A16] https://learn.microsoft.com/azure/container-apps/revisions-manage#revision-deactivate
- [A17] https://learn.microsoft.com/azure/container-apps/revisions#labels
- [A18] https://learn.microsoft.com/azure/web-application-firewall/afds/waf-front-door-configure-ip-restriction
- [A19] https://learn.microsoft.com/azure/container-apps/jobs
- [A20] https://learn.microsoft.com/azure/storage/blobs/storage-blob-static-website （検索結果で確認）
- [A21] https://learn.microsoft.com/azure/frontdoor/front-door-caching （検索結果で確認）
- [A22] https://learn.microsoft.com/azure/frontdoor/cache-purge （検索結果で確認）
- [A23] https://learn.microsoft.com/azure/frontdoor/front-door-rules-engine-actions （検索結果で確認）
- [A24] https://learn.microsoft.com/azure/cosmos-db/how-to-connect-role-based-access-control （検索結果で確認）
- [A25] https://learn.microsoft.com/azure/cosmos-db/time-to-live （検索結果で確認）
- [A26] https://learn.microsoft.com/azure/service-bus-messaging/service-bus-dead-letter-queues （検索結果で確認）
- [A27] https://learn.microsoft.com/azure/storage/common/secure-storage （検索結果で確認）
- [A28] https://learn.microsoft.com/azure/storage/blobs/storage-auth-abac-attributes （検索結果で確認）
- [A29] https://learn.microsoft.com/azure/cosmos-db/database-transactions-optimistic-concurrency （検索結果で確認）
- [A30] https://learn.microsoft.com/azure/container-apps/managed-identity （検索結果で確認）
- [A31] https://learn.microsoft.com/azure/container-registry/data-loss-prevention （検索結果で確認）
- [A32] https://learn.microsoft.com/azure/logic-apps/concepts-schedule-automated-recurring-tasks-workflows （検索結果で確認）
- [A33] https://learn.microsoft.com/azure/web-application-firewall/afds/waf-front-door-rate-limit （検索結果で確認）
- [A34] https://learn.microsoft.com/azure/web-application-firewall/afds/waf-front-door-policy-settings （検索結果で確認、2026-12-30）
- [A35] https://learn.microsoft.com/azure/web-application-firewall/afds/waf-front-door-custom-rules （検索結果で確認、2026-12-30）
- [A36] https://learn.microsoft.com/azure/role-based-access-control/role-assignments-steps （検索結果で確認、2026-12-30）
- [A37] https://prices.azure.com/api/retail/prices （Azure Retail Prices API。`japaneast` の従量課金、2026-12-30 確認）
- [A38] https://learn.microsoft.com/azure/defender-for-cloud/support-matrix-defender-for-containers#registries-and-images-support-for-vulnerability-assessment （2026-12-30 確認）
- [A39] https://learn.microsoft.com/azure/defender-for-cloud/cloud-security-explorer-kubernetes-clusters （2026-12-30 確認）
- [A40] https://learn.microsoft.com/azure/defender-for-cloud/defender-cli-syntax#sbom-scan （2026-12-30 確認）
- [A41] https://learn.microsoft.com/azure/defender-for-cloud/query-software-bill-of-materials （2026-12-30 確認）
- [A42] https://learn.microsoft.com/azure/defender-for-cloud/agentless-code-scanning （2026-12-30 確認）
- [A43] https://learn.microsoft.com/azure/defender-for-cloud/concept-cloud-security-posture-management#azure-billable-resources （2026-12-30 確認）
- [A44] https://learn.microsoft.com/azure/service-health/service-retirement-alerting-guidance （2026-12-30 確認）
- [A45] https://learn.microsoft.com/azure/advisor/advisor-workbook-service-retirement （2026-12-30 確認）
- [A46] https://learn.microsoft.com/azure/postgresql/configure-maintain/concepts-version-policy （2026-12-30 確認）
- [A47] https://learn.microsoft.com/azure/postgresql/configure-maintain/extended-support （2026-12-30 確認）
- [A48] https://learn.microsoft.com/azure/web-application-firewall/ruleset-support-policy （2026-12-30 確認）
- [A49] https://learn.microsoft.com/azure/security/fundamentals/managed-tls-changes （2026-12-30 確認）

AWS

- [W1] https://docs.aws.amazon.com/AmazonECS/latest/developerguide/canary-deployment.html
- [W2] https://aws.amazon.com/blogs/containers/gradual-deployments-in-amazon-ecs-with-linear-and-canary-strategies/
- [W3] https://docs.aws.amazon.com/AmazonCloudFront/latest/DeveloperGuide/private-content-vpc-origins.html
- [W4] https://docs.aws.amazon.com/AmazonECS/latest/developerguide/task-maintenance.html
- [W5] https://aws.amazon.com/blogs/containers/announcing-software-version-consistency-for-amazon-ecs-services/
- [W6] https://aws.amazon.com/waf/pricing/
- [W7] https://aws.amazon.com/premiumsupport/knowledge-center/ecs-fargate-tasks-private-subnet/
- [W8] https://aws.amazon.com/blogs/aws/amazon-inspector-enhances-container-security-by-mapping-amazon-ecr-images-to-running-containers/
- [W9] https://docs.aws.amazon.com/inspector/latest/user/scanning_resources_configure_duration_setting_ecr.html
- [W10] https://aws.amazon.com/blogs/security/export-a-software-bill-of-materials-using-amazon-inspector/
- [W11] https://docs.aws.amazon.com/waf/latest/developerguide/web-acl-editing.html
- [W12] https://docs.aws.amazon.com/elasticloadbalancing/latest/application/add-rule.html
- [W13] https://docs.aws.amazon.com/cli/latest/reference/scheduler/create-schedule.html
- [W14] https://docs.aws.amazon.com/AmazonCloudFront/latest/DeveloperGuide/private-content-restricting-access-to-s3.html （検索結果で確認）
- [W15] https://docs.aws.amazon.com/AmazonCloudFront/latest/DeveloperGuide/Invalidation.html （検索結果で確認）
- [W16] https://docs.aws.amazon.com/AmazonCloudFront/latest/DeveloperGuide/modifying-response-headers.html （検索結果で確認）
- [W17] https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/iam-policy-specific-table-indexes.html （検索結果で確認）
- [W18] https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/example_dynamodb_Scenario_ConditionalOperations_section.html （検索結果で確認）
- [W19] https://docs.aws.amazon.com/amazondynamodb/latest/APIReference/API_UpdateTimeToLive.html （検索結果で確認）
- [W20] https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/Concepts.AuroraHighAvailability.html （検索結果で確認）
- [W21] https://docs.aws.amazon.com/sns/latest/dg/welcome-related.html （検索結果で確認）
- [W22] https://docs.aws.amazon.com/AmazonS3/latest/userguide/example-policies-s3.html （検索結果で確認）
- [W23] https://docs.aws.amazon.com/AmazonECS/latest/developerguide/task-iam-roles.html （検索結果で確認）
- [W24] https://docs.aws.amazon.com/AmazonECS/latest/developerguide/task_execution_IAM_role.html （検索結果で確認）
- [W25] https://docs.aws.amazon.com/AmazonECR/latest/userguide/Registries.html （検索結果で確認）
- [W26] https://docs.aws.amazon.com/AmazonECR/latest/userguide/vpc-endpoints.html （検索結果で確認）
- [W27] https://docs.aws.amazon.com/step-functions/latest/dg/state-wait.html （検索結果で確認）
- [W28] https://docs.aws.amazon.com/waf/latest/developerguide/waf-rule-statement-type-rate-based.html （検索結果で確認）
- [W29] https://docs.aws.amazon.com/waf/latest/developerguide/waf-rule-statement-type-rate-based-caveats.html （検索結果で確認）
- [W30] https://docs.aws.amazon.com/service-authorization/latest/reference/list_wafv2.html （検索結果で確認、2026-12-30）

Google Cloud

- [G1] https://docs.cloud.google.com/deploy/docs/deployment-strategies/canary/cloud-run
- [G2] https://docs.cloud.google.com/deploy/docs/automation
- [G3] https://docs.cloud.google.com/run/docs/securing/ingress
- [G4] https://docs.cloud.google.com/run/docs/configuring/services/automatic-base-image-updates
- [G5] https://docs.cloud.google.com/run/docs/deploying
- [G6] https://cloud.google.com/armor/pricing
- [G7] https://docs.cloud.google.com/run/docs/deploy-worker-pools
- [G8] https://docs.cloud.google.com/run/docs/configuring/vpc-direct-vpc
- [G9] https://docs.cloud.google.com/run/docs/securing/cloud-run-vulnerability-scanning
- [G10] https://docs.cloud.google.com/security-command-center/docs/vulnerability-assessment-google-cloud
- [G11] https://docs.cloud.google.com/artifact-analysis/docs/generate-store-sboms
- [G12] https://docs.cloud.google.com/armor/docs/waf-rules
- [G13] https://docs.cloud.google.com/run/docs/configuring/services/manual-scaling
- [G14] https://docs.cloud.google.com/scheduler/docs/configuring/cron-job-schedules
- [G15] https://docs.cloud.google.com/resource-manager/docs/labels-overview
- [G16] https://docs.cloud.google.com/cdn/docs/configure-private-bucket-access （検索結果で確認）
- [G17] https://docs.cloud.google.com/storage/docs/metadata （検索結果で確認）
- [G18] https://docs.cloud.google.com/cdn/docs/caching （検索結果で確認）
- [G19] https://docs.cloud.google.com/cdn/docs/cache-invalidation-overview （検索結果で確認）
- [G20] https://docs.cloud.google.com/load-balancing/docs/https/custom-headers （検索結果で確認）
- [G21] https://docs.cloud.google.com/firestore/native/docs/manage-databases （検索結果で確認）
- [G22] https://docs.cloud.google.com/firestore/native/docs/ttl （検索結果で確認）
- [G23] https://docs.cloud.google.com/sql/docs/postgres/editions-intro （検索結果で確認）
- [G24] https://docs.cloud.google.com/pubsub/docs/subscription-overview （検索結果で確認）
- [G25] https://docs.cloud.google.com/pubsub/docs/subscription-properties （検索結果で確認）
- [G26] https://docs.cloud.google.com/storage/docs/access-control/iam （検索結果で確認）
- [G27] https://docs.cloud.google.com/firestore/native/docs/manage-data/transactions （検索結果で確認）
- [G28] https://docs.cloud.google.com/run/docs/securing/service-identity （検索結果で確認）
- [G29] https://docs.cloud.google.com/artifact-registry/docs/protect-artifacts （検索結果で確認）
- [G30] https://docs.cloud.google.com/artifact-registry/docs/securing-with-vpc-sc （検索結果で確認）
- [G31] https://docs.cloud.google.com/workflows/docs/migrate-from-step-functions （検索結果で確認）
- [G32] https://docs.cloud.google.com/armor/docs/rate-limiting-overview （検索結果で確認）
- [G33] https://docs.cloud.google.com/armor/docs/configure-rate-limiting （検索結果で確認）
- [G34] https://docs.cloud.google.com/armor/docs/create-security-policies （検索結果で確認、2026-12-30）

そのほか

- [T1] https://github.com/cisagov/kev-data
- [T2] https://docs.vulncheck.com/community/vulncheck-kev/introduction と https://www.vulncheck.com/blog/economic-value-lead-time （検索結果で確認）
- [T3] https://google.github.io/osv.dev/faq/
- [T4] https://google.github.io/osv.dev/data/
- [T5] https://www.nist.gov/news-events/news/2026/04/nist-updates-nvd-operations-address-record-cve-growth （検索結果で確認）
- [T6] https://docs.dependencytrack.org/datasources/osv/
- [T7] https://github.com/aquasecurity/trivy-db
- [T8] https://github.com/CVEProject/cvelistV5
- [T9] https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Content-Security-Policy/report-to （検索結果で確認）
- [T10] https://developer.mozilla.org/en-US/docs/Web/API/Trusted_Types_API （検索結果で確認）
- [T11] https://datatracker.ietf.org/doc/html/draft-ietf-oauth-browser-based-apps （検索結果で確認）
- [T12] https://docs.github.com/actions/reference/openid-connect-reference （検索結果で確認）
- [T13] https://docs.github.com/organizations/managing-organization-settings/about-azure-private-networking-for-github-hosted-runners-in-your-organization （検索結果で確認）
- [T14] https://datatracker.ietf.org/doc/draft-ietf-httpbis-rfc6265bis/ （2026-12-30 確認）
- [T15] https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Set-Cookie （2026-12-30 確認）
- [T16] https://github.com/actions/runner-images#software-and-image-support （2026-12-30 確認）
- [T17] https://github.com/cisagov/vulnrichment （2026-12-31）
- [T18] https://github.com/CERTCC/SSVC/tree/main/data/json/decision_points/ssvc （`exploitation_1_0_0.json` と `exploitation_1_1_0.json`、2026-12-31）
- [T19] https://github.com/CVEProject/cve-schema/blob/main/schema/tags/reference-tags.json （2026-12-31）
- [T20] https://github.com/github/docs/blob/main/content/code-security/concepts/vulnerability-reporting-and-management/github-advisory-database.md （2026-12-31）
- [T21] https://github.com/github/advisory-database （2026-12-31）
- [T22] https://github.com/github/docs/blob/main/content/code-security/concepts/vulnerability-reporting-and-management/repository-security-advisories.md （2026-12-31）
- [T23] https://github.com/golang/vulndb/blob/master/doc/format.md （2026-12-31）
- [T24] https://github.com/rustsec/advisory-db/blob/main/CONTRIBUTING.md （2026-12-31）
- [T25] https://github.com/pypa/advisory-database （2026-12-31）
- [T26] https://github.com/google/osv.dev/blob/master/source.yaml （2026-12-31）
- [T27] https://github.com/ossf/malicious-packages （2026-12-31）

作図の参考にしたもの

- Azure の作図の指針：https://learn.microsoft.com/azure/well-architected/architect-role/design-diagrams
- Container Apps の構成例：https://learn.microsoft.com/azure/architecture/example-scenario/serverless/microservices-with-container-apps
- Fargate を CloudFront の VPC オリジンで公開する例：https://aws.amazon.com/blogs/dotnet/deploy-blazor-server-applications-on-amazon-ecs-with-aws-fargate/
- Cloud Run の作りの全体像：https://docs.cloud.google.com/run/docs/securing/security
