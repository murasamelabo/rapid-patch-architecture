# ADR-0048：認証トークンの受け渡しは薄い認証プロキシと HttpOnly Cookie に限定し、API はローカル検証する

- 状態：Proposed
- 日付：2026-12-29

## 背景

[ADR-0043](0043-frontend-minimal-deps-and-browser-egress-control.md) で、画面側のコードが侵害されても生の認証トークンを持ち出されないよう、JavaScript から読める場所へトークンを置かない方針を定めた。また、[設計要件](../admission-criteria.md) では、API がリクエストごとに認証サービス（Identity Provider（IdP））へ問い合わせずにサインインの証明を検証できることを求めている。IdP の更新や一時停止（[S6](../scenarios.md#s6-マネージドサービスの更新)）で、サインイン済みの利用者の操作まで止まるのを防ぐためである。

ブラウザーの JavaScript が直接 OAuth や OIDC のトークンを保持せずにサインインとトークン更新をする、業務ロジックの薄い構成要素を決める必要がある。

## 決定

- Backend For Frontend（BFF）の考え方に沿った認証専用の薄いコンポーネント（`認証プロキシ`、`tier=core`、`exposure=public`）を置く。業務ロジックは持たせず、依存部品を最小限に抑える（A-6）。
- サインイン、コールバック、トークン更新、サインアウトは認証プロキシが受け持ち、IdP と OIDC の認可コードフローおよび Proof Key for Code Exchange（PKCE）で通信する。
  - ログイン CSRF とリプレイを防ぐため、`state`、`nonce`、PKCE `code_verifier` を検証する。複数インスタンス稼働でもステートレス（B-1）を保つよう、これらは短命の暗号化 Cookie（`HttpOnly; Secure; SameSite=Lax; Path=/auth/callback`）に保持する。
  - IdP とのクライアント認証にはワークロード ID 連携または短命なクライアントアサーション（`private_key_jwt`）を優先する。IdP が非対応の場合に限り、認証情報を「管理対象のシークレット」として扱う（[ADR-0068](0068-authenticated-operations-and-managed-secrets.md)）。
- ブラウザーへ渡す Cookie は、次の 2 本に分ける。接頭辞と `Path` は、[ADR-0056](0056-cookie-prefixes-host-session-and-secure-refresh.md) で決めた。
  - `__Host-session`（`HttpOnly; Secure; SameSite=Lax; Path=/`、`Domain` 属性なし）：認証プロキシ自身の署名鍵（シークレット管理で保管）で署名した短命（15 分、提案）の JSON Web Token（JWT）。含める項目は `iss`、`sub`、`exp`、`aud` と試験アカウント区画識別子（I-09）のみとし、個人情報は含めない（D-5）。
  - `__Secure-refresh`（`HttpOnly; Secure; SameSite=Strict; Path=/auth/refresh`、`Domain` 属性なし）：暗号化したリフレッシュトークン。`/auth/refresh` 配下以外には送信させない。サインアウトは `/auth/refresh/logout` に配置し、Cookie 送信範囲を `/auth` 全体へ広げずに IdP 側のトークン失効と Cookie 破棄を実行できるようにする。
- 認証プロキシは自身の公開鍵を JSON Web Key Set（JWKS）として内部限定の公開鍵エンドポイントまたは静的公開鍵ファイルへ公開する。各業務 API コンポーネントは IdP の JWKS ではなく **認証プロキシの JWKS** をキャッシュしてローカル検証し、リクエストごとに IdP や認証プロキシへ問い合わせない。
- `/api` 配下の状態変更リクエストおよび `/auth/refresh`・`/auth/refresh/logout` にはすべて `POST` を必須とする。あわせて `SameSite` 属性、`Origin`・`Sec-Fetch-Site` ヘッダーの検証（欠落時は拒否）、単純リクエストにならないヘッダー（`Content-Type: application/json` または専用ヘッダー）を組み合わせて Cross-Site Request Forgery（CSRF）を防ぐ。

## 影響

- 自社でパッチを適用する薄いコア コンポーネントが 1 つ増える。
- サインイン済みの利用者は、IdP や認証プロキシの一時停止中も `__Host-session` の有効期限内であれば API を利用できる（S6）。
- 生のアクセストークンとリフレッシュトークンをブラウザーの JavaScript から読めないため、外部からのトークン再利用を防げる。
- 短命 JWT は標準では有効期限（最大 15 分、提案）内の即時失効ができない。侵害などで即時失効が要る場合は、認証プロキシの署名鍵ローテーションで対応する。
- 同一オリジンの Cross-Site Scripting（XSS）が発生した場合、実行中セッションによる API 呼び出し自体は防げない（生トークンの持ち出しのみ防げる）。

## 更新の記録

| 決めた日 | 更新した所 | 更新前 | 更新後 | もとになった決定 |
|---|---|---|---|---|
| 2026-12-30 | 決定の `__Host-session` | `Path=/api` | `Path=/`、`Domain` 属性なし。`__Host-` の接頭辞には `Path=/` が必須のため | [ADR-0056](0056-cookie-prefixes-host-session-and-secure-refresh.md) |
| 2026-12-30 | 決定のリフレッシュ用の Cookie | `__Host-refresh` | `__Secure-refresh`、`Domain` 属性なし。`Path=/auth/refresh` は変えない | [ADR-0056](0056-cookie-prefixes-host-session-and-secure-refresh.md) |
| 2026-12-31 | 決定の IdP とのクライアント認証 | I-11 の例外として記録する | 「管理対象のシークレット」の要件に従う | [ADR-0068](0068-authenticated-operations-and-managed-secrets.md) |
