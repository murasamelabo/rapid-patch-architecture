# ADR-0056：セッション Cookie は __Host-（Path=/）、リフレッシュ Cookie は __Secure-（Path=/auth/refresh）に分離する

- 状態：Proposed
- 日付：2026-12-30

## 背景

[ADR-0048](0048-auth-token-handler-httponly-cookie.md) では、`__Host-session` に `Path=/api`、`__Host-refresh` に `Path=/auth/refresh` を指定した。しかし、Internet Engineering Task Force（IETF）のドラフト（`draft-ietf-httpbis-rfc6265bis-22`、2025-12-01）と主要ブラウザーは、異なる条件を課す。`__Host-` 接頭辞の Cookie には、`Secure` 属性、`Domain` 属性なし、`Path=/` の 3 点が必須である。このため、`Path=/api` や `Path=/auth/refresh` を付けた `__Host-` Cookie はブラウザーに拒否され、サインインとトークン更新が動かない。

両方の Cookie を `__Host-` かつ `Path=/` にそろえる案もある。しかし、エッジ（入口）で `Cookie` ヘッダーから特定 Cookie だけを取り除く独自処理を入れない限り、すべての業務 API がリフレッシュトークンを受け取ってしまう。補助コンポーネントが侵害されたときの被害局所化（[通信と権限](../security-and-permissions.md)）が弱まるうえ、クラウドごとにエッジ処理の実装差が大きくなる。

認証プロキシを別のサブドメインへ分ける案も、別ホストからアプリ側ホストの `__Host-session` を直接発行できない。Cross-Origin Resource Sharing（CORS）と Content Security Policy（CSP）の拡張が必要になり、構成が複雑になるため採らない。

## 決定

[ADR-0048](0048-auth-token-handler-httponly-cookie.md) のうち認証用 Cookie 2 本の接頭辞と `Path` 属性を、同一オリジンでのハイブリッド構成で置き換える。認証プロキシの役割、JSON Web Key Set（JWKS）のローカル検証、Cross-Site Request Forgery（CSRF）対策、一時認証状態用 Cookie（`Path=/auth/callback`）は変えない。

- **`__Host-session`**（`HttpOnly; Secure; SameSite=Lax; Path=/`、`Domain` 属性なし）：認証プロキシ自身の署名鍵で署名した短命（15 分、提案）の JSON Web Token（JWT）。`__Host-` 接頭辞の要件を満たし、同一親ドメイン配下の別サブドメインによる Cookie 上書きを防ぐ。
- **`__Secure-refresh`**（`HttpOnly; Secure; SameSite=Strict; Path=/auth/refresh`、`Domain` 属性なし）：認証プロキシ自身の鍵で Authenticated Encryption with Associated Data（AEAD）暗号化したリフレッシュトークン。`Path=/auth/refresh` により `/auth/refresh` と `/auth/refresh/logout` 以外へ送信させず、業務 API へ届かせない。
- **エッジでの静的経路の扱い**：静的資産（`index.html`、ハッシュ付き資産、稼働状態ファイル）の配信経路では、エッジの標準設定でキャッシュキーから `Cookie` を除外し、静的ストレージへ `Cookie` ヘッダーを転送しない。特定の Cookie だけを取り除く独自処理は置かない。
- **`__Secure-refresh` の上書き混入対策**：`Domain` 属性を付けずホスト限定で発行し、認証プロキシは AEAD の関連データに発行元ホストなどを含めて検証する。さらに 1 つのリクエスト内に同名の `__Secure-refresh` が複数含まれていた場合は拒否する。

## 影響

- 主要ブラウザーの仕様に準拠して動作しつつ、業務 API 侵害時のリフレッシュトークン窃取とクラウド固有の Cookie を取り除く処理を同時に避けられる。
- `__Host-session` は `Path=/` のため、静的配信経路へのリクエストにもブラウザーが載せる。エッジでのキャッシュキー除外とオリジン非転送を徹底し、検証で確かめる。
- 同じ親ドメインの別のサブドメインが、`__Secure-refresh` と同じ名前で `Domain` 属性付きの Cookie を設定することは、ブラウザーだけでは防げない。重複検知と AEAD 検証で実害を抑え、強化構成では独立ドメインの利用または別サブドメインの隔離を推奨する。

## 出典

確認日：2026-12-30

- IETF `draft-ietf-httpbis-rfc6265bis-22`：https://datatracker.ietf.org/doc/draft-ietf-httpbis-rfc6265bis/
- Mozilla Developer Network `Set-Cookie`：https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Set-Cookie
