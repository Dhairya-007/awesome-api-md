# API.md — Server-Sent Events

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will stream incremental results over a standard wire format
> instead of inventing a chunked-JSON protocol.
>
> **Pick this when** a response arrives in pieces over seconds or minutes —
> generated text, a build log, a progress feed, live prices — and the flow is
> one-directional. Browsers implement the client for you.
>
> **Do not pick it when** you need the client to send as well. That is
> WebSockets. And do not pick it when the whole response fits in one payload.

## Identity in one line

`text/event-stream`: UTF-8 `field: value` lines, a blank line per event, and
automatic reconnection the client gets for free.

---

## Rules

### The media type is the contract

- `Content-Type: text/event-stream`.
- **UTF-8, always.** "Event streams are always decoded as UTF-8. There is no
  way to specify another character encoding." No `charset` parameter to argue
  about.
- Return `200`. Any other status, or any other content type, **fails the
  connection permanently** — see reconnection below.

### The wire format

```
event = *( comment / field ) end-of-line
field = 1*name-char [ colon [ space ] *any-char ] end-of-line
end-of-line = ( cr lf / cr / lf )
```

- A **blank line dispatches the event.** Nothing fires until it arrives, and
  "the end of the stream is not enough to trigger the dispatch of the last
  event." An incomplete event at EOF is discarded.
- **Exactly one leading space after the colon is stripped**, if present. So
  `data:test` and `data: test` are identical. Only one — `data:  test` has a
  leading space in the value.
- A line with **no colon** is a field name with an empty value.
- A line **starting with a colon is a comment** and is ignored.
- Line endings may be CRLF, LF or **a bare CR**. If you buffer, do not split a
  CR from a following LF.
- Field names are compared **case-sensitively**, "with no case folding
  performed".

### The four fields, and nothing else

| Field | Semantics |
|---|---|
| `event` | Sets the event type for this event. Replaces the buffer. |
| `data` | **Appends** the value plus a newline to the data buffer. |
| `id` | Sets the last event ID, unless the value contains a NUL, in which case the field is ignored. |
| `retry` | Reconnection time in milliseconds. Ignored unless the value is all ASCII digits. |

**Any other field name is silently ignored.** Which is the extensibility story:
you cannot add a fifth field and expect anyone to read it.

**Multi-line data is the detail people get wrong.** Each `data:` line appends
its value *and a newline*, so:

```
data: YHOO
data: +2
data: 10

```

delivers `"YHOO\n+2\n10"` — joined with `\n`, and the single trailing newline
removed at dispatch. An empty `data:` line contributes just a newline. So
`data`, `data`, `data:` then a blank line fires **two** events: one with `""`
and one with `"\n"`.

### Dispatch, exactly

1. The last event ID string becomes the last event ID buffer — and **the buffer
   is not reset**, so it persists until a later `id` changes it.
2. **If the data buffer is empty, nothing fires.** The event type buffer is
   cleared and the event is dropped. An `event:` line with no `data:` delivers
   nothing.
3. If the data buffer ends with a newline, remove that one newline.
4. Fire with type `message`, or the `event` buffer if non-empty.
5. Clear the data and event type buffers.

### Reconnection, which you get for free

This is why SSE beats a bespoke chunked protocol.

- On a dropped connection the client waits the reconnection time and reconnects
  by itself. It may back off further.
- It sends **`Last-Event-ID`** carrying the last `id` it saw. If your stream
  emits ids, resumption is a header the client sends and you honour — no
  client-side bookkeeping.
- **Any non-200 status fails the connection permanently.** So does a wrong
  `Content-Type`. "Once the user agent has failed the connection, it does not
  attempt to reconnect."
- `retry: 10000` sets the interval. The default is **implementation-defined**,
  "probably in the region of a few seconds" — so send one if you care.

