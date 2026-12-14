"""Version-consistent comparison evidence from one read-only SQLite snapshot."""
import sqlite3
from backend.database import document


def comparison_from_database(db):
    # A single read transaction also protects against legacy in-place metadata updates.
    db.execute("BEGIN")
    try:
        if db.execute("SELECT 1 FROM documents WHERE name='comparison'").fetchone():
            result = document(db, "comparison")
        else:
            # Compatibility with committed pre-Phase-4 databases: all substantive
            # evidence was retained in SQLite; the full-call timing was JSON-only.
            evidence = document(db, "change_request")
            result = {"baseline": document(db, "baseline_summary"), "revised": document(db, "summary"),
                      "assessment_answers": document(db, "answers"), "incremental": evidence,
                      "execution": {"elapsed_seconds": evidence.get("elapsed_seconds_to_publication", 0),
                                    "scope": "Legacy time through publication; complete-call timing is not retained transactionally"}}
        if result["revised"] != document(db, "summary") or result["assessment_answers"] != document(db, "answers"):
            raise sqlite3.DatabaseError("Comparison and published results disagree")
        return result
    finally:
        db.rollback()
