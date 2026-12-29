# API.md — Reddit style

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will wrap every object in the same envelope, give it a
> globally unique type-prefixed "fullname", and page fast-moving feeds by
> anchoring on an item rather than counting pages.
>
> **Pick this style when** your content is a fast-moving feed — posts,
> comments, messages — where items are inserted and re-ranked constantly, so
> page numbers would skip and repeat, and where one field can point at several
> kinds of object.
>
> **Do not pick it when** you want a conventional resource API. Reddit's
> writes are RPC-style form posts, it has no versioning, and some of its
> defaults exist for a web page from 2008 (see *Do not copy*).

## Identity in one line

Every object is a "thing" with a `kind` and a fullname like `t3_15bfi0`;
listings page by `after` / `before` fullnames; OAuth-only at
`oauth.reddit.com`; a descriptive `User-Agent` is mandatory.

---

## Rules

### Things and fullnames

The reason to choose this style.

- Wrap every object the same way: `kind` names the type, `data` holds the
  fields, and `id` and `name` identify it.
- Make IDs globally unique by **prefixing the type**. A fullname is the type
  prefix plus the object's base-36 ID:

  | Prefix | Type |
  |---|---|
  | `t1_` | Comment |
  | `t2_` | Account |
  | `t3_` | Link (a post) |
  | `t4_` | Message |
  | `t5_` | Subreddit |
  | `t6_` | Award |

  so `t3_15bfi0` is a post and `t1_c3v7f8u` a comment.
- Because the type travels with the ID, **one parameter can take several
  types**. `POST /api/comment` takes a `parent` fullname: a link makes a
  top-level comment, a comment makes a reply, a message makes a message reply.
  The type decides what is created and which OAuth scope is needed.
- Accept bare base-36 IDs only where the type is already fixed (the comment
  IDs passed to `/api/morechildren`, for example).

### Listings

- A collection is a `Listing`: `kind: "Listing"` and a `data` object with
  `children` (a list of things), `before` and `after`.
- A Listing is not a thing: it has no `id` or `name`, because it is generated
  on demand and expires quickly.
- Page with five shared parameters:

  | Parameter | Meaning |
  |---|---|
  | `after` / `before` | Fullname of the item to anchor on. Send only one. |
  | `limit` | Most items to return. Default 25, maximum 100 on most listings. |
  | `count` | Items already seen. Optional, but helps the server decide whether to send `before` and `after`. |
  | `show` | `all` turns off per-user filters such as "hide links I voted on". |

- **No page numbers.** The docs say why: the content "changes so frequently"
  that only a slice anchored on a known item is stable.
- Fetch the first page without `after`, then pass back the `after` you were
  given. `null` means there is no next page.

### Batch reads

- Look objects up in bulk by fullname: `GET /api/info?id=t3_a,t1_b` returns a
  Listing of the links, comments and subreddits named; `GET /by_id/{names}`
  does the same for links.
- Say it in the rules: "Requests for multiple resources at a time are always
  better than requests for single-resources in a loop."
- Return omitted comment subtrees as `more` stubs, and fill them with
  `GET /api/morechildren` (`link_id`, `children`, up to 100 at a time). Allow
  one such request at a time per client and return an error for more.

### Authentication

- Require OAuth 2. Bearer-token calls go to `https://oauth.reddit.com`, not the
  website host.
- Get tokens from `https://www.reddit.com/api/v1/access_token` with HTTP Basic:
  `client_id` as the user, `client_secret` (or an empty string for installed
  apps) as the password, and form-encoded grant parameters in the body.
