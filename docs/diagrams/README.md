# 構成図

説明文書に載せる図の置き場。文書の図はすべて画像にし、Mermaid は使わない。

| ファイル | 用途 |
|---|---|
| `azure.png`、`aws.png`、`gcp.png` | クラウド別の構成図。[クラウド別の対応表](../cloud-mapping.md) に載せる |
| `layers.png` | 5 つのレイヤーの関係の図。[アーキテクチャ](../../README.md) に載せる |
| `page.png` | ページの縮退の図。[アプリ](../layers/application.md) に載せる |
| `stop-and-resume.png` | 停止と再開の時間の図。[コンポーネントの停止と再開](../stop-and-resume.md) に載せる |
| `operations-overview.png`、`management-overview.png`、`deployment-overview.png`、`runtime-platform.png`、`app-components.png` | レイヤーごとの全体像。順に [オペレーション](../layers/operations.md)、[管理基盤](../layers/management.md)、[デプロイ基盤](../layers/deployment.md)、[実行基盤](../layers/runtime.md)、[アプリ](../layers/application.md) の先頭に載せる |
| `pipeline-identities.png`、`canary-orchestration.png` | [デプロイ基盤](../layers/deployment.md) の権限の分離と、カナリアの流れ |
| `reference-architecture.png`、`operations-flow.png` | 全体の構成図と、運用の流れ。[アーキテクチャ](../../README.md) に載せる |
| `announced-updates.png`、`precautionary-maintenance.png` | [予告された修正版の予約](../announced-updates.md) の流れと、念のため先に止める流れ |
| `update-schedule.png` | [適用の時期と、適用予定の一覧](../planned-updates.md) の流れ |
| `scheduled-maintenance.png` | [メンテナンス時間での自動適用](../scheduled-maintenance.md) の流れ |
| `delivery-overview.png`、`patch-workflow.png`、`stop-trigger.png` | [パッチの配信と適用](../delivery.md) の流れ |
| `matching.png` | [台帳と照合](../ledger.md) の流れ |
| `component-states.png` | [コンポーネントの停止と再開](../stop-and-resume.md) の状態 |
| `data-sync.png`、`read-model-rebuild.png` | [データと読み取りモデル](../data-and-read-models.md) の反映と再構築 |
| `frontend-loading.png`、`frontend-release.png` | [画面側のコード](../frontend.md) の読み込みと置き換え |
| `auth-sequence.png` | [通信と権限](../security-and-permissions.md) のサインインの流れ |
| `speed-contribution.png` | 適用の時間とレイヤーの対応。[アーキテクチャ](../../README.md) に載せる |
| `uncovered-operations.png` | 修正版で直る変化と、移行が要る変化。[カバーしない運用と考慮点](../uncovered-operations.md) に載せる |
| それぞれの `.svg` | 拡大して見る、または作図ツールで直すための元の図 |
| `src/build.py` | 構成図、レイヤーの図、縮退の図、時間の図の内容。SVG を書き出す |
| `src/flows.py` | 上の表の `operations-overview.png` から `uncovered-operations.png` までの内容。SVG を書き出す |
| `src/render.js` | SVG を PNG にする |

## 作り直し方

アイコンとフォントは、リポジトリに入れていない。次のパッケージを取得し、展開して使う。

| パッケージ | 版 | 使うもの |
|---|---|---|
| npm `@tabler/icons` | 3.65.0 | 役割を示すアイコン |
| PyPI `diagrams` | 0.26.0 | Azure と GitHub Actions のアイコン |
| npm `aws-icons` | 3.3.0 | AWS のアイコン |
| npm `gcp-icons` | 1.0.6 | Google Cloud のアイコン |
| npm `@expo-google-fonts/noto-sans-jp` | 0.4.4 | 日本語のフォント |

アイコンの 4 つは、1 つのフォルダに `tabler`、`diagrams`、`aws-icons`、`gcp-icons` の名前で展開し、そのフォルダを `<ICONS_DIR>` に渡す。フォントは別に展開し、そのフォルダを `<NOTO_SANS_JP_DIR>` に渡す。PNG の書き出しには Playwright を使う。

```bash
python3 docs/diagrams/src/build.py <ICONS_DIR>
```

```bash
python3 docs/diagrams/src/flows.py <ICONS_DIR>
```

```bash
node docs/diagrams/src/render.js <NOTO_SANS_JP_DIR>
```

`render.js` では、引数の最後に `matching` のような図の名前を並べると、その図だけを PNG にする。

## アイコンの利用条件

クラウド別の構成図（`azure.png`、`aws.png`、`gcp.png`）は、各社の製品のアイコンを、形や色を変えず、製品名を添えて使う。ほかの図は製品を決めないので、特定のクラウドのアイコンを使わず、[Tabler Icons](https://github.com/tabler/tabler-icons)（MIT ライセンス）の線画を使う。

- **Azure：** 構成図、研修資料、文書での利用が認められている。切り抜き、反転、回転、変形はできない。自分の製品やサービスを表すために使うこともできない（[条件](https://learn.microsoft.com/azure/architecture/icons/)、2026-12-31 に確認）。
- **AWS：** 構成図を作るために使うことが認められている（[アイコンのページ](https://aws.amazon.com/architecture/icons/)）。細かい条件は未確認。
- **Google Cloud：** 構成図を作るためのアイコンとして配布されている（[アイコンのページ](https://cloud.google.com/icons)）。細かい条件は未確認。製品専用のアイコンがないものは、分類のアイコンに製品名を添えた。
