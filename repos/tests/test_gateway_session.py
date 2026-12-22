"""GATEWAY_SESSION: with ITER_GATEWAY_SESSION=1 the foreground keeps one gateway session per request and sends
the system message plus only what the session doesn't hold yet; the session restarts (full context) at a new
request, after a failed or promoted call, when the history no longer matches it, and after the call cap.

    python3 repos/tests/test_gateway_session.py
"""
import ast
import hashlib
import json
import os
import uuid
from pathlib import Path

src = (Path(__file__).resolve().parent.parent / "iter.py").read_text()
tree = ast.parse(src)
names = ("_gateway_fingerprint", "_gateway_hold", "gateway_session_end", "gateway_session_request",
         "gateway_session_answered", "gateway_session_kept_reply", "inference_messages")
wanted = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in names]
assert len(wanted) == len(names)
ns = {"os": os, "uuid": uuid, "hashlib": hashlib, "json": json, "SESSION_ID": "0123456789abcdef", "ITER_GATEWAY_SESSION": True,
      "ITER_GATEWAY_SESSION_MAX_CALLS": 5, "_gateway_session": {"key": None, "held": 0, "calls": 0, "last": None}}
exec(compile(ast.Module(body=wanted, type_ignores=[]), "iter.py", "exec"), ns)
request, answered, kept, end = (ns["gateway_session_request"], ns["gateway_session_answered"],
                                ns["gateway_session_kept_reply"], ns["gateway_session_end"])
SYS = {"role": "system", "content": "prompt.txt: ..."}
step = lambda text: {"role": "user", "content": "Step 2026-12-03 00:00:00: " + text}

history = [step("old a"), {"role": "assistant", "content": "x"}, step("hello")]
# 1. first call of a request: everything, in a new session named in `user`
msgs, key = request([SYS] + history + [step("[NO ADDITIONAL USER INPUT]")], history)
assert key and key.startswith("iter-01234567-") and len(msgs) == 5, (key, msgs)
answered(history, len(history))
reply = {"role": "assistant", "tool_calls": [{"id": "c1", "function": {"name": "shell", "arguments": "{}"}}]}
history += [reply]; kept(history)
history += [{"role": "tool", "tool_call_id": "c1", "content": "Step ...: done"}]
# 2. next call: the system message, the tool result and this call's note; not the reply the gateway gave
msgs, key2 = request([SYS] + history + [step("[CONTINUE]")], history)
assert key2 == key and msgs == [SYS, history[-1], step("[CONTINUE]")], msgs
# 3. a reply without a tool call isn't kept: the next call resends only its own notes
answered(history, len(history))
msgs, key3 = request([SYS] + history + [step("[CONTINUE]"), {"role": "user", "content": "[CALL A TOOL]"}], history)
assert key3 == key and msgs == [SYS, step("[CONTINUE]"), {"role": "user", "content": "[CALL A TOOL]"}], msgs
# 4. a cut of the history (MAX/RETAIN): a new session with the full context
answered(history, len(history)); history += [reply]; kept(history)
cut = history[-2:]
msgs, key4 = request([SYS] + cut, cut)
assert key4 != key and msgs == [SYS] + cut, msgs
# 5. the history rewritten under the session (not a cut): a new session too
answered(cut, len(cut)); cut += [reply]; kept(cut)
older = [dict(cut[0], content="Step ...: done [TRUNCATED]")] + cut[1:]       # the clean-up shortens an old output
msgs, key5 = request([SYS] + older + [step("y")], older)
assert key5 == key4 and msgs == [SYS, step("y")], "an older message rewritten: the session keeps its copy"
changed = cut[:-1] + [dict(cut[-1], content="other")]                     # the last held message isn't there
msgs, key5 = request([SYS] + changed, changed)
assert key5 != key4 and len(msgs) == 1 + len(changed), "the history diverged from the session: a new one"
# 6. a failed or promoted call, and a new request, end the session
end("call failed")
msgs, key6 = request([SYS] + changed, changed)
assert key6 != key5 and len(msgs) == 1 + len(changed)
# 7. the call cap
for _ in range(5):
    answered(changed, len(changed))
msgs, key7 = request([SYS] + changed + [step("x")], changed)
assert key7 != key6 and len(msgs) == 2 + len(changed), "after 5 calls: a new session"
# 8. off: the old full-context call, no session
ns["ITER_GATEWAY_SESSION"] = False
msgs, key8 = request([SYS] + changed, changed)
assert key8 is None and msgs == [SYS] + changed
print("PASSED: one gateway session per request, only the new messages sent; a new session (full context) at a "
      "new request, a failed or promoted call, a cut or rewritten history, and the call cap; off = the old call")

# Model-only inference always sends its full history, even with the legacy session flag on.
ns["ITER_GATEWAY_SESSION"] = True
source = [{"role": "system", "content": "Stable\n\nMutable"}] + history
full = ns["inference_messages"](source, "Stable")
assert full[:2] == [{"role": "system", "content": "Stable"}, {"role": "system", "content": "Mutable"}]
assert full[2:] == history
assert request(full, history, model_only=True) == (full, None)
assert ns["inference_messages"](source, "Rewritten by a transformation") is source
