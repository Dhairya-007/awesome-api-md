# API.md — Amazon S3 REST API style

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will design a blob or object storage API in the shape of the
> most-copied storage API there is: Amazon S3.
>
> **Pick this when** you are building storage that existing S3 tools and SDKs
> should be able to talk to, or when your resources really are opaque bytes
> under a key, with metadata in headers.
>
> **Do not pick it when** you are designing a JSON resource API. S3's XML
> bodies, `x-amz-` headers and query-string sub-resources are compatibility
> obligations, not a style to adopt for anything else. Request signing is
> covered separately in [aws-sigv4](../aws-sigv4/API.md).

## Identity in one line

Buckets as hostnames, keys as paths, bytes as the body, metadata as
`x-amz-meta-` headers, XML for everything else, and the `ETag` as the
integrity and concurrency handle.

---

## Rules

### Addressing

- Put the bucket in the hostname and the key in the path (virtual-hosted
  style):

  ```text
  https://amzn-s3-demo-bucket1.s3.us-west-2.amazonaws.com/puppy.png
  ```

- Path style, `https://s3.us-west-2.amazonaws.com/amzn-s3-demo-bucket1/puppy.png`,
  still works, but AWS announced its deprecation and then delayed it. Do not
  design new clients around it.
- A bucket name with dots does not match the TLS wildcard certificate in
  virtual-hosted style. Keep bucket names DNS-safe and dot-free.
- Wrong Region: path-style requests to the wrong endpoint get `301` with code
  `PermanentRedirect`; new buckets reached through the legacy global endpoint
  may get `307` while DNS settles.

### Objects are written whole

- `PUT /{key}` with the bytes as the body. "Amazon S3 never adds partial
  objects"; a success means the whole object was stored.
- You cannot `PUT` just new metadata. Change metadata by copying the object
  over itself with new values.
- User metadata travels as headers prefixed `x-amz-meta-`, is stored with
  lowercased keys, and is limited to 2 KB inside an 8 KB `PUT` header block.
- System metadata uses standard headers where one exists: `Content-Type`,
  `Content-Encoding`, `Cache-Control`, `Content-Disposition`.
- The response to a successful `PUT` is `200 OK` with an `ETag` and an empty
  body; with versioning enabled, also `x-amz-version-id`.

```http
PUT /my-image.jpg HTTP/1.1
Host: myBucket.s3.<Region>.amazonaws.com
Content-Type: text/plain
Content-Length: 11434
x-amz-meta-author: Janet
Expect: 100-continue

HTTP/1.1 200 OK
x-amz-id-2: LriYPLdmOdAiIfgSm/F1YsViT1LW94/xUQxMsF7xiEb1a0wiIOIxl+zbwZ163pt7
x-amz-request-id: 0A49CE4060975EAC
ETag: "1b2cf535f27731c974343645a3985328"
Content-Length: 0
```

### Integrity

- Accept `Content-MD5` (base64 of the 128-bit MD5) and reject a mismatch with
  `BadDigest` (`400`).
- Accept the newer `x-amz-checksum-*` headers (`crc32`, `crc32c`, `crc64nvme`,
  `sha1`, `sha256`, and others) and return the stored checksum.
- Treat the `ETag` as opaque. It is the MD5 only for single-part,
  unencrypted or SSE-S3 objects; after a multipart upload it is "not
  necessarily an MD5 hash."

### Conditional writes

Concurrency control uses standard HTTP preconditions on writes:

- `If-None-Match: *` on `PutObject`, `CopyObject` or `CompleteMultipartUpload`:
  write only if the key does not exist; otherwise `412 Precondition Failed`.
- `If-Match: "<etag>"`: write only if the current object has that ETag;
  otherwise `412`.
- A concurrent conflicting operation returns `409` with code
  `ConditionalRequestConflict`; retry the `PUT`, or restart the multipart
  upload from `CreateMultipartUpload`.
- Without a precondition, concurrent writers to one key resolve to last
  writer wins.

### Listing

`GET /?list-type=2` lists a bucket; use v2, which the docs recommend over the
original `ListObjects`.

| Parameter | Meaning |
|---|---|
| `prefix` | Only keys starting with this |
| `delimiter` | Roll keys up into `CommonPrefixes` at this character |
| `max-keys` | Up to 1,000; never more |
| `continuation-token` | Opaque token from the last page |
| `start-after` | Begin after this key |
| `encoding-type=url` | Percent-encode keys XML cannot carry |

- Results are in lexicographic key order for general purpose buckets.
- The response is a `ListBucketResult` with `IsTruncated`, `KeyCount`,
  `Contents` (`Key`, `LastModified`, `ETag`, `Size`, `StorageClass`) and, when
  truncated, `NextContinuationToken`. The token "is obfuscated and is not a real
  key."
- A delimiter gives directory-like browsing: each `CommonPrefixes` entry counts
  as one result against `max-keys`. Folders do not exist; prefixes do.

### Large objects: multipart upload

1. `CreateMultipartUpload` returns an `UploadId`. Metadata goes here.
2. `UploadPart` with `partNumber` (1 to 10,000) and `uploadId`; record each
   part's `ETag`. Re-uploading a part number overwrites it.
