"""Manual tool loop around the Anthropic Messages API. Client is injectable so tests can use a fake."""
import os

from .tools import TOOL_DEFS, Toolbox

MODEL = os.environ.get("AGENT_MODEL", "claude-sonnet-5-5")
MAX_ITERATIONS = 6
MAX_TOKENS = 1500


def load_system_prompt():
    p = os.path.join(os.path.dirname(__file__), "..", "..", "prompts", "system.md")
    with open(p) as f:
        return f.read()


def make_client():
    import anthropic
    return anthropic.Anthropic()  # reads ANTHROPIC_API_KEY


def _block_to_dict(b):
    if b.type == "text":
        return {"type": "text", "text": b.text}
    if b.type == "tool_use":
        return {"type": "tool_use", "id": b.id, "name": b.name, "input": b.input}
    return {"type": b.type}


def run_turn(client, toolbox: Toolbox, history, user_text, model=MODEL):
    """history: list of messages (kept server-side). Returns (reply_text, run_ids)."""
    system = load_system_prompt()
    history.append({"role": "user", "content": user_text})
    toolbox.last_run_ids = []
    for _ in range(MAX_ITERATIONS):
        resp = client.messages.create(model=model, max_tokens=MAX_TOKENS, system=system,
                                      tools=TOOL_DEFS, messages=history)
        blocks = [_block_to_dict(b) for b in resp.content]
        history.append({"role": "assistant", "content": blocks})
        uses = [b for b in blocks if b["type"] == "tool_use"]
        if resp.stop_reason != "tool_use" or not uses:
            text = "".join(b["text"] for b in blocks if b["type"] == "text").strip()
            return text or "I could not produce an answer. Please try rephrasing.", list(toolbox.last_run_ids)
        import json
        results = []
        for u in uses:
            out = toolbox.call(u["name"], u["input"])
            results.append({"type": "tool_result", "tool_use_id": u["id"], "content": json.dumps(out)[:30000]})
        history.append({"role": "user", "content": results})
    return "That took more steps than allowed. Please ask for one thing at a time.", list(toolbox.last_run_ids)
