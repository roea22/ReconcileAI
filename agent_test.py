from strands import Agent
from strands.models import OllamaModel

from finance_agent import (
    reconcile_transactions,
    investigate_transaction,
    prioritize_findings,
    generate_correction_proposals,
)


# ============================================================
# LOCAL MODEL
# ============================================================

model = OllamaModel(
    host="http://localhost:11434",
    model_id="qwen2.5:7b",
)


# ============================================================
# AI AGENT
# ============================================================

agent = Agent(
    model=model,
    tools=[
        reconcile_transactions,
        investigate_transaction,
        prioritize_findings,
        generate_correction_proposals,
    ],
)


# ============================================================
# STEP 1 — RECONCILIATION
# ============================================================

print("\n" + "=" * 60)
print("STEP 1 — RECONCILIATION")
print("=" * 60)

reconciliation = reconcile_transactions()

print(
    f"\nMatched: "
    f"{len(reconciliation['matched'])}"
)

print(
    f"Issues: "
    f"{len(reconciliation['mismatches']) + len(reconciliation['missing_from_accounting']) + len(reconciliation['missing_from_bank'])}"
)


# ============================================================
# STEP 2 — INVESTIGATION
# ============================================================

print("\n" + "=" * 60)
print("STEP 2 — INVESTIGATION")
print("=" * 60)

issues = (
    reconciliation["mismatches"]
    + reconciliation["missing_from_accounting"]
    + reconciliation["missing_from_bank"]
)

investigations = []

for issue in issues:

    investigation = investigate_transaction(
        issue["date"],
        issue["description"],
    )

    investigations.append(
        investigation
    )

    print(
        f"\nInvestigated: "
        f"{issue['description']} "
        f"{issue['date']}"
    )


# ============================================================
# STEP 3 — AI ANALYSIS
# ============================================================

print("\n" + "=" * 60)
print("STEP 3 — AI ANALYSIS")
print("=" * 60)

prompt = f"""
You are a financial reconciliation analyst.

Analyze the reconciliation and investigation results below.

Your job is NOT to modify financial records.

RECONCILIATION:
{reconciliation}

INVESTIGATIONS:
{investigations}

Perform the following analysis:

1. Identify every unresolved issue.
2. Explain what the investigation found.
3. Determine the priority of each issue.
4. Recommend the safest correction.
5. Do not invent causes.
6. Do not claim fraud.
7. Do not claim something is an error unless the data proves it.
8. Do not modify any files.
9. Do not execute any correction.

Give the analysis in a concise structured format.
"""

agent(prompt)