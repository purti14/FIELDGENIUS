# FIELDGENIUS — Cloud Deployment Guide (₹0/month Free-Tier Stack)

This guide explains how to deploy **FIELDGENIUS** publicly over managed HTTPS while keeping the monthly infrastructure budget at **₹0/month** and preserving **100% of offline-first PWA, IndexedDB, OCR, OpenCV, and local SQLite capabilities**.

---

## 1. Architecture Overview

| Layer | Local Development (Default) | Cloud Production (`₹0/month`) |
|---|---|---|
| **Web Runtime** | Flask dev server (`127.0.0.1:5000`) | **Render Free Web Service** (Gunicorn `--workers 1 --threads 4 --timeout 120`, managed HTTPS) |
| **Database** | SQLite + FTS5 (`instance/fieldgenius.db`) | **Supabase Free PostgreSQL** (`500 MB`, `GIN tsvector` full-text search) |
| **Media Storage** | Local disk (`instance/uploads/`) | **Cloudflare R2** (`10 GB`, ₹0 egress) *or* **Supabase Storage S3** (`1 GB`, zero-card fallback) |
| **Authentication** | Optional (`AUTH_REQUIRED=false`) | Mandatory multi-user Plant Workspaces (`AUTH_REQUIRED=true`, `scrypt` + signed cookies + CSRF) |
| **PDF Hindi Font** | Bundled `NotoSansDevanagari-Regular.ttf` | Bundled `static/fonts/NotoSansDevanagari-Regular.ttf` (Linux-verified in ReportLab) |
| **Offline PWA** | Service Worker `fieldgenius-shell-v14` + IndexedDB | Same Service Worker over Render trusted HTTPS (zero CA cert setup on Android/iOS!) |

---

## 2. Step-by-Step Provisioning (₹0/month)

### Step A — Create Supabase PostgreSQL Database
1. Sign up at [supabase.com](https://supabase.com/) (Free plan, no card required) and create a project (choose a nearby region such as **Mumbai** or **Singapore**).
2. In **Project Settings → Database → Connection string**, select **Transaction Pooler (Supavisor)** — **NOT** the direct host (`db.<ref>.supabase.co:5432`), because Render Free outbound networking is IPv4-only while Supabase direct connections are IPv6-only.
3. Copy the IPv4 Pooler URI and append `?sslmode=require`:
   ```text
   postgresql://postgres.<project-ref>:<DB_PASSWORD>@aws-0-<region>.pooler.supabase.com:6543/postgres?sslmode=require
   ```
   *(FIELDGENIUS automatically configures `psycopg` with `prepare_threshold=None` for Supavisor transaction pooling.)*

### Step B — Create Persistent Media Storage (Cloudflare R2 or Supabase Storage S3)
#### Option 1: Cloudflare R2 (Recommended — 10 GB free, ₹0 egress)
> **Billing Note:** Cloudflare R2 is ₹0/month within the 10 GB / 1M Class A / 10M Class B free tier, though Cloudflare requires a payment method on file to activate R2.
1. Open Cloudflare Dashboard → **R2 Object Storage** → Create bucket `fieldgenius-media` (**private** — do NOT enable public access; FIELDGENIUS serves authorized media via short-lived presigned URLs after checking workspace ownership).
2. Go to **R2 → Manage R2 API Tokens → Create API Token** with **Object Read & Write** permission scoped to `fieldgenius-media`.
3. Note your `R2_ACCOUNT_ID`, `R2_ACCESS_KEY_ID`, and `R2_SECRET_ACCESS_KEY`.

#### Option 2: Zero-Card Fallback — Supabase Storage (S3 Protocol, 1 GB free)
1. In your existing Supabase project, open **Storage → New Bucket** → name it `fieldgenius-media` (**Private**).
2. Under **Project Settings → Storage → S3 Access Keys**, generate an Access Key ID and Secret Access Key.
3. Set `STORAGE_BACKEND=s3`, `R2_ENDPOINT_URL=https://<project-ref>.supabase.co/storage/v1/s3`, `R2_REGION=<your-supabase-region>`, `R2_BUCKET_NAME=fieldgenius-media`.

### Step C — Deploy to Render Free Web Service
1. Go to [render.com](https://render.com/) → **New → Blueprint** (or **New → Web Service**) and connect `https://github.com/purti14/FIELDGENIUS`.
2. Render reads `render.yaml` automatically (or configure manually):
   - **Build Command:** `pip install -r requirements.txt`
   - **Start Command:** `python -m database.migrate && gunicorn --bind 0.0.0.0:$PORT --workers 1 --threads 4 --timeout 120 app:app`
   - **Health Check Path:** `/api/health`
3. Enter these environment variables in the Render Dashboard (**never** commit secrets to Git):
   - `APP_ENV=production`
   - `FLASK_DEBUG=false`
   - `FORCE_SECURE_COOKIES=true`
   - `AUTH_REQUIRED=true`
   - `SKIP_STARTUP_DB_INIT=true`
   - `SECRET_KEY` *(let Render auto-generate a 64-char secret)*
   - `DATABASE_URL` *(Supabase IPv4 Supavisor Pooler URI)*
   - `STORAGE_BACKEND=r2` *(or `s3` for Supabase Storage)*
   - `R2_ACCOUNT_ID` *(for R2)* or `R2_ENDPOINT_URL` *(for S3)*
   - `R2_BUCKET_NAME=fieldgenius-media`
   - `R2_ACCESS_KEY_ID` & `R2_SECRET_ACCESS_KEY`
   - `GEMINI_API_KEY` *(optional — leave blank to run without Gemini)*

---

## 3. Optional: Migrating Existing Local Data to Cloud

Both migration scripts are **strictly non-destructive** (read-only on local SQLite / `instance/uploads/`) and **idempotent** (safe to re-run):

```powershell
# 1. Run PostgreSQL schema migrations against Supabase
$env:DATABASE_URL="postgresql://postgres.<ref>:<pass>@aws-0-<region>.pooler.supabase.com:6543/postgres?sslmode=require"
.\.venv\Scripts\python.exe -m database.migrate

# 2. Migrate local SQLite records into a dedicated cloud workspace (preserves all IDs & UUIDs)
.\.venv\Scripts\python.exe scripts\migrate_sqlite_to_pg.py --workspace-name "Primary Plant Workspace"

# 3. Upload local instance/uploads/ media to Cloudflare R2 / S3 (skips preview_* temp files)
$env:STORAGE_BACKEND="r2"
$env:R2_ACCOUNT_ID="<account-id>"
$env:R2_BUCKET_NAME="fieldgenius-media"
$env:R2_ACCESS_KEY_ID="<key-id>"
$env:R2_SECRET_ACCESS_KEY="<secret>"
.\.venv\Scripts\python.exe scripts\migrate_uploads_to_r2.py
```

---

## 4. Backups, Migrations & Rollback Strategy

- **Run forward migrations:** `python -m database.migrate` (idempotent, protected by PostgreSQL advisory lock `742019`).
- **Roll back a migration:** `python -m database.migrate --rollback 001_initial` (executes `database/migrations/pg/001_initial_down.sql`).
- **App Rollback on Render:** Render Dashboard → **Events** → select previous healthy deploy → **Rollback to this deploy**.
- **Scheduled / Manual Backups:** Run `python scripts/backup_cloud.py` (or `--include-password-hashes` for full disaster recovery) to export all tables + an R2 object manifest into `instance/backups/` (gitignored).
- **Local SQLite fallback:** Leaving `DATABASE_URL` unset and `STORAGE_BACKEND=local` immediately restores 100% local offline-first SQLite mode without losing any local data.

---

## 5. Free-Tier Operational Constraints (Transparent Disclosure)

1. **Render Free Cold Starts:** Services sleep after ~15 minutes of inactivity and take ~20–50 seconds to wake. FIELDGENIUS's Service Worker (`fieldgenius-shell-v14`) races cached navigation against a 4.5-second timeout so technicians on mobile still open the cached app instantly even if Render is waking up.
2. **Render 512 MB RAM Ceiling:** Gunicorn runs with `--workers 1 --threads 4` to stay safely below 512 MB RAM while running OpenCV and ReportLab; OpenCV previews run in `tempfile.TemporaryDirectory()` and clean up immediately.
3. **Supabase Free Inactivity Pause:** Free Supabase databases pause after 7 days with zero queries; unpausing in the Supabase Dashboard restores full data.
4. **Cloudflare R2 Card Verification:** Free tier is ₹0/month, but requires a payment method on file; use Supabase Storage S3 (`STORAGE_BACKEND=s3`) if you prefer zero-card setup.

---

## 6. Post-Deploy Live Cloud Acceptance Checklist (Run After Going Live)

- [ ] `GET https://<your-app>.onrender.com/api/health` returns `database_backend: "postgresql"`, `media_storage.persistent_cloud_storage: true`, `auth_required: true`.
- [ ] Register User A (Plant A) and User B (Plant B); verify complete data & `/uploads/*` media isolation.
- [ ] Register User C with Plant A's `FG-XXXXXX` invite code; verify shared plant history & Industrial Knowledge Memory.
- [ ] On Android Chrome over the live `https://` URL (no USB/adb needed!), open once online, turn on Airplane Mode, refresh, create an offline inspection with rear camera + mic + Hindi note + offline PDF, then disable Airplane Mode and confirm duplicate-safe sync to Supabase + R2.
- [ ] Download server-side ReportLab PDF for a Hindi inspection and confirm Devanagari glyphs render cleanly on Linux.
- [ ] Trigger a Render redeploy and verify all photos, audio clips, and inspections survive container restart intact.
