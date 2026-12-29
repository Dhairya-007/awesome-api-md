# API.md — WebSocket (RFC 6455, RFC 8441)

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will design a WebSocket endpoint that follows the protocol
> as standardised — handshake, subprotocol, framing, close codes, keepalive
> and reconnection — rather than as one framework happens to implement it.
>
> **Pick this when** both sides need to send at any moment over one
> long-lived connection: chat, collaborative editing, live trading, multiplayer
> state, an agent streaming in both directions.
>
> **Do not pick it when** only the server talks (use `apis/sse`), or when a
> request gets one response (plain HTTP). To *document* a WebSocket API's messages, pair this with
> `apis/asyncapi`; this file covers the protocol underneath.

## Identity in one line

An HTTP request upgraded to a full-duplex stream of masked client frames and
unmasked server frames, with the application's own protocol named in
`Sec-WebSocket-Protocol` and every ending explained by a close code.

---

## Rules

### The endpoint

- Use `wss://`. Confidentiality and integrity come only from TLS, which
  implementations MUST support and SHOULD use. Default ports: 443 (`wss`), 80
  (`ws`).
- The URI is `wss://host[:port]/path[?query]`. Fragments are meaningless here
  and **MUST NOT** be used; escape a literal `#` as `%23`.
- The path and query pick the endpoint, so one host can serve many
  (`wss://api.example.com/v1/stream`).

### The opening handshake (HTTP/1.1)

- The client sends a `GET` with exactly these protocol headers:

  ```http
  GET /chat HTTP/1.1
  Host: server.example.com
  Upgrade: websocket
  Connection: Upgrade
  Sec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==
  Origin: http://example.com
  Sec-WebSocket-Protocol: chat, superchat
  Sec-WebSocket-Version: 13
  ```

- Accept with `101`, `Upgrade: websocket`, `Connection: Upgrade`, and a
  `Sec-WebSocket-Accept` equal to base64(SHA-1(key + `258EAFA5-E914-47DA-95CA-C5AB0DC85B11`)).
  For the key above that is `s3pPLMBiTxaQ9kYGzzhZRbK+xOo=`. Any other status is
  handled as ordinary HTTP: a `401` invites authentication, a `3xx` a redirect.
- `Sec-WebSocket-Version` is `13`. If a client asks for a version you do not
  speak, answer with a `Sec-WebSocket-Version` header listing the versions you
  do, so it can retry.
- **Authenticate before upgrading.** The protocol defines no auth of its own:
  use whatever an HTTP server can — cookies, HTTP authentication with `401` and
  `WWW-Authenticate`, or TLS client certificates. You may also redirect with a
  `3xx`.
- **Check `Origin`.** Browser clients MUST send it. If the server is meant for
  certain sites only, reject other origins with `403 Forbidden`. This stops
  hostile pages riding a user's cookies; it does not stop non-browser clients,
  so it is not authentication.

### Subprotocols: your API's name and version

- Define your message protocol as a **subprotocol** and negotiate it. The
  client offers a list in `Sec-WebSocket-Protocol`; the server echoes exactly
  one, or none.
- Name it after a domain you control: `chat.example.com`.
- Version it **by name**: a breaking change is a new subprotocol
  (`v2.bookings.example.net`), and clients treat the two as unrelated. Keep the
  same name only for backward-compatible changes.
- Register widely used names with IANA.

### Messages and frames

- Pick one data type per message type: **text** frames (opcode `0x1`) must
  contain valid UTF-8 across the whole message; **binary** frames (`0x2`) are
  yours to interpret. Invalid UTF-8 in text fails the connection.
- Clients **MUST** mask every frame, over TLS too. Servers **MUST NOT** mask, and
  each side must close the connection if the other gets this wrong (code
  `1002`).
- Large messages may be fragmented into continuation frames (`0x0`); control
  frames may be interleaved between fragments.
- **Set limits** on frame size and on total message size after reassembly, and
  enforce them. A peer can announce a 2^60-byte frame. Close with `1009` when a
  message is too big.

### Keepalive

- Send **Ping** (`0x9`) to check the peer is alive; a peer **MUST** answer with a
  **Pong** (`0xA`) carrying the same payload.
- A Pong may also be sent unsolicited, as a one-way heartbeat.
- Control frames carry at most 125 bytes and are never fragmented.

### Closing

- End every connection with a **Close** frame (`0x8`) whose body starts with a
  two-byte status code, optionally followed by a UTF-8 reason. Send no data
  frames after it. The receiver replies with its own Close, usually echoing the
  code; then the server closes TCP.
- Use the defined codes for what they mean:

  | Code | Use it for |
  |---|---|
  | `1000` | Normal closure; the purpose was fulfilled |
  | `1001` | Going away: server shutdown, page navigated away |
  | `1002` | Protocol error |
  | `1003` | Data type you cannot accept (binary to a text-only endpoint) |
  | `1007` | Data inconsistent with the message type (bad UTF-8) |
  | `1008` | Policy violation; the generic code when nothing fits or details must stay hidden |
  | `1009` | Message too big |
  | `1010` | (client) A required extension was not negotiated |
  | `1011` | Server hit an unexpected condition |

