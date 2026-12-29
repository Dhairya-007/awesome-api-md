# API.md — OpenID Connect

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will build login — an OpenID Provider, or a relying party
> that trusts one — on the OpenID Foundation's identity layer over OAuth 2.0.
>
> **Pick this style when** clients need to know **who** the user is, not just
> get a token to call an API: single sign-on, "log in with," federating your
> users to third-party apps. Every major identity provider and client library
> implements it.
>
> **Do not pick it when** you only need delegated API access with no user
> identity — plain OAuth 2.0 (`apis/oauth2`) is enough. Read that file first
> regardless; this one adds to it and does not repeat its security rules.
>
> **Pair it with** `apis/oauth2`. OIDC is OAuth 2.0 plus an ID Token, a
> UserInfo endpoint and a discovery document.

## Identity in one line

`scope=openid` on an OAuth request returns a signed JWT ID Token whose `iss` +
`sub` is the user, with configuration published at
`/.well-known/openid-configuration`.

---

## Rules

### The authentication request

It is an OAuth 2.0 authorization request with extra rules (Core §3.1.2.1):

```http
GET /authorize?response_type=code
  &scope=openid%20profile%20email
  &client_id=s6BhdRkqt3
  &state=af0ifjsldkj
  &nonce=n-0S6_WzA2Mj
  &redirect_uri=https%3A%2F%2Fclient.example.org%2Fcb
```

- `scope` MUST contain `openid`. Without it the request is plain OAuth, not
  OIDC.
- `redirect_uri` is **REQUIRED** here (it is optional in RFC 6749), and MUST
  exactly match a registered value.
- Support both `GET` and `POST` at the authorization endpoint.
- `nonce` binds the ID Token to this browser session. If sent, the server MUST
  echo it unchanged in the ID Token, and the client MUST check it. Give it
  real entropy.
- Use the **authorization code flow** (`response_type=code`). The spec also
  defines implicit (`id_token`, `id_token token`) and hybrid flows; see *Do not
  copy*.

Optional parameters with defined meanings:

| Parameter | Meaning |
|---|---|
| `prompt` | Space-delimited: `none`, `login`, `consent`, `select_account`. `none` with anything else is an error |
| `max_age` | Seconds since last active authentication; if exceeded, re-authenticate. Forces `auth_time` into the ID Token |
| `login_hint` | Identifier the user might log in with |
| `id_token_hint` | A previously issued ID Token, for `prompt=none` session checks |
| `acr_values` | Requested authentication context classes, in preference order |
| `ui_locales` | Preferred UI languages, BCP 47 tags |
| `display` | How to render the UI |

### Authentication errors

On top of RFC 6749's codes, return these on the redirect (§3.1.2.6):

| `error` | When |
|---|---|
| `login_required` | `prompt=none` and the user is not logged in |
| `consent_required` | `prompt=none` and consent is needed |
| `interaction_required` | `prompt=none` and some other interaction is needed |
| `account_selection_required` | The user must pick a session |
| `invalid_request_uri`, `invalid_request_object` | Problems with `request_uri` / `request` |
| `request_not_supported`, `request_uri_not_supported`, `registration_not_supported` | Feature not supported |

`prompt=none` MUST NOT show any UI. Return the error instead.

### The ID Token

The token endpoint response carries an `id_token` member alongside OAuth's
`access_token`. It is a JWT (§2):

```json
{
  "iss": "https://server.example.com",
  "sub": "24400320",
  "aud": "s6BhdRkqt3",
  "nonce": "n-0S6_WzA2Mj",
  "exp": 1311281970,
  "iat": 1311280970,
  "auth_time": 1311280969,
  "acr": "urn:mace:incommon:iap:silver"
}
```

| Claim | Rule |
|---|---|
| `iss` | REQUIRED. `https` URL, no query or fragment |
| `sub` | REQUIRED. Locally unique, **never reassigned**, at most 255 ASCII characters |
| `aud` | REQUIRED. Contains the client's `client_id`; a string or an array |
| `exp`, `iat` | REQUIRED. Seconds since the epoch, JSON numbers |
| `auth_time` | REQUIRED when `max_age` was sent or it was requested as essential |
| `nonce` | REQUIRED when the request carried one |
| `acr`, `amr` | OPTIONAL. Context class and authentication method references |
| `azp` | OPTIONAL. Ignore it unless you use an extension that defines it |

- ID Tokens **MUST** be signed (JWS). If encrypted, sign then encrypt.
- `alg: none` MUST NOT be used unless no ID Token comes from the
  authorization endpoint and the client registered for it.
- Do not put `x5u`, `x5c`, `jku` or `jwk` in the header (SHOULD NOT); publish
  keys at `jwks_uri`.
- Unknown claims MUST be ignored.

### Validating an ID Token (client side, §3.1.3.7)

