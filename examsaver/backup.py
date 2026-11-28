from __future__ import annotations

import json
import os
import shutil
import sqlite3
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .config import APP_VERSION, ASSETS_DIR, DB_PATH, UPLOADS_DIR, ensure_dirs


class BackupError(RuntimeError):
    pass


def _add_tree(archive: zipfile.ZipFile, root: Path, prefix: str) -> None:
    if not root.is_dir():
        return
    for path in root.rglob("*"):
        if path.is_file():
            archive.write(path, f"{prefix}/{path.relative_to(root).as_posix()}")


def create_backup() -> Path:
    ensure_dirs()
    database_fd, database_name = tempfile.mkstemp(prefix="examsaver-db-", suffix=".sqlite3")
    output_fd, output_name = tempfile.mkstemp(prefix="examsaver-backup-", suffix=".zip")
    os.close(database_fd)
    os.close(output_fd)
    database_copy = Path(database_name)
    output = Path(output_name)
    try:
        source = sqlite3.connect(DB_PATH, timeout=30)
        try:
            source.execute("PRAGMA wal_checkpoint(FULL)")
            destination = sqlite3.connect(database_copy)
            try:
                source.backup(destination)
            finally:
                destination.close()
        finally:
            source.close()
        with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.write(database_copy, "examsaver.sqlite3")
            _add_tree(archive, UPLOADS_DIR, "uploads")
            _add_tree(archive, ASSETS_DIR, "assets")
            archive.writestr(
                "manifest.json",
                json.dumps(
                    {
                        "app": "Examsaver",
                        "version": APP_VERSION,
                        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                        "contains_secrets": False,
                    },
                    ensure_ascii=False,
                ),
            )
        return output
    except Exception:
        output.unlink(missing_ok=True)
        raise
    finally:
        database_copy.unlink(missing_ok=True)


def restore_backup(archive_path: Path) -> dict[str, Any]:
    ensure_dirs()
    with tempfile.TemporaryDirectory(prefix="examsaver-restore-") as temporary:
        root = Path(temporary)
        try:
            with zipfile.ZipFile(archive_path) as archive:
                names = archive.namelist()
                for name in names:
                    normalized = Path(name)
                    if normalized.is_absolute() or ".." in normalized.parts:
                        raise BackupError("备份包含不安全的路径")
                    if name not in {"examsaver.sqlite3", "manifest.json"} and not (
                        name.startswith("uploads/") or name.startswith("assets/")
                    ):
                        raise BackupError(f"备份包含不支持的文件：{name}")
                archive.extractall(root)
        except zipfile.BadZipFile as exc:
            raise BackupError("备份文件不是有效的 ZIP") from exc

        restored_db = root / "examsaver.sqlite3"
        if not restored_db.is_file():
            raise BackupError("备份中缺少数据库")
        try:
            check = sqlite3.connect(restored_db)
            try:
                table = check.execute(
                    "SELECT 1 FROM sqlite_master WHERE type='table' AND name='messages'"
                ).fetchone()
            finally:
                check.close()
        except sqlite3.DatabaseError as exc:
            raise BackupError("备份数据库无法读取") from exc
        if not table:
            raise BackupError("备份数据库结构不正确")

        for suffix in ("-wal", "-shm"):
            Path(str(DB_PATH) + suffix).unlink(missing_ok=True)
        shutil.copy2(restored_db, DB_PATH)
        for target, prefix in ((UPLOADS_DIR, "uploads"), (ASSETS_DIR, "assets")):
            source = root / prefix
            if target.exists():
                shutil.rmtree(target)
            if source.is_dir():
                shutil.copytree(source, target)
            else:
                target.mkdir(parents=True, exist_ok=True)
    return {"ok": True, "restart_required": False}
