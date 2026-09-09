
import csv
import os
from decimal import Decimal, InvalidOperation
 
from strands import Agent, tool
from strands.models import OllamaModel

model = OllamaModel(
    host="http://localhost:11434",
    model_id="qwen2.5:7b",
)
# ============================================================
# FILE CONFIGURATION
# ============================================================
 
BANK_FILE = "bank_statement.csv"
ACCOUNTING_FILE = "accounting_records.csv"
REVIEW_FILE = "review_queue.csv"
 
 
# Runtime files.
# Streamlit can change these to temporary uploaded files.
_RUNTIME_CONTEXT = {
    "bank_file": BANK_FILE,
    "accounting_file": ACCOUNTING_FILE,
    "review_file": REVIEW_FILE,
}
 
 
def set_runtime_files(
    bank_file=None,
    accounting_file=None,
    review_file=None,
):
    """
    Set the files used by the Strands tools during the current workflow.
 
    For normal CLI usage, the default project files are used.
 
    Streamlit can call this after creating temporary uploaded files.
    """
 
    _RUNTIME_CONTEXT["bank_file"] = bank_file or BANK_FILE
    _RUNTIME_CONTEXT["accounting_file"] = (
        accounting_file or ACCOUNTING_FILE
    )
    _RUNTIME_CONTEXT["review_file"] = review_file or REVIEW_FILE
 
 
def get_runtime_files():
    """
    Return the currently active runtime files.
    """
 
    return (
        _RUNTIME_CONTEXT["bank_file"],
        _RUNTIME_CONTEXT["accounting_file"],
        _RUNTIME_CONTEXT["review_file"],
    )
 
 
# ============================================================
# OLLAMA MODEL
# ============================================================
 
model = OllamaModel(
    host="http://localhost:11434",
    model_id="qwen2.5:7b",
)
 
 
# ============================================================
# MONEY HELPERS
# ============================================================
 
def parse_amount(value):
    """
    Convert an amount to Decimal.
 
    Raises ValueError if the amount cannot be parsed.
    """
 
    try:
        return Decimal(str(value).strip())
    except (InvalidOperation, ValueError, TypeError):
        raise ValueError(f"Invalid amount: {value}")
 
 
def amount_to_string(amount):
    """
    Convert Decimal/number to a CSV-friendly string.
    """
 
    amount = parse_amount(amount)
 
    return f"{amount:.2f}"
 
 
def format_money(amount):
    """
    Format an amount for human-readable output.
    """
 
    amount = parse_amount(amount)
 
    return f"{amount:.2f}"
 
 
# ============================================================
# DESCRIPTION / MERCHANT NORMALIZATION
# ============================================================
 
def normalize_description(description):
    """
    Normalize merchant descriptions so that small naming
    differences do not prevent matching.
 
    Example:
        NETFLIX.COM -> netflix
        Netflix     -> netflix
    """
 
    if description is None:
        return ""
 
    value = str(description).strip().lower()
 
    for suffix in [".com", ".net", ".org"]:
        if value.endswith(suffix):
            value = value[: -len(suffix)]
 
    return value.strip()
 
 
def descriptions_match(bank_description, accounting_description):
    """
    Determine whether two transaction descriptions represent
    the same merchant.
    """
 
    return (
        normalize_description(bank_description)
        == normalize_description(accounting_description)
    )
 
 
# ============================================================
# CSV HELPERS
# ============================================================
 
def load_csv(file_path, required_columns):
    """
    Load a CSV file and validate its required columns.
 
    Returns a list of dictionaries.
    """
 
    if not os.path.exists(file_path):
        raise FileNotFoundError(
            f"CSV file not found: {file_path}"
        )
 
    with open(
        file_path,
        "r",
        newline="",
        encoding="utf-8-sig",
    ) as file:
 
        reader = csv.DictReader(file)
 
        if reader.fieldnames is None:
            raise ValueError(
                f"CSV file has no header: {file_path}"
            )
 
        missing_columns = [
            column
            for column in required_columns
            if column not in reader.fieldnames
        ]
 
        if missing_columns:
            raise ValueError(
                f"{file_path} is missing required columns: "
                f"{missing_columns}"
            )
 
        rows = []
 
        for row in reader:
            cleaned_row = {
                key: value.strip() if isinstance(value, str) else value
                for key, value in row.items()
            }
 
            # Normalize amount
            cleaned_row["amount"] = amount_to_string(
                cleaned_row["amount"]
            )
 
            rows.append(cleaned_row)
 
        return rows
 
 
def load_transactions(
    bank_file=None,
    accounting_file=None,
):
    """
    Load bank and accounting transactions.
 
    If paths are not supplied, use the default project files.
    """
 
    bank_file = bank_file or BANK_FILE
    accounting_file = accounting_file or ACCOUNTING_FILE
 
    bank_transactions = load_csv(
        bank_file,
        ["date", "description", "amount"],
    )
 
    accounting_transactions = load_csv(
        accounting_file,
        ["date", "description", "amount"],
    )
 
    return bank_transactions, accounting_transactions
 
 
