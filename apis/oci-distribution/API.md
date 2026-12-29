# API.md — OCI Distribution Specification

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will design content-addressed storage APIs the way container
> registries do: immutable blobs named by their hash, mutable tags pointing at
> them, and resumable uploads through server-issued session URLs.
>
> **Pick this style when** your API stores large, immutable artefacts — images,
> models, packages, datasets, build outputs — that clients deduplicate, verify
> and upload in pieces. Or when you are building a registry: then this is not
> a style but the contract `docker`, `podman`, `oras` and every other OCI
> client already speaks.
>
> **Do not pick it when** your resources are mutable records with fields to
> edit. Content addressing makes every change a new object.
>
> **Pair it with** `apis/rfc8288` for its `Link`-header pagination, which this
> spec uses.

## Identity in one line

`/v2/<name>/blobs/<digest>` and `/v2/<name>/manifests/<reference>`: everything
is addressed by `sha256:` digest, tags are pointers, and pushes are
`POST`-for-a-session, `PATCH` chunks, `PUT ?digest=` to commit.

---

## Rules

### Discovery and naming

- `GET /v2/` returns `200` if you implement the spec. Use it for the auth
  challenge too (`401`).
- Repository `<name>` MUST match
  `[a-z0-9]+((\.|_|__|-+)[a-z0-9]+)*(\/[a-z0-9]+((\.|_|__|-+)[a-z0-9]+)*)*`:
  lowercase, slash-separated path components.
- Keep host + `/` + `<name>` under 255 characters; many clients cap it there.
- A tag MUST match `[a-zA-Z0-9_][a-zA-Z0-9._-]{0,127}` — at most 128
  characters.
- `<reference>` is a digest or a tag, nothing else.

### Endpoints

| ID | Method | Path | Success | Failure |
|---|---|---|---|---|
| end-1 | `GET` | `/v2/` | `200` | `404`/`401` |
| end-2 | `GET`/`HEAD` | `/v2/<name>/blobs/<digest>` | `200` | `404` |
| end-3 | `GET`/`HEAD` | `/v2/<name>/manifests/<reference>` | `200` | `404` |
| end-4a | `POST` | `/v2/<name>/blobs/uploads/` | `202` | `404` |
| end-4b | `POST` | `/v2/<name>/blobs/uploads/?digest=<digest>` | `201`/`202` | `404`/`400` |
| end-5 | `PATCH` | `/v2/<name>/blobs/uploads/<reference>` | `202` | `404`/`416` |
| end-6 | `PUT` | `/v2/<name>/blobs/uploads/<reference>?digest=<digest>` | `201` | `404`/`400` |
| end-7 | `PUT` | `/v2/<name>/manifests/<reference>` | `201` | `404`/`413` |
| end-8b | `GET` | `/v2/<name>/tags/list?n=<integer>&last=<tagname>` | `200` | `404` |
| end-9 | `DELETE` | `/v2/<name>/manifests/<reference>` | `202` | `404`/`400`/`405` |
| end-10 | `DELETE` | `/v2/<name>/blobs/<digest>` | `202` | `404`/`400`/`405` |
| end-11 | `POST` | `/v2/<name>/blobs/uploads/?mount=<digest>&from=<other_name>` | `201`/`202` | `404` |
| end-12a | `GET` | `/v2/<name>/referrers/<digest>` | `200` | `404`/`400` |
| end-13 | `GET` | `/v2/<name>/blobs/uploads/<reference>` | `204` | `404` |

### Content addressing

- A blob's identity **is** its digest (`sha256:...`). `GET` by digest MUST
  return exactly those bytes; clients SHOULD verify the body against the
  digest they asked for.
- `HEAD` on a blob or manifest answers "do you have it?" with `200` or `404`
  and SHOULD carry `Content-Length` and the digest. Clients call it before
  uploading, so de-duplication is free.
- Support `Range` on blob `GET` (RFC 9110) so pulls resume.
- Store manifests in **the exact bytes** the client pushed. Re-serialising
  changes the digest.
- Delete returns `202 Accepted`. If deletion is disabled, return `400` or `405`.

### Pushing a blob: sessions

1. `POST /v2/<name>/blobs/uploads/` → `202 Accepted` with
   `Location: <location>`. The location MUST contain a UUID for the session
   and MAY point at another server (a signed storage URL is fine).
2. Upload, either whole or in chunks.
3. `PUT <location>?digest=<digest>` closes the session → `201 Created` with
   `Location: <blob-location>`. The digest is of the **whole** blob.

Clients use `Location` exactly as returned — it may carry critical query
parameters — and never assemble it themselves.

Chunked upload:

```http
PATCH <location>
Content-Type: application/octet-stream
Content-Range: 0-1048575
Content-Length: 1048576

<bytes>
```

- Each chunk returns `202` with `Location` and `Range: 0-<end-of-range>`; the
  next chunk uses the new `Location`.
- Ranges are inclusive, start at `0`, match `^[0-9]+-[0-9]+$`, and MUST be in
  order. Out of order is `416 Requested Range Not Satisfiable`.
- After a `416`, `GET <location>` returns `204` with the current `Range`, so
  the client resumes from the right byte.
- Advertise a minimum chunk size with `OCI-Chunk-Min-Length` on the `POST`
  response. The `POST` that starts a chunked upload carries `Content-Length: 0`.
- Single-request upload: `POST .../uploads/?digest=<digest>` with the body.
  If you do not support it, answer `202` with a `Location` and the client
  falls back to `POST` then `PUT`.
