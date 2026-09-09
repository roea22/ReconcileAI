import os
import tempfile

import pandas as pd
import streamlit as st

from finance_agent import (
    perform_reconciliation,
    perform_investigation,
    build_final_report,
    get_ai_commentary,
    prioritize_findings_impl,
    generate_correction_proposals_impl,
    execute_approved_proposals,
)


st.set_page_config(
    page_title="ReconcileAI",
    page_icon="💰",
    layout="wide",
)

st.title("💰 ReconcileAI")
st.caption("AI-powered financial reconciliation with human approval")

st.divider()

# ============================================================
# SIDEBAR — FILE UPLOAD
# ============================================================

with st.sidebar:
    st.header("📂 Upload Data")

    bank_file = st.file_uploader(
        "Bank statement",
        type=["csv"],
        key="bank_upload",
    )

    accounting_file = st.file_uploader(
        "Accounting records",
        type=["csv"],
        key="accounting_upload",
    )

    st.divider()

    st.info(
        "ReconcileAI compares your bank transactions "
        "with your accounting records and identifies "
        "discrepancies."
    )


# ============================================================
# UPLOAD PREVIEW
# ============================================================

if bank_file is not None and accounting_file is not None:

    bank_df = pd.read_csv(bank_file)
    accounting_df = pd.read_csv(accounting_file)

    # Store uploaded data so it survives Streamlit reruns.
    st.session_state["bank_df"] = bank_df
    st.session_state["accounting_df"] = accounting_df

    st.success("Both files uploaded successfully.")

    st.subheader("📊 Uploaded Data")

    col1, col2 = st.columns(2)

    with col1:
        st.markdown("### Bank Statement")
        st.dataframe(
            bank_df,
            use_container_width=True,
            hide_index=True,
        )

    with col2:
        st.markdown("### Accounting Records")
        st.dataframe(
            accounting_df,
            use_container_width=True,
            hide_index=True,
        )

    st.divider()

    # ========================================================
    # RUN RECONCILIATION
    # ========================================================

    if st.button(
        "🔍 Run Reconciliation",
        type="primary",
        use_container_width=True,
    ):

        old_accounting_path = st.session_state.get("accounting_path")
        if old_accounting_path and os.path.exists(old_accounting_path):
            os.remove(old_accounting_path)

        old_review_path = st.session_state.get("review_path")
        if old_review_path and os.path.exists(old_review_path):
            os.remove(old_review_path)

        bank_path = None
        accounting_path = None
        review_path = None

        try:
            # Create temporary copies of the uploaded files.
            with tempfile.NamedTemporaryFile(
                mode="w",
                suffix=".csv",
                delete=False,
                encoding="utf-8",
                newline="",
            ) as temp_bank:

                bank_df.to_csv(
                    temp_bank,
                    index=False,
                )

                bank_path = temp_bank.name
                st.session_state["bank_path"] = bank_path

            with tempfile.NamedTemporaryFile(
                mode="w",
                suffix=".csv",
                delete=False,
                encoding="utf-8",
                newline="",
            ) as temp_accounting:

                accounting_df.to_csv(
                    temp_accounting,
                    index=False,
                )

                accounting_path = temp_accounting.name
                st.session_state["accounting_path"] = accounting_path

            with tempfile.NamedTemporaryFile(
                mode="w",
                suffix=".csv",
                delete=False,
                encoding="utf-8",
                newline="",
            ) as temp_review:

                temp_review.write("date,description,amount\n")

                review_path = temp_review.name
                st.session_state["review_path"] = review_path

            with st.spinner(
                "ReconcileAI is analyzing your transactions..."
            ):

                result = perform_reconciliation(
                    bank_path,
                    accounting_path,
                )

            # Save the REAL backend result.
            st.session_state["reconciliation"] = result
            st.session_state["priorities"] = prioritize_findings_impl(result)
            st.session_state["proposals"] = generate_correction_proposals_impl(result)

            st.success(
                "Reconciliation completed successfully!"
            )

        except Exception as e:

            st.error(
                f"Reconciliation failed: {e}"
            )

# ============================================================
# DISPLAY RESULTS
# ============================================================