- **Never send** `1005`, `1006` or `1015`. They are reserved for an API to report
  "no code", "closed abnormally" and "TLS failed" locally.
- Your own application codes go in **4000–4999** (private, by agreement) or
  **3000–3999** (registered with IANA, for libraries and frameworks). Do not mint
  codes in 1000–2999.
- The reason is for debugging. Clients **MUST NOT** show it to end users.

### Reconnecting

- After an abnormal closure, reconnect with backoff: delay the first attempt by
  a random amount (0–5 s is the RFC's suggested range), then back off further,
  for example truncated binary exponential. Without jitter, a server restart
  becomes a self-inflicted denial of service.

### Over HTTP/2 and HTTP/3

- A server that supports WebSockets over HTTP/2 sends
  `SETTINGS_ENABLE_CONNECT_PROTOCOL = 1` (`0x8`). Only then may the client open a
  WebSocket on a stream with an **extended CONNECT**:

  ```text
  :method = CONNECT
  :protocol = websocket
  :scheme = https
  :path = /chat
  :authority = server.example.com
  sec-websocket-protocol = chat, superchat
  sec-websocket-version = 13
  origin = http://www.example.com
  ```

- Success is `:status = 200`, not `101`. There is no `Sec-WebSocket-Key` or
  `Sec-WebSocket-Accept`, and `Connection` / `Upgrade` **MUST NOT** be sent.
  `Origin`, `Sec-WebSocket-Version`, `-Protocol` and `-Extensions` work as in
  RFC 6455, in lowercase.
- Never turn the setting back to `0` after sending `1`.
- RFC 9220 applies the same mechanism to HTTP/3 with the same setting value.

### Compression

- `permessage-deflate` (RFC 7692) is the standard extension, negotiated in
  `Sec-WebSocket-Extensions` and signalled per message by the RSV1 bit. Weigh
  the RFC's own warning first: history-based compression over a secure
  transport is the known CRIME exploit. Do not compress messages that mix
  secrets with data an attacker can influence.

---

## Recognisable markers

1. `Upgrade: websocket` answered by `101 Switching Protocols` and
   `Sec-WebSocket-Accept`.
2. A domain-named subprotocol in `Sec-WebSocket-Protocol`, versioned by name.
3. `wss://` endpoint URIs with no fragment.
4. Close frames with codes such as `1000`, `1008`, `1011`, and app codes in the
   4000s.
5. Ping/Pong keepalive and jittered reconnection.

---

## Do not copy

- **The `Sec-WebSocket-Key` / SHA-1 dance as security.** It proves the server
  understood the WebSocket handshake; the RFC states it depends on no security
  property of SHA-1. Authenticate with real HTTP auth.
- **Treating `Origin` as authentication.** It only protects browsers from
  hostile pages. Any other client can send any `Origin`.
- **An unnamed, unversioned message format.** Without a subprotocol, client and
  server cannot detect that they disagree. Name it, and put the version in the
  name.
- **Closing with no code, or a 1xxx code you invented.** Clients then cannot
  tell a deploy from a ban. Use the defined codes and the 4000 range.
- **Immediate reconnect loops.** Every client reconnecting at once after an
  outage is exactly the failure mode RFC 6455 section 7.2.3 warns about.
- **HTTP/1.1 headers on HTTP/2.** `Connection` and `Upgrade` do not exist there
  and are forbidden in the extended CONNECT.

---

## Sources

IETF, read 2026-12-29:
[RFC 6455, The WebSocket Protocol](https://www.rfc-editor.org/rfc/rfc6455.html)
(December 2011) — sections 1.3, 1.9, 3, 4.1–4.4, 5.1–5.6, 7.2.3, 7.4, 8.1, 10.2,
10.4–10.6, 10.8 ·
[RFC 8441, Bootstrapping WebSockets with HTTP/2](https://www.rfc-editor.org/rfc/rfc8441.html)
(September 2018, updates RFC 6455) — sections 3–5 ·
[RFC 9220, Bootstrapping WebSockets with HTTP/3](https://www.rfc-editor.org/rfc/rfc9220.html)
— abstract and settings section only ·
[RFC 7692, Compression Extensions for WebSocket](https://www.rfc-editor.org/rfc/rfc7692.html)
— framing summary, negotiation examples and security considerations only.

Not verified: the current IANA WebSocket Close Code registry (not fetched; it
may list codes after `1011` that RFC 6455 does not define, so none are used
above); the browser WebSocket API, which is a WHATWG standard rather than an
RFC; the `permessage-deflate` window and context-takeover parameters in
detail; and any errata to RFC 6455.
