# API.md — OAuth 2.0 (RFC 6749, as updated by the Security BCP, RFC 9700)

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will build an authorization server, or protect an API with
> one, using the OAuth 2.0 wire format and the IETF's current security rules —
> not the 2012 defaults.
>
> **Pick this style when** third-party clients need delegated access to your
> users' data, or when you are issuing tokens to clients you do not control.
> It is the standard every client library, gateway and identity provider
> already speaks.
>
> **Do not pick it when** you only need service-to-service keys for your own
> backends, or when you need to know *who the user is* — that is OpenID
> Connect (`apis/openid-connect`), which is built on top of this.
>
> **Pair it with** any resource-API style in this repo. OAuth governs how a
> token is obtained and presented; it says nothing about your resource URLs.

## Identity in one line

Authorization code plus PKCE, flat JSON token responses with `access_token` and
`token_type`, `error` codes from a closed list, and `Authorization: Bearer` on
every API call.

---

## Rules

### Grants: what to support in 2026

- **Authorization code grant with PKCE**, for every client. RFC 9700 §2.1.1:
  public clients MUST use PKCE; for confidential clients it is RECOMMENDED;
  authorization servers MUST support it.
- **Client credentials** for machine-to-machine, where the client is the
  resource owner (RFC 6749 §4.4).
- **Refresh tokens**, issued after a risk assessment (RFC 9700 §4.14.2).
- **Not the implicit grant.** Clients SHOULD NOT use `response_type=token`
  (RFC 9700 §2.1.2).
- **Not the password grant.** The resource owner password credentials grant
  "MUST NOT be used" (RFC 9700 §2.4).

### The authorization request

Parameters go in the query string of the authorization endpoint
(RFC 6749 §4.1.1, RFC 7636 §4.3):

```http
GET /authorize?response_type=code
  &client_id=s6BhdRkqt3
  &redirect_uri=https%3A%2F%2Fclient.example.com%2Fcb
  &scope=read%20write
  &state=xyz
  &code_challenge=E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM
  &code_challenge_method=S256
```

- `response_type=code` and `client_id` are REQUIRED; `redirect_uri` and `scope`
  are OPTIONAL in RFC 6749, `state` RECOMMENDED.
- `code_challenge_method`: use `S256`. RFC 9700 says it is currently the only
  method that does not expose the verifier. The `code_verifier` is 43–128
  unreserved characters; `code_challenge = BASE64URL-ENCODE(SHA256(ASCII(code_verifier)))`.
- Compare `redirect_uri` to the registered value by **exact string match**,
  except the port of a native app's localhost redirect (RFC 9700 §2.1).
- Do not allow `http` redirect URIs except native-app loopback (§2.6).
- If a request carried `code_challenge`, enforce `code_verifier` at the token
  endpoint; accept a `code_verifier` only if there was a challenge, to stop
  downgrade (§2.1.1).
- Never enable CORS on the authorization endpoint; it is reached by redirect,
  not by script (§2.6).
- After a credential form `POST`, redirect with `303`, never `307`, or the
  browser re-posts the password to the client (§4.12).

### The authorization response

```http
HTTP/1.1 302 Found
Location: https://client.example.com/cb?code=SplxlOBeZQQYbYS6WxSbIA&state=xyz
```

- The code MUST be short-lived — a maximum of 10 minutes is RECOMMENDED — and
  single use. A second use MUST be denied and SHOULD revoke the tokens issued
  from it (RFC 6749 §4.1.2).
- Echo `state` exactly when it was sent.
- Errors go back on the redirect as `error=access_denied&state=xyz`. The codes
  are `invalid_request`, `unauthorized_client`, `access_denied`,
  `unsupported_response_type`, `invalid_scope`, `server_error`,
  `temporarily_unavailable` (§4.1.2.1). If the `redirect_uri` or `client_id`
  is invalid, show the error to the user and MUST NOT redirect.
- If clients may talk to several authorization servers, return `iss` in the
  response so they can defend against mix-up (RFC 9700 §2.1, RFC 9207).

### The token endpoint

- `POST`, `application/x-www-form-urlencoded` body, TLS required:
  `grant_type=authorization_code&code=...&redirect_uri=...&code_verifier=...`.
- Authenticate confidential clients. The server MUST support HTTP Basic with
  `client_id:client_secret` (RFC 6749 §2.3.1); secrets in the body are NOT
  RECOMMENDED. Prefer asymmetric methods — mutual TLS or `private_key_jwt` —
  per RFC 9700 §2.5.
- Successful response, `200`, JSON, every member at the top level:

  ```http
  HTTP/1.1 200 OK
  Content-Type: application/json;charset=UTF-8
  Cache-Control: no-store
  Pragma: no-cache

  {
    "access_token": "2YotnFZFEjr1zCsicMWpAA",
    "token_type": "Bearer",
    "expires_in": 3600,
    "refresh_token": "tGzv3JOkF0XG5Qx2TlKWIA",
    "scope": "read"
  }
  ```

- `access_token` and `token_type` REQUIRED; `expires_in` RECOMMENDED, in
  seconds; `scope` REQUIRED if it differs from what was asked (§5.1).
- `Cache-Control: no-store` is a MUST on any response containing tokens.
- Clients MUST ignore unknown members. Do not document token sizes as fixed.

### Token endpoint errors

`400` unless stated otherwise, same JSON shape (RFC 6749 §5.2):

