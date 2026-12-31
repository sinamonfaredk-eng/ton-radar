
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
                project_key TEXT UNIQUE,
                project_name TEXT,
                token_symbol TEXT,
                network TEXT DEFAULT 'TON',
                contract_address TEXT UNIQUE,
                website TEXT,
                telegram TEXT,
                source TEXT,
                source_url TEXT,
                launch_date TEXT,
                listing_exchange TEXT,
                description TEXT,
                mintable TEXT,
                total_supply TEXT,
                status TEXT DEFAULT 'discovered',
                credibility_score INTEGER DEFAULT 0,
                risk_score INTEGER DEFAULT 0,
                risk_flags TEXT,
                warnings TEXT,
                first_seen TEXT DEFAULT CURRENT_TIMESTAMP,
                last_checked TEXT DEFAULT CURRENT_TIMESTAMP,
                last_notified TEXT
            )
        """)

        existing_columns = {
            row["name"]
            for row in conn.execute(
                "PRAGMA table_info(projects)"
            ).fetchall()
        }

        new_columns = {
            "project_key": "TEXT",
            "source_url": "TEXT",
            "description": "TEXT",
            "mintable": "TEXT",
            "total_supply": "TEXT",
            "credibility_score": "INTEGER DEFAULT 0",
            "risk_score": "INTEGER DEFAULT 0",
            "risk_flags": "TEXT",
            "warnings": "TEXT",
        }

        for column, definition in new_columns.items():
            if column not in existing_columns:
                conn.execute(
                    f"ALTER TABLE projects ADD COLUMN "
                    f"{column} {definition}"
                )

        conn.execute("""
            CREATE UNIQUE INDEX IF NOT EXISTS
            idx_projects_project_key
            ON projects(project_key)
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


def make_project_key(project):
    address = project.get("contract_address")

    if address:
        return "contract:" + address.strip().lower()

    source_url = project.get("article_url") or project.get("source_url")

    if source_url:
        return "listing:" + source_url.strip().lower()

    source = project.get("source", "unknown")
    name = project.get("project_name", "unknown")
    date = project.get("launch_date", "")

    return f"other:{source}:{name}:{date}".lower()


def save_project(project):
    project_key = make_project_key(project)

    flags = project.get("risk_flags") or []
    warnings = project.get("warnings") or []

    with get_connection() as conn:
        cursor = conn.execute("""
            INSERT OR IGNORE INTO projects (
                project_key,
                project_name,
                token_symbol,
                network,
                contract_address,
                website,
                telegram,
                source,
                source_url,
                launch_date,
                listing_exchange,
                description,
                mintable,
                total_supply,
                status,
                credibility_score,
                risk_score,
                risk_flags,
                warnings
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            project_key,
            project.get("project_name"),
            project.get("token_symbol"),
            project.get("network", "TON"),
            project.get("contract_address"),
            project.get("website"),
            project.get("telegram"),
            project.get("source"),
            project.get("article_url") or project.get("source_url"),
            project.get("launch_date"),
            project.get("listing_exchange"),
            project.get("description"),
            str(project.get("mintable"))
            if project.get("mintable") is not None else None,
            str(project.get("total_supply"))
            if project.get("total_supply") is not None else None,
            project.get("status", "discovered"),
            project.get("credibility_score", 0),
            project.get("risk_score", 0),
            " | ".join(map(str, flags)),
            " | ".join(map(str, warnings)),
        ))

        return cursor.rowcount > 0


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


def update_project(
    project_id,
    credibility_score=None,
    risk_score=None,
    status=None,
    risk_flags=None
):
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
        values.append(" | ".join(map(str, risk_flags)))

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

def get_unnotified_projects(limit=100):
    with get_connection() as conn:
        return conn.execute("""
            SELECT *
            FROM projects
            WHERE last_notified IS NULL
            ORDER BY first_seen ASC
            LIMIT ?
        """, (limit,)).fetchall()


def save_scan_history(source, projects_found, errors=None):
    with get_connection() as conn:
        conn.execute("""
            INSERT INTO scan_history (
                source, projects_found, errors
            )
            VALUES (?, ?, ?)
        """, (source, projects_found, errors))
