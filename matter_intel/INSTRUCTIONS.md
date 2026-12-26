# Matter Intelligence — Data Infrastructure Engineer

This is a 55-minute working interview: 15 minutes of independent Python, 25 minutes
of agent-assisted building, and 15 minutes of diagnosis and discussion. We will 
move to diagnosis at minute 40 even if the build is incomplete. Explain your reasoning
as you work.

## Part 1 — Reconcile a telemetry batch (15 minutes, solo)

Do not use an AI agent or internet search. Use Python 3.9+ and the standard
library. Implement `prepare_batch(records)` in `pipeline_exercise.py`.

The supplied `validate_record` helper owns all field validation; use it unchanged.
Each input is a dictionary. The batch fits in memory. Valid records contain a
nonblank `sensor_id`, an integer `timestamp_ms` (Unix milliseconds), and a finite
numeric `temperature_1`. Extra fields are allowed. The helper returns a shallow
copy for a valid record, or `None`. You do not need to implement timestamp parsing.

Return `(accepted, rejected)`, two lists with these rules:

1. Validate each record before considering its identity. An invalid record must
   not reserve an identity or prevent processing subsequent records.
2. Identity is `(sensor_id, timestamp_ms)`. Keep the first valid occurrence in
   input order. Reject subsequent valid occurrences, even if temperatures differ.
3. Sort accepted records by `(timestamp_ms, sensor_id)` ascending. Preserve extra
   fields. Do not mutate the input list or its dictionaries/nested values.
4. Return rejections in input order, as dictionaries containing exactly `index`
   (zero-based input position) and `reason` (`"invalid"` or `"duplicate"`).
5. Empty input returns two empty lists. A shallow copy is sufficient; no recursive
   copying is required.

Run `python3 pipeline_exercise.py`. Add two meaningful tests of your own in
`candidate_tests()`. The supplied examples are a sanity check, not a complete
specification of test coverage. Be ready to explain time and space complexity.

## Part 2 — Build a local telemetry system (25 minutes building)

You may now use an AI coding agent and internet access.

You receive `telemetry.proto`, generated Python bindings `telemetry_pb2.py`,
`requirements.txt`, and `sample.bin`. Install the provided protobuf dependency
if using Python. Other languages/stacks are allowed. The sample contains six
points from `2026-08-31T04:55:10Z` through `2026-08-31T04:56:00Z`, including two
values strictly above 45°C and one exactly equal to 45°C.

Build a system that:

1. Watches a configurable raw telemetry directory for existing and newly arriving
   `.bin` files. Default to `./raw_telemetry/`; polling is fine. Each file is one
   serialized `telemetry.v1.TelemetryBatch`, not a stream of separate messages.
   Producers write elsewhere and atomically rename completed files into this
   directory. Files are immutable after arrival; ignore non-`.bin` files.
2. Parses and durably stores points locally. For this exercise there is exactly
   one sensor stream, and the full timestamp (seconds plus nanoseconds) uniquely
   identifies a point. Keep the first persisted occurrence of a timestamp.
   Replays, renamed copies, overlapping batches, and restarts must not duplicate
   points or their exceedance records. Late points are accepted.
3. Supports a machine-readable query over any requested subset of the five
   schema fields and a UTC timestamp interval `[start, end)` (inclusive start,
   exclusive end), sorted by timestamp ascending. Reject unknown requested
   fields with a clear error. An HTTP endpoint, CLI, or documented database query
   is acceptable. For interviewer checks, provide a way to export JSON arrays of
   rows; represent timestamps as timezone-qualified ISO-8601 strings.
4. Stores one exceedance record for each accepted point whose `temperature_1`
   is strictly greater than 45°C. Include its timestamp in a distinct durable,
   independently queryable table, collection, or measurement. Logs alone do not
   satisfy this requirement. Keep telemetry and exceedance results consistent.
5. Runs a local telemetry UI that displays ingested values over time. Demonstrate
   `temperature_1` versus timestamp and a way to inspect latitude/longitude for
   the selected interval. A simple functional UI is sufficient.
6. Rejects a malformed protobuf file as a whole, without persisting any of its
   points. Record a useful error identifying the file and continue ingesting
   later files. Quarantine or mark failures to avoid an endless retry/log loop.

Use one documented command to start the complete system locally. Containers are
allowed; paid or hosted services are not. Provide a short README describing setup,
startup, query/export commands, the exceedance query, reset procedure, and important
tradeoffs. Reset must clear both persisted data and ingestion bookkeeping.

Demonstrate sample ingestion, a range query selecting `timestamp`, `latitude`,
`longitude`, and `temperature_1`, the independent exceedance query, and the UI.
The full fixture query interval is `[2026-08-31T04:55:10Z, 2026-08-31T04:57:10Z)`.
Document your ingestion polling/settling interval so checks wait for completion.

## Part 3 — Diagnose and improve (15 minutes, agent allowed)

The interviewer will introduce replayed data, overlapping/late points, one truncated
file, and a valid follow-up batch. These exercise the contracts above. Do not edit 
supplied fixtures or checks. You may change your implementation and add your own tests.

Before each check, predict the outcome. When a check fails, establish the cause,
review the relevant code and proposed fix, and rerun the failing check. If all
checks pass, demonstrate a focused test or explain the remaining failure modes.

Be ready to explain what you would change for production.
