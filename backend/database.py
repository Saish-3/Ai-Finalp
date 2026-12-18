from contextlib import contextmanager
import json
import sqlite3
from datetime import datetime, timezone
from typing import Iterator, Optional
from backend.config import DATABASE_PATH
from backend.schemas import AnalysisResult, HumanVerification, VerificationRequest


@contextmanager
def _connect() -> Iterator[sqlite3.Connection]:
    conn = sqlite3.connect(DATABASE_PATH)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _ensure_verification_columns(conn: sqlite3.Connection) -> None:
    cols = {row[1] for row in conn.execute("PRAGMA table_info(analyses)").fetchall()}
    migrations = {
        "verification_status": "ALTER TABLE analyses ADD COLUMN verification_status TEXT NOT NULL DEFAULT 'pending'",
        "verification_notes": "ALTER TABLE analyses ADD COLUMN verification_notes TEXT NOT NULL DEFAULT ''",
        "checked_flags_json": "ALTER TABLE analyses ADD COLUMN checked_flags_json TEXT NOT NULL DEFAULT '[]'",
        "verified_at": "ALTER TABLE analyses ADD COLUMN verified_at TEXT",
    }
    for col, sql in migrations.items():
        if col not in cols:
            conn.execute(sql)


def init_db() -> None:
    with _connect() as conn:
        conn.execute("""
        CREATE TABLE IF NOT EXISTS analyses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            filename TEXT NOT NULL,
            prompt_type TEXT NOT NULL,
            image_type TEXT,
            description TEXT,
            result_json TEXT NOT NULL,
            verification_status TEXT NOT NULL DEFAULT 'pending',
            verification_notes TEXT NOT NULL DEFAULT '',
            checked_flags_json TEXT NOT NULL DEFAULT '[]',
            verified_at TEXT,
            created_at TEXT NOT NULL
        )
        """)
        _ensure_verification_columns(conn)


def save_analysis(filename: str, prompt_type: str, result: AnalysisResult) -> int:
    created_at = datetime.now(timezone.utc).isoformat()
    with _connect() as conn:
        _ensure_verification_columns(conn)
        cur = conn.execute(
            """
            INSERT INTO analyses (
                filename, prompt_type, image_type, description, result_json,
                verification_status, verification_notes, checked_flags_json,
                verified_at, created_at
            ) VALUES (?, ?, ?, ?, ?, 'pending', '', '[]', NULL, ?)
            """,
            (
                filename,
                prompt_type,
                result.image_type,
                result.description,
                result.model_dump_json(),
                created_at,
            ),
        )
        return cur.lastrowid


def get_analysis(analysis_id: int) -> Optional[dict]:
    with _connect() as conn:
        conn.row_factory = sqlite3.Row
        _ensure_verification_columns(conn)
        row = conn.execute(
            """
            SELECT id, filename, prompt_type, result_json,
                   verification_status, verification_notes, checked_flags_json,
                   verified_at, created_at
            FROM analyses WHERE id = ?
            """,
            (analysis_id,),
        ).fetchone()
        if not row:
            return None
        result = AnalysisResult.model_validate_json(row["result_json"])
        verification = HumanVerification(
            status=row["verification_status"] or "pending",
            notes=row["verification_notes"] or "",
            checked_flags=json.loads(row["checked_flags_json"] or "[]"),
            verified_at=row["verified_at"],
        )
        return {
            "analysis_id": row["id"],
            "filename": row["filename"],
            "prompt_type": row["prompt_type"],
            "analysis": result,
            "verification": verification,
            "created_at": row["created_at"],
        }


def save_verification(analysis_id: int, req: VerificationRequest) -> Optional[dict]:
    verified_at = (
        datetime.now(timezone.utc).isoformat()
        if req.status != "pending"
        else None
    )
    with _connect() as conn:
        _ensure_verification_columns(conn)
        cur = conn.execute(
            """
            UPDATE analyses
            SET verification_status = ?,
                verification_notes = ?,
                checked_flags_json = ?,
                verified_at = ?
            WHERE id = ?
            """,
            (
                req.status,
                req.notes.strip(),
                json.dumps(req.checked_flags),
                verified_at,
                analysis_id,
            ),
        )
        if cur.rowcount == 0:
            return None
    return get_analysis(analysis_id)


def list_analyses(limit: int = 50) -> list[dict]:
    with _connect() as conn:
        conn.row_factory = sqlite3.Row
        _ensure_verification_columns(conn)
        rows = conn.execute(
            """
            SELECT id, filename, prompt_type, image_type, description,
                   verification_status, verified_at, created_at
            FROM analyses
            ORDER BY id DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
        return [dict(row) for row in rows]
