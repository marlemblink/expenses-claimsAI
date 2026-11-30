import json
import sys
import re
from pathlib import Path

from claude_agent_sdk import tool, create_sdk_mcp_server

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from policy_engine import load, evaluate

DATA_DIR = ROOT / "data"
KB_DIR = DATA_DIR / "kb"
INBOX_DIR = ROOT / "inbox"
OUTBOX_DIR = ROOT / "outbox"


@tool(
    "list_claims",
    "List expense claims available for review.",
    {"type": "object", "properties": {}, "required": []},
)
async def list_claims(args):
    claims = load("claims.json")
    return {
        "content": [{
            "type": "text",
            "text": json.dumps(
                [{"id": c["id"], "employee": c["employee"],
                  "amount": c["amount"], "currency": c["currency"],
                  "category": c["category"]} for c in claims],
                indent=2
            )
        }]
    }


@tool(
    "evaluate_claim",
    "Evaluate one expense claim against company expense policies.",
    {
        "type": "object",
        "properties": {"claim_id": {"type": "string"}},
        "required": ["claim_id"],
    },
)
async def evaluate_claim(args):
    data = {
        "claims": load("claims.json"),
        "employees": load("employees.json"),
        "past_claims": load("past_claims.json"),
        "fx_rates": load("fx_rates.json"),
    }

    claim = next(
        (c for c in data["claims"] if c["id"] == args["claim_id"]),
        None
    )

    if claim is None:
        return {"content": [{"type": "text", "text": "Claim not found."}]}

    result = evaluate(claim, data)
    return {
        "content": [{
            "type": "text",
            "text": json.dumps(result, indent=2)
        }]
    }


@tool(
    "evaluate_inbox_claim",
    "Read a submitted claim from inbox, evaluate it using the deterministic policy engine, and save the exact seven-field decision to outbox.",
    {
        "type": "object",
        "properties": {
            "claim_id": {"type": "string"}
        },
        "required": ["claim_id"],
    },
)
async def evaluate_inbox_claim(args):
    claim_id = str(args.get("claim_id", "")).strip()

    if not re.fullmatch(r"CLM-[A-Za-z0-9_-]+", claim_id):
        return {
            "content": [{
                "type": "text",
                "text": json.dumps({"error": "Invalid claim ID."})
            }]
        }

    claim_path = INBOX_DIR / f"{claim_id}.json"

    if not claim_path.is_file():
        return {
            "content": [{
                "type": "text",
                "text": json.dumps({"error": "Claim not found in inbox."})
            }]
        }

    try:
        claim = json.loads(claim_path.read_text(encoding="utf-8-sig"))

        required = [
            "id", "employee", "expense_date", "submitted_at",
            "category", "vendor", "amount", "currency"
        ]

        missing = [
            field for field in required
            if field not in claim or claim[field] in (None, "")
        ]

        if missing:
            return {
                "content": [{
                    "type": "text",
                    "text": json.dumps({
                        "error": "Claim is incomplete.",
                        "missing_fields": missing
                    })
                }]
            }

        if claim["id"] != claim_id:
            return {
                "content": [{
                    "type": "text",
                    "text": json.dumps({"error": "Claim ID does not match its filename."})
                }]
            }

        if not isinstance(claim["amount"], (int, float)) or isinstance(claim["amount"], bool) or claim["amount"] <= 0:
            return {
                "content": [{
                    "type": "text",
                    "text": json.dumps({"error": "Claim amount must be a positive number."})
                }]
            }

        # Normalize receipt values for the policy engine.
        receipt = claim.get("receipt", False)
        if receipt is True or str(receipt).lower() in ("attached", "true", "yes"):
            claim["receipt"] = "attached"
        else:
            claim["receipt"] = "missing"

        data = {
            "claims": load("claims.json"),
            "employees": load("employees.json"),
            "past_claims": load("past_claims.json"),
            "fx_rates": load("fx_rates.json"),
        }

        # Unsupported currencies become a reviewable needs_info decision.
        if claim["currency"] not in data["fx_rates"]:
            first_name = str(claim["employee"]).split()[0]
            decision = {
                "claim_id": claim_id,
                "decision": "needs_info",
                "approved_amount_usd": 0.0,
                "policy_refs": ["EX-206"],
                "flags": [],
                "reply_to_employee": (
                    f"Hello {first_name}, please provide a supported expense currency. "
                    "The finance team will review the next step. Finance Operations"
                ),
                "escalate_to": "none",
            }
        else:
            decision = evaluate(claim, data)

        OUTBOX_DIR.mkdir(parents=True, exist_ok=True)
        output_path = OUTBOX_DIR / f"{claim_id}.json"

        output_path.write_text(
            json.dumps(decision, indent=2, ensure_ascii=False),
            encoding="utf-8"
        )

        return {
            "content": [{
                "type": "text",
                "text": json.dumps({
                    "decision": decision,
                    "saved_to": str(output_path.relative_to(ROOT))
                }, indent=2, ensure_ascii=False)
            }]
        }

    except (OSError, json.JSONDecodeError, ValueError, KeyError, TypeError) as exc:
        return {
            "content": [{
                "type": "text",
                "text": json.dumps({
                    "error": f"Could not evaluate claim: {exc}"
                })
            }]
        }


@tool(
    "get_policy_article",
    "Retrieve the full text of a company expense policy article, EX-201 through EX-206.",
    {
        "type": "object",
        "properties": {
            "article_id": {
                "type": "string",
                "description": "Policy article ID, for example EX-201."
            }
        },
        "required": ["article_id"],
    },
)
async def get_policy_article(args):
    article_id = str(args.get("article_id", "")).upper()

    allowed_ids = {f"EX-{number}" for number in range(201, 207)}

    if article_id not in allowed_ids:
        return {
            "content": [{
                "type": "text",
                "text": "Invalid article ID. Allowed articles: EX-201 through EX-206."
            }]
        }

    try:
        article_path = next(
            (
                path for path in KB_DIR.glob("*.md")
                if path.stem.upper().startswith(article_id + "-")
                or path.stem.upper() == article_id
            ),
            None
        )

        if article_path is None:
            return {
                "content": [{
                    "type": "text",
                    "text": f"Policy article {article_id} was not found."
                }]
            }

        content = article_path.read_text(encoding="utf-8-sig")

        return {
            "content": [{
                "type": "text",
                "text": content
            }]
        }

    except OSError as exc:
        return {
            "content": [{
                "type": "text",
                "text": f"Could not read policy article: {exc}"
            }]
        }


server = create_sdk_mcp_server(
    name="expense-claims",
    version="1.0.0",
    tools=[list_claims, evaluate_claim, evaluate_inbox_claim, get_policy_article],
)