1. `iss` MUST exactly match the issuer from discovery.
2. `aud` MUST contain your `client_id`; reject if it lists audiences you do not
   trust.
3. Verify the signature with the issuer's keys and the expected `alg`
   (`RS256` by default). With `HS256`/`HS384`/`HS512` the key is the
   client secret.
4. Current time MUST be before `exp`. Allow a few minutes of skew at most.
5. If you sent `nonce`, it MUST match.
6. If you sent `max_age`, check `auth_time`.

### Identifying the user

- **`iss` + `sub` together is the only stable user key** (§5.7). Store that
  pair as the foreign key in your user table.
- Never key accounts on `email` or `preferred_username`. The spec says the RP
  MUST NOT rely on either being unique, and an issuer MAY reassign an email to
  a different user later.
- Trust `email` for login decisions only when `email_verified` is `true`, and
  even then only as a hint.

### Scopes and claims

| Scope | Requests |
|---|---|
| `openid` | Required; makes it OIDC |
| `profile` | `name`, `family_name`, `given_name`, `middle_name`, `nickname`, `preferred_username`, `profile`, `picture`, `website`, `gender`, `birthdate`, `zoneinfo`, `locale`, `updated_at` |
| `email` | `email`, `email_verified` |
| `address` | `address` (a JSON object: `street_address`, `locality`, `postal_code`, ...) |
| `phone` | `phone_number`, `phone_number_verified` |
| `offline_access` | A refresh token usable when the user is absent; requires `prompt=consent` |

Claim names are `snake_case`. These scope-requested claims are voluntary: the
provider may decline.

### The UserInfo endpoint

- `GET` or `POST`, authenticated with the access token as
  `Authorization: Bearer` (§5.3).
- Return a JSON object of claims with `Content-Type: application/json`, or a
  signed/encrypted JWT as `application/jwt`.
- Always include `sub`; the client MUST check it equals the ID Token's `sub`
  and discard the response if not.
- Errors are RFC 6750 bearer errors: `WWW-Authenticate: Bearer
  error="invalid_token"`.

### Discovery

- Serve JSON at `{issuer}/.well-known/openid-configuration`
  (Discovery §4), `Content-Type: application/json`.
- REQUIRED members: `issuer`, `authorization_endpoint`, `token_endpoint`
  (unless implicit-only), `jwks_uri`, `response_types_supported`,
  `subject_types_supported` (`public` and/or `pairwise`),
  `id_token_signing_alg_values_supported` (MUST include `RS256`).
  `userinfo_endpoint` is RECOMMENDED.
- `issuer` in the document MUST be identical to the URL it was fetched from
  and to the `iss` in every ID Token.

---

## Recognisable markers

1. `scope=openid` and a `nonce` on the authorization request.
2. An `id_token` JWT next to `access_token` in the token response.
3. `iss` + `sub` as the user identity, never email.
4. `/.well-known/openid-configuration` and a `jwks_uri`.
5. `prompt=none` with `login_required` / `consent_required` errors.

---

## Do not copy

- **The implicit and hybrid flows.** Tokens in the URL fragment are what
  RFC 9700 tells OAuth clients to stop using (`apis/oauth2`). Use
  `response_type=code` with PKCE.
- **`alg: none` and MAC-signed ID Tokens.** Both are allowed in narrow cases;
  with `HS*` every client holding the secret can mint tokens. Sign with an
  asymmetric key and publish it at `jwks_uri`.
- **Using the ID Token as an API access token.** Its `aud` is the client, not
  your API. Send the access token to APIs.
- **Accounts keyed on email.** The spec explicitly allows email reuse across
  users over time.
- **Seconds-since-epoch numbers.** Inherited from JWT and fixed now; do not
  copy the convention into your own resource API.
- **`azp`.** The spec itself says implementations not using extensions should
  ignore it.

---

## Sources

Read 2026-12-29:

- [OpenID Connect Core 1.0 incorporating errata set 2](https://openid.net/specs/openid-connect-core-1_0.html),
  Final, 15 December 2023 — §2 (ID Token), §3 (flows table), §3.1.2.1
  (authentication request), §3.1.2.6 (errors), §3.1.3.7 (ID Token
  validation), §5.1 (standard claims), §5.3 (UserInfo), §5.4 (scopes), §5.7
  (claim stability), §11 (`offline_access`).
- [OpenID Connect Discovery 1.0](https://openid.net/specs/openid-connect-discovery-1_0.html)
  — §3 (provider metadata), §4 (obtaining configuration, issuer matching).

Not verified:

- Session management, front-/back-channel logout and dynamic client
  registration specs were not read and are not covered.
- Which flows and `prompt` values a given provider supports varies; nothing
  here was tested against a live provider.
- The `display` parameter's defined values (`page`, `popup`, ...) were not
  transcribed; check §3.1.2.1 before using it.