def write_csv(
    file_path,
    fieldnames,
    rows,
):
    """
    Safely write CSV data.
 
    Data is first written to a temporary file and then
    atomically moved into place.
    """
 
    directory = os.path.dirname(os.path.abspath(file_path))
 
    os.makedirs(directory, exist_ok=True)
 
    temp_path = f"{file_path}.tmp"
 
    with open(
        temp_path,
        "w",
        newline="",
        encoding="utf-8",
    ) as file:
 
        writer = csv.DictWriter(
            file,
            fieldnames=fieldnames,
        )
 
        writer.writeheader()
 
        for row in rows:
            writer.writerow(row)
 
    os.replace(temp_path, file_path)
 
 
# ============================================================
# TRANSACTION MATCHING
# ============================================================
 
def same_transaction_identity(
    bank_transaction,
    accounting_transaction,
):
    """
    Check whether two transactions have the same date
    and merchant.
    """
 
    return (
        bank_transaction["date"]
        == accounting_transaction["date"]
        and descriptions_match(
            bank_transaction["description"],
            accounting_transaction["description"],
        )
    )
 
def find_best_accounting_match(
    bank_transaction,
    accounting_transactions,
    used_indices,
):
    """
    Find the best accounting match for a bank transaction,
    skipping any accounting transaction already claimed by
    an earlier match.
 
    Priority:
        1. Same date + merchant + amount
        2. Same date + merchant
    """
 
    exact_match_index = None
    identity_match_index = None
 
    bank_amount = parse_amount(bank_transaction["amount"])
 
    for index, accounting_transaction in enumerate(accounting_transactions):
 
        if index in used_indices:
            continue
 
        if not same_transaction_identity(
            bank_transaction,
            accounting_transaction,
        ):
            continue
 
        if identity_match_index is None:
            identity_match_index = index
 
        if parse_amount(accounting_transaction["amount"]) == bank_amount:
            exact_match_index = index
            break
 
    if exact_match_index is not None:
        return exact_match_index, accounting_transactions[exact_match_index]
 
    if identity_match_index is not None:
        return identity_match_index, accounting_transactions[identity_match_index]
 
    return None, None
    
# ============================================================
# DETERMINISTIC RECONCILIATION
# ============================================================
 
def perform_reconciliation(
    bank_file=None,
    accounting_file=None,
):
    """
    Perform deterministic reconciliation.
 
    IMPORTANT:
    This function is the financial source of truth.
 
    The AI should never invent or modify these figures.
    """
 
    bank_transactions, accounting_transactions = load_transactions(
        bank_file,
        accounting_file,
    )
 
    matched = []
    mismatches = []
    missing_from_accounting = []
    missing_from_bank = []
 
    matched_accounting_indices = set()
 
    # --------------------------------------------------------
    # Bank -> Accounting
    # --------------------------------------------------------
 
    for bank_transaction in bank_transactions:
 
        match_index, match = find_best_accounting_match(
            bank_transaction,
            accounting_transactions,
            matched_accounting_indices,
        )
 
        if match is None:
 
            missing_from_accounting.append(
                {
                    "date": bank_transaction["date"],
                    "description": bank_transaction["description"],
                    "amount": bank_transaction["amount"],
                }
            )
 
            continue
 
        matched_accounting_indices.add(match_index)
        bank_amount = parse_amount(
            bank_transaction["amount"]
        )
 
        accounting_amount = parse_amount(
            match["amount"]
        )
 
        if bank_amount == accounting_amount:
 
            matched.append(
                {
                    "date": bank_transaction["date"],
                    "description": bank_transaction["description"],
                    "amount": amount_to_string(bank_amount),
                }
            )
 
        else:
 
            difference = bank_amount - accounting_amount
 
            mismatches.append(
                {
                    "date": bank_transaction["date"],
                    "description": bank_transaction["description"],
                    "bank_amount": amount_to_string(bank_amount),
                    "accounting_amount": amount_to_string(
                        accounting_amount
                    ),
                    "difference": amount_to_string(difference),
                }
            )
 
    # --------------------------------------------------------
    # Accounting -> Bank
    # --------------------------------------------------------
 
    for index, accounting_transaction in enumerate(
        accounting_transactions
    ):
 
        if index in matched_accounting_indices:
            continue
 
        # Check whether it has an identity match in bank
        found_in_bank = False
 
        for bank_transaction in bank_transactions:
 
            if same_transaction_identity(
                bank_transaction,
                accounting_transaction,
            ):
 
                found_in_bank = True
                break
 
        if not found_in_bank:
 
            missing_from_bank.append(
                {
                    "date": accounting_transaction["date"],
                    "description": accounting_transaction[
                        "description"
                    ],
                    "amount": accounting_transaction["amount"],
                }
            )
 
    return {
        "matched": matched,
        "mismatches": mismatches,
        "missing_from_accounting": missing_from_accounting,
        "missing_from_bank": missing_from_bank,
    }
 
 