if "reconciliation" in st.session_state:

    result = st.session_state["reconciliation"]

    matched = result["matched"]
    mismatches = result["mismatches"]
    missing_from_accounting = result["missing_from_accounting"]
    missing_from_bank = result["missing_from_bank"]

    st.header("📋 Reconciliation Results")

    bank_df = st.session_state.get("bank_df", pd.DataFrame())
    accounting_df = st.session_state.get("accounting_df", pd.DataFrame())

    col1, col2, col3, col4, col5 = st.columns(5)

    with col1:
        st.metric(
            "Bank",
            len(bank_df),
        )

    with col2:
        st.metric(
            "Accounting",
            len(accounting_df),
        )

    with col3:
        st.metric(
            "Matched",
            len(matched),
        )

    with col4:
        st.metric(
            "Mismatches",
            len(mismatches),
        )

    with col5:
        st.metric(
            "Missing",
            len(missing_from_accounting)
            + len(missing_from_bank),
        )

    st.divider()

    # ========================================================
    # MATCHED TRANSACTIONS
    # ========================================================

    st.subheader("✅ Matched Transactions")

    if matched:

        matched_df = pd.DataFrame(matched)

        st.dataframe(
            matched_df,
            use_container_width=True,
            hide_index=True,
        )

    else:

        st.info("No matched transactions.")

    # ========================================================
    # AMOUNT MISMATCHES
    # ========================================================

    st.subheader("⚠️ Amount Mismatches")

    if mismatches:

        mismatch_df = pd.DataFrame(mismatches)

        st.dataframe(
            mismatch_df,
            use_container_width=True,
            hide_index=True,
        )

    else:

        st.success(
            "No amount mismatches."
        )

    # ========================================================
    # MISSING FROM ACCOUNTING
    # ========================================================

    st.subheader("❌ Missing from Accounting")

    if missing_from_accounting:

        missing_accounting_df = pd.DataFrame(
            missing_from_accounting
        )

        st.dataframe(
            missing_accounting_df,
            use_container_width=True,
            hide_index=True,
        )

    else:

        st.success(
            "No transactions missing from accounting."
        )

    # ========================================================
    # MISSING FROM BANK
    # ========================================================

    st.subheader("❌ Missing from Bank")

    if missing_from_bank:

        missing_bank_df = pd.DataFrame(
            missing_from_bank
        )

        st.dataframe(
            missing_bank_df,
            use_container_width=True,
            hide_index=True,
        )

    else:

        st.success(
            "No transactions missing from the bank."
        )

    st.divider()
    st.subheader("🧭 Prioritized Issues")

    priorities = st.session_state.get("priorities", [])
    if priorities:
        st.dataframe(
            pd.DataFrame(priorities),
            use_container_width=True,
            hide_index=True,
        )
    else:
        st.success("No issues to prioritize.")

    st.subheader("📝 Correction Proposals")

    proposals = st.session_state.get("proposals", [])
    if proposals:
        for i, proposal in enumerate(proposals):
            with st.container():
                st.write(f"**Action:** {proposal.get('action', '')}")
                st.write(f"**Date:** {proposal.get('date', '')}")
                st.write(f"**Description:** {proposal.get('description', '')}")
                st.write(f"**Reason:** {proposal.get('reason', '')}")

                if "current_amount" in proposal or "new_amount" in proposal:
                    st.write(
                        f"**Amount:** {proposal.get('current_amount', '')} -> "
                        f"{proposal.get('new_amount', '')}"
                    )
                elif "amount" in proposal:
                    st.write(f"**Amount:** {proposal['amount']}")

                st.write(f"**Status:** {proposal.get('status', '')}")

                approve_col, reject_col = st.columns(2)
                with approve_col:
                    if st.button("✅ Approve", key=f"approve_{i}"):
                        st.session_state["proposals"][i]["status"] = "approved"
                        st.rerun()
                with reject_col:
                    if st.button("❌ Reject", key=f"reject_{i}"):
                        st.session_state["proposals"][i]["status"] = "rejected"
                        st.rerun()
    else:
        st.info("No corrections proposed.")

    if st.button("🚀 Execute Approved", use_container_width=True):
        st.session_state["execution_results"] = execute_approved_proposals(
            st.session_state["proposals"],
            accounting_file=st.session_state["accounting_path"],
            review_file=st.session_state["review_path"],
        )

        final_result = perform_reconciliation(
            bank_file=st.session_state.get("bank_path"),
            accounting_file=st.session_state["accounting_path"],
        )
        st.session_state["final_reconciliation"] = final_result

        issues = (
            st.session_state["reconciliation"]["mismatches"]
            + st.session_state["reconciliation"]["missing_from_accounting"]
            + st.session_state["reconciliation"]["missing_from_bank"]
        )
        investigations = [
            perform_investigation(
                issue["date"],
                issue["description"],
                bank_file=st.session_state["bank_path"],
                accounting_file=st.session_state["accounting_path"],
            )
            for issue in issues
        ]
        final_priorities = prioritize_findings_impl(final_result)
        st.session_state["final_report"] = build_final_report(
            initial_reconciliation=st.session_state["reconciliation"],
            investigations=investigations,
            priorities=st.session_state["priorities"],
            proposals=st.session_state["proposals"],
            execution_results=st.session_state["execution_results"],
            final_reconciliation=final_result,
            final_priorities=final_priorities,
        )
        with st.spinner("Generating AI analyst commentary..."):
            st.session_state["ai_commentary"] = get_ai_commentary(
                fact_report=st.session_state["final_report"],
                investigations=investigations,
                final_reconciliation=final_result,
            )
        st.session_state["investigations"] = investigations
        st.rerun()

    if st.session_state.get("final_reconciliation"):
        final_result = st.session_state["final_reconciliation"]

        st.header("✅ Final Reconciliation")

        final_matched = final_result["matched"]
        final_mismatches = final_result["mismatches"]
        final_missing = (
            len(final_result["missing_from_accounting"])
            + len(final_result["missing_from_bank"])
        )

        col1, col2, col3 = st.columns(3)

        with col1:
            st.metric("Matched", len(final_matched))

        with col2:
            st.metric("Mismatches", len(final_mismatches))

        with col3:
            st.metric("Missing", final_missing)

        for execution_result in st.session_state.get("execution_results", []):
            if execution_result.get("success"):
                st.success(execution_result.get("message", "Success"))
            else:
                st.error(
                    execution_result.get(
                        "error",
                        execution_result.get("message", "Execution failed."),
                    )
                )
        with st.expander("🔎 Investigations"):
            for investigation in st.session_state.get("investigations", []):
                st.write(f"**Description:** {investigation.get('description', '')}")
                st.write(f"**Date:** {investigation.get('date', '')}")
                st.write(f"**Finding:** {investigation.get('finding', '')}")
                st.write(f"**Summary:** {investigation.get('summary', '')}")

        st.subheader("🤖 AI Analyst Commentary")
        st.info(st.session_state.get("ai_commentary", ""))

else:

    st.info(
        "👈 Upload your bank statement and accounting "
        "records to begin reconciliation."
    )