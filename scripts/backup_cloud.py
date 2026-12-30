"""Cloud & Local Backup Export Utility for FIELDGENIUS.

Exports all core tables (`workspaces`, `users`, `assets`, `inspections`,
`knowledge_entries`) from the active database (Supabase PostgreSQL or local SQLite)
into a timestamped JSON snapshot under `instance/backups/` (gitignored), and—when
`STORAGE_BACKEND=r2|s3`—writes a Cloudflare R2 / S3 object manifest for verification.

Usage:
  python scripts/backup_cloud.py
  python scripts/backup_cloud.py --output instance/backups/custom_snapshot.json
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from config import Config
from database.db import connect_db
from services import media_storage

TABLES = ("workspaces", "users", "assets", "inspections", "knowledge_entries")


def _json_default(obj: Any) -> Any:
    if hasattr(obj, "isoformat"):
        return obj.isoformat()
    return str(obj)


def _list_r2_objects() -> list[dict[str, Any]]:
    if not Config.is_r2_storage():
        return []
    client = media_storage._get_s3_client()
    items: list[dict[str, Any]] = []
    paginator = client.get_paginator("list_objects_v2")
    for page in paginator.paginate(Bucket=Config.R2_BUCKET_NAME):
        for obj in page.get("Contents", []):
            items.append(
                {
                    "key": obj.get("Key"),
                    "size": obj.get("Size"),
                    "last_modified": _json_default(obj.get("LastModified")),
                    "etag": (obj.get("ETag") or "").strip('"'),
                }
            )
    return items


def run_backup(output_path: Path | None = None, include_password_hashes: bool = False) -> Path:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    backups_dir = Config.INSTANCE_DIR / "backups"
    backups_dir.mkdir(parents=True, exist_ok=True)
    target = output_path or (backups_dir / f"fieldgenius_backup_{stamp}.json")
    target.parent.mkdir(parents=True, exist_ok=True)

    conn = connect_db()
    try:
        tables_dump: dict[str, list[dict[str, Any]]] = {}
        counts: dict[str, int] = {}
        for table in TABLES:
            rows = [dict(r) for r in conn.execute(f"SELECT * FROM {table} ORDER BY id ASC").fetchall()]
            if table == "users" and not include_password_hashes:
                for row in rows:
                    row.pop("password_hash", None)
            tables_dump[table] = rows
            counts[table] = len(rows)
    finally:
        conn.close()

    media_manifest: dict[str, Any] = {
        "backend": Config.STORAGE_BACKEND,
        "objects": [],
    }
    if Config.is_r2_storage():
        media_manifest["bucket"] = Config.R2_BUCKET_NAME
        media_manifest["objects"] = _list_r2_objects()
    else:
        local_files = []
        if Config.UPLOAD_DIR.exists():
            for p in sorted(Config.UPLOAD_DIR.rglob("*")):
                if p.is_file():
                    local_files.append(
                        {
                            "key": p.relative_to(Config.UPLOAD_DIR).as_posix(),
                            "size": p.stat().st_size,
                        }
                    )
        media_manifest["objects"] = local_files

    snapshot = {
        "schema_version": "1.1.0-cloud",
        "exported_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "database_backend": "postgresql" if Config.is_postgres() else "sqlite",
        "counts": counts,
        "tables": tables_dump,
        "media_manifest": media_manifest,
    }

    target.write_text(
        json.dumps(snapshot, ensure_ascii=False, indent=2, default=_json_default),
        encoding="utf-8",
    )
    print(f"[backup] Wrote snapshot to: {target}")
    print(f"[backup] Row counts: {counts}")
    print(f"[backup] Media objects indexed: {len(media_manifest['objects'])}")
    return target


def main() -> None:
    parser = argparse.ArgumentParser(description="Export FIELDGENIUS database & media manifest backup.")
    parser.add_argument("--output", default="", help="Optional output JSON path (default: instance/backups/)")
    parser.add_argument(
        "--include-password-hashes",
        action="store_true",
        help="Include scrypt password hashes for full disaster recovery (keep file strictly private!).",
    )
    args = parser.parse_args()
    out = Path(args.output) if args.output else None
    run_backup(output_path=out, include_password_hashes=args.include_password_hashes)


if __name__ == "__main__":
    main()