# ============================================================
# INVESTIGATION
# ============================================================
 
def perform_investigation(
    date,
    description,
    bank_file=None,
    accounting_file=None,
):
    """
    Investigate a specific transaction.
 
    This compares the transaction across both datasets.
    """
 
    bank_transactions, accounting_transactions = load_transactions(
        bank_file,
        accounting_file,
    )
 
    bank_matches = []
    accounting_matches = []
 
    for transaction in bank_transactions:
 
        if (
            transaction["date"] == date
            and descriptions_match(
                transaction["description"],
                description,
            )
        ):
 
            bank_matches.append(transaction)
 
    for transaction in accounting_transactions:
 
        if (
            transaction["date"] == date
            and descriptions_match(
                transaction["description"],
                description,
            )
        ):
 
            accounting_matches.append(transaction)
 
    result = {
        "date": date,
        "description": description,
        "found_in_bank": len(bank_matches) > 0,
        "found_in_accounting": len(accounting_matches) > 0,
        "bank_transactions": bank_matches,
        "accounting_transactions": accounting_matches,
    }
 
    # --------------------------------------------------------
    # Determine investigation finding
    # --------------------------------------------------------
 
    if bank_matches and not accounting_matches:
 
        result["finding"] = "missing_from_accounting"
 
        result["summary"] = (
            f"{description} on {date} exists in the bank "
            f"statement but is missing from accounting."
        )
 
    elif accounting_matches and not bank_matches:
 
        result["finding"] = "missing_from_bank"
 
        result["summary"] = (
            f"{description} on {date} exists in accounting "
            f"but is missing from the bank statement."
        )
 
    elif bank_matches and accounting_matches:
 
        bank_amount = parse_amount(
            bank_matches[0]["amount"]
        )
 
        accounting_amount = parse_amount(
            accounting_matches[0]["amount"]
        )
 
        if bank_amount == accounting_amount:
 
            result["finding"] = "matched"
 
            result["summary"] = (
                f"{description} on {date} exists in both "
                f"systems with the same amount."
            )
 
        else:
 
            difference = bank_amount - accounting_amount
 
            result["finding"] = "amount_mismatch"
 
            result["difference"] = amount_to_string(
                difference
            )
 
            result["summary"] = (
                f"{description} on {date} exists in both "
                f"systems but the amounts differ by "
                f"{format_money(difference)}."
            )
 
    else:
 
        result["finding"] = "not_found"
 
        result["summary"] = (
            f"{description} on {date} could not be found "
            f"in either dataset."
        )
 
    return result
 
 
# ============================================================
# PRIORITIZATION
# ============================================================
 
def prioritize_findings_impl(
    reconciliation,
):
    """
    Deterministically prioritize reconciliation issues.
 
    Financial amounts remain calculated by Python.
    """
 
    priorities = []
 
    # --------------------------------------------------------
    # Amount mismatches
    # --------------------------------------------------------
 
    for issue in reconciliation["mismatches"]:
 
        difference = abs(
            parse_amount(issue["difference"])
        )
 
        if difference >= Decimal("500"):
            priority = "HIGH"
 
        elif difference >= Decimal("50"):
            priority = "MEDIUM"
 
        else:
            priority = "LOW"
 
        priorities.append(
            {
                "type": "amount_mismatch",
                "date": issue["date"],
                "description": issue["description"],
                "amount": issue["difference"],
                "priority": priority,
                "reason": (
                    f"Amount difference is "
                    f"{format_money(difference)}."
                ),
            }
        )
 
    # --------------------------------------------------------
    # Missing from accounting
    # --------------------------------------------------------
 
    for issue in reconciliation[
        "missing_from_accounting"
    ]:
 
        amount = abs(
            parse_amount(issue["amount"])
        )
 
        if amount >= Decimal("500"):
            priority = "HIGH"
        else:
            priority = "MEDIUM"
 
        priorities.append(
            {
                "type": "missing_from_accounting",
                "date": issue["date"],
                "description": issue["description"],
                "amount": issue["amount"],
                "priority": priority,
                "reason": (
                    "Transaction exists in the bank "
                    "but is absent from accounting."
                ),
            }
        )
 
    # --------------------------------------------------------
    # Missing from bank
    # --------------------------------------------------------
 
    for issue in reconciliation[
        "missing_from_bank"
    ]:
 
        amount = abs(
            parse_amount(issue["amount"])
        )
 
        if amount >= Decimal("500"):
            priority = "HIGH"
        else:
            priority = "MEDIUM"
 
        priorities.append(
            {
                "type": "missing_from_bank",
                "date": issue["date"],
                "description": issue["description"],
                "amount": issue["amount"],
                "priority": priority,
                "reason": (
                    "Transaction exists in accounting "
                    "but is absent from the bank."
                ),
            }
        )
 
    # Sort HIGH -> MEDIUM -> LOW
    priority_order = {
        "HIGH": 0,
        "MEDIUM": 1,
        "LOW": 2,
    }
 
    priorities.sort(
        key=lambda item: priority_order[item["priority"]]
    )
 
    return priorities
 
 
# ============================================================
# CORRECTION PROPOSALS
# ============================================================
 
def generate_correction_proposals_impl(
    reconciliation,
):
    """
    Generate proposed corrections.
 
    IMPORTANT:
    Every proposal requires explicit human approval.
    """
 
    proposals = []
 
    # --------------------------------------------------------
    # Amount mismatch
    # --------------------------------------------------------
 
    for issue in reconciliation["mismatches"]:
 
        proposals.append(
            {
                "action": "update_accounting_transaction",
                "date": issue["date"],
                "description": issue["description"],
                "current_amount": issue[
                    "accounting_amount"
                ],
                "new_amount": issue["bank_amount"],
                "reason": (
                    "Accounting amount differs from "
                    "the bank statement."
                ),
                "requires_approval": True,
                "status": "pending",
            }
        )
 
    # --------------------------------------------------------
    # Missing from accounting
    # --------------------------------------------------------
 
    for issue in reconciliation[
        "missing_from_accounting"
    ]:
 
        proposals.append(
            {
                "action": "add_accounting_transaction",
                "date": issue["date"],
                "description": issue["description"],
                "amount": issue["amount"],
                "reason": (
                    "Transaction exists in the bank "
                    "but is missing from accounting."
                ),
                "requires_approval": True,
                "status": "pending",
            }
        )
 
    # --------------------------------------------------------
    # Missing from bank
    # --------------------------------------------------------
 
    for issue in reconciliation[
        "missing_from_bank"
    ]:
 
        proposals.append(
            {
                "action": "mark_transaction_for_review",
                "date": issue["date"],
                "description": issue["description"],
                "amount": issue["amount"],
                "reason": (
                    "Transaction exists in accounting "
                    "but is missing from the bank."
                ),
                "requires_approval": True,
                "status": "pending",
            }
        )
 
    return proposals
 
 
# ============================================================
# SAFE ACCOUNTING UPDATES
# ============================================================
 
def update_accounting_transaction_impl(
    date,
    description,
    new_amount,
    accounting_file=None,
):
    """
    Update an existing accounting transaction.
 
    This function only executes after explicit approval.
    """
 
    accounting_file = (
        accounting_file or ACCOUNTING_FILE
    )
 
    transactions = load_csv(
        accounting_file,
        ["date", "description", "amount"],
    )
 
    updated = False
 
    for transaction in transactions:
 
        if (
            transaction["date"] == date
            and descriptions_match(
                transaction["description"],
                description,
            )
        ):
 
            transaction["amount"] = amount_to_string(
                new_amount
            )
 
            updated = True
            break
 
    if not updated:
        raise ValueError(
            f"Could not find accounting transaction "
            f"{description} on {date}."
        )
 
    write_csv(
        accounting_file,
        ["date", "description", "amount"],
        transactions,
    )
 
    return {
        "success": True,
        "action": "update_accounting_transaction",
        "date": date,
        "description": description,
        "new_amount": amount_to_string(new_amount),
        "message": (
            f"Updated {description} on {date} "
            f"to {amount_to_string(new_amount)}."
        ),
    }
 
 
def add_accounting_transaction_impl(
    date,
    description,
    amount,
    accounting_file=None,
):
    """
    Add a new transaction to accounting.
 
    This function only executes after explicit approval.
    """
 
    accounting_file = (
        accounting_file or ACCOUNTING_FILE
    )
 
    transactions = load_csv(
        accounting_file,
        ["date", "description", "amount"],
    )
 
    # Prevent accidental duplicates.
    for transaction in transactions:
 
        if (
            transaction["date"] == date
            and descriptions_match(
                transaction["description"],
                description,
            )
            and parse_amount(
                transaction["amount"]
            )
            == parse_amount(amount)
        ):
 
            return {
                "success": True,
                "action": "add_accounting_transaction",
                "date": date,
                "description": description,
                "amount": amount_to_string(amount),
                "message": (
                    "Transaction already exists. "
                    "No duplicate was created."
                ),
            }
 
    new_transaction = {
        "date": date,
        "description": description,
        "amount": amount_to_string(amount),
    }
 
    transactions.append(new_transaction)
 
    write_csv(
        accounting_file,
        ["date", "description", "amount"],
        transactions,
    )
 
    return {
        "success": True,
        "action": "add_accounting_transaction",
        "date": date,
        "description": description,
        "amount": amount_to_string(amount),
        "message": (
            f"Added {description} on {date} "
            f"to accounting."
        ),
    }
 
 
