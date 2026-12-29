# API.md — Confluent Kafka REST API v3 style

> Drop this file in your repo root (or `docs/API.md`) and point your coding
> agent at it. It will design an admin and produce API over a cluster-shaped
> system the way Confluent's REST Proxy v3 does: typed resources with `kind`,
> `self` links and resource names, nested under the cluster they belong to.
>
> **Pick this when** you expose infrastructure — clusters, brokers, topics,
> partitions, configs, ACLs — over HTTP, and you want every resource to say
> what it is, where it lives and how to reach its children.
>
> **Do not pick it when** you need high-volume streaming consumption. The v3
> API covers administration and producing; the consuming API in this product
> is still v2's stateful consumer instances, which you should not copy (see
> below).

## Identity in one line

Every object has a `kind` and `metadata.self`; lists are `{kind, metadata,
data}`; children are linked as `{related}`; non-CRUD actions are `:verbs`; and
errors are a numeric `error_code` plus `message`.

---

## Rules

### URLs

- Nest by ownership, starting at the cluster: `/v3/clusters/{cluster_id}/topics/{topic_name}/partitions/{partition_id}`.
- Use `-` as a wildcard segment for "all of this level":
  `GET /v3/clusters/{cluster_id}/topics/-/configs` lists configs for every
  topic, and `.../topics/-/partitions/-/reassignment` lists every ongoing
  reassignment.
- Put actions that are not create, read, update or delete after a colon on the
  collection: `POST .../configs:alter`, `POST .../acls:batch`,
  `POST .../brokers:delete`, `POST .../mirrors:promote`.
- Document where the API is mounted. Confluent mounts the same API at
  `/kafka/v3/...` when embedded in the broker and at `/v3/...` in the
  standalone proxy.

### Every resource describes itself

```json
{
  "kind": "KafkaTopic",
  "metadata": {
    "self": "https://pkc-00000.region.provider.confluent.cloud/kafka/v3/clusters/cluster-1/topics/topic-1",
    "resource_name": "crn:///kafka=cluster-1/topic=topic-1"
  },
  "cluster_id": "cluster-1",
  "topic_name": "topic-1",
  "is_internal": false,
  "replication_factor": 3,
  "partitions_count": 1,
  "partitions": {
    "related": "https://pkc-00000.region.provider.confluent.cloud/kafka/v3/clusters/cluster-1/topics/topic-1/partitions"
  },
  "configs": {
    "related": "https://pkc-00000.region.provider.confluent.cloud/kafka/v3/clusters/cluster-1/topics/topic-1/configs"
  }
}
```

- `kind` names the type in `PascalCase` with a product prefix: `KafkaCluster`,
  `KafkaTopic`.
- `metadata.self` is the absolute URL of the object.
- `metadata.resource_name` is a CRN, a path of `type=id` pairs used for
  authorization: `crn:///kafka=cluster-1/topic=topic-1`.
- Repeat the parent identifiers (`cluster_id`) on the child.
- Link every sub-collection as an object with one field, `related`, holding the
  absolute URL. Clients follow links instead of building URLs.
- Field names are `snake_case`; counts end in `_count`; booleans start `is_`.

### Lists

```json
{
  "kind": "KafkaTopicList",
  "metadata": {
    "self": "https://pkc-00000.region.provider.confluent.cloud/kafka/v3/clusters/cluster-1/topics",
    "next": null
  },
  "data": [ { "kind": "KafkaTopic", "...": "..." } ]
}
```

- The list's `kind` is the item kind plus `List`.
- Items go in `data`; `metadata.next` is the next page's URL, or `null`.

### Writes

- Create with `POST` to the collection and a flat body; answer `201 Created`
  with the new resource:

  ```json
  {
    "topic_name": "topic-X",
    "partitions_count": 64,
    "replication_factor": 3,
    "configs": [
      { "name": "cleanup.policy", "value": "compact" },
      { "name": "compression.type", "value": "gzip" }
    ]
  }
  ```

- Support a dry run with `"validate_only": true` in the body. A successful dry
  run returns `200 OK`, not `201`, so a client cannot mistake it for a create.
- Use `PATCH` for the one mutable property of an object
  (`{"partitions_count": 10}` on a topic), returning `200` with the object.
- Update a single config with `PUT .../configs/{name}` and `{"value": "gzip"}`;
  reset it with `DELETE`. Both return `204 No Content`.
