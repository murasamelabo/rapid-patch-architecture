"""Layer 3: Generate profile- and feature-aware manual verification checklists."""

from __future__ import annotations

from .manifest import WorkloadManifest
from .models import ManualCheckItem


def generate_manual_checks(manifest: WorkloadManifest | None) -> list[ManualCheckItem]:
    """Return human-review items tailored to the declared profile and feature flags."""
    profile = manifest.profile if manifest else "standard"
    has_ui = manifest.feature("has_ui") if manifest else False
    has_browser_signin = manifest.feature("has_browser_signin") if manifest else False
    uses_async = manifest.feature("uses_async_writes") if manifest else False
    uses_read_models = manifest.feature("uses_read_models") if manifest else False
    uses_static_export = manifest.feature("uses_static_export") if manifest else False
    uses_l3 = manifest.feature("uses_l3_degradation") if manifest else False
    uses_private_registry = manifest.feature("uses_private_registry") if manifest else False
    parses_user_files = manifest.feature("parses_user_files") if manifest else False

    items: list[ManualCheckItem] = [
        ManualCheckItem(
            item_id="MC-01",
            level="必須",
            category="データ保持（D-5）",
            summary="保持するすべてのデータに業務・運用上の保持理由が定義されている",
            how_to_verify="DB テーブル・ストア・ログの保持期限と削除手順を設計書と照合する",
            ref="docs/admission-criteria.md#データ",
        ),
        ManualCheckItem(
            item_id="MC-02",
            level="必須",
            category="ライブラリ選定（A-5）",
            summary="採用ライブラリの修正版提供方針と選定理由を説明できる",
            how_to_verify="主要依存関係のメンテナンス頻度と過去のセキュリティ修正実績を確認する",
            ref="docs/admission-criteria.md#ビルドとテスト",
        ),
        ManualCheckItem(
            item_id="MC-03",
            level="必須",
            category="スキーマ両対応（I-05）",
            summary="スキーマ変更が新旧バージョン双方で動作する手順（追加→切替→削除）になっている",
            how_to_verify="最新マイグレーションに対し、1 つ前の版の結合テストを実行して合格を確認する",
            ref="docs/data-and-read-models.md#スキーマ変更の進め方",
        ),
        ManualCheckItem(
            item_id="MC-04",
            level="必須",
            category="定期更新・緊急時手順（C-1）",
            summary="定期更新の実行間隔と日次緩和時のリスク受容（該当する場合）が記録されている",
            how_to_verify="定期実行スケジュールと 適用までの時間が目標（平常時は 3 時間以内）に収まっているかを確認する",
            ref="docs/adr/0020-scheduled-updates.md",
        ),
        ManualCheckItem(
            item_id="MC-05",
            level="必須",
            category="SBOM・来歴確認（D-8）",
            summary="稼働中イメージのダイジェストから SBOM と元のコミットを 1 分以内に逆引きできる",
            how_to_verify="検証環境で稼働中のダイジェストを指定し、台帳検索の所要時間を計測する",
            ref="docs/ledger.md",
        ),
        ManualCheckItem(
            item_id="MC-16",
            level="必須",
            category="最小バージョン更新（I-04）",
            summary="ライブラリ更新が脆弱性の修正される最小バージョンだけに限定されている（悪意のある版を前の版に戻す場合を除く）",
            how_to_verify="更新差分と脆弱性情報の修正バージョンを照合するテスト・検査手順を確認する",
            ref="docs/delivery.md#不変条件を強制する場所",
        ),
        ManualCheckItem(
            item_id="MC-17",
            level="必須",
            category="ステートレス・終了・冗長性（B-1・B-2・B-6）",
            summary="1 台停止でデータ消失がなく、終了シグナル後 30 秒以内に処理完了し、2 つ以上の可用性ゾーンで稼働する",
            how_to_verify="実行基盤の設定と結合試験・置き換え中の無停止確認結果を参照する",
            ref="docs/admission-criteria.md#実行時の要件",
        ),
        ManualCheckItem(
            item_id="MC-20",
            level="必須",
            category="適用時間の記録（E-1）",
            summary="適用のたびに、全量切り替えまでと停止までの時間を記録し、目標と比べている",
            how_to_verify="直近の適用の記録と、目標を超えた回の調査結果を確認する",
            ref="docs/layers/operations.md#時間の目標",
        ),
        ManualCheckItem(
            item_id="MC-21",
            level="必須",
            category="見送りと除外の期限（E-5）",
            summary="適用を延ばした修正版、見送った修正版、照合の除外ルールのすべてに、理由と 30 日以内の期限があり、見送りと長い延期は別の人が確かめている",
            how_to_verify="適用予定の一覧と除外ルールの一覧を開き、理由の空欄、期限切れ、1 人だけで決めたままの見送りがないことを確認する",
            ref="docs/adr/0058-operations-recommendations.md",
        ),
        ManualCheckItem(
            item_id="MC-22",
            level="必須",
            category="マネージドなスキャンとの併用（A-7・D-8）",
            summary="すべてのイメージがスキャンの対応範囲にあり、台帳と日次で突き合わせている",
            how_to_verify="対応範囲の一覧、言語ごとに部品が現れた記録、台帳との突き合わせの記録を確認する",
            ref="docs/ledger.md#スキャンとの併用",
        ),
        ManualCheckItem(
            item_id="MC-23",
            level="必須",
            category="修正版の中身の比較と署名の分離（ADR-0066）",
            summary="新しい依存かインストール時のスクリプトが増えた修正版は自動の適用が止まり、署名はビルドの手順から触れられない環境で行われる",
            how_to_verify="依存が 1 つ増えた試験用の修正版を流して止まることと、build 環境の実行主体に署名の権限がないことを確認する",
            ref="docs/delivery.md#修正版の中身の比較",
        ),
        ManualCheckItem(
            item_id="MC-24",
            level="必須",
            category="人の操作の認証と記録（ADR-0068）",
            summary="人の操作に多要素認証、期限のある権限、消せない記録があり、除外ルールは別の人が承認する",
            how_to_verify="試験用の除外ルールを 1 人で作れないこと、操作する人に記録を消す権限がないことを確認する",
            ref="docs/security-and-permissions.md#人の操作の経路",
        ),
        ManualCheckItem(
            item_id="MC-25",
            level="必須",
            category="管理対象のシークレット（ADR-0068）",
            summary="署名鍵のようになくせないシークレットを専用のサービスに置き、使える主体を限り、90 日以内ごとに入れ替えている",
            how_to_verify="シークレットの一覧と許可表を照らし合わせ、直近の入れ替えの記録と、漏えいしたときの手順を確認する",
            ref="docs/security-and-permissions.md#管理対象のシークレット",
        ),
        ManualCheckItem(
            item_id="MC-27",
            level="必須",
            category="適用の時期（C-1・ADR-0070）",
            summary="至急でない修正版を待たせる時間を、ワークロードの事情に合わせて決めている。至急の修正版が待たずに適用され、ほかも 24 時間以内に適用の時刻が来ている",
            how_to_verify="update-schedule.yaml が例のままでないかを見て、直近の適用の記録で、公開から適用の時刻までの長さを確認する",
            ref="docs/planned-updates.md",
        ),
    ]

    if profile in ("standard", "hardened"):
        items.extend(
            [
                ManualCheckItem(
                    item_id="MC-06",
                    level="推奨",
                    category="当番エスカレーション（E-3・ADR-0053）",
                    summary="夜間帯を含む当番体制（15 分 / 30 分）と不在時の連絡経路が運用可能である",
                    how_to_verify="四半期ごとの模擬呼び出し訓練を実施し、L4 と、前もって承認していないコアの停止が、自動で起きないことを確認する",
                    ref="docs/layers/operations.md#当番エスカレーション体制と不在時の動作",
                ),
                ManualCheckItem(
                    item_id="MC-07",
                    level="推奨",
                    category="週次の停止・再開確認（E-4・D-6）",
                    summary="補助コンポーネントの停止から再開までを定期的に通し確認する計画がある",
                    how_to_verify="週次運用の対象一覧と目標時間（停止 1 分・切替 2 秒）の記録先を確認する",
                    ref="docs/stop-and-resume.md#週次の動作確認",
                ),
                ManualCheckItem(
                    item_id="MC-26",
                    level="推奨（自動停止時は必須）",
                    category="情報の取り込みと照合の分離、侵害の兆候の確認（ADR-0067）",
                    summary="情報の取り込みと照合が別の実行 ID で動き、緊急の停止のあとは侵害の兆候を調べてから再開する",
                    how_to_verify="取り込みの実行 ID に停止の指示の権限がないこと、許可していない宛先への通信を起こした試験で自動の再開が止まることを確認する",
                    ref="docs/stop-and-resume.md#侵害の兆候の確認",
                ),
            ]
        )

    if profile in ("standard", "hardened") or uses_async or uses_read_models:
        items.append(
            ManualCheckItem(
                item_id="MC-18",
                level="推奨（合成書き込み時は必須）",
                category="合成書き込みの隔離（I-09）",
                summary="合成リクエストの書き込みが試験用の区画に閉じ、本番データ・集計・外部送信・静的出力へ影響しない",
                how_to_verify="合成書き込みを実行し、本番区画・集計結果・外部送信ログ・静的出力への混入 0 件を確認する",
                ref="docs/delivery.md#不変条件を強制する場所",
            )
        )

    if has_ui:
        items.append(
            ManualCheckItem(
                item_id="MC-08",
                level="必須",
                category="画面側供給網・キャッシュ（ADR-0041〜0043）",
                summary="ハッシュ付き資産の長期追記とエントリポイント短期キャッシュ、マニフェスト署名検証が機能している",
                how_to_verify="配置後の `Cache-Control` と、未署名マニフェスト配置の拒否を確認する",
                ref="docs/frontend.md",
            )
        )

    in_app = manifest is not None and has_browser_signin and manifest.components and not any(getattr(c, "role", "") == "auth" for c in manifest.components)
    if in_app:
        items.append(
            ManualCheckItem(
                item_id="MC-09",
                level="必須",
                category="アプリの中でのサインイン",
                summary="サインインの状態と Cookie を守り、認証に関わる部品も台帳に載せている",
                how_to_verify="Cookie の `Secure`、`HttpOnly`、`SameSite`、ログアウトと期限切れでの無効化、置き換えのあとにサインインが保たれるかを確認する",
                ref="docs/security-and-permissions.md",
            )
        )
    elif has_browser_signin:
        items.append(
            ManualCheckItem(
                item_id="MC-09",
                level="必須",
                category="認証プロキシ（ADR-0048・ADR-0056）",
                summary="認証プロキシ署名鍵のローテーション手順と IdP 遮断時の継続動作を確認している",
                how_to_verify="IdP 遮断シミュレーション、`Origin` 欠落拒否、重複 `__Secure-refresh` の拒否、静的経路での `Cookie` 非転送を確認する",
                ref="docs/security-and-permissions.md#認証トークンの受け渡しとローカル検証",
            )
        )

    if uses_async:
        items.append(
            ManualCheckItem(
                item_id="MC-10",
                level="推奨（非同期時は必須）",
                category="ワーカー余力・再接続（B-6・B-8）",
                summary="ワーカーが流入速度の 1.5 倍以上の処理能力を持ち、DB 切断時に取り出しを停止・再接続できる",
                how_to_verify="負荷試験と DB フェイルオーバー模擬試験の記録を確認する",
                ref="docs/admission-criteria.md#実行時の要件",
            )
        )

    if uses_read_models:
        items.append(
            ManualCheckItem(
                item_id="MC-11",
                level="推奨（読み取りモデル分離時は必須）",
                category="読み取りモデル再構築（ADR-0045・0046）",
                summary="書き込み用の DB（正本）から稼働を止めずに Blue-Green 方式で再構築できる",
                how_to_verify="全量再構築ジョブの所要時間と DB 負荷の測定結果を確認する",
                ref="docs/data-and-read-models.md#読み取りモデルの全量再構築",
            )
        )

    if uses_static_export:
        items.append(
            ManualCheckItem(
                item_id="MC-12",
                level="任意（採用時は必須）",
                category="静的書き出しジョブ検査（ADR-0047）",
                summary="スキーマ検証・件数急減検知・停止中コンポーネントの上書き抑止が機能している",
                how_to_verify="異常データ投入時と停止中コンポーネントに対する書き出し挙動を確認する",
                ref="docs/data-and-read-models.md#静的データと代替表示の書き出し",
            )
        )

    if parses_user_files:
        items.append(
            ManualCheckItem(
                item_id="MC-13",
                level="任意（利用者ファイル解析時は必須）",
                category="サンドボックス隔離（D-3）",
                summary="サンドボックスから許可外宛先への通信が遮断され、アラートとして検知される",
                how_to_verify="テスト環境でサンドボックス内から外部へ接続試行し、遮断とアラートを確認する",
                ref="docs/security-and-permissions.md",
            )
        )

    if uses_l3:
        items.append(
            ManualCheckItem(
                item_id="MC-14",
                level="任意（採用時は必須）",
                category="L3 縮退訓練（ADR-0054）",
                summary="L3-a / L3-b / L3-c の切り替え手順が合意され、L3-c に人の承認が必要である",
                how_to_verify="切り替え訓練記録と承認フローの確認結果を参照する",
                ref="docs/layers/operations.md#定期訓練と運用の維持",
            )
        )

    if uses_private_registry:
        items.append(
            ManualCheckItem(
                item_id="MC-15",
                level="任意（閉域レジストリ採用時）",
                category="閉域レジストリ（ADR-0049）",
                summary="閉域接続型ランナーまたはマネージドビルドの運用負荷・費用と起動時間を確認している",
                how_to_verify="プライベートネットワーク接続とビルド所要時間・費用の記録を確認する",
                ref="docs/adr/0049-container-registry-access-and-private-runners.md",
            )
        )

    if profile == "hardened":
        items.append(
            ManualCheckItem(
                item_id="MC-19",
                level="任意",
                category="設定の逸脱の監視（ADR-0060）",
                summary="CNAPP や CSPM による管理外リソースと設定の逸脱の検知が稼働している",
                how_to_verify="管理外リソースと設定の逸脱の検出結果と、対処の記録を確認する",
                ref="docs/ledger.md",
            )
        )

    return items