def save_review_item_impl(
    date,
    description,
    amount,
    review_file=None,
):
    """
    Save a transaction to the review queue.
 
    This is used for cases where the agent cannot safely
    make an accounting correction.
    """
 
    review_file = review_file or REVIEW_FILE
 
    existing_rows = []
 
    if os.path.exists(review_file):
 
        existing_rows = load_csv(
            review_file,
            ["date", "description", "amount"],
        )
 
    for row in existing_rows:
 
        if (
            row["date"] == date
            and descriptions_match(
                row["description"],
                description,
            )
            and parse_amount(
                row["amount"]
            )
            == parse_amount(amount)
        ):
 
            return {
                "success": True,
                "action": "mark_transaction_for_review",
                "date": date,
                "description": description,
                "amount": amount_to_string(amount),
                "message": (
                    "Transaction is already in "
                    "the review queue."
                ),
            }
 
    existing_rows.append(
        {
            "date": date,
            "description": description,
            "amount": amount_to_string(amount),
        }
    )
 
    write_csv(
        review_file,
        ["date", "description", "amount"],
        existing_rows,
    )
 
    return {
        "success": True,
        "action": "mark_transaction_for_review",
        "date": date,
        "description": description,
        "amount": amount_to_string(amount),
        "message": (
            f"Marked {description} on {date} "
            f"for manual review."
        ),
    }
 
 
# ============================================================
# EXECUTE APPROVED PROPOSALS
# ============================================================
 
def execute_approved_proposals(
    proposals,
    accounting_file=None,
    review_file=None,
):
    """
    Execute ONLY proposals whose status is approved.
 
    Rejected or pending proposals are never executed.
    """
 
    results = []
 
    for proposal in proposals:
 
        if proposal.get("status") != "approved":
 
            results.append(
                {
                    "success": False,
                    "skipped": True,
                    "proposal": proposal,
                    "message": (
                        "Proposal was not approved. "
                        "No action taken."
                    ),
                }
            )
 
            continue
 
        action = proposal.get("action")
 
        try:
 
            if action == "update_accounting_transaction":
 
                result = update_accounting_transaction_impl(
                    date=proposal["date"],
                    description=proposal["description"],
                    new_amount=proposal["new_amount"],
                    accounting_file=accounting_file,
                )
 
            elif action == "add_accounting_transaction":
 
                result = add_accounting_transaction_impl(
                    date=proposal["date"],
                    description=proposal["description"],
                    amount=proposal["amount"],
                    accounting_file=accounting_file,
                )
 
            elif action == "mark_transaction_for_review":
 
                result = save_review_item_impl(
                    date=proposal["date"],
                    description=proposal["description"],
                    amount=proposal["amount"],
                    review_file=review_file,
                )
 
            else:
 
                raise ValueError(
                    f"Unknown correction action: {action}"
                )
 
            results.append(result)
 
        except Exception as error:
 
            results.append(
                {
                    "success": False,
                    "action": action,
                    "date": proposal.get("date"),
                    "description": proposal.get(
                        "description"
                    ),
                    "error": str(error),
                }
            )
 
    return results
 
 
# ============================================================
# STRANDS TOOLS
# ============================================================
 
@tool
def reconcile_transactions() -> dict:
    """
    Reconcile the active bank and accounting files.
 
    Returns matched transactions, mismatches, and missing
    transactions.
    """
 
    bank_file = _RUNTIME_CONTEXT["bank_file"]
    accounting_file = _RUNTIME_CONTEXT["accounting_file"]
 
    return perform_reconciliation(
        bank_file,
        accounting_file,
    )
 
 
@tool
def investigate_transaction(
    date: str,
    description: str,
) -> dict:
    """
    Investigate a specific transaction across the bank
    and accounting records.
    """
 
    bank_file = _RUNTIME_CONTEXT["bank_file"]
    accounting_file = _RUNTIME_CONTEXT["accounting_file"]
 
    return perform_investigation(
        date=date,
        description=description,
        bank_file=bank_file,
        accounting_file=accounting_file,
    )
 
 
@tool
def prioritize_findings(
    reconciliation: dict,
) -> dict:
    """
    Prioritize reconciliation findings according to
    deterministic business rules.
    """
 
    return prioritize_findings_impl(
        reconciliation
    )
 
 