```json
{ "error": "invalid_grant", "error_description": "Code expired", "error_uri": "https://docs.example.com/oauth#invalid_grant" }
```

| `error` | When |
|---|---|
| `invalid_request` | Missing/repeated/unsupported parameter, more than one auth method |
| `invalid_client` | Client authentication failed — `401` with `WWW-Authenticate` if the client used the `Authorization` header |
| `invalid_grant` | Code or refresh token invalid, expired, revoked, wrong `redirect_uri`, other client's |
| `unauthorized_client` | This client may not use this grant type |
| `unsupported_grant_type` | You do not support the grant type |
| `invalid_scope` | Scope invalid, unknown, or beyond what was granted |

`error` and `error_description` are restricted to printable ASCII without `"`
and `\`.

### Calling the API

- Send tokens in the header: `Authorization: Bearer <token>` (RFC 6750).
  Clients MUST NOT put access tokens in a URI query parameter
  (RFC 9700 §4.3.2).
- Resource-server errors use `WWW-Authenticate: Bearer` with an `error`
  attribute (RFC 6750 §3.1): `invalid_request` → `400`, `invalid_token` →
  `401`, `insufficient_scope` → `403` (optionally with the needed `scope`).
  A request with no credentials gets `401` with no error code at all.
- **Audience-restrict tokens** to one resource server and reject a token not
  meant for you (RFC 9700 §2.3). The `aud` claim (RFC 9068) or the `resource`
  parameter (RFC 8707) are the standard handles.
- Sender-constrain tokens where you can, with mTLS (RFC 8705) or DPoP
  (RFC 9449) (§2.2.1).

### Refresh tokens

- For public clients, refresh tokens MUST be sender-constrained or **rotated**:
  every refresh returns a new refresh token and invalidates the old one; a
  reused old token revokes the active one (RFC 9700 §4.14.2).
- Bind refresh tokens to the scope and resource servers consented to.

### Discovery

- Publish Authorization Server Metadata at
  `/.well-known/oauth-authorization-server` (RFC 8414), including
  `code_challenge_methods_supported` (RFC 9700 §2.1.1, §2.6).

---

## Recognisable markers

1. `response_type=code` with `code_challenge` / `code_challenge_method=S256`.
2. A flat token response: `access_token`, `token_type`, `expires_in`,
   `refresh_token`, `scope`.
3. Errors as `{"error": "invalid_grant", "error_description": ...}` from a
   short registered list.
4. `Authorization: Bearer` and `WWW-Authenticate: Bearer error="invalid_token"`.
5. Form-encoded `POST` to a token endpoint, `Cache-Control: no-store` back.

---

## Do not copy

These are in RFC 6749 and now discouraged or forbidden by RFC 9700.

- **The implicit grant** (`response_type=token`): tokens in URL fragments, no
  sender constraint, replayable. Use code + PKCE.
- **The password grant**: MUST NOT be used. It trains users to type passwords
  into clients and cannot do multi-factor login.
- **`state` as your only CSRF defence** when PKCE is available, and constant
  PKCE challenges. PKCE values MUST be per-transaction.
- **`code_challenge_method=plain`.** It sends the verifier in the request.
- **Prefix or pattern matching of redirect URIs.** Exact match only.
- **`access_token` in the query string** (RFC 6750 §2.3). It ends up in logs
  and `Referer` headers.
- **`Pragma: no-cache`.** RFC 6749 requires it alongside `Cache-Control:
  no-store`; it is an HTTP/1.0 relic. Send it if you claim RFC 6749
  conformance, but `no-store` is what does the work.
- **Shared client secrets as the default.** Allowed, but RFC 9700 recommends
  asymmetric client authentication.

---

## Sources

Read 2026-12-29:

- [RFC 6749, The OAuth 2.0 Authorization Framework](https://www.rfc-editor.org/rfc/rfc6749.html)
  — §2.3.1 (client password), §4.1.1–§4.1.3 (authorization code request,
  response, errors, token request), §4.4, §5.1 (token response), §5.2 (error
  response).
- [RFC 9700, Best Current Practice for OAuth 2.0 Security](https://www.rfc-editor.org/rfc/rfc9700.html),
  BCP 240, January 2025, updates RFC 6749, 6750, 6819 — §2 in full
  (§2.1–§2.6), §4.3.2 (tokens in query), §4.12 (307 redirect), §4.14.2
  (refresh token protection).
- [RFC 6750, Bearer Token Usage](https://www.rfc-editor.org/rfc/rfc6750.html)
  — §2.3 (URI query parameter), §3.1 (error codes).
- [RFC 7636, PKCE](https://www.rfc-editor.org/rfc/rfc7636.html) — §4.1–§4.3
  (verifier length, S256 transform, parameters).
- [RFC 8414, Authorization Server Metadata](https://www.rfc-editor.org/rfc/rfc8414.html)
  — §3 (well-known path).

Not verified:

- RFC 9207 (`iss` response parameter), RFC 8705 (mTLS), RFC 9449 (DPoP),
  RFC 9068 (JWT access tokens) and RFC 8707 (resource indicators) are cited as
  RFC 9700 cites them; they were not read for this file.
- The `token_type` value `Bearer` in the example comes from RFC 6750; RFC 6749's
  own example uses `"example"`.
- The status of the OAuth 2.1 draft was not checked.
