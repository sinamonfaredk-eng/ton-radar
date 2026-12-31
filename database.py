
import sqlite3
from config import DATABASE_FILE


def get_connection():
    conn = sqlite3.connect(DATABASE_FILE)
    conn.row_factory = sqlite3.Row
    return conn


def init_database():
    with get_connection() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS projects (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                project_name TEXT,
                token_symbol TEXT,
                network TEXT DEFAULT 'TON',
                contract_address TEXT UNIQUE,
                website TEXT,
                telegram TEXT,
                source TEXT,
                launch_date TEXT,
                listing_exchange TEXT,
                status TEXT DEFAULT 'discovered',
                credibility_score INTEGER DEFAULT 0,
                risk_score INTEGER DEFAULT 0,
                risk_flags TEXT,
                first_seen TEXT DEFAULT CURRENT_TIMESTAMP,
                last_checked TEXT DEFAULT CURRENT_TIMESTAMP,
                last_notified TEXT
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS scan_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                source TEXT,
                scanned_at TEXT DEFAULT CURRENT_TIMESTAMP,
                projects_found INTEGER DEFAULT 0,
                errors TEXT
            )
        """)


def save_project(project):
    with get_connection() as conn:
        conn.execute("""
            INSERT OR IGNORE INTO projects (
                project_name,
                token_symbol,
                network,
                contract_address,
                website,
                telegram,
                source,
                launch_date,
                listing_exchange,
                status
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            project.get("project_name"),
            project.get("token_symbol"),
            "TON",
            project.get("contract_address"),
            project.get("website"),
            project.get("telegram"),
            project.get("source"),
            project.get("launch_date"),
            project.get("listing_exchange"),
            project.get("status", "discovered")
        ))


def get_project_count():
    with get_connection() as conn:
        result = conn.execute(
            "SELECT COUNT(*) FROM projects"
        ).fetchone()
        return result[0]


def get_all_projects():
    with get_connection() as conn:
        return conn.execute(
            "SELECT * FROM projects ORDER BY first_seen DESC"
        ).fetchall()


def update_project(project_id, credibility_score=None,
                   risk_score=None, status=None, risk_flags=None):

    updates = []
    values = []

    if credibility_score is not None:
        updates.append("credibility_score = ?")
        values.append(credibility_score)

    if risk_score is not None:
        updates.append("risk_score = ?")
        values.append(risk_score)

    if status is not None:
        updates.append("status = ?")
        values.append(status)

    if risk_flags is not None:
        updates.append("risk_flags = ?")
        values.append(risk_flags)

    if not updates:
        return

    updates.append("last_checked = CURRENT_TIMESTAMP")
    values.append(project_id)

    with get_connection() as conn:
        conn.execute(
            f"UPDATE projects SET {', '.join(updates)} WHERE id = ?",
            values
        )


def mark_notified(project_id):
    with get_connection() as conn:
        conn.execute("""
            UPDATE projects
            SET last_notified = CURRENT_TIMESTAMP
            WHERE id = ?
        """, (project_id,))


def save_scan_history(source, projects_found, errors=None):
    with get_connection() as conn:
        conn.execute("""
            INSERT INTO scan_history (
                source, projects_found, errors
            )
            VALUES (?, ?, ?)
        """, (source, projects_found, errors))
