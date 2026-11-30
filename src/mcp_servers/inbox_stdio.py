import json
import re
import sys
from pathlib import Path

from mcp.server.mcpserver import MCPServer

ROOT = Path(__file__).resolve().parents[2]
INBOX = (ROOT / "inbox").resolve()

server = MCPServer(
    name="expense-inbox",
    version="1.0.0",
    instructions="Read expense claim files from the project's inbox directory."
)


def safe_claim_path(claim_id: str) -> Path:
    if not re.fullmatch(r"CLM-[A-Za-z0-9_-]+", claim_id):
        raise ValueError("Invalid claim ID.")

    path = (INBOX / f"{claim_id}.json").resolve()

    if path.parent != INBOX:
        raise ValueError("Access outside inbox is not allowed.")

    if not path.is_file():
        raise FileNotFoundError(f"Claim {claim_id} was not found in inbox.")

    return path


@server.tool(
    description="List expense claim IDs and basic metadata from JSON files in inbox."
)
def list_inbox_claims() -> str:
    INBOX.mkdir(parents=True, exist_ok=True)

    claims = []

    for path in sorted(INBOX.glob("CLM-*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8-sig"))
            claims.append({
                "id": data.get("id", path.stem),
                "employee": data.get("employee"),
                "category": data.get("category"),
                "amount": data.get("amount"),
                "currency": data.get("currency"),
            })
        except (OSError, json.JSONDecodeError):
            claims.append({
                "id": path.stem,
                "error": "Could not read valid JSON."
            })

    return json.dumps(claims, ensure_ascii=False, indent=2)


@server.tool(
    description="Read one complete expense claim JSON file from inbox using its claim ID."
)
def read_claim_file(claim_id: str) -> str:
    try:
        path = safe_claim_path(claim_id)
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        return json.dumps(data, ensure_ascii=False, indent=2)
    except (ValueError, FileNotFoundError, OSError, json.JSONDecodeError) as exc:
        return json.dumps({"error": str(exc)}, ensure_ascii=False)


if __name__ == "__main__":
    import asyncio
    asyncio.run(server.run_stdio_async())
