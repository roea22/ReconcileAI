
import shutil

# Restore the clean demo state
shutil.copy("bank_statement_backup.csv", "bank_statement.csv")
shutil.copy("accounting_records_backup.csv", "accounting_records.csv")

# Clear the review queue
open("review_queue.csv", "w").write(
    "date,description,amount,status\n"
)

print("Demo data reset successfully.")

