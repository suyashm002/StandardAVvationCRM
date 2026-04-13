"""Add new columns/tables to existing database.

Safe to run multiple times — it checks existing schema first.
"""
import sqlite3
import os

DB = os.path.join(os.path.dirname(__file__), "logbook.db")

NEW_FLIGHT_LOG_COLUMNS = [
    ("distance_nm", "FLOAT DEFAULT 0"),
    ("on_duty", "VARCHAR(5)"),
    ("off_duty", "VARCHAR(5)"),
    ("duty_hours", "FLOAT DEFAULT 0"),
    ("dual_given", "FLOAT DEFAULT 0"),
    ("simulated_flight", "FLOAT DEFAULT 0"),
    ("day_takeoffs", "INTEGER DEFAULT 0"),
    ("night_takeoffs", "INTEGER DEFAULT 0"),
    ("all_landings", "INTEGER DEFAULT 0"),
    ("approach_1", "VARCHAR(80)"),
    ("approach_2", "VARCHAR(80)"),
    ("approach_3", "VARCHAR(80)"),
    ("approach_4", "VARCHAR(80)"),
    ("approach_5", "VARCHAR(80)"),
    ("approach_6", "VARCHAR(80)"),
    ("flight_review", "BOOLEAN DEFAULT 0"),
    ("checkride", "BOOLEAN DEFAULT 0"),
    ("ipc", "BOOLEAN DEFAULT 0"),
    ("crew_1", "VARCHAR(80)"),
    ("crew_2", "VARCHAR(80)"),
    ("crew_3", "VARCHAR(80)"),
    ("crew_4", "VARCHAR(80)"),
    ("crew_5", "VARCHAR(80)"),
    ("crew_6", "VARCHAR(80)"),
    ("instructor_comments", "TEXT"),
    ("pilot_comments", "TEXT"),
    ("instructor_id", "INTEGER REFERENCES instructor(id)"),
]

CREATE_INSTRUCTOR_TABLE = """
CREATE TABLE IF NOT EXISTS instructor (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    first_name VARCHAR(60) NOT NULL,
    last_name VARCHAR(60) NOT NULL,
    email VARCHAR(120),
    phone VARCHAR(20),
    certificate_number VARCHAR(40),
    certificate_type VARCHAR(40),
    certificate_expiry DATE,
    medical_class VARCHAR(10),
    medical_expiry DATE,
    hire_date DATE,
    hourly_rate FLOAT,
    notes TEXT
)
"""


def main():
    conn = sqlite3.connect(DB)
    cur = conn.cursor()

    # Create instructor table first (so FK reference works)
    cur.execute(CREATE_INSTRUCTOR_TABLE)
    print("  ✓ instructor table ensured")

    # Check existing flight_log columns
    cur.execute("PRAGMA table_info(flight_log)")
    existing = {row[1] for row in cur.fetchall()}

    added = 0
    for col, decl in NEW_FLIGHT_LOG_COLUMNS:
        if col not in existing:
            cur.execute(f"ALTER TABLE flight_log ADD COLUMN {col} {decl}")
            print(f"  + Added column: flight_log.{col}")
            added += 1

    conn.commit()
    conn.close()
    print(f"Migration complete. {added} columns added.")


if __name__ == "__main__":
    main()
