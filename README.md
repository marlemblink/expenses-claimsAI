# Expense Claims AI Agent

A policy-driven expense claims review assistant built with Python and
the Claude Agent SDK. The application combines an AI agent,
deterministic policy evaluation, two MCP servers, audit hooks, and
persistent sessions.

The agent provides recommendations only. Final approval and payment
decisions remain the responsibility of a human Finance reviewer.

## Features

-   Interactive expense claim intake with unique claim IDs.
-   JSON-based claim persistence in the inbox directory.
-   AI-assisted review using the Claude Agent SDK.
-   Deterministic policy evaluation based on EX-201 through EX-206.
-   Two MCP servers:
    -   In-process server for policy and claim evaluation.
    -   External stdio server for inbox access.
-   Persistent conversation sessions with restart support.
-   PreToolUse and PostToolUse audit logging.
-   Explicit MCP tool allow-list and bounded execution.
-   Individual JSON decision files and consolidated sample results.
-   Streamlit interface for claim intake, evaluation, dashboard metrics,
    and decision history.

## Architecture

``` text
expenses-claimsAI/
├── data/
│   ├── claims.json
│   ├── employees.json
│   ├── past_claims.json
│   ├── fx_rates.json
│   ├── expense_policy.md
│   └── kb/
├── inbox/
│   └── receipts/
├── outbox/
├── results/
├── evidence/
├── sessions/
├── tests/
└── src/
    ├── app.py
    ├── agent.py
    ├── audit.py
    ├── config.py
    ├── intake.py
    ├── policy_engine.py
    └── mcp_servers/
        ├── claims_server.py
        └── inbox_stdio.py
```

### Components

-   `app.py`: Streamlit interface for dashboard, claim intake, AI
    evaluation, and decision history.
-   `agent.py`: interactive Claude Agent SDK client, MCP configuration,
    session management, and execution limits.
-   `config.py`: shared environment configuration and project directory
    setup.
-   `intake.py`: captures and validates new expense claims and saves
    them to the inbox.
-   `policy_engine.py`: deterministic policy evaluation and
    reimbursement calculations.
-   `audit.py`: records tool activity through SDK hooks.
-   `claims_server.py`: in-process MCP server for claim evaluation and
    policy retrieval.
-   `inbox_stdio.py`: external MCP server for listing and reading
    submitted claims.

## Requirements

-   Python 3.11 or newer.
-   An Anthropic API key.
-   Dependencies listed in `requirements.txt`.

## Installation

Clone the repository and open its root directory.

Create and activate a virtual environment:

``` powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

Install dependencies:

``` powershell
pip install -r requirements.txt
```

Create a `.env` file in the project root with the required environment
variables:

``` text
ANTHROPIC_API_KEY=your_anthropic_api_key
VOYAGE_API_KEY=your_voyage_api_key
COURSE_MODEL=claude-haiku-5-5
LANGSMITH_TRACING=true
LANGSMITH_API_KEY=your_langsmith_api_key
LANGSMITH_PROJECT=expenses-claimsAI
LANGSMITH_AGENT_ENVIRONMENT=local
LANGSMITH_ENDPOINT=https://eu.api.smith.langchain.com
```

Replace the placeholder API key values with your own credentials. Never
commit the `.env` file or expose API credentials.

## Running the application

### 1. Start the Streamlit application

``` powershell
python -m streamlit run .\src\app.py
```

Open the local URL displayed by Streamlit (usually
http://localhost:8501).

The application provides: - Dashboard with submitted claims and decision
metrics. - New claim form with optional receipt upload. - AI-powered
claim evaluation. - Decision history with saved policy decisions.

### 2. Submit a new claim

``` powershell
python .\src\intake.py
```

The intake process collects employee, expense date, category, vendor,
amount, currency, receipt, optional preapproval, and description.

Each claim is saved as a separate JSON file in `inbox/`. Receipt files,
when supplied, are copied to `inbox/receipts/`.

### 3. Start the AI agent

``` powershell
python .\src\agent.py
```

The agent can list claims, read submitted claims, retrieve policy
articles, and request deterministic evaluation.

Example prompt:

``` text
Evaluate claim CLM-20261129-0001.
Read the claim from inbox, consult the relevant policies,
and save the decision to outbox.
```

### 4. Resume a previous session

``` powershell
python .\src\agent.py --resume
```

The most recent session ID is stored in `sessions/last_session.txt`.

### 5. Run deterministic sample evaluations

``` powershell
python .\src\policy_engine.py
```

The results are saved in `results/results.json`.

## MCP tools

### In-process server: expense-claims

-   `list_claims`: lists sample claims.
-   `evaluate_claim`: evaluates a sample claim.
-   `evaluate_inbox_claim`: validates, evaluates, and saves a submitted
    claim decision.
-   `get_policy_article`: retrieves an approved policy knowledge-base
    article.

### External stdio server: expense-inbox

-   `list_inbox_claims`: lists submitted claim files.
-   `read_claim_file`: reads a claim by ID.

The agent uses an explicit allow-list of these six MCP tools.

## Policy evaluation

The deterministic policy engine applies the expense policy in priority
order:

1.  Prohibited expenses.
2.  Duplicate claims.
3.  Late submissions.
4.  Split purchases.
5.  Missing documentation and invalid preapprovals.
6.  Currency conversion and reimbursement limits.
7.  Monthly employee caps.
8.  Final recommendation.

The engine checks employee records, historical claims, preapprovals,
exchange rates, and reimbursement limits.

Decision values:

-   `approve`
-   `reject`
-   `needs_info`
-   `escalate`

Every saved decision contains exactly seven fields:

-   `claim_id`
-   `decision`
-   `approved_amount_usd`
-   `policy_refs`
-   `flags`
-   `reply_to_employee`
-   `escalate_to`

The agent does not independently invent or modify the deterministic
decision.

## Guardrails and auditability

-   MCP tools are restricted through an explicit allow-list.
-   Built-in tools are disabled using `tools=[]`.
-   Strict MCP configuration is enabled.
-   Execution is bounded to 8 turns and a maximum budget of USD 0.50 per
    run.
-   PreToolUse and PostToolUse hooks record tool activity.
-   Employee-provided descriptions are treated as untrusted input.
-   The agent cannot promise payment or a payment date.
-   Final payment decisions remain with a human reviewer.

Audit records are written to `evidence/tool_calls.jsonl`.

## Testing

Run the automated tests:

``` powershell
python -m unittest discover -s tests -v
```

The test suite covers:

-   Seven-field decision structure.
-   Expected sample decisions.
-   Approved amount not exceeding the claimed amount.
-   Unknown employees.
-   Prohibited expenses.
-   Unsupported currencies.

The current test suite contains six automated tests.

## Results and evidence

-   `results/results.json`: consolidated sample evaluation results.
-   `results/CLM-*.json`: individual sample decisions.
-   `outbox/`: evaluated submitted claims.
-   `evidence/tool_calls.jsonl`: MCP tool execution audit log.
-   `evidence/session_persistence.txt`: session restart evidence.

## Design decisions

The project separates language-model reasoning from policy enforcement.
The model selects and invokes MCP tools, explains results, and manages
the conversation. The Python policy engine performs deterministic
calculations and policy checks.

This separation improves consistency, auditability, and resistance to
instructions embedded in employee-submitted claim descriptions.

The application is a recommendation system and does not execute
payments.

## Interface

<img width="1825" height="811" alt="evaluate1" src="https://github.com/user-attachments/assets/91f3e16e-c006-4179-b0da-288b4aa7632b" />
<img width="1827" height="799" alt="desicionHistory" src="https://github.com/user-attachments/assets/99ffcf69-8ff9-4146-9696-464719f078b8" />
<img width="1830" height="819" alt="newClaim2" src="https://github.com/user-attachments/assets/cc60427e-b4f2-46a8-b234-6dcd1cab8362" />
<img width="1882" height="821" alt="langchainTracking" src="https://github.com/user-attachments/assets/bc5cf103-deb5-4d57-93e5-7c7763117637" />
