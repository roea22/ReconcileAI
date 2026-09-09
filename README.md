# ReconcileAI

An autonomous reconciliation system that compares a bank statement against accounting records, uses an LLM-backed agent to investigate and prioritize discrepancies, then deterministically generates correction proposals that are applied only after a human approves each one.

Built for the Agents for Humans Hackathon (Everyday Agents track).
[![Try ReconcileAI](https://img.shields.io/badge/🚀%20Try%20ReconcileAI-Live-brightgreen)](https://reconcileai.streamlit.app/)

## The problem

Reconciling a bank statement against accounting records is repetitive and error-prone. Doing it by hand means manually cross-checking every line for two things: does the transaction exist on both sides, and does the amount match?

```
Bank                          Accounting
Netflix       -150            NETFLIX.COM   -150
Carrefour     -300            Carrefour     -300
Spotify        -70            Spotify        -50   ⚠ amount mismatch
Amazon        -250            Amazon        -250
Uber          -100            Apple          -80   ⚠ missing from bank
                               (Uber missing from accounting) ⚠
```

A human accountant has to spot every one of these by eye. ReconcileAI does it automatically, explains why each discrepancy matters, and asks for a decision before touching anything.

## Why an agent, and not just a script?

A plain script can already diff two CSVs — that part doesn't need AI. What it can't do well is decide what's worth investigating and how urgent it is, because that takes judgment: is a $20 gap worth flagging the same way as a $700 one? Is a transaction missing because of a timing delay, or something that needs a human's attention today?

In ReconcileAI, an LLM-backed agent is handed a small set of read-only tools and decides for itself, at runtime, which transactions to look into and how to prioritize them — you can watch it call its own tools and reason live in the terminal. Nothing about which tool it calls or when is scripted in advance.

What's deliberately not left to the agent: the facts. The numbers in the final report, and the specific correction proposed for each issue, are always computed by plain deterministic Python — the same code whether the AI model is running well, hallucinating, or unreachable. The architecture below shows this separation in detail.

## Safety design: AI recommends, human decides, system executes

This handles real financial data, so the agent is deliberately kept on a short leash:

- The agent never modifies a record on its own, and never generates the corrections either. The orchestrating agent (the one you watch reason live in the terminal) is only ever given two tools: `investigate_transaction` and `prioritize_all_issues` — both read-only. It never sees `generate_correction_proposals`, `update_accounting_transaction`, `add_accounting_transaction`, or `mark_transaction_for_review`. Correction proposals are produced by a plain Python function call (`generate_correction_proposals_impl`), not by the agent invoking a tool — the agent's role ends at investigation and prioritization.
- A second, separate agent writes the commentary — the short paragraph appended after the fact report (`get_ai_commentary`, run silently rather than streamed). Its tool list also includes `generate_correction_proposals`, but that function only returns a list of proposed corrections as data — per its own docstring, it does not write to any file. Neither agent in the system is ever given `update_accounting_transaction`, `add_accounting_transaction`, or `mark_transaction_for_review` — the only tools that touch a CSV. Those three run exclusively from `execute_approved_proposals`, called directly by the workflow after a human has approved each item.
- Every correction requires an explicit human y/N. Corrections are proposed, listed one by one, and only applied if approved — individually, not as a batch.
- The final report is never AI-generated. It's built with plain string formatting directly from the reconciliation data structures. The AI only adds a clearly labeled, non-authoritative commentary section underneath it, and only about issues the report already lists as still open.
- A model failure never corrupts the run. If the local model is unreachable, the report still prints correctly and the run ends cleanly with an honest message instead of a crash.

## Architecture

Python owns facts. AI owns reasoning. Every box that touches a number or a record is deterministic Python. Two separate agent instances appear in this pipeline — one deciding what to investigate, one writing the closing commentary — and neither is ever given a tool that can write to a CSV.

## Demo scenario

The bundled demo data (`bank_statement.csv` / `accounting_records.csv`) covers all four outcomes the reconciliation engine can produce, including a high-value case:

| Merchant | Bank | Accounting | Result |
|---|---|---|---|
| Netflix / Carrefour / Amazon / Electricity | matches | matches | ✅ Matched |
| Spotify | -70 | -50 | ⚠ Mismatch — LOW (diff $20) |
| Uber | -100 | (absent) | ⚠ Missing from accounting — MEDIUM |
| Apple | (absent) | -80 | ⚠ Missing from bank — MEDIUM |
| OfficeRent | -9200 | -8500 | ⚠ Mismatch — HIGH (diff $700) |

Priority is assigned by financial impact, and the rule differs slightly by issue type (see `prioritize_findings_impl`):

- Amount mismatches use three tiers based on the dollar difference: ≥ $500 → HIGH, ≥ $50 → MEDIUM, below that → LOW.
- Missing-from-accounting / missing-from-bank issues use two tiers based on the transaction amount: ≥ $500 → HIGH, otherwise MEDIUM. There is no LOW tier for a missing transaction — even a small one is treated as worth a look, since "the record doesn't exist on one side" is a different kind of problem than "the amount is slightly off."

Run `reset_demo.py` any time to restore this exact scenario — the agent writes to the CSVs as it applies corrections, so resetting between runs keeps the demo reproducible.

## Getting started

Requirements: Python 3.10+, Ollama running locally with a pulled model (default: `qwen2.5:7b`).

```bash
# 1. Clone and enter the project
git clone https://github.com/<your-username>/<repo-name>.git
cd <repo-name>/my_agent

# 2. Install dependencies
pip install -r requirements.txt

# 3. Make sure Ollama is running and the model is available
ollama pull qwen2.5:7b
ollama serve

# 4. Reset to the known-good demo dataset
python reset_demo.py

# 5a. Try it in the UI (recommended — full workflow: upload, approve/reject, execute, report)
streamlit run ui.py
# if `streamlit` isn't recognized as a command, use:
python -m streamlit run ui.py

# 5b. Or try the raw CLI agent (watch it reason and call tools live in the terminal)
python finance_agent.py
```

### What to expect when you run it

- **UI (`ui.py`)**: upload the two CSVs, click "Run Reconciliation," review prioritized issues and proposed corrections, approve or reject each one, then click "Execute Approved" to see the before/after reconciliation.
- **CLI (`finance_agent.py`)**: you'll see the agent's own tool calls printed live — `investigate_transaction`, `prioritize_all_issues` — as it reasons through the discrepancies. This is intentional: it's the agent deciding what to look into, not debug output or an error. You'll be prompted `y/N` to approve each correction individually, then get a deterministic fact report followed by a short AI commentary.

## Project structure

```
my_agent/
├── finance_agent.py              # main workflow — the entire agent lives here
├── ui.py                         # Streamlit UI wrapping the same workflow
├── reset_demo.py                 # restores the known-good demo dataset
├── bank_statement.csv            # live data (bank side)
├── accounting_records.csv        # live data (accounting side)
├── review_queue.csv              # transactions marked for manual review
├── bank_statement_backup.csv     # clean baseline for reset_demo.py
├── accounting_records_backup.csv # clean baseline for reset_demo.py
├── requirements.txt
└── test_reconcile.py
```

## Tech stack

- Strands Agents SDK for the tool-calling agent loop
- Ollama, running a local `qwen2.5:7b` model — no data leaves the machine
- Streamlit for the UI wrapping the workflow end to end
- Plain Python (`csv`, `decimal.Decimal` for exact money arithmetic) for every deterministic step

## A note on the model backend

The project was designed to use AWS-hosted models through the Strands Agents SDK, and AWS model access was attempted during development. However, AWS model access/token limitations prevented reliable execution in our development environment, so the model backend was switched to a local Ollama model (`qwen2.5:7b`) to complete and test the project reliably. Strands Agents SDK is still used for the agent orchestration and tool-calling loop; only the underlying model provider was changed. This also provides a privacy benefit for the demo: financial data stays on the local machine instead of being sent to a hosted model API. The agent architecture is provider-independent, so the local model can be replaced with an AWS-hosted model without changing the reconciliation, safety, human-approval, or deterministic reporting logic.

## Known limitations

- Matching is by exact date + normalized merchant name (case-insensitive, strips `.com`/`.net`/`.org`). It doesn't yet handle near-miss dates (e.g. a transaction posting a day later) or fuzzy merchant name matches.
- Only one CSV pair is supported per run; no multi-account or multi-currency support.
- The AI commentary quality depends on the local model — a stronger model will reason better, but the fact report's correctness never depends on it.
