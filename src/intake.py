
import json
import shutil
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
INBOX = ROOT / "inbox"
RECEIPTS = INBOX / "receipts"


def load(name):
    with (DATA / name).open(encoding="utf-8") as f:
        return json.load(f)


def save_claim(
    employee,
    expense_date,
    category,
    vendor,
    amount,
    currency,
    description,
    receipt_path=None,
    pre_approval=None,
):
    employees = load("employees.json")
    rates = load("fx_rates.json")

    if employee not in employees:
        raise ValueError("Employee not found.")

    if category not in ["meals", "travel", "equipment", "other"]:
        raise ValueError("Unsupported expense category.")

    try:
        datetime.strptime(expense_date, "%Y-%m-%d")
    except ValueError:
        raise ValueError("Date must use YYYY-MM-DD.")

    if not vendor.strip() or not description.strip():
        raise ValueError("Vendor and description are required.")

    try:
        amount = Decimal(str(amount))
        if not amount.is_finite() or amount <= 0:
            raise InvalidOperation
    except InvalidOperation:
        raise ValueError("Amount must be a positive number.")

    currency = currency.upper()
    if currency not in rates:
        raise ValueError("Unsupported currency.")

    INBOX.mkdir(parents=True, exist_ok=True)
    RECEIPTS.mkdir(parents=True, exist_ok=True)

    date_prefix = datetime.now(timezone.utc).strftime("%Y%m%d")
    existing = list(INBOX.glob(f"CLM-{date_prefix}-*.json"))
    claim_id = f"CLM-{date_prefix}-{len(existing) + 1:04d}"

    receipt = "missing"
    saved_receipt = None

    if receipt_path:
        source = Path(receipt_path)
        if not source.is_file():
            raise ValueError("Receipt file does not exist.")

        destination = RECEIPTS / f"{claim_id}{source.suffix.lower()}"
        shutil.copy2(source, destination)
        saved_receipt = str(destination.relative_to(ROOT))
        receipt = "attached"

    claim = {
        "id": claim_id,
        "employee": employee,
        "submitted_at": datetime.now(timezone.utc).isoformat(),
        "expense_date": expense_date,
        "category": category,
        "vendor": vendor.strip(),
        "amount": float(amount),
        "currency": currency,
        "receipt": receipt,
        "pre_approval": pre_approval or None,
        "description": description.strip(),
    }

    if saved_receipt:
        claim["receipt_file"] = saved_receipt

    output = INBOX / f"{claim_id}.json"
    with output.open("w", encoding="utf-8") as f:
        json.dump(claim, f, indent=2, ensure_ascii=False)

    return claim


def ask_required(label):
    while True:
        value = input(label).strip()
        if value:
            return value
        print("This field is required.")


def create_claim():
    employees = load("employees.json")
    rates = load("fx_rates.json")

    print("\n=== New Expense Claim ===")
    print("Registered employees:")
    for name in employees:
        print(f" - {name}")

    employee = ask_required("Employee full name: ")
    category = ask_required("Category (meals/travel/equipment/other): ").lower()
    expense_date = ask_required("Expense date (YYYY-MM-DD): ")
    vendor = ask_required("Vendor: ")
    amount = ask_required("Amount: ")
    currency = ask_required("Currency: ").upper()
    receipt_path = input("Receipt file path (Enter if unavailable): ").strip()
    pre_approval = input("Pre-approval ID (optional): ").strip()
    description = ask_required("Business purpose / description: ")

    try:
        claim = save_claim(
            employee=employee,
            expense_date=expense_date,
            category=category,
            vendor=vendor,
            amount=amount,
            currency=currency,
            description=description,
            receipt_path=receipt_path or None,
            pre_approval=pre_approval or None,
        )
        print(f"\nClaim created successfully: {claim['id']}")
    except ValueError as exc:
        print(f"Error: {exc}")


if __name__ == "__main__":
    create_claim()