@tool
def prioritize_all_issues() -> dict:
    """
    Reconcile the active files and prioritize all issues.
    """
 
    bank_file = _RUNTIME_CONTEXT["bank_file"]
    accounting_file = _RUNTIME_CONTEXT["accounting_file"]
 
    reconciliation = perform_reconciliation(
        bank_file,
        accounting_file,
    )
 
    return prioritize_findings_impl(
        reconciliation
    )
 
 
@tool
def generate_correction_proposals(
    reconciliation: dict,
) -> dict:
    """
    Generate correction proposals.
 
    Every correction requires explicit human approval.
    """
 
    return generate_correction_proposals_impl(
        reconciliation
    )
 
 
# ============================================================
# AGENT ORCHESTRATION
# ============================================================
 
def run_agent_orchestration(
    issues,
):
    """
    Ask the Strands agent to investigate the reconciliation
    issues and summarize what it found.
 
    IMPORTANT:
    The returned narration is not the financial source of truth.
    Python reconciliation results remain authoritative.
    """
 
    if not issues:
 
        return (
            "No reconciliation issues were found. "
            "All transactions are currently reconciled."
        )
 
    agent = Agent(
        model=model,
        tools=[
            investigate_transaction,
            prioritize_all_issues,
        ],
    )
 
    issue_text = "\n".join(
        [
            (
                f"- {issue.get('description')} "
                f"on {issue.get('date')}"
            )
            for issue in issues
        ]
    )
 
    prompt = f"""
You are ReconcileAI, an AI financial reconciliation assistant.
 
The deterministic Python reconciliation engine has identified
the following unresolved issues:
 
{issue_text}
 
Your job is to investigate each issue.
 
For EACH issue:
1. Call investigate_transaction.
2. Determine whether the transaction exists in the bank,
   accounting, or both.
3. Call prioritize_all_issues after investigating.
4. Give a concise explanation.
 
Important rules:
- Do not invent financial facts.
- Do not change transaction amounts.
- Do not claim that a correction was executed.
- Do not assume why a transaction is missing.
- Python's reconciliation results are the source of truth.
- Your role is investigation and explanation.
 
At the end, provide a short 3-5 sentence summary of the
most important findings.
"""
 
    response = agent(prompt)
 
    return str(response)
 
 
# ============================================================
# INVESTIGATION HELPERS
# ============================================================
 
def filter_investigations_to_unresolved(
    investigations,
    final_reconciliation,
):
    """
    Remove investigations that are no longer unresolved.
 
    Useful after approved corrections are executed.
    """
 
    unresolved_keys = set()
 
    for issue in final_reconciliation[
        "mismatches"
    ]:
 
        unresolved_keys.add(
            (
                issue["date"],
                normalize_description(
                    issue["description"]
                ),
            )
        )
 
    for issue in final_reconciliation[
        "missing_from_accounting"
    ]:
 
        unresolved_keys.add(
            (
                issue["date"],
                normalize_description(
                    issue["description"]
                ),
            )
        )
 
    for issue in final_reconciliation[
        "missing_from_bank"
    ]:
 
        unresolved_keys.add(
            (
                issue["date"],
                normalize_description(
                    issue["description"]
                ),
            )
        )
 
    filtered = []
 
    for investigation in investigations:
 
        key = (
            investigation["date"],
            normalize_description(
                investigation["description"]
            ),
        )
 
        if key in unresolved_keys:
            filtered.append(investigation)
 
    return filtered
 
 
def format_investigations_for_prompt(
    investigations,
):
    """
    Convert investigation dictionaries into concise
    human-readable text for the AI commentary.
    """
 
    if not investigations:
        return "No unresolved investigations."
 
    lines = []
 
    for investigation in investigations:
 
        lines.append(
            f"""
Transaction: {investigation['description']}
Date: {investigation['date']}
Finding: {investigation['finding']}
Summary: {investigation['summary']}
"""
        )
 
    return "\n".join(lines)
 
 
# ============================================================
# FINAL REPORT
# ============================================================
 
def build_final_report(
    initial_reconciliation,
    investigations,
    priorities,
    proposals,
    execution_results,
    final_reconciliation,
    final_priorities,
):
    """
    Build a deterministic final report.
 
    This report is based on Python-calculated facts,
    not LLM-generated numbers.
    """
 
    initial_issue_count = (
        len(initial_reconciliation["mismatches"])
        + len(
            initial_reconciliation[
                "missing_from_accounting"
            ]
        )
        + len(
            initial_reconciliation[
                "missing_from_bank"
            ]
        )
    )
 
    final_issue_count = (
        len(final_reconciliation["mismatches"])
        + len(
            final_reconciliation[
                "missing_from_accounting"
            ]
        )
        + len(
            final_reconciliation[
                "missing_from_bank"
            ]
        )
    )
 
    successful_actions = [
        result
        for result in execution_results
        if result.get("success")
    ]
 
    failed_actions = [
        result
        for result in execution_results
        if not result.get("success")
        and not result.get("skipped")
    ]
 
    return {
        "initial": {
            "matched_count": len(
                initial_reconciliation["matched"]
            ),
            "issue_count": initial_issue_count,
        },
        "investigations": investigations,
        "priorities": priorities,
        "proposals": proposals,
        "execution": {
            "successful_actions": successful_actions,
            "failed_actions": failed_actions,
        },
        "final": {
            "matched_count": len(
                final_reconciliation["matched"]
            ),
            "issue_count": final_issue_count,
            "reconciliation": final_reconciliation,
            "priorities": final_priorities,
        },
        "status": (
            "RECONCILED"
            if final_issue_count == 0
            else "ISSUES_REMAIN"
        ),
    }
 
 
