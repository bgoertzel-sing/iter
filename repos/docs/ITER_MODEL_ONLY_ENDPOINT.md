# Why Iter has a model-only mode for the /iter/v1 endpoint

Iter bots can reach Claude through the OpenClaw gateway's `/iter/v1` endpoint
(the protohive-iter-inference plugin). That plugin checks every request before
passing it on. An unmodified Iter request fails those checks with one of two
errors:

- `Invalid Iter inference request`
- `Expected Iter system instructions`

## What the fix does (repos/iter.py)

The mode is on when the base URL path ends in `/iter/v1`
(`ITER_MODEL_ONLY`). When it is on:

1. **System-message split.** Iter normally sends one system message containing
   prompt.txt, the transformations list and the memory files. In model-only
   mode `inference_messages()` splits it in two:
   - first, the stable instructions (prompt.txt plus the transformations list);
   - second, the changing part (the memory files).

   The plugin expects the stable instructions as their own system message. If
   a transformation has rewritten the prefix, the messages are sent unchanged.
2. **model_only requests.** `gateway_session_request(..., model_only=True)`
   never opens a gateway session. Each call sends the full message list, even
   if the older `ITER_GATEWAY_SESSION` flag is on. The endpoint serves only the
   model, not the gateway's agent session.
3. **Usage notes.** Each response's token usage goes to the hive route log
   (`HIVE_ROUTE_LOG`, via `_route_note`) as an `inference_usage` note: request key, completion id, served model, prompt
   and output tokens, and cache read/write tokens. This is separate from
   the usage log (`ITER_USAGE_LOG`, `.runtime/usage.jsonl`), which every
   Iter records since 9930e57.

Other base URLs behave exactly as before.

## Tests

`python3 repos/tests/test_gateway_session.py` checks the split, the
unchanged-if-rewritten case, and that a model_only request is never a session
request.

## History

ProtomegaTron ran this as an uncommitted change from 2026-12-03 onwards. It was
committed on top of iter 9930e57 for t-2026-12-22-iter-model-only-endpoint.
