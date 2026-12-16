"""Each model call's usage goes to ITER_USAGE_LOG as one JSON line (USAGE_LOG): the gateway's Anthropic-style
fields when it gives them, else OpenAI-style prompt/cached tokens; the larger of the parts and total_tokens; nothing
for a response without usage; the file moved to .1 past its size limit; a write that fails never fails the call.

    python3 repos/tests/test_usage_log.py
"""
import ast
import json
import os
import tempfile
import threading
import time
from pathlib import Path
from types import SimpleNamespace as NS

src = (Path(__file__).resolve().parent.parent / "iter.py").read_text()
tree = ast.parse(src)
wanted = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in ("usage_row", "record_usage")]
assert len(wanted) == 2
tmp = Path(tempfile.mkdtemp())
log = tmp / "rt" / "usage.jsonl"
ns = {"os": os, "json": json, "time": time, "Path": Path, "_usage_lock": threading.Lock(),
      "ITER_USAGE_LOG": str(log), "ITER_USAGE_LOG_MAX_BYTES": 400}
exec(compile(ast.Module(body=wanted, type_ignores=[]), "iter.py", "exec"), ns)
row, record = ns["usage_row"], ns["record_usage"]

# the gateway (OpenClaw) with Anthropic-style fields: prompt_tokens = input + cache writes + cache reads
r = row(NS(served_model="anthropic/claude-opus-5-5", usage=NS(
    completion_tokens=251, prompt_tokens=21005, total_tokens=21256, input_tokens=4,
    cache_read_input_tokens=19742, cache_creation_input_tokens=1259,
    prompt_tokens_details=NS(cached_tokens=19742, cache_write_tokens=None))), at=100)
assert r == {"at": 100, "model": "anthropic/claude-opus-5-5", "input": 4, "output": 251, "cache_read": 19742,
             "cache_write": 1259, "total": 21256}, r

# OpenAI-style only: the uncached input is prompt minus cached; total_tokens kept when it is larger
r = row(NS(model="m", usage=NS(completion_tokens=547, prompt_tokens=46336, total_tokens=49026,
                               prompt_tokens_details=NS(cached_tokens=46332, cache_write_tokens=None))), at=1)
assert r["input"] == 4 and r["cache_read"] == 46332 and "cache_write" not in r and r["total"] == 49026, r

# a dict usage, and no usage at all
assert row(NS(usage={"prompt_tokens": 10, "completion_tokens": 5}), at=1)["total"] == 15
assert row(NS(usage=None)) is None and row(NS()) is None
assert row(NS(usage=NS(prompt_tokens=0, completion_tokens=0))) is None

# appended one line per call; moved to .1 past the limit
for i in range(8):
    record(NS(served_model="m", usage=NS(prompt_tokens=100 + i, completion_tokens=1)))
lines = [json.loads(l) for l in log.read_text().splitlines()]
old = [json.loads(l) for l in Path(str(log) + ".1").read_text().splitlines()]
assert len(lines) + len(old) == 8 and lines[-1]["input"] == 107, (lines, old)
assert log.stat().st_size <= 400 + 200

# a write that fails is logged, never raised
ns["ITER_USAGE_LOG"] = "/proc/no/such/usage.jsonl"
record(NS(usage=NS(prompt_tokens=1, completion_tokens=1)))
print("PASSED: each model call's usage is logged for the hive, never failing the call")