3. `CompleteMultipartUpload`, `POST /{key}?uploadId=...` with an XML list of
   `<Part><PartNumber>` and `<ETag>`, in ascending order.

- Every part except the last must be at least 5 MB (`EntityTooSmall`).
- Recommend multipart for objects of 100 MB or more.
- Uploads never expire on their own and their parts are billed until completed
  or aborted. Document `AbortMultipartUpload` and a lifecycle rule using
  `AbortIncompleteMultipartUpload`.

### Errors

An XML body under the `Error` root, plus request IDs in headers:

```xml
<?xml version="1.0" encoding="UTF-8"?>
<Error>
  <Code>AccessDenied</Code>
  <Message>Access Denied</Message>
  <RequestId>656c76696e6727732072657175657374</RequestId>
  <HostId>Uuag1LuByRx9e6j5Onimru9pO4ZVKnJ2Qz7/C1NPcfTWAtRPfTaOFg==</HostId>
</Error>
```

- `Code` is a string "meant to be read and understood by programs"; `Message`
  is English for humans, and sophisticated programs "are more likely to ignore"
  it. Branch on `Code`.
- Echo `x-amz-request-id` and `x-amz-id-2` on every response, and repeat them
  as `RequestId` and `HostId` in error bodies.

| Code | Status |
|---|---|
| `NoSuchBucket`, `NoSuchKey`, `NoSuchUpload` | `404` |
| `AccessDenied`, `SignatureDoesNotMatch`, `RequestTimeTooSkewed` | `403` |
| `BucketAlreadyExists`, `BucketNotEmpty`, `OperationAborted` | `409` |
| `PreconditionFailed` | `412` |
| `InvalidRange` | `416` |
| `InvalidArgument`, `MalformedXML`, `EntityTooLarge` | `400` |
| `MissingContentLength` | `411` |
| `InternalError` | `500` |
| `SlowDown`, `ServiceUnavailable` | `503` |

- `SlowDown` is S3's throttle: a `503`, not a `429`. A compatible service must
  send it; a new design should not.

---

## Recognisable markers

1. Bucket in the hostname, key as the path, raw bytes as the body.
2. `x-amz-meta-*` user metadata and `x-amz-request-id` / `x-amz-id-2` on every
   response.
3. `<Error><Code>NoSuchKey</Code>...` XML error bodies.
4. `?list-type=2` with `prefix`, `delimiter` and `continuation-token`.
5. Multipart uploads keyed by `UploadId`, with ETags per part.

---

## Do not copy

- **`200 OK` with an error inside.** `CompleteMultipartUpload` sends `200`
  headers early, keeps the connection alive with whitespace, and may then put
  an `<Error>` in the body. Clients must parse every `200`. Return the real
  status, or make the operation asynchronous.
- **`503 Slow Down` for rate limiting.** Use `429` with `Retry-After`
  ([RFC 6585](../rfc6585/API.md)).
- **XML bodies.** Every structured request and response body is XML in the
  `http://s3.amazonaws.com/doc/2006-03-01/` namespace. Accept and return JSON.
- **Sub-resources in the query string.** `?uploadId=` and `?list-type=2`
  overload one path with many operations. Give each operation its own
  path or method.
- **Region-specific legacy quirks.** `BucketAlreadyOwnedByYou` returns `409`
  everywhere except US East (N. Virginia), where re-creating an owned bucket
  returns `200`. Pick one behaviour.
- **`403` for a clock problem.** `RequestTimeTooSkewed` is a `403`. A `400`, or
  a `401` with `WWW-Authenticate`, says more.

---

## Sources

Amazon S3 documentation, read 2026-12-29:
[PutObject](https://docs.aws.amazon.com/AmazonS3/latest/API/API_PutObject.html) ·
[ListObjectsV2](https://docs.aws.amazon.com/AmazonS3/latest/API/API_ListObjectsV2.html) ·
[CompleteMultipartUpload](https://docs.aws.amazon.com/AmazonS3/latest/API/API_CompleteMultipartUpload.html) ·
[Error type and error codes](https://docs.aws.amazon.com/AmazonS3/latest/API/API_Error.html) ·
[conditional writes](https://docs.aws.amazon.com/AmazonS3/latest/userguide/conditional-writes.html) ·
[virtual hosting](https://docs.aws.amazon.com/AmazonS3/latest/userguide/VirtualHosting.html) ·
[multipart upload overview](https://docs.aws.amazon.com/AmazonS3/latest/userguide/mpuoverview.html) ·
[object metadata](https://docs.aws.amazon.com/AmazonS3/latest/userguide/UsingMetadata.html)

Not verified: the former error-responses page,
`https://docs.aws.amazon.com/AmazonS3/latest/API/ErrorResponses.html`, now
redirects to the API reference home, so the error body shape is taken from the
examples on the CompleteMultipartUpload page; which other storage services are
S3-compatible, and how closely, was not checked; the 5 GB single-`PUT` and
5 TB object limits are left out because the limits page was not read; directory
buckets (S3 Express One Zone) differ in ordering, delimiters and ETags and are
not covered.
