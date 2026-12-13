# Kafka publish/subscribe sample

Implement a dedicated authenticated endpoint that publishes a message and a separate
worker that logs it. Keep registration and other existing use cases unchanged.

## HTTP and event contract

Expose `POST /v1/messages` as agreed. The existing v1 router is mounted at
`/api/v1`. Register the sample route explicitly at the agreed path without
changing existing routes. Reuse the bearer-token dependency in
`app/infra/api/dependencies/auth.py`.

1. Accept JSON such as `{"text":"hello"}`. Require a nonblank string.
   Reject invalid input using the existing validation conventions. Unauthorized
   requests return 401. Neither case should publish anything.
2. Generate a UUID in the publish use case. Publish one UTF-8 JSON record to
   the configured sample topic. For example,
   `{"id":"7a85e39e-7af5-4ed7-97c1-1d3b53af8f64","text":"hello"}`.
3. Wait for broker acknowledgement before returning HTTP 202 with
   `{"id":"7a85e39e-7af5-4ed7-97c1-1d3b53af8f64"}`. Consumer progress
   does not affect the response.
4. Return 503 if publishing is unavailable or acknowledgement times out.
   Bound the wait. A timeout can leave delivery uncertain, so a client retry
   may produce another message.

## Architecture

- In `app/core`, define the message DTO, asynchronous publisher port, publish
  use case and transport-independent publication failure. Keep Kafka types,
  offsets and HTTP status codes in infrastructure.
- In `app/infra`, implement the Kafka publisher and consumer adapters. Wire
  the publisher through the existing FastAPI dependency and lifespan patterns.
  Share the producer across requests and close it on shutdown.
- Run the consumer in its own process and Compose service. Decode and validate
  records before invoking the message handler. Use the repository logger to
  emit the ID and text as structured fields. Treat text as untrusted input.
  Document that sample text appears in logs and should contain no secrets.
- Configure broker addresses, topic and consumer group through the existing
  settings mechanism. Use one shared topic and a stable group across worker
  replicas. Include a real Kafka broker in local Compose and document startup,
  authentication, a sample request and how to find its ID in worker logs.

## Startup and delivery

Both processes independently ensure the topic exists through Kafka Admin.
Treat an already-existing topic as success, including concurrent creation.
Do not depend on broker auto-creation. Retry transient setup failures with
bounded backoff. Allow API startup and unrelated routes to proceed during
an outage. Publishing should recover automatically once Kafka is ready.

A fresh consumer group should read from the earliest retained offset so the
worker can start after the producer. Disable automatic commits. Process each
partition in order and commit only after successful logging. Retry transient
failures without committing past the failed record. For malformed JSON or
invalid message fields, warn with record metadata, skip the record and advance
its offset. A crash between logging and committing can cause duplicate logs.
On shutdown, stop polling and close clients without committing unfinished work.

## Acceptance tests

Use unit tests for use cases, acknowledgement timing, error mapping, retry
and commit decisions. Follow `tests/integration/conftest.py` for real Kafka
via Testcontainers. Isolate topics and groups per test. Use bounded waits for
observable results and clean up clients even on failure.

| Scenario | Evidence |
| --- | --- |
| Producer alone | An authenticated POST returns 202. An independent Kafka reader verifies the exact ID and text on the automatically created topic. |
| Consumer alone | Start the worker on a missing topic. An independent producer sends a record. Verify the worker log and committed offset. |
| Round trip | Run the API and actual worker against the same broker. Match the returned ID and submitted text in worker logs. |
| Startup order | Exercise API first, worker first and concurrent setup with broker auto-creation disabled. Verify delivery in each case. |
| Outage | Start with Kafka unavailable. Verify an unrelated route works and publishing returns 503. Restore Kafka and verify delivery without restarting either process. |
| Invalid requests | Missing or invalid credentials and invalid bodies produce no records. |
| Invalid records | Send malformed data followed by a valid record in the same partition. Verify a warning, successful logging of the valid record and offset advancement. |

Run the repository's lint, type and test checks, including the Kafka integration
tests in CI. Keep this sample independent of database migrations and user events.
