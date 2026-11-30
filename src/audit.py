import json
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AUDIT_FILE = ROOT / "evidence" / "tool_calls.jsonl"


async def audit_tool(hook_input, tool_use_id, context):
    """Record tool calls before and after execution."""

    AUDIT_FILE.parent.mkdir(parents=True, exist_ok=True)

    event = hook_input.get("hook_event_name", "unknown")

    record = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "event": event,
        "session_id": hook_input.get("session_id"),
        "tool_use_id": tool_use_id,
        "tool_name": hook_input.get("tool_name"),
        "tool_input": hook_input.get("tool_input", {}),
    }

    if event == "PostToolUse":
        response = hook_input.get("tool_response")
        record["tool_response"] = str(response)[:12000]

    with AUDIT_FILE.open("a", encoding="utf-8") as file:
        file.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")

    return {}