- Name three app types by whether they can keep a secret: **web app** (yes),
  **installed app** (no, so no secret is issued), **script** (yes, but only for
  the developer's own account).
- Tokens last one hour. Ask for `duration=permanent` to get a `refresh_token`.
- Support app-only access: `client_credentials` for confidential clients, and
  `https://oauth.reddit.com/grants/installed_client` with a 20–30 character
  `device_id` for installed apps (`DO_NOT_TRACK_THIS_DEVICE` opts out of
  tracking).
- Tag every endpoint with the one scope it needs (`identity`, `read`,
  `submit`, `vote`, `modposts` ...) and serve the list at `GET /api/v1/scopes`;
  an unknown scope there returns `400`.

### User-Agent as identity

- Require a unique, descriptive `User-Agent` in a fixed format:

  ```http
  User-Agent: android:com.example.myredditapp:v1.2.3 (by /u/kemitche)
  ```

  that is, `<platform>:<app ID>:<version string> (by /u/<reddit username>)`.
- The version lets you block one broken release of a client without blocking
  the client.
- Throttle generic agents (`Python/urllib`, `Java`) hard, and ban clients
  that pretend to be a browser or another bot.

### Rate limits

- 60 requests per minute per OAuth client.
- Report usage on every response:

  ```http
  X-Ratelimit-Used: 12
  X-Ratelimit-Remaining: 48
  X-Ratelimit-Reset: 37
  ```

  `Reset` is the approximate number of **seconds until the period ends**, not a
  timestamp, so clients need not trust their clocks.

### Writes

- Writes are `POST`s of form parameters to verb-named endpoints:
  `/api/submit`, `/api/comment`, `/api/vote` (`dir` of `1`, `0` or `-1`),
  `/api/lock`, `/api/save`.
- Pass `api_type=json` to get a JSON response.
- Document limits next to the parameter: `title` up to 300 characters,
  `flair_text` up to 64.

---

## Recognisable markers

1. Type-prefixed base-36 fullnames: `t1_`, `t3_`, `t5_`.
2. `kind` + `data` around every object, and `"kind": "Listing"` around lists.
3. `after` / `before` anchored on a fullname, with `limit` up to 100.
4. A `User-Agent` of the form `platform:appid:version (by /u/name)`.
5. `X-Ratelimit-Reset` counting down in seconds.

---

## Do not copy

- **HTML-escaped JSON.** For legacy reasons every JSON body has `<`, `>` and
  `&` replaced with `&lt;`, `&gt;` and `&amp;` unless the client adds
  `raw_json=1`. Escape at render time, never in the API.
- **Modhashes.** A CSRF token (`X-Modhash` header or `uh` parameter) that exists
  for cookie sessions and is not needed with OAuth. Do not build cookie auth
  into an API.
- **Two creation times.** `created` (local epoch seconds) next to
  `created_utc`, both floats with a fraction that is always zero. Send one UTC
  timestamp, as ISO 8601.
- **Paired verb endpoints.** `/api/lock` and `/api/unlock`, `/api/save` and
  `/api/unsave`, `/api/marknsfw` and `/api/unmarknsfw`. Make the state a field
  and update it.
- **JSON on request only.** `api_type=json` should be the default, not a flag.
- **No versioning.** The wiki says changes "can happen without warning" and
  points to a forum for announcements. Version the API and announce changes in
  the API itself.

---

## Sources

Reddit API documentation, read 2026-12-29:
[API rules (archived wiki)](https://github.com/reddit-archive/reddit/wiki/API) ·
[JSON objects (archived wiki)](https://github.com/reddit-archive/reddit/wiki/JSON) ·
[OAuth2 (archived wiki)](https://github.com/reddit-archive/reddit/wiki/OAuth2)

The generated API reference at `https://www.reddit.com/dev/api` was read with
`curl` on 2026-12-29 and is the source for the listing parameters, fullname
prefixes, `raw_json`, modhashes and the endpoint details. It is given as plain
text rather than a link because Reddit refused the documentation fetcher, and
it may refuse a link checker too.

Not verified: anything against the live API. Not established: the error
response shape (the reference does not describe a common error envelope or the
HTTP statuses used), whether the archived wiki's 60-requests-per-minute figure
is still current under the newer Data API terms, and whether `t6_` awards are
still issued. The `X-Ratelimit-*` values in the example are illustrative.
