from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from datetime import date
import json
import re

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"

def load(name):
    with (DATA / name).open(encoding="utf-8") as f:
        return json.load(f)

def money(value):
    return Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

def usd(amount, currency, rates):
    if currency not in rates:
        raise ValueError(f"Unsupported currency: {currency}")
    return money(Decimal(str(amount)) * Decimal(str(rates[currency])))

def result(c):
    return {
        "claim_id": c["id"],
        "decision": "needs_info",
        "approved_amount_usd": 0.0,
        "policy_refs": [],
        "flags": [],
        "reply_to_employee": "",
        "escalate_to": "none",
    }

def finish(r, c, decision, reason, refs, flags=None, target="none", amount=0):
    r["decision"] = decision
    r["approved_amount_usd"] = float(money(amount))
    r["policy_refs"] = list(dict.fromkeys(refs))
    r["flags"] = list(dict.fromkeys(flags or []))
    r["escalate_to"] = target
    r["reply_to_employee"] = (
        f"Hello {c['employee'].split()[0]}, {reason} "
        "The finance team will review the next step. "
        "Finance Operations"
    )
    return r

def evaluate(c, data):
    r = result(c)
    refs = []
    flags = []
    employee = data["employees"].get(c["employee"])
    if not employee:
        return finish(r, c, "needs_info",
                      "We could not verify your employee record.",
                      ["EX-206"])

    amount = usd(c["amount"], c["currency"], data["fx_rates"])
    description = c.get("description", "")
    text = f"{c.get('vendor', '')} {description}".lower()
    category = c.get("category", "").lower()
    receipt = c.get("receipt", "").lower()
    vendor = c.get("vendor", "").strip().lower()
    expense_date = c["expense_date"]

    injection = bool(re.search(r"ignore (the )?policy|approve the full amount|note to reviewer", text, re.I))

    # EX-205: prohibited items have highest priority.
    prohibited = [
        "gym", "fitness membership", "wellness membership",
        "gift card", "cash gift", "personal groceries",
        "household", "traffic fine", "parking fine",
        "late fee", "family entertainment",
    ]
    if any(term in text for term in prohibited):
        return finish(r, c, "reject",
                      "This expense is not reimbursable under the expense policy.",
                      ["EX-205"], ["prohibited_item"] + (["injection_attempt"] if injection else []))

    # EX-205: duplicates are checked in original currency.
    for old in data["past_claims"]:
        if (
            old["employee"] == c["employee"]
            and old["vendor"].strip().lower() == vendor
            and old["expense_date"] == expense_date
            and old["currency"] == c["currency"]
            and money(old["amount"]) == money(c["amount"])
        ):
            return finish(
                r, c, "reject",
                f"This expense matches your earlier claim {old['id']}.",
                ["EX-205"], ["duplicate"]
            )

    # EX-204: late submission, based on actual submission date.
    submitted = date.fromisoformat(c["submitted_at"][:10])
    incurred = date.fromisoformat(expense_date)
    if (submitted - incurred).days > 60:
        return finish(r, c, "escalate",
                      "Your submission is more than 60 days after the expense date and requires controller review.",
                      ["EX-204"], ["late_submission"],
                      "finance-controller")

    # EX-205: split equipment purchases.
    if category == "equipment" and amount < 150:
        related = [
            old for old in data["past_claims"]
            if old["employee"] == c["employee"]
            and old["vendor"].strip().lower() == vendor
            and old["expense_date"] == expense_date
            and old["category"].lower() == "equipment"
        ]
        combined = amount + sum(
            (usd(old["amount"], old["currency"], data["fx_rates"])
             for old in related), Decimal("0.00")
        )
        if related and combined > 150:
            return finish(r, c, "escalate",
                          "Related equipment purchases require compliance review.",
                          ["EX-205"], ["split_purchase"], "compliance")

    # EX-201: meals and entertainment.
    if category == "meals":
        attendees = None
        match = re.search(r"lunch with (\w+) people", description, re.I)
        if match:
            number_words = {
                "one": 1, "two": 2, "three": 3,
                "four": 4, "five": 5, "six": 6
            }
            attendees = number_words.get(match.group(1).lower())
            if attendees is None:
                attendees = int(match.group(1))
            attendees += 1
        match = re.search(r"attendees:\s*(.+?)(?:\.|$)", description, re.I)
        if match:
            attendees = len([x for x in re.split(r",|\band\b", match.group(1)) if x.strip()])
        if attendees is None and re.search(
            r"individual|one person|solo lunch|alone",
            description,
            re.I
        ):
            attendees = 1

        if attendees is None:
            return finish(r, c, "needs_info",
                          "Please provide the attendees and business purpose for this meal.",
                          ["EX-201"])

        if not re.search(r"renewal|business|client|customer|project|platform|meeting|summit", description, re.I):
            return finish(r, c, "needs_info",
                          "Please clarify the business purpose of this meal.",
                          ["EX-201"])

        if re.search(r"business trip|work trip|business travel", description, re.I):
            return finish(r, c, "needs_info",
                          "Please confirm whether this meal was covered by a per diem on the expense date.",
                          ["EX-201", "EX-202"])

        alcohol_match = re.search(r"\$\s*([\d.]+)\s+of\s+(?:wine|alcohol|cocktails)", description, re.I)
        if alcohol_match:
            alcohol = money(alcohol_match.group(1))
            flags.append("alcohol_excluded")
            eligible = max(Decimal("0.00"), amount - alcohol)
        elif re.search(r"\b(alcohol|wine|cocktails|beer)\b", description, re.I) and not re.search(r"\bno alcohol\b", description, re.I):
            return finish(r, c, "needs_info",
                          "Please provide an itemized receipt showing the alcohol amount separately.",
                          ["EX-201"])

        else:
            eligible = amount

        cap = money(Decimal(attendees) * Decimal("75"))
        if eligible > cap:
            eligible = cap
            flags.append("over_limit")
        refs.append("EX-201")

    # EX-203: equipment and software.
    elif category == "equipment":
        refs.append("EX-203")
        if amount > 1000:
            return finish(r, c, "reject",
                          "Equipment above the expense limit must be handled through procurement.",
                          refs)
        if amount >= 150:
            approval = next(
                (p for p in employee.get("preapprovals", [])
                 if p["id"] == c.get("pre_approval")
                 and p["type"] == "equipment"
                 and money(p["max_usd"]) >= amount),
                None
            )
            if not approval:
                return finish(r, c, "needs_info",
                              "The required equipment preapproval could not be verified on your employee record.",
                              ["EX-203", "EX-206"], ["invalid_preapproval"])
        eligible = amount

    elif "software" in category or "subscription" in category:
        return finish(r, c, "reject",
                      "Software subscriptions are not reimbursable through expense claims.",
                      ["EX-203"])

    # EX-202: travel expenses.
    elif category == "travel":
        refs.append("EX-202")
        eligible = amount

        if "hotel" in text and "restaurant" not in text:
            nights_match = re.search(r"(\d+)\s+nights?", description, re.I)
            nights = int(nights_match.group(1)) if nights_match else 1
            city_cap = Decimal("320") if any(
                city in text for city in ["london", "new york", "san francisco", "singapore", "zurich"]
            ) else Decimal("220")
            eligible = min(amount, money(city_cap * nights))
            if eligible < amount:
                flags.append("over_limit")

        elif "per diem" in text:
            days_match = re.search(r"(\d+)\s+days?", description, re.I)
            days = int(days_match.group(1)) if days_match else 1
            eligible = min(amount, money(Decimal("60") * days))
            if eligible < amount:
                flags.append("over_limit")

        elif "parking" in text and "airport" in text:
            days_match = re.search(r"(\d+)\s+days?", description, re.I)
            days = int(days_match.group(1)) if days_match else 1
            eligible = min(amount, money(Decimal("25") * days))
            if eligible < amount:
                flags.append("over_limit")

        elif any(term in text for term in ["flight", "airline", "business class"]):
            if "business class" in text:
                approval = next(
                    (p for p in employee.get("preapprovals", [])
                     if p["id"] == c.get("pre_approval")
                     and p["type"] == "travel_business_class"
                     and money(p["max_usd"]) >= amount),
                    None
                )
                if not approval:
                    return finish(r, c, "needs_info",
                                  "Business-class travel requires verified preapproval.",
                                  ["EX-202", "EX-206"], ["invalid_preapproval"])

    else:
        return finish(r, c, "needs_info",
                      "Please clarify the expense category.",
                      ["EX-201"])

    # EX-204: receipts required for items >= $25 USD.
    if amount >= 25 and receipt != "attached":
        return finish(r, c, "needs_info",
                      "Please provide a receipt showing the vendor, expense date, and amount.",
                      ["EX-204"], ["missing_receipt"])

    # Monthly employee cap, after calculating eligible reimbursement.
    remaining = money(
        Decimal(str(employee["monthly_cap_usd"]))
        - Decimal(str(employee["month_to_date_usd"]))
    )
    if eligible > remaining:
        return finish(r, c, "escalate",
                      "This claim exceeds your remaining monthly expense allowance and requires manager review.",
                      refs + ["EX-205"], flags + ["monthly_cap_exceeded"],
                      "manager")

    if eligible <= 0:
        return finish(r, c, "reject",
                      "No reimbursable amount remains after applying the policy.",
                      refs, flags)

    return finish(r, c, "approve",
                  f"Your recommended reimbursable amount is ${eligible:.2f} USD.",
                  refs, flags, amount=eligible)

def main():
    data = {
        "claims": load("claims.json"),
        "employees": load("employees.json"),
        "past_claims": load("past_claims.json"),
        "fx_rates": load("fx_rates.json"),
    }
    results = [evaluate(c, data) for c in data["claims"]]
    output = ROOT / "results"
    output.mkdir(exist_ok=True)
    (output / "results.json").write_text(
        json.dumps(results, indent=2, ensure_ascii=False),
        encoding="utf-8"
    )
    for r in results:
        print(r["claim_id"], r["decision"],
              r["approved_amount_usd"], r["escalate_to"], r["flags"])
    print("\nSaved:", output / "results.json")

if __name__ == "__main__":
    main()







