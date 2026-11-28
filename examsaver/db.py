from __future__ import annotations

import json
import logging
import re
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Iterator

from . import secrets as secret_store
from .config import (
    ASSETS_DIR,
    DB_PATH,
    DEFAULT_SETTINGS,
    SECRET_SETTING_KEYS,
    decode_setting,
    encode_setting,
    ensure_dirs,
    normalize_setting,
)

logger = logging.getLogger("examsaver.db")


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def new_id() -> str:
    return uuid.uuid4().hex


@contextmanager
def connect() -> Iterator[sqlite3.Connection]:
    ensure_dirs()
    conn = sqlite3.connect(DB_PATH, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def row_to_dict(row: sqlite3.Row | None) -> dict[str, Any] | None:
    return dict(row) if row is not None else None


def init_db() -> None:
    ensure_dirs()
    with connect() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS settings (
              key TEXT PRIMARY KEY,
              value TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS conversations (
              id TEXT PRIMARY KEY,
              title TEXT NOT NULL DEFAULT '新会话',
              created_at TEXT NOT NULL,
              updated_at TEXT NOT NULL,
              deleted_at TEXT
            );

            CREATE TABLE IF NOT EXISTS messages (
              id TEXT PRIMARY KEY,
              conversation_id TEXT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
              role TEXT NOT NULL,
              content TEXT NOT NULL DEFAULT '',
              status TEXT NOT NULL DEFAULT 'complete',
              created_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_messages_conversation
              ON messages(conversation_id, created_at);

            CREATE TABLE IF NOT EXISTS conversation_summaries (
              conversation_id TEXT PRIMARY KEY,
              summary TEXT NOT NULL DEFAULT '',
              summarized_message_id TEXT,
              updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS assets (
              id TEXT PRIMARY KEY,
              provider TEXT NOT NULL,
              title TEXT NOT NULL DEFAULT '',
              caption TEXT NOT NULL DEFAULT '',
              source_url TEXT,
              source_page TEXT,
              license TEXT NOT NULL DEFAULT '',
              attribution TEXT NOT NULL DEFAULT '',
              local_path TEXT NOT NULL,
              mime TEXT NOT NULL DEFAULT 'image/jpeg',
              width INTEGER,
              height INTEGER,
              sha256 TEXT,
              query TEXT,
              created_at TEXT NOT NULL
            );
            CREATE UNIQUE INDEX IF NOT EXISTS idx_assets_sha ON assets(sha256);
            CREATE INDEX IF NOT EXISTS idx_assets_source_url ON assets(source_url);

            CREATE TABLE IF NOT EXISTS message_assets (
              message_id TEXT NOT NULL REFERENCES messages(id) ON DELETE CASCADE,
              asset_id TEXT NOT NULL REFERENCES assets(id) ON DELETE CASCADE,
              position INTEGER NOT NULL DEFAULT 0,
              PRIMARY KEY (message_id, asset_id)
            );

            CREATE TABLE IF NOT EXISTS asset_feedback (
              asset_id TEXT NOT NULL,
              reason TEXT NOT NULL,
              created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS quizzes (
              id TEXT PRIMARY KEY,
              conversation_id TEXT,
              message_id TEXT,
              topic TEXT NOT NULL,
              questions_json TEXT NOT NULL,
              status TEXT NOT NULL DEFAULT 'active',
              score REAL,
              explanation_message_id TEXT,
              created_at TEXT NOT NULL,
              graded_at TEXT
            );

            CREATE TABLE IF NOT EXISTS quiz_attempts (
              id TEXT PRIMARY KEY,
              quiz_id TEXT NOT NULL REFERENCES quizzes(id) ON DELETE CASCADE,
              answers_json TEXT NOT NULL,
              results_json TEXT NOT NULL,
              score REAL NOT NULL,
              created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS quiz_followups (
              id TEXT PRIMARY KEY,
              conversation_id TEXT NOT NULL,
              quiz_id TEXT NOT NULL,
              summary TEXT NOT NULL,
              consumed_at TEXT,
              created_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_quiz_followups_conversation
              ON quiz_followups(conversation_id, consumed_at, created_at);

            CREATE TABLE IF NOT EXISTS review_items (
              id TEXT PRIMARY KEY,
              topic TEXT NOT NULL UNIQUE,
              due_at TEXT NOT NULL,
              interval_days REAL NOT NULL DEFAULT 1,
              ease REAL NOT NULL DEFAULT 2.5,
              reps INTEGER NOT NULL DEFAULT 0,
              lapses INTEGER NOT NULL DEFAULT 0,
              last_score REAL,
              updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS coach_sessions (
              id TEXT PRIMARY KEY,
              conversation_id TEXT NOT NULL,
              problem TEXT NOT NULL,
              final_answer TEXT NOT NULL,
              solution_json TEXT NOT NULL,
              hint_ladder_json TEXT NOT NULL,
              hint_level INTEGER NOT NULL DEFAULT 0,
              attempts INTEGER NOT NULL DEFAULT 0,
              revealed INTEGER NOT NULL DEFAULT 0,
              created_at TEXT NOT NULL,
              updated_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_coach_conversation
              ON coach_sessions(conversation_id, updated_at);

            CREATE TABLE IF NOT EXISTS fsrs_cards (
              topic TEXT PRIMARY KEY,
              card_json TEXT NOT NULL,
              updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS uploads (
              id TEXT PRIMARY KEY,
              name TEXT NOT NULL,
              mime TEXT NOT NULL,
              size INTEGER NOT NULL,
              sha256 TEXT NOT NULL,
              local_path TEXT NOT NULL,
              text_content TEXT NOT NULL DEFAULT '',
              is_image INTEGER NOT NULL DEFAULT 0,
              created_at TEXT NOT NULL
            );
            CREATE UNIQUE INDEX IF NOT EXISTS idx_uploads_sha ON uploads(sha256);

            CREATE TABLE IF NOT EXISTS message_uploads (
              message_id TEXT NOT NULL REFERENCES messages(id) ON DELETE CASCADE,
              upload_id TEXT NOT NULL REFERENCES uploads(id) ON DELETE CASCADE,
              position INTEGER NOT NULL DEFAULT 0,
              PRIMARY KEY (message_id, upload_id)
            );
            """
        )
        quiz_columns = {
            row["name"] for row in conn.execute("PRAGMA table_info(quizzes)").fetchall()
        }
        if "message_id" not in quiz_columns:
            conn.execute("ALTER TABLE quizzes ADD COLUMN message_id TEXT")
        if "explanation_message_id" not in quiz_columns:
            conn.execute("ALTER TABLE quizzes ADD COLUMN explanation_message_id TEXT")
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_quizzes_message ON quizzes(message_id)"
        )
        for key, value in DEFAULT_SETTINGS.items():
            conn.execute(
                "INSERT OR IGNORE INTO settings(key, value) VALUES (?, ?)",
                (key, encode_setting(value)),
            )


def get_settings() -> dict[str, Any]:
    settings = dict(DEFAULT_SETTINGS)
    plaintext: dict[str, str] = {}
    with connect() as conn:
        rows = conn.execute("SELECT key, value FROM settings").fetchall()
        for row in rows:
            key = row["key"]
            value = decode_setting(row["value"], settings.get(key))
            if key in SECRET_SETTING_KEYS:
                if isinstance(value, str) and value.strip():
                    plaintext[key] = value.strip()
                settings[key] = value
            else:
                settings[key] = value
        if rows:
            try:
                # Use the strict store API here: if the keychain/encrypted file
                # cannot be read or written, keep the legacy plaintext row.
                existing = secret_store.get_store().get_all()
                for key, value in plaintext.items():
                    if key not in existing:
                        secret_store.set_secret(key, value)
            except Exception as exc:
                logger.warning("could not migrate plaintext API keys: %s", exc)
            else:
                conn.execute(
                    f"DELETE FROM settings WHERE key IN ({','.join('?' for _ in SECRET_SETTING_KEYS)})",
                    tuple(SECRET_SETTING_KEYS),
                )

    try:
        stored = secret_store.get_all_secrets()
    except Exception as exc:
        logger.warning("could not read API key store: %s", exc)
        stored = {}
    for key in SECRET_SETTING_KEYS:
        if stored.get(key):
            settings[key] = stored[key]
    return settings


def update_settings(patch: dict[str, Any]) -> dict[str, Any]:
    secret_patch = {
        key: value
        for key, value in patch.items()
        if key in SECRET_SETTING_KEYS and value is not None
    }
    for key, value in secret_patch.items():
        text = str(value).strip()
        if text:
            secret_store.set_secret(key, text)
        else:
            secret_store.delete_secret(key)

    with connect() as conn:
        for key, value in patch.items():
            if key not in DEFAULT_SETTINGS or value is None:
                continue
            if key in SECRET_SETTING_KEYS:
                # Secrets live in the keychain or encrypted file, never in SQLite.
                conn.execute("DELETE FROM settings WHERE key = ?", (key,))
                continue
            normalized = normalize_setting(key, value)
            conn.execute(
                """
                INSERT INTO settings(key, value) VALUES (?, ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value
                """,
                (key, encode_setting(normalized)),
            )
    return get_settings()


def list_conversations() -> list[dict[str, Any]]:
    with connect() as conn:
        rows = conn.execute(
            """
            SELECT c.*,
                   (SELECT COUNT(*) FROM messages m WHERE m.conversation_id = c.id) AS message_count
            FROM conversations c
            WHERE c.deleted_at IS NULL
            ORDER BY c.updated_at DESC
            """
        ).fetchall()
    return [dict(row) for row in rows]


def create_conversation(title: str = "新会话") -> dict[str, Any]:
    conversation_id = new_id()
    now = utc_now()
    title = (title or "新会话").strip()[:80] or "新会话"
    with connect() as conn:
        conn.execute(
            "INSERT INTO conversations(id, title, created_at, updated_at) VALUES (?, ?, ?, ?)",
            (conversation_id, title, now, now),
        )
        row = conn.execute(
            "SELECT * FROM conversations WHERE id = ?", (conversation_id,)
        ).fetchone()
    return dict(row)


def get_conversation(conversation_id: str) -> dict[str, Any] | None:
    with connect() as conn:
        row = conn.execute(
            """
            SELECT c.*,
                   (SELECT COUNT(*) FROM messages m WHERE m.conversation_id = c.id) AS message_count
            FROM conversations c
            WHERE c.id = ? AND c.deleted_at IS NULL
            """,
            (conversation_id,),
        ).fetchone()
    return row_to_dict(row)


def rename_conversation(conversation_id: str, title: str) -> dict[str, Any] | None:
    title = (title or "").strip()[:80]
    if not title:
        return get_conversation(conversation_id)
    with connect() as conn:
        conn.execute(
            "UPDATE conversations SET title = ?, updated_at = ? WHERE id = ? AND deleted_at IS NULL",
            (title, utc_now(), conversation_id),
        )
    return get_conversation(conversation_id)


def maybe_set_title(conversation_id: str, text: str) -> None:
    title = (text or "").strip().splitlines()[0][:36] if (text or "").strip() else "新会话"
    if not title:
        return
    with connect() as conn:
        conn.execute(
            """
            UPDATE conversations
            SET title = ?, updated_at = ?
            WHERE id = ? AND deleted_at IS NULL AND (title = '新会话' OR title = '')
            """,
            (title, utc_now(), conversation_id),
        )


def touch_conversation(conversation_id: str) -> None:
    with connect() as conn:
        conn.execute(
            "UPDATE conversations SET updated_at = ? WHERE id = ? AND deleted_at IS NULL",
            (utc_now(), conversation_id),
        )


def soft_delete_conversation(conversation_id: str) -> bool:
    with connect() as conn:
        cursor = conn.execute(
            "UPDATE conversations SET deleted_at = ?, updated_at = ? WHERE id = ? AND deleted_at IS NULL",
            (utc_now(), utc_now(), conversation_id),
        )
        return cursor.rowcount > 0


def add_message(
    conversation_id: str,
    role: str,
    content: str,
    *,
    status: str = "complete",
    message_id: str | None = None,
) -> dict[str, Any]:
    message_id = message_id or new_id()
    now = utc_now()
    with connect() as conn:
        conn.execute(
            """
            INSERT INTO messages(id, conversation_id, role, content, status, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (message_id, conversation_id, role, content or "", status, now),
        )
        conn.execute(
            "UPDATE conversations SET updated_at = ? WHERE id = ?",
            (now, conversation_id),
        )
        row = conn.execute("SELECT * FROM messages WHERE id = ?", (message_id,)).fetchone()
    return dict(row)


def update_message(
    message_id: str,
    *,
    content: str | None = None,
    status: str | None = None,
) -> None:
    fields: list[str] = []
    values: list[Any] = []
    if content is not None:
        fields.append("content = ?")
        values.append(content)
    if status is not None:
        fields.append("status = ?")
        values.append(status)
    if not fields:
        return
    values.append(message_id)
    with connect() as conn:
        conn.execute(f"UPDATE messages SET {', '.join(fields)} WHERE id = ?", values)


def get_message(message_id: str) -> dict[str, Any] | None:
    with connect() as conn:
        row = conn.execute("SELECT * FROM messages WHERE id = ?", (message_id,)).fetchone()
    return row_to_dict(row)


def get_messages(conversation_id: str) -> list[dict[str, Any]]:
    with connect() as conn:
        rows = conn.execute(
            "SELECT * FROM messages WHERE conversation_id = ? ORDER BY created_at ASC, rowid ASC",
            (conversation_id,),
        ).fetchall()
        messages: list[dict[str, Any]] = []
        for row in rows:
            message = dict(row)
            assets = conn.execute(
                """
                SELECT a.*
                FROM message_assets ma
                JOIN assets a ON a.id = ma.asset_id
                WHERE ma.message_id = ?
                ORDER BY ma.position ASC
                """,
                (message["id"],),
            ).fetchall()
            message["assets"] = [dict(asset) for asset in assets]
            uploads = conn.execute(
                """
                SELECT u.*
                FROM message_uploads mu
                JOIN uploads u ON u.id = mu.upload_id
                WHERE mu.message_id = ?
                ORDER BY mu.position ASC
                """,
                (message["id"],),
            ).fetchall()
            message["uploads"] = [dict(upload) for upload in uploads]
            messages.append(message)
    return messages


def get_conversation_summary(conversation_id: str) -> dict[str, Any] | None:
    with connect() as conn:
        row = conn.execute(
            "SELECT * FROM conversation_summaries WHERE conversation_id = ?",
            (conversation_id,),
        ).fetchone()
    return row_to_dict(row)


def upsert_conversation_summary(
    conversation_id: str, summary: str, summarized_message_id: str | None
) -> None:
    now = utc_now()
    with connect() as conn:
        conn.execute(
            """
            INSERT INTO conversation_summaries(
              conversation_id, summary, summarized_message_id, updated_at
            ) VALUES (?, ?, ?, ?)
            ON CONFLICT(conversation_id) DO UPDATE SET
              summary = excluded.summary,
              summarized_message_id = excluded.summarized_message_id,
              updated_at = excluded.updated_at
            """,
            (conversation_id, summary, summarized_message_id, now),
        )


def _like_terms(text: str, limit: int = 6) -> list[str]:
    cleaned = re.sub(r"\s+", " ", text or "").strip()[:240]
    chunks = [
        chunk
        for chunk in re.split(r"[^\w\u4e00-\u9fff]+", cleaned)
        if len(chunk) >= 2
    ]
    terms: list[str] = []
    for chunk in chunks:
        if len(chunk) <= 8:
            terms.append(chunk)
        else:
            for index in range(0, len(chunk) - 2, 3):
                terms.append(chunk[index : index + 3])
    return list(dict.fromkeys(terms))[:limit]


def search_messages(
    conversation_id: str,
    query: str,
    *,
    limit: int = 4,
    exclude_ids: set[str] | None = None,
) -> list[dict[str, Any]]:
    terms = _like_terms(query)
    if not terms:
        return []
    exclude_ids = exclude_ids or set()
    clauses = " OR ".join("m.content LIKE ?" for _ in terms)
    params: list[Any] = [conversation_id] + [f"%{term}%" for term in terms]
    excluded = ""
    if exclude_ids:
        placeholders = ",".join("?" for _ in exclude_ids)
        excluded = f" AND m.id NOT IN ({placeholders})"
        params.extend(sorted(exclude_ids))
    params.append(limit)
    with connect() as conn:
        rows = conn.execute(
            f"""
            SELECT m.id, m.role, m.content, m.created_at
            FROM messages m
            WHERE m.conversation_id = ?
              AND m.role IN ('user', 'assistant')
              AND ({clauses})
              {excluded}
            ORDER BY m.created_at DESC, m.rowid DESC
            LIMIT ?
            """,
            params,
        ).fetchall()
    return [dict(row) for row in rows]


def search_conversations(query: str, limit: int = 20) -> list[dict[str, Any]]:
    terms = _like_terms(query, limit=8)
    if not terms:
        return []
    message_clauses = " OR ".join("m.content LIKE ?" for _ in terms)
    title_clauses = " OR ".join("c.title LIKE ?" for _ in terms)
    values = [f"%{term}%" for term in terms]
    message_params = values * 2  # snippet subquery + exists subquery
    sql_params: list[Any] = [*values, *message_params, limit]
    with connect() as conn:
        rows = conn.execute(
            f"""
            SELECT c.*,
                   (SELECT substr(m.content, 1, 180)
                    FROM messages m
                    WHERE m.conversation_id = c.id AND ({message_clauses})
                    ORDER BY m.created_at DESC, m.rowid DESC
                    LIMIT 1) AS snippet
            FROM conversations c
            WHERE c.deleted_at IS NULL
              AND (({title_clauses}) OR EXISTS (
                SELECT 1 FROM messages m
                WHERE m.conversation_id = c.id AND ({message_clauses})
              ))
            ORDER BY c.updated_at DESC
            LIMIT ?
            """,
            sql_params,
        ).fetchall()
    return [dict(row) for row in rows]


def update_upload_text(upload_id: str, text_content: str) -> None:
    with connect() as conn:
        conn.execute(
            "UPDATE uploads SET text_content = ? WHERE id = ?",
            ((text_content or "")[:8000], upload_id),
        )


def list_mistakes(limit: int = 200) -> list[dict[str, Any]]:
    with connect() as conn:
        rows = conn.execute(
            """
            SELECT qa.results_json, qa.score, qa.created_at, q.id AS quiz_id,
                   q.topic, q.conversation_id, c.title AS conversation_title
            FROM quiz_attempts qa
            JOIN quizzes q ON q.id = qa.quiz_id
            JOIN conversations c ON c.id = q.conversation_id
            WHERE qa.id = (
              SELECT qa2.id FROM quiz_attempts qa2
              WHERE qa2.quiz_id = qa.quiz_id
              ORDER BY qa2.created_at DESC, qa2.rowid DESC
              LIMIT 1
            )
            ORDER BY qa.created_at DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
    mistakes: list[dict[str, Any]] = []
    for row in rows:
        try:
            results = json.loads(row["results_json"])
        except (TypeError, ValueError):
            continue
        for result in results if isinstance(results, list) else []:
            if result.get("correct"):
                continue
            mistakes.append(
                {
                    "quiz_id": row["quiz_id"],
                    "topic": row["topic"],
                    "conversation_id": row["conversation_id"],
                    "conversation_title": row["conversation_title"],
                    "attempt_score": row["score"],
                    "created_at": row["created_at"],
                    **result,
                }
            )
    return mistakes


def delete_last_turn(conversation_id: str, *, include_user: bool) -> dict[str, Any] | None:
    with connect() as conn:
        last = conn.execute(
            """
            SELECT rowid, * FROM messages
            WHERE conversation_id = ? AND role = 'user'
            ORDER BY rowid DESC LIMIT 1
            """,
            (conversation_id,),
        ).fetchone()
        if last is None:
            return None
        upload_rows = conn.execute(
            "SELECT upload_id FROM message_uploads WHERE message_id = ? ORDER BY position",
            (last["id"],),
        ).fetchall()
        if include_user:
            where = "conversation_id = ? AND rowid >= ?"
            params: tuple[Any, ...] = (conversation_id, last["rowid"])
        else:
            where = "conversation_id = ? AND rowid > ?"
            params = (conversation_id, last["rowid"])
        deleted = [
            row["id"]
            for row in conn.execute(
                f"SELECT id FROM messages WHERE {where}", params
            ).fetchall()
        ]
        if deleted:
            placeholders = ",".join("?" for _ in deleted)
            quiz_ids = [
                row["id"]
                for row in conn.execute(
                    f"SELECT id FROM quizzes WHERE message_id IN ({placeholders})",
                    deleted,
                ).fetchall()
            ]
            if quiz_ids:
                qplaceholders = ",".join("?" for _ in quiz_ids)
                conn.execute(
                    f"DELETE FROM quiz_followups WHERE quiz_id IN ({qplaceholders})",
                    quiz_ids,
                )
                conn.execute(
                    f"DELETE FROM quizzes WHERE id IN ({qplaceholders})", quiz_ids
                )
            conn.execute(
                f"DELETE FROM messages WHERE id IN ({placeholders})", deleted
            )
        conn.execute(
            "UPDATE conversations SET updated_at = ? WHERE id = ?",
            (utc_now(), conversation_id),
        )
    return {
        "message": dict(last),
        "upload_ids": [row["upload_id"] for row in upload_rows],
        "deleted_message_ids": deleted,
    }


def attach_assets(message_id: str, asset_ids: list[str]) -> None:
    with connect() as conn:
        for position, asset_id in enumerate(asset_ids):
            conn.execute(
                """
                INSERT INTO message_assets(message_id, asset_id, position)
                VALUES (?, ?, ?)
                ON CONFLICT(message_id, asset_id) DO UPDATE SET position = excluded.position
                """,
                (message_id, asset_id, position),
            )


def get_asset(asset_id: str) -> dict[str, Any] | None:
    with connect() as conn:
        row = conn.execute("SELECT * FROM assets WHERE id = ?", (asset_id,)).fetchone()
    return row_to_dict(row)


def find_asset_by_sha(sha256: str) -> dict[str, Any] | None:
    with connect() as conn:
        row = conn.execute("SELECT * FROM assets WHERE sha256 = ?", (sha256,)).fetchone()
    return row_to_dict(row)


def find_asset_by_source_url(source_url: str) -> dict[str, Any] | None:
    if not source_url:
        return None
    with connect() as conn:
        row = conn.execute(
            "SELECT * FROM assets WHERE source_url = ? ORDER BY created_at DESC LIMIT 1",
            (source_url,),
        ).fetchone()
    return row_to_dict(row)


def insert_asset(fields: dict[str, Any]) -> dict[str, Any]:
    existing = find_asset_by_sha(fields.get("sha256") or "")
    if existing:
        return existing
    asset_id = fields.get("id") or new_id()
    now = utc_now()
    values = {
        "id": asset_id,
        "provider": fields.get("provider", ""),
        "title": fields.get("title", ""),
        "caption": fields.get("caption", ""),
        "source_url": fields.get("source_url", ""),
        "source_page": fields.get("source_page", ""),
        "license": fields.get("license", ""),
        "attribution": fields.get("attribution", ""),
        "local_path": fields["local_path"],
        "mime": fields.get("mime", "image/jpeg"),
        "width": fields.get("width"),
        "height": fields.get("height"),
        "sha256": fields.get("sha256"),
        "query": fields.get("query", ""),
        "created_at": now,
    }
    with connect() as conn:
        conn.execute(
            """
            INSERT INTO assets(
              id, provider, title, caption, source_url, source_page, license,
              attribution, local_path, mime, width, height, sha256, query, created_at
            ) VALUES (
              :id, :provider, :title, :caption, :source_url, :source_page, :license,
              :attribution, :local_path, :mime, :width, :height, :sha256, :query, :created_at
            )
            """,
            values,
        )
    return get_asset(asset_id) or values


def add_asset_feedback(asset_id: str, reason: str) -> None:
    with connect() as conn:
        conn.execute(
            "INSERT INTO asset_feedback(asset_id, reason, created_at) VALUES (?, ?, ?)",
            (asset_id, reason[:80], utc_now()),
        )


def asset_file_path(local_path: str):
    return ASSETS_DIR / local_path


def create_quiz(
    conversation_id: str,
    topic: str,
    questions: list[dict[str, Any]],
    *,
    message_id: str | None = None,
) -> dict[str, Any]:
    quiz_id = new_id()
    now = utc_now()
    with connect() as conn:
        conn.execute(
            """
            INSERT INTO quizzes(
              id, conversation_id, message_id, topic, questions_json, status, created_at
            )
            VALUES (?, ?, ?, ?, ?, 'active', ?)
            """,
            (
                quiz_id,
                conversation_id,
                message_id,
                topic[:120],
                json.dumps(questions, ensure_ascii=False),
                now,
            ),
        )
        row = conn.execute("SELECT * FROM quizzes WHERE id = ?", (quiz_id,)).fetchone()
    return quiz_row(row)


def quiz_row(row: sqlite3.Row | None) -> dict[str, Any] | None:
    if row is None:
        return None
    data = dict(row)
    try:
        data["questions"] = json.loads(data.pop("questions_json"))
    except (TypeError, ValueError):
        data["questions"] = []
    return data


def get_quiz(quiz_id: str) -> dict[str, Any] | None:
    with connect() as conn:
        row = conn.execute("SELECT * FROM quizzes WHERE id = ?", (quiz_id,)).fetchone()
    return quiz_row(row)


def list_quizzes(conversation_id: str) -> list[dict[str, Any]]:
    with connect() as conn:
        rows = conn.execute(
            """
            SELECT * FROM quizzes
            WHERE conversation_id = ?
            ORDER BY created_at ASC, rowid ASC
            """,
            (conversation_id,),
        ).fetchall()
    return [quiz for row in rows if (quiz := quiz_row(row)) is not None]


def get_latest_quiz_attempt(quiz_id: str) -> dict[str, Any] | None:
    with connect() as conn:
        row = conn.execute(
            """
            SELECT * FROM quiz_attempts
            WHERE quiz_id = ?
            ORDER BY created_at DESC, rowid DESC
            LIMIT 1
            """,
            (quiz_id,),
        ).fetchone()
    if row is None:
        return None
    data = dict(row)
    for key in ("answers_json", "results_json"):
        try:
            data[key.removesuffix("_json")] = json.loads(data.pop(key))
        except (TypeError, ValueError):
            data[key.removesuffix("_json")] = []
    return data


def set_quiz_explanation(quiz_id: str, message_id: str) -> None:
    with connect() as conn:
        conn.execute(
            "UPDATE quizzes SET explanation_message_id = ? WHERE id = ?",
            (message_id, quiz_id),
        )


def add_quiz_followup(conversation_id: str, quiz_id: str, summary: str) -> None:
    now = utc_now()
    with connect() as conn:
        existing = conn.execute(
            """
            SELECT id FROM quiz_followups
            WHERE quiz_id = ? AND consumed_at IS NULL
            ORDER BY created_at DESC
            LIMIT 1
            """,
            (quiz_id,),
        ).fetchone()
        if existing:
            conn.execute(
                "UPDATE quiz_followups SET summary = ?, conversation_id = ? WHERE id = ?",
                (summary, conversation_id, existing["id"]),
            )
            return
        conn.execute(
            """
            INSERT INTO quiz_followups(
              id, conversation_id, quiz_id, summary, created_at
            ) VALUES (?, ?, ?, ?, ?)
            """,
            (new_id(), conversation_id, quiz_id, summary, now),
        )


def take_quiz_followups(conversation_id: str) -> list[str]:
    now = utc_now()
    with connect() as conn:
        rows = conn.execute(
            """
            SELECT id, summary FROM quiz_followups
            WHERE conversation_id = ? AND consumed_at IS NULL
            ORDER BY created_at ASC
            """,
            (conversation_id,),
        ).fetchall()
        if rows:
            conn.executemany(
                "UPDATE quiz_followups SET consumed_at = ? WHERE id = ?",
                [(now, row["id"]) for row in rows],
            )
    return [str(row["summary"]) for row in rows]


def save_quiz_attempt(
    quiz_id: str, answers: list[dict[str, Any]], results: list[dict[str, Any]], score: float
) -> dict[str, Any]:
    attempt_id = new_id()
    now = utc_now()
    with connect() as conn:
        conn.execute(
            """
            INSERT INTO quiz_attempts(id, quiz_id, answers_json, results_json, score, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                attempt_id,
                quiz_id,
                json.dumps(answers, ensure_ascii=False),
                json.dumps(results, ensure_ascii=False),
                float(score),
                now,
            ),
        )
        conn.execute(
            "UPDATE quizzes SET status = 'completed', score = ?, graded_at = ? WHERE id = ?",
            (float(score), now, quiz_id),
        )
    return {"id": attempt_id, "quiz_id": quiz_id, "score": score, "created_at": now}


def get_review_item(topic: str) -> dict[str, Any] | None:
    with connect() as conn:
        row = conn.execute(
            "SELECT * FROM review_items WHERE topic = ?", (topic[:120],)
        ).fetchone()
    return row_to_dict(row)


def upsert_review_item(
    topic: str,
    *,
    due_at: str,
    interval_days: float,
    ease: float,
    reps: int,
    lapses: int,
    last_score: float,
) -> dict[str, Any]:
    topic = topic[:120]
    now = utc_now()
    with connect() as conn:
        conn.execute(
            """
            INSERT INTO review_items(
              id, topic, due_at, interval_days, ease, reps, lapses, last_score, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(topic) DO UPDATE SET
              due_at = excluded.due_at,
              interval_days = excluded.interval_days,
              ease = excluded.ease,
              reps = excluded.reps,
              lapses = excluded.lapses,
              last_score = excluded.last_score,
              updated_at = excluded.updated_at
            """,
            (
                new_id(),
                topic,
                due_at,
                float(interval_days),
                float(ease),
                int(reps),
                int(lapses),
                float(last_score),
                now,
            ),
        )
        row = conn.execute("SELECT * FROM review_items WHERE topic = ?", (topic,)).fetchone()
    return dict(row)


def list_review_items() -> list[dict[str, Any]]:
    with connect() as conn:
        rows = conn.execute(
            "SELECT * FROM review_items ORDER BY due_at ASC"
        ).fetchall()
    return [dict(row) for row in rows]


def list_due_reviews(now: str | None = None) -> list[dict[str, Any]]:
    cutoff = now or utc_now()
    with connect() as conn:
        rows = conn.execute(
            "SELECT * FROM review_items WHERE due_at <= ? ORDER BY due_at ASC",
            (cutoff,),
        ).fetchall()
    return [dict(row) for row in rows]


def find_upload_by_sha(sha256: str) -> dict[str, Any] | None:
    with connect() as conn:
        row = conn.execute("SELECT * FROM uploads WHERE sha256 = ?", (sha256,)).fetchone()
    return row_to_dict(row)


def get_upload(upload_id: str) -> dict[str, Any] | None:
    with connect() as conn:
        row = conn.execute("SELECT * FROM uploads WHERE id = ?", (upload_id,)).fetchone()
    return row_to_dict(row)


def insert_upload(fields: dict[str, Any]) -> dict[str, Any]:
    existing = find_upload_by_sha(fields["sha256"])
    if existing:
        return existing
    upload_id = fields.get("id") or new_id()
    now = utc_now()
    with connect() as conn:
        conn.execute(
            """
            INSERT INTO uploads(
              id, name, mime, size, sha256, local_path, text_content, is_image, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                upload_id,
                fields.get("name", "file"),
                fields.get("mime", "application/octet-stream"),
                int(fields.get("size", 0)),
                fields["sha256"],
                fields["local_path"],
                fields.get("text_content", ""),
                1 if fields.get("is_image") else 0,
                now,
            ),
        )
        row = conn.execute("SELECT * FROM uploads WHERE id = ?", (upload_id,)).fetchone()
    return dict(row)


def attach_uploads(message_id: str, upload_ids: list[str]) -> None:
    with connect() as conn:
        for position, upload_id in enumerate(upload_ids):
            conn.execute(
                """
                INSERT INTO message_uploads(message_id, upload_id, position)
                VALUES (?, ?, ?)
                ON CONFLICT(message_id, upload_id) DO UPDATE SET position = excluded.position
                """,
                (message_id, upload_id, position),
            )


def get_fsrs_card(topic: str) -> dict[str, Any] | None:
    with connect() as conn:
        row = conn.execute(
            "SELECT * FROM fsrs_cards WHERE topic = ?", (topic[:120],)
        ).fetchone()
    return row_to_dict(row)


def upsert_fsrs_card(topic: str, card_json: str) -> dict[str, Any]:
    topic = topic[:120]
    now = utc_now()
    with connect() as conn:
        conn.execute(
            """
            INSERT INTO fsrs_cards(topic, card_json, updated_at) VALUES (?, ?, ?)
            ON CONFLICT(topic) DO UPDATE SET
              card_json = excluded.card_json,
              updated_at = excluded.updated_at
            """,
            (topic, card_json, now),
        )
        row = conn.execute(
            "SELECT * FROM fsrs_cards WHERE topic = ?", (topic,)
        ).fetchone()
    return dict(row)


def _coach_row(row: sqlite3.Row | None) -> dict[str, Any] | None:
    if row is None:
        return None
    data = dict(row)
    try:
        data["hint_ladder"] = json.loads(data.pop("hint_ladder_json"))
    except (TypeError, ValueError):
        data["hint_ladder"] = []
    try:
        data["solution"] = json.loads(data.pop("solution_json"))
    except (TypeError, ValueError):
        data["solution"] = []
    data["revealed"] = bool(data.get("revealed"))
    return data


def create_coach_session(
    conversation_id: str,
    problem: str,
    final_answer: str,
    solution: Any,
    hints: list[str],
) -> dict[str, Any]:
    session_id = new_id()
    now = utc_now()
    with connect() as conn:
        conn.execute(
            """
            INSERT INTO coach_sessions(
              id, conversation_id, problem, final_answer, solution_json,
              hint_ladder_json, hint_level, attempts, revealed, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, 0, 0, 0, ?, ?)
            """,
            (
                session_id,
                conversation_id,
                problem[:20000],
                final_answer[:4000],
                json.dumps(solution, ensure_ascii=False),
                json.dumps(hints[:8], ensure_ascii=False),
                now,
                now,
            ),
        )
        row = conn.execute(
            "SELECT * FROM coach_sessions WHERE id = ?", (session_id,)
        ).fetchone()
    return _coach_row(row) or {}


def get_active_coach_session(conversation_id: str) -> dict[str, Any] | None:
    with connect() as conn:
        row = conn.execute(
            """
            SELECT * FROM coach_sessions
            WHERE conversation_id = ?
            ORDER BY updated_at DESC LIMIT 1
            """,
            (conversation_id,),
        ).fetchone()
    return _coach_row(row)


def update_coach_session(
    session_id: str,
    *,
    hint_level: int | None = None,
    attempts: int | None = None,
    revealed: bool | None = None,
) -> dict[str, Any] | None:
    fields: list[str] = ["updated_at = ?"]
    values: list[Any] = [utc_now()]
    if hint_level is not None:
        fields.append("hint_level = ?")
        values.append(int(hint_level))
    if attempts is not None:
        fields.append("attempts = ?")
        values.append(int(attempts))
    if revealed is not None:
        fields.append("revealed = ?")
        values.append(1 if revealed else 0)
    values.append(session_id)
    with connect() as conn:
        conn.execute(
            f"UPDATE coach_sessions SET {', '.join(fields)} WHERE id = ?", values
        )
        row = conn.execute(
            "SELECT * FROM coach_sessions WHERE id = ?", (session_id,)
        ).fetchone()
    return _coach_row(row)