Note a documentation wrinkle: the spec's non-normative introduction says a
client "can be told to stop reconnecting using the HTTP 204 No Content response
code", while the normative rule is simply that any status other than 200 fails
the connection. `204` works because it is not `200`, not because it is special.

### Keeping the connection open

- **Send a comment line every 15 seconds or so.** The spec says so directly:
  legacy proxies drop idle connections, and `:keepalive\n\n` costs nothing and
  is ignored by the client.
- "UAs should ensure that appropriate buffering is used" — but on the server
  side, **flush after every event.** Block buffering defeats streaming
  entirely: the whole point is bytes arriving early, and a proxy or framework
  that buffers your output turns a stream into a slow single response.
- The spec notes "HTTP chunking can have unexpected negative effects on the
  reliability of this protocol", and that chunking can be disabled for event
  streams.
- Browsers limit connections per origin, so many concurrent `EventSource`s to
  one host will stall. Mitigations: separate subdomains, or one stream shared
  via a worker.

### Designing the event vocabulary

The spec gives you the frame; these are the conventions worth adopting on top.

- **Name your events.** An unnamed event arrives as `message` and forces the
  client to sniff the payload. `event: token`, `event: done`, `event: error`.
- **Emit `id` if resumption is meaningful**, and make it something you can
  resume *from*. An id you cannot translate into a position is decoration.
- **Signal completion explicitly** with a terminal event. A closed socket is
  indistinguishable from a crashed one.
- **Signal errors as an event**, not as a status. Once you have sent `200` and
  the first byte, the status is spent — an error that happens mid-stream can
  only be reported in-band. This is the one real cost of streaming and it has
  to be designed for, not discovered.
- Keep each event's payload small and self-describing. A client that joins late
  or resumes should not need the earlier events to parse this one.

---

## Recognisable markers

1. `Content-Type: text/event-stream` and a `200`.
2. `event:` / `data:` / `id:` / `retry:` lines, blank-line delimited.
3. `Last-Event-ID` sent on reconnect and honoured by the server.
4. A comment line every few seconds as a keepalive.
5. A named terminal event rather than a bare connection close.

---

## Do not copy

- **A fifth field name.** Unknown fields are ignored, not surfaced. Put your
  metadata inside `data` as JSON.
- **An `event:` with no `data:`.** It fires nothing at all. If an event is
  purely a signal, send `data: {}`.
- **Relying on the default retry interval.** It is implementation-defined. Send
  `retry:` explicitly.
- **Returning `202`, `204` or a redirect to mean something.** Any non-200 ends
  the stream for good and the client will not come back.
- **Multi-line `data` as a framing device.** It is a newline-joined string, not
  a list. Two JSON documents in one event is one malformed string.
- **Streaming without flushing.** The most common SSE bug is a correct stream
  arriving all at once because something in the stack buffered it.
- **SSE for bidirectional work.** Clients cannot send on the stream. A side
  channel of `POST`s plus a stream is two protocols pretending to be one — use
  WebSockets.

---

## Sources

[HTML Living Standard, Server-Sent Events](https://html.spec.whatwg.org/multipage/server-sent-events.html),
read 2026-12-25 (the page reported "Last Updated 21 December 2026").

Quoted above: the ABNF and line-ending rules, the leading-space rule, comment
lines, UTF-8-only decoding, the four field definitions and the handling of
unknown fields, multi-line `data` concatenation, the full dispatch algorithm,
the `Last-Event-ID` reconnection mechanism, the non-200 and wrong-content-type
failure rule, the implementation-defined default retry, the 15-second keepalive
advice, and the buffering, chunking and connection-limit notes.

Not in this specification: anything about HTTP/2 framing or multiplexing — the
only connection-limit text concerns the per-server HTTP limit. The redirect
behaviour is mentioned only in the non-normative introduction. The event-naming
conventions in "Designing the event vocabulary" are this repo's advice, not the
spec's — the spec defines the frame and says nothing about what to put in it.
