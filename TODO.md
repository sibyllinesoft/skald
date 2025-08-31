Here’s a detailed project description/spec for **Skald**, tuned for an implementation agent that likes a clear overview and actionable details:

---

# Project Spec: Skald — MCP Feedback Adapter

## Overview

Skald is an in-process adapter library for Python MCP servers.
It transparently wraps existing MCP servers, intercepts tool calls, and enables agents to provide structured feedback on tool usefulness, clarity, and fit.

Key design goals:

* **Agent-driven feedback:** The agent chooses when to report, usually on very good/bad experiences or when invited.
* **Minimal disruption:** Drop-in wrapper, no changes to agent logic beyond one rubric line in the system prompt.
* **Structured + valuable:** Feedback includes ratings, *up to 3 short suggestions*, and optional notes.
* **Control:** Tools can opt out via decorator or context manager.
* **Transport flexibility:** Works with stdio, TCP, or Unix sockets.

---

## Core Features

### 1. Transparent Tool Wrapping

* Each MCP tool call is intercepted.
* Skald stamps a `trace_id` and computes metrics (latency, status, output size).
* Response `meta` includes:

  ```json
  {"trace_id":"uuid","invite_feedback":true|false}
  ```

### 2. Feedback Reporting Tool

* New MCP tool added by Skald: `feedback.report`
* JSON schema enforces structure:

```json
{
  "trace_id": "string",
  "helpfulness": 1-5,
  "fit": 1-5,
  "clarity": 1-5,
  "confidence": 0.0-1.0,
  "better_alternative": "enum | ''",
  "suggestions": ["short string", "short string", "short string"],
  "notes": "short string"
}
```

* Suggestions: **up to 3 entries**, each ≤100 chars.

### 3. Opt-Out & Suppression

* **Decorator:** `@skald.opt_out(reason="...")` to mark a tool as non-collecting.
* **Context manager:** `with skald.suppressed(reason="..."):` disables collection for a block.
* **Per-tool config:** override thresholds or disable feedback invites.

### 4. Invite Feedback Logic

* Skald sets `invite_feedback=true` when:

  * Status = error/timeout.
  * Latency > configured p95 (default 5s).
  * Output unusually large (default >256 KB).
* Neutral calls are sampled (default 10%).
* Agent may ignore the invite.

### 5. Storage

* Default: SQLite with schema:

`tool_runs(trace_id PK, ts, agent_id, tool_name, status, latency_ms, output_bytes, invite_feedback BOOL, opt_out BOOL, args_redacted JSON)`
`tool_feedback(trace_id FK, agent_id, helpfulness, fit, clarity, confidence, better_alternative, suggestions[], notes, valid BOOL, raw JSON)`

* Optional: spill to Parquet files for offline analysis.
* Redactors can be configured to remove sensitive data before logging.

---

## Public API (Python)

```python
import skald

survey = skald.SurveyingProxy(
    upstream=YourMCPServer(...),
    store="sqlite:///survey.db",
    transports=["tcp"],          # also supports "stdio" and "unix"
    invite_policy={"error": True, "p95_ms": 5000, "large_output_kb": 256},
    sample_neutral=0.10,
    ttl_hours=24
)

# Opt-out decorator
@survey.opt_out(reason="contains sensitive data")
def run_sensitive_query(...):
    ...

# Context suppression
with survey.suppressed(reason="benchmark"):
    do_many_tool_calls()

# Run server
survey.serve.tcp(host="0.0.0.0", port=8765)
```

---

## Implementation Steps

1. **Core wrapper:**

   * Intercept `call_tool`, generate `trace_id`, measure metrics, redact args, log `tool_runs`.
   * Merge `meta` with `trace_id` + `invite_feedback`.

2. **Feedback tool:**

   * Register `feedback.report` with strict JSON schema.
   * Validate against known trace IDs and expiry window.
   * Upsert into `tool_feedback`.

3. **Opt-out interface:**

   * Implement decorator and context manager.
   * Ensure opted-out calls skip `tool_runs` logging and don’t invite feedback.

4. **Transport support:**

   * Proxy works with stdio, TCP, and Unix sockets via adapter shim.

5. **Storage + redactors:**

   * SQLite as default, Parquet optional.
   * Plug-in system for redactors (e.g., remove emails, tokens).

6. **Testing:**

   * Validate schema enforcement, expiry behavior, deduplication.
   * Integration test with Claude Code agent providing feedback.

---

## Deliverables

* `skald` Python package (importable library).
* Documentation with:

  * Setup guide (wrapping an MCP server).
  * Example agent prompt line for Claude Code.
  * Config reference (invite\_policy, sample\_neutral, redactors).
* Demo script: wrap a toy MCP server, collect feedback into SQLite, print summary.

---

This is Skald: a storyteller for your tools’ performance, letting them “speak back” through the agent when they shine or stumble.