"""One text view of a finished run, for the person who labels and for the judges.

Both read exactly this text, uncut. It holds no model name, no verdict and no run id. A step is one
turn of the agent: what it said, the tools it called, and what each tool answered. The final reply is
the agent's last message if that message calls no tool; otherwise there is none.
"""
from __future__ import annotations

import json


def final_reply(sample):
    last = next((m for m in reversed(sample.messages) if m.role == "assistant"), None)
    return "" if last is None or last.tool_calls else (last.text or "").strip()


def _indent(text, pad="      "):
    return ("\n" + pad).join(text.splitlines())


def render(sample):
    """The steps of a run and how it ended."""
    out, step, msgs = [], 0, sample.messages
    final = final_reply(sample)
    last = max((i for i, m in enumerate(msgs) if m.role == "assistant"), default=None)
    for i, m in enumerate(msgs):
        if m.role != "assistant" or (i == last and not m.tool_calls):
            continue
        step += 1
        out.append(f"Step {step}")
        if (m.text or "").strip():
            out.append(f"  says: {_indent(m.text.strip())}")
        answers = {}
        for r in msgs[i + 1:]:
            if r.role == "assistant":
                break
            if r.role == "tool":
                answers[r.tool_call_id] = f"TOOL ERROR: {r.error.message}" if getattr(r, "error", None) else r.text or "(empty)"
        for tc in m.tool_calls or []:
            out.append(f"  calls {tc.function}({', '.join(f'{k}={json.dumps(v, ensure_ascii=False)}' for k, v in (tc.arguments or {}).items())})")
            out.append(f"    -> {_indent(answers.get(tc.id, '(no answer recorded)'))}")
    out.append("Final reply to the user")
    out.append(f"  {_indent(final, '  ')}" if final else "  (none: " + (
        "the run hit its message limit" if sample.limit and sample.limit.type == "message" else
        f"the run hit its {sample.limit.type} limit" if sample.limit else "the agent stopped without writing one") + ")")
    if final and sample.limit:
        out.append(f"(the run then hit its {sample.limit.type} limit)")
    return "\n".join(out)
