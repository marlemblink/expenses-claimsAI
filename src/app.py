
import json
import subprocess
import sys
import tempfile
from datetime import date
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import config
from intake import load, save_claim


st.set_page_config(
    page_title="Expense Claims AI",
    layout="wide",
)

st.title("Expense Claims Management")
st.caption("Expense review dashboard")


def read_json(path):
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError):
        return None


def get_inbox_claims():
    config.ensure_dirs()
    claims = []

    for path in sorted(config.INBOX.glob("CLM-*.json")):
        claim = read_json(path)
        if claim:
            claims.append(claim)

    return claims


def get_decisions():
    decisions = []

    for path in sorted(config.OUTBOX.glob("CLM-*.json")):
        decision = read_json(path)
        if decision:
            decisions.append(decision)

    return decisions


def evaluate_with_agent(claim_id):
    prompt = (
        f"Evalúa la reclamación {claim_id}. "
        "Lee la reclamación desde inbox usando las herramientas MCP, "
        "consulta las políticas relevantes y utiliza evaluate_inbox_claim. "
        "Muestra exactamente la decisión devuelta por la herramienta. "
        "No inventes ni modifiques importes o decisiones."
    )

    try:
        result = subprocess.run(
            [sys.executable, str(ROOT / "src" / "agent.py")],
            input=prompt + "\nsalir\n",
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            cwd=str(ROOT),
            timeout=240,
        )

        return result.stdout, result.stderr, result.returncode

    except subprocess.TimeoutExpired:
        return "", "The agent exceeded the 240-second timeout.", 1


# Sidebar
st.sidebar.header("Navigation")

section = st.sidebar.radio(
    "Select section",
    [
        "Dashboard",
        "New claim",
        "Evaluate claims",
        "Decision history",
    ],
)

st.sidebar.divider()
st.sidebar.caption(f"Model: {config.MODEL or 'SDK default'}")
st.sidebar.caption(
    f"LangSmith: {'Enabled' if config.LANGSMITH_TRACING else 'Disabled'}"
)


# Dashboard
if section == "Dashboard":
    claims = get_inbox_claims()
    decisions = get_decisions()

    approved = sum(
        1 for d in decisions if d.get("decision") == "approve"
    )
    rejected = sum(
        1 for d in decisions if d.get("decision") == "reject"
    )
    pending = len(claims) - len(decisions)

    st.subheader("Overview")

    col1, col2, col3, col4 = st.columns(4)

    col1.metric("Submitted claims", len(claims))
    col2.metric("Approved", approved)
    col3.metric("Rejected", rejected)
    col4.metric("Pending review", max(0, pending))

    st.divider()
    st.subheader("Recent claims")

    if claims:
        rows = []

        for claim in claims:
            decision = read_json(
                config.OUTBOX / f"{claim['id']}.json"
            )

            rows.append({
                "Claim ID": claim["id"],
                "Employee": claim["employee"],
                "Vendor": claim["vendor"],
                "Amount": f"{claim['amount']} {claim['currency']}",
                "Decision": (
                    decision["decision"]
                    if decision else "Pending"
                ),
            })

        st.dataframe(rows, use_container_width=True)
    else:
        st.info("No submitted claims found.")


# New claim
elif section == "New claim":
    st.subheader("Register a new expense claim")

    employees = load("employees.json")
    rates = load("fx_rates.json")

    currencies = sorted(
        currency for currency in rates
        if currency != "_about"
    )

    with st.form("new_claim_form"):
        employee = st.selectbox(
            "Employee",
            options=list(employees.keys()),
        )

        expense_date = st.date_input(
            "Expense date",
            value=date.today(),
        )

        category = st.selectbox(
            "Expense category",
            ["meals", "travel", "equipment", "other"],
        )

        vendor = st.text_input("Vendor")

        col1, col2 = st.columns(2)

        with col1:
            amount = st.number_input(
                "Amount",
                min_value=0.01,
                step=1.0,
            )

        with col2:
            currency = st.selectbox(
                "Currency",
                currencies,
            )

        description = st.text_area(
            "Business purpose / description"
        )

        pre_approval = st.text_input(
            "Pre-approval ID (optional)"
        )

        receipt_file = st.file_uploader(
            "Receipt (optional)"
        )

        submitted = st.form_submit_button(
            "Save claim",
            type="primary",
        )

        if submitted:
            temporary_path = None

            try:
                if not vendor.strip():
                    raise ValueError("Vendor is required.")

                if not description.strip():
                    raise ValueError("Description is required.")

                if receipt_file:
                    with tempfile.NamedTemporaryFile(
                        delete=False,
                        suffix=Path(receipt_file.name).suffix,
                    ) as temp:
                        temp.write(receipt_file.getvalue())
                        temporary_path = Path(temp.name)

                claim = save_claim(
                    employee=employee,
                    expense_date=expense_date.isoformat(),
                    category=category,
                    vendor=vendor,
                    amount=amount,
                    currency=currency,
                    description=description,
                    receipt_path=temporary_path,
                    pre_approval=pre_approval,
                )

                st.success(
                    f"Claim {claim['id']} saved successfully."
                )
                st.info("You can now evaluate it in Evaluate claims.")

            except (ValueError, OSError) as exc:
                st.error(str(exc))

            finally:
                if temporary_path and temporary_path.exists():
                    temporary_path.unlink()

# Evaluate claims
elif section == "Evaluate claims":
    st.subheader("Evaluate submitted claims")

    claims = get_inbox_claims()

    if not claims:
        st.info("There are no submitted claims to evaluate.")
    else:
        claim_options = {
            f"{c['id']} | {c['employee']} | "
            f"{c['amount']} {c['currency']}": c["id"]
            for c in claims
        }

        selected = st.selectbox(
            "Select a claim",
            list(claim_options.keys()),
        )

        claim_id = claim_options[selected]

        claim = read_json(config.INBOX / f"{claim_id}.json")

        with st.expander("Claim details"):
            st.json(claim)

        if st.button(
            "Run AI evaluation",
            type="primary",
        ):
            with st.spinner(
                "Claude is reviewing the claim and consulting policies..."
            ):
                stdout, stderr, returncode = evaluate_with_agent(
                    claim_id
                )

            if returncode != 0:
                st.error("The agent could not complete the evaluation.")

                if stderr:
                    st.code(stderr)

                if stdout:
                    st.text(stdout)

            else:
                decision = read_json(
                    config.OUTBOX / f"{claim_id}.json"
                )

                if decision:
                    st.success("Evaluation completed and saved.")
                    st.subheader("Policy decision")
                    st.json(decision)

                    with st.expander("Agent execution details"):
                        st.text(stdout)

                    if stderr:
                        with st.expander("Warnings"):
                            st.text(stderr)
                else:
                    st.warning(
                        "The agent finished, but no decision file "
                        "was found in outbox."
                    )
                    st.text(stdout)


# Decision history
elif section == "Decision history":
    st.subheader("Saved decisions")

    decisions = get_decisions()

    if decisions:
        st.dataframe(
            decisions,
            use_container_width=True,
        )

        selected_id = st.selectbox(
            "View decision details",
            [d["claim_id"] for d in decisions],
        )

        selected_decision = next(
            d for d in decisions
            if d["claim_id"] == selected_id
        )

        st.json(selected_decision)

    else:
        st.info("No saved decisions found.")
