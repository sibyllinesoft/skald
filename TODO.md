**TL;DR:** Keep Skald as a sidecar wrapper; add a lightweight REST **skald-log** collector and an async emitter. Batch POST events to `/v2/events`, land in SQLite (WAL) + daily Parquet, and expose simple query/export endpoints. That’s a strong local/dev loop now with a clean path to real analytics later—no gateway.

**Idea → mechanism.** You already intercept tool calls, mint `trace_id`, invite feedback, and persist runs/feedback with redaction and TTL cleanup—via `SurveyingProxy`, `SQLiteStorage`, and CLI ops. Extend that to a **trace/event stream**: emit `tool_run_started|finished|error|feedback_submitted` (link by `trace_id`) with richer IDs and timing. Keep inline persistence optional; prefer **fire-and-forget** batching to a local REST collector for minimal coupling. Arbiter contracts already push you toward strict schemas and non-breaking changes—version the event payload (`schema_version=2`).

**REST API (collector).**

* **Endpoints:** `POST /v2/events` (batch NDJSON or JSON array), `GET /v2/health`, `POST /v2/export/parquet` (optional trigger), `GET /v2/stats` (mini ops). Keep feedback as just another `event_type`.
* **Headers & limits:** `Content-Type: application/json`, accept `Content-Encoding: gzip`; cap \~128 KB per batch; return `413` with `maxBatchBytes` to hint split size; `429/503` for backpressure with `Retry-After`.
* **Idempotency:** client sends `event_id` (UUIDv7); server de-dupes on `(tenant_id,event_id)`.
* **Auth:** none for local dev; bearer token later (no need for mTLS yet).
* **Response shape:** `{accepted: N, rejected: M, errors:[{idx,reason}]}`—simple to code against.

**Emitter behavior (in `SurveyingProxy`).**

* **Buffer + flush:** ring buffer; flush every `flush_ms` or `batch_size` (e.g., 64). On `413`, split batch; on `429/503`, exponential backoff.
* **Drop policy:** under sustained failure, drop neutral-success events first; never drop errors or “invite\_feedback=true” (ties directly to your refinement loop).
* **Fallback queue:** durable local spill (tiny SQLite or append-only log file) drained by the flusher when the collector recovers.
* **Fields to add (v2):** `span_id, parent_span_id, agent_session_id, mcp_id, tool_version, model_id (if known), tenant_id`; timing `{t_request, t_upstream_start, t_upstream_end, t_response}` → breakdown `{queue_ms, network_ms, server_ms, serialize_ms}`; sizes `{in_bytes, out_bytes}`; `error_class, error_code`; `redaction_rule_id` alongside your existing `args_redacted`.

**Collector storage & analytics.**

* **SQLite (OLTP):** enable WAL; single writer via batched `executemany`; indexes on `(tenant_id, tool_name, t_request DESC)` and `(trace_id)`; keep your TTL cleanup pattern.
* **Parquet (OLAP):** async writer rolls files by day and tenant: `parquet/dt=YYYY-MM-DD/tenant_id=…/*.parquet`. That gives you DuckDB/Polars locally, and a straight lift to S3 + ClickHouse/Trino later—no schema rewrite.
* **Queries you unlock:** fleet P95/99 by tool/MCP over time; error-rate by MCP version; invite→submitted feedback funnel using your existing `tool_feedback.valid` flag.

**Next steps (order matters).**

1. **Schema v2 & adapters:** add IDs/timing fields to `ToolRunMetadata` family with `schema_version=2`; keep v1 writes for compatibility.
2. **Emitter module:** `SkaldEmitter` with config `{endpoint, batch_size, flush_ms, max_batch_bytes, backoff}`; wire to `SurveyingProxy.call_tool` and `feedback.report` paths.
3. **Collector MVP:** asyncio REST service (`/v2/events` only), validate with your Pydantic models, WAL SQLite writes, basic metrics (emitted/accepted/dropped) and `GET /v2/health`.
4. **Parquet job:** background task rotating daily; ship `skald export parquet` CLI to backfill from SQLite if needed.

This stays true to your current design, requires no gateway, and gives you the analytics backbone to actually refine MCP tools—while keeping the local dev story frictionless and the production path obvious.
