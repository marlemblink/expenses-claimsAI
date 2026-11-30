# Assessment 2 - Reflection

## What I built

I developed an expense claims review application using Python,
Streamlit, and the Claude Agent SDK. The solution combines a user
interface for submitting and reviewing claims with an AI agent,
deterministic policy evaluation, two MCP servers, persistent sessions,
and audit logging.

## Key design decisions

I separated language-model reasoning from policy enforcement. The agent
selects tools, retrieves relevant policy information, and communicates
results. A deterministic Python engine performs reimbursement
calculations and applies policy rules so that financial recommendations
remain consistent and explainable.

I implemented an in-process MCP server for policy and claim evaluation
and an external stdio MCP server for inbox access. This demonstrates
both MCP integration patterns.

I also implemented an explicit tool allow-list, bounded execution
limits, and PreToolUse/PostToolUse audit hooks to improve safety and
traceability. The application provides recommendations only; a human
Finance reviewer remains responsible for final payment decisions.

## Challenges and lessons learned

One challenge was ensuring that the agent reads submitted claims through
MCP tools rather than receiving claim data directly from the
application. I also addressed file encoding compatibility, session
resumption, and policy edge cases.

Testing highlighted the importance of distinguishing missing receipts
from itemized receipts required for specific expense cases. I refined
the employee-facing message to request only the information required by
policy.

I tested the Streamlit workflow from claim creation through AI
evaluation and confirmed that decisions are saved as JSON files. The
automated policy test suite also passed all six tests.

The implementation reinforced the value of deterministic validation for
financial workflows, where decisions must be explainable and
reproducible.

## Future improvements

-   Add more automated tests for all policy edge cases and malformed
    submissions.
-   Improve receipt validation and support structured receipt
    extraction.
-   Add stronger session isolation for multiple concurrent users.
-   Improve audit-log redaction and retention controls.
-   Add a human reviewer interface and approval workflow.

## Conclusion

The project demonstrates how an AI agent can coordinate tools and
explain policy outcomes while deterministic business logic retains
control over financial recommendations. Human review remains required
before any payment decision.