# ============================================================
# AI COMMENTARY
# ============================================================
 
def get_ai_commentary(
    fact_report,
    investigations,
    final_reconciliation,
):
    """
    Ask Claude to explain the final deterministic report.
 
    Claude does not calculate or modify financial facts.
    """
 
    unresolved_investigations = (
        filter_investigations_to_unresolved(
            investigations,
            final_reconciliation,
        )
    )
 
    investigation_text = (
        format_investigations_for_prompt(
            unresolved_investigations
        )
    )
 
    final_issue_count = (
        len(final_reconciliation["mismatches"])
        + len(
            final_reconciliation[
                "missing_from_accounting"
            ]
        )
        + len(
            final_reconciliation[
                "missing_from_bank"
            ]
        )
    )
 
    if final_issue_count == 0:
 
        status_text = (
            "The final deterministic reconciliation has "
            "zero unresolved issues."
        )
 
    else:
 
        status_text = (
            f"The final deterministic reconciliation has "
            f"{final_issue_count} unresolved issue(s)."
        )
 
    prompt = f"""
You are the final AI analyst for ReconcileAI.
 
The deterministic Python reconciliation engine is the
SOURCE OF TRUTH.
 
Never invent numbers or transaction facts.
 
Final status:
{status_text}
 
Final fact report:
{fact_report}
 
Unresolved investigations:
{investigation_text}
 
Write a concise professional analyst commentary.
 
Rules:
- Do not change any numbers.
- Do not invent causes.
- Do not claim a correction happened unless the fact report
  confirms successful execution.
- Clearly distinguish between confirmed facts and unresolved
  issues.
- If everything is reconciled, say so clearly.
- If issues remain, explain what still needs human attention.
- Keep the commentary to approximately 3-6 sentences.
"""
 
    try:
 
        agent = Agent(
            model=model,
            tools=[
                investigate_transaction,
                prioritize_findings,
                generate_correction_proposals,
            ],
        )
 
        response = agent(prompt)
 
        text = str(response).strip()
 
        # Remove accidental repeated headers.
        if text.startswith("ReconcileAI"):
            lines = text.splitlines()
 
            if len(lines) > 1:
                text = "\n".join(lines[1:]).strip()
 
        return text
 
    except Exception as error:
 
        # This is intentionally NOT presented as AI output.
        return (
            "AI commentary is currently unavailable. "
            f"Deterministic reconciliation completed successfully. "
            f"Technical reason: {error}"
        )
 
 
# ============================================================
# CLI HUMAN APPROVAL
# ============================================================
 
def request_approval(
    proposals,
):
    """
    CLI-only approval flow.
 
    Streamlit should use buttons instead of this function.
    """
 
    approved = []
 
    for proposal in proposals:
 
        print("\n" + "=" * 60)
        print("CORRECTION PROPOSAL")
        print("=" * 60)
 
        print(
            f"Action: {proposal['action']}"
        )
 
        print(
            f"Date: {proposal['date']}"
        )
 
        print(
            f"Description: {proposal['description']}"
        )
 
        if "current_amount" in proposal:
 
            print(
                f"Current amount: "
                f"{proposal['current_amount']}"
            )
 
            print(
                f"New amount: "
                f"{proposal['new_amount']}"
            )
 
        elif "amount" in proposal:
 
            print(
                f"Amount: {proposal['amount']}"
            )
 
        print(
            f"Reason: {proposal['reason']}"
        )
 
        answer = input(
            "Approve this correction? [y/N]: "
        )
 
        if answer.strip().lower() == "y":
 
            proposal_copy = dict(proposal)
 
            proposal_copy["status"] = "approved"
 
            approved.append(proposal_copy)
 
        else:
 
            print("Proposal rejected.")
 
    return approved
 
 
# ============================================================
# COMPLETE CLI WORKFLOW
# ============================================================
 