- Cross-repository mount: `POST .../uploads/?mount=<digest>&from=<other>`
  returns `201` if mounted, or `202` and a session if not.

### Manifests

- `PUT /v2/<name>/manifests/<reference>` with `Content-Type` equal to the
  manifest's `mediaType`, e.g. `application/vnd.oci.image.manifest.v1+json`,
  and no parameters on it.
- Return `201` with `Location`. Support at least 4 MB; reject larger with
  `413`.
- The manifest MUST reference every blob in the object. You MAY reject one that
  references unknown blobs, with `MANIFEST_BLOB_UNKNOWN`.
- Accept a manifest whose `subject` does not exist yet, so referrers can be
  pushed before what they refer to. If you implement the referrers API,
  answer such a push with `OCI-Subject: <subject digest>`.
- On `GET`, honour `Accept` for content negotiation and return the stored
  type in `Content-Type`.

### Listing

- Tags: `GET /v2/<name>/tags/list` → `{"name": "<name>", "tags": [...]}` in
  lexical order.
- Paginate with `n` (page size) and `last` (the **tag value** to start after,
  never an index), plus `Link: <...>; rel="next"` when more exist. `n=0`
  returns an empty list and no `Link`.
- Referrers: `GET /v2/<name>/referrers/<digest>` returns an image index
  (`Content-Type: application/vnd.oci.image.index.v1+json`) of descriptors
  whose `subject` is that digest, with `artifactType` and `annotations`.
  Never `404` if you support the API — an empty `manifests` list instead.
  Filter with `?artifactType=`.

### Errors

A JSON error body MUST be:

```json
{
  "errors": [
    { "code": "BLOB_UNKNOWN", "message": "blob unknown to registry", "detail": {} }
  ]
}
```

- `code` is UPPERCASE_WITH_UNDERSCORES from a closed list: `BLOB_UNKNOWN`,
  `BLOB_UPLOAD_INVALID`, `BLOB_UPLOAD_UNKNOWN`, `DIGEST_INVALID`,
  `MANIFEST_BLOB_UNKNOWN`, `MANIFEST_INVALID`, `MANIFEST_UNKNOWN`,
  `NAME_INVALID`, `NAME_UNKNOWN`, `SIZE_INVALID`, `UNAUTHORIZED`, `DENIED`,
  `UNSUPPORTED`, `TOOMANYREQUESTS`.
- `message` and `detail` are optional; `detail` is arbitrary JSON.

### Warnings

- Send advisories as `Warning: 299 - "This image is deprecated and will be
  removed soon."` — code `299`, agent `-`, no date, at most 4096 bytes total.
- Clients show warnings to the user and MUST NOT act on them automatically.

---

## Recognisable markers

1. Digest-addressed paths: `/v2/<name>/blobs/sha256:...`.
2. Upload sessions: `202` + `Location`, `PATCH` with `Content-Range`, `PUT
   ?digest=` to commit.
3. `HEAD` for existence checks before every upload.
4. `{"errors": [{"code": "MANIFEST_UNKNOWN", ...}]}` with shouting codes.
5. Vendor media types as `Content-Type`:
   `application/vnd.oci.image.manifest.v1+json`.

---

## Do not copy

- **`Docker-Content-Digest` and `Docker-Distribution-API-Version`.** Legacy
  Docker headers; the spec says clients SHOULD NOT depend on them. In your own
  API, use RFC 9530's `Content-Digest`/`Repr-Digest` or an `ETag` that is the
  digest.
- **`/v2/` as the version.** It is the Docker Registry V2 protocol's prefix,
  kept for compatibility, not a versioning scheme to copy.
- **The referrers tag schema** (`sha256-<hex>` tags as a fallback index).
  Clients race to update it; the spec admits it can lose data. It exists for
  registries without the referrers API.
- **`last` + `n` pagination by itself.** Older registries omitted `Link`;
  clients that stop when a page is short miss data. Always send `Link`.
- **`Content-Range` without `bytes=`.** The chunk range syntax here is
  `0-1023`, not HTTP's `bytes 0-1023/*`. Do not mix it with real range
  requests in your own API.
- **Schema1-era error codes** like `TAG_INVALID` and `MANIFEST_UNVERIFIED`,
  which clients may still meet from old registries.

---

## Sources

Read 2026-12-29:

- [OCI Distribution Specification v1.1.1](https://github.com/opencontainers/distribution-spec/blob/v1.1.1/spec.md)
  (latest release, 29 January 2025) — Historical context and legacy Docker
  headers/codes, Definitions, Pull, Push (monolithic, single POST, chunked,
  mount, manifests, subject), Content Discovery (tags, referrers), Content
  Management, Backwards Compatibility (referrers tag schema), API (endpoints,
  error codes, warnings).
- [Release list](https://github.com/opencontainers/distribution-spec/releases)
  via the GitHub API, to confirm v1.1.1 is the latest release.

Also read: `spec.md` on the `main` branch, which adds unreleased items
(`?digest-algorithm=`, multiple `?tag=` on manifest push) that are deliberately
not included above.

Not verified:

- Authentication (the token flow behind the `401` from `/v2/`) is outside the
  spec and was not read.
- `content-negotiation.md` and the OCI Image Spec (manifest, index, descriptor
  formats) were not read; field names used here (`mediaType`, `artifactType`,
  `subject`, `annotations`) are as they appear in the distribution spec.
- [RFC 9530, Digest Fields](https://www.rfc-editor.org/rfc/rfc9530.html) was
  checked only for the names `Content-Digest` and `Repr-Digest`, not read in
  full.
