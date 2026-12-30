r"""Idempotent migrator: copy existing local `instance/uploads/*` files into Cloudflare R2 / S3.

Usage:
    # Configure STORAGE_BACKEND=r2 and R2_* env vars in .env first
    .\.venv\Scripts\python.exe scripts/migrate_uploads_to_r2.py
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from config import Config
from services.media_storage import save_file


def migrate_uploads_to_r2(upload_dir: Path | None = None) -> dict[str, int]:
    if not Config.is_r2_storage():
        raise RuntimeError(
            "Configure STORAGE_BACKEND=r2 (or s3), R2_BUCKET_NAME, R2_ACCESS_KEY_ID, "
            "R2_SECRET_ACCESS_KEY, and R2_ACCOUNT_ID / R2_ENDPOINT_URL first."
        )

    src_dir = upload_dir or Config.UPLOAD_DIR
    if not src_dir.exists():
        return {"uploaded": 0, "skipped_previews": 0}

    uploaded = 0
    skipped = 0
    for item in sorted(src_dir.rglob("*")):
        if not item.is_file():
            continue
        rel_key = item.relative_to(src_dir).as_posix()
        if item.name.startswith(("preview_", "asr_tmp_")):
            skipped += 1
            continue
        save_file(rel_key, item)
        uploaded += 1

    return {"uploaded": uploaded, "skipped_previews": skipped}


if __name__ == "__main__":
    summary = migrate_uploads_to_r2()
    print("Local uploads -> R2 migration complete:", summary)