def run_reconciliation_workflow():
    """
    Complete command-line ReconcileAI workflow.
 
    Streamlit can implement the same workflow with UI buttons.
    """
 
    print("\n")
    print("=" * 70)
    print("RECONCILEAI")
    print("=" * 70)
 
    # --------------------------------------------------------
    # 1. Initial reconciliation
    # --------------------------------------------------------
 
    print("\n[1/7] Running deterministic reconciliation...")
 
    reconciliation = perform_reconciliation()
 
    print(
        f"Matched: {len(reconciliation['matched'])}"
    )
 
    print(
        f"Mismatches: {len(reconciliation['mismatches'])}"
    )
 
    print(
        "Missing from accounting: "
        f"{len(reconciliation['missing_from_accounting'])}"
    )
 
    print(
        "Missing from bank: "
        f"{len(reconciliation['missing_from_bank'])}"
    )
 
    # --------------------------------------------------------
    # 2. Build issue list
    # --------------------------------------------------------
 
    issues = (
        reconciliation["mismatches"]
        + reconciliation["missing_from_accounting"]
        + reconciliation["missing_from_bank"]
    )
 
    if not issues:
 
        print("\nEverything is already reconciled.")
 
        return
 
    # --------------------------------------------------------
    # 3. AI investigation
    # --------------------------------------------------------
 
    print("\n[2/7] AI agent investigating issues...")
 
    try:
 
        agent_summary = run_agent_orchestration(
            issues
        )
 
        print("\nAgent summary:")
        print(agent_summary)
 
    except Exception as error:
 
        print(
            "\nAI agent unavailable. "
            "Continuing with deterministic analysis."
        )
 
        print(
            f"Reason: {error}"
        )
 
    # --------------------------------------------------------
    # 4. Deterministic investigations
    # --------------------------------------------------------
 
    print(
        "\n[3/7] Performing transaction investigations..."
    )
 
    investigations = []
 
    for issue in issues:
 
        investigation = perform_investigation(
            issue["date"],
            issue["description"],
        )
 
        investigations.append(
            investigation
        )
 
    # --------------------------------------------------------
    # 5. Prioritize + proposals
    # --------------------------------------------------------
 
    print(
        "\n[4/7] Prioritizing findings..."
    )
 
    priorities = prioritize_findings_impl(
        reconciliation
    )
 
    print(
        "\n[5/7] Generating correction proposals..."
    )
 
    proposals = (
        generate_correction_proposals_impl(
            reconciliation
        )
    )
 
    # --------------------------------------------------------
    # 6. Human approval
    # --------------------------------------------------------
 
    print(
        "\n[6/7] Human approval required..."
    )
 
    approved_proposals = request_approval(
        proposals
    )
 
    for proposal in proposals:
 
        if any(
            approved["action"] == proposal["action"]
            and approved["date"] == proposal["date"]
            and approved["description"]
            == proposal["description"]
            for approved in approved_proposals
        ):
 
            proposal["status"] = "approved"
 
    # --------------------------------------------------------
    # Execute approved proposals
    # --------------------------------------------------------
 
    execution_results = execute_approved_proposals(
        approved_proposals
    )
 
    # --------------------------------------------------------
    # 7. Final reconciliation
    # --------------------------------------------------------
 
    print(
        "\n[7/7] Running final reconciliation..."
    )
 
    final_reconciliation = perform_reconciliation()
 
    final_priorities = (
        prioritize_findings_impl(
            final_reconciliation
        )
    )
 
    final_report = build_final_report(
        initial_reconciliation=reconciliation,
        investigations=investigations,
        priorities=priorities,
        proposals=proposals,
        execution_results=execution_results,
        final_reconciliation=final_reconciliation,
        final_priorities=final_priorities,
    )
 
    # --------------------------------------------------------
    # Final output
    # --------------------------------------------------------
 
    print("\n")
    print("=" * 70)
    print("FINAL RESULT")
    print("=" * 70)
 
    print(
        f"Matched: "
        f"{len(final_reconciliation['matched'])}"
    )
 
    print(
        f"Mismatches: "
        f"{len(final_reconciliation['mismatches'])}"
    )
 
    print(
        "Missing from accounting: "
        f"{len(final_reconciliation['missing_from_accounting'])}"
    )
 
    print(
        "Missing from bank: "
        f"{len(final_reconciliation['missing_from_bank'])}"
    )
 
    print(
        f"Status: {final_report['status']}"
    )
 
    # --------------------------------------------------------
    # AI final commentary
    # --------------------------------------------------------
 
    print("\nGenerating AI analyst commentary...")
 
    commentary = get_ai_commentary(
        fact_report=final_report,
        investigations=investigations,
        final_reconciliation=final_reconciliation,
    )
 
    print("\nAI Analyst Commentary:")
    print(commentary)
 
    return final_report
 
 
# ============================================================
# MAIN
# ============================================================
 
if __name__ == "__main__":
    run_reconciliation_workflow()
 