- Change several configs in one request with `POST .../configs:alter`:

  ```json
  {
    "data": [
      { "name": "cleanup.policy", "operation": "DELETE" },
      { "name": "compression.type", "value": "gzip" }
    ],
    "validate_only": false
  }
  ```

  It returns `204`.
- `DELETE` a topic returns `204`.

### Producing records

`POST /v3/clusters/{cluster_id}/topics/{topic_name}/records`:

```json
{
  "partition_id": 1,
  "headers": [ { "name": "Header-1", "value": "SGVhZGVyLTE=" } ],
  "key":   { "type": "BINARY", "data": "Zm9vYmFy" },
  "value": { "type": "JSON", "data": { "foo": "bar" } },
  "timestamp": "2021-02-05T19:14:42Z"
}
```

- Key and value are each a typed envelope: `type` (`BINARY`, `JSON`, `STRING`,
  `AVRO`, and schema-backed types) plus `data`. Binary is base64.
- Schema-backed values may name `schema_id`, `schema_version`, `subject` or
  `subject_name_strategy` instead of embedding a schema.
- The response is a delivery report: `cluster_id`, `topic_name`,
  `partition_id`, `offset`, `timestamp`, and the `type` and `size` of key and
  value.
- With `Transfer-Encoding: chunked` the connection becomes a stream: records go
  in as concatenated JSON and delivery reports come back in the same order.

### Errors

```json
{
  "error_code": 40301,
  "message": "Request is not authorized"
}
```

- Two fields. `error_code` is either the HTTP status (`400`, `404`, `500`) or a
  five-digit refinement; in every documented example its first three digits
  are the HTTP status.
- The documented refinements include `40101` Kafka authentication failed,
  `40301` authorization failed, `40002` (for example "Topic 'my-topic' already
  exists."), `40035` unsupported version, `40403` unknown topic-partition or
  consumer instance, `50002` Kafka error, and `50003` **retriable** Kafka error.
- Make retriability machine-readable the same way: a distinct code that means
  "the same request may succeed later."
- Status codes in use: `400`, `401`, `403`, `404`, `413`, `415`, `422`, `429`,
  `5xx`.

### Content types

- v3 is plain `application/json` in both directions. Do not version through
  the media type.
- Accept weighted negotiation in `Accept`, so clients can prefer a newer API
  and fall back: `Accept: application/vnd.kafka.v2+json; q=0.9, application/json; q=0.5`.

---

## Recognisable markers

1. `"kind": "KafkaTopic"` and `"metadata": {"self": ..., "resource_name": "crn:///..."}`.
2. Sub-collections as `{"related": "<url>"}`.
3. `-` as a wildcard path segment.
4. Colon actions: `configs:alter`, `acls:batch`, `mirrors:promote`.
5. `{"error_code": 40301, "message": ...}` with five-digit refined codes.

---

## Do not copy

- **`200 OK` with failed records.** The produce API returns `200` even when
  individual records fail; the docs warn that relying on the status "can result
  in silent data loss." If one write per request is the norm, fail the request.
  If you must stream, make per-record failure impossible to miss.
- **Stateful consumer instances (v2).** `POST /consumers/{group}` returns a
  `base_uri` "tied to a specific REST Proxy instance"; every later call must
  reach that host. It defeats load balancing. Keep consumer state in the
  backing system, not in one HTTP server.
- **Media-type versioning (v2).**
  `application/vnd.kafka[.embedded_format].[api_version]+[serialization_format]`
  multiplies content types. v3 dropped it; so should you.
- **A different error body from the rate limiter.** The documented `429` is
  Jetty's HTML page, not the JSON error shape. Put every error, including
  throttling, through one formatter.
- **`error_code` that sometimes equals the status.** A client cannot tell
  whether `400` is a code or a fallback. Always emit a specific code.

---

## Sources

Confluent documentation, read 2026-12-29:
[API Reference for Confluent REST Proxy](https://docs.confluent.io/platform/current/kafka-rest/api.html)
(content types, errors, v2 consumers, and the v3 sections on clusters, configs,
topics, records and ACLs) ·
[Confluent REST Proxy overview](https://docs.confluent.io/platform/current/kafka-rest/index.html).

Not verified: how `metadata.next` is populated and which page-size parameters
exist, since every list example shows `"next": null`; the Confluent Cloud
variant of the API, which was not read separately; whether `configs:alter` is
atomic across entries (the docs say only "update or delete a set").
