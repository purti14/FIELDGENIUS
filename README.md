<p align="center">
  <img src="static/brand/logo-horizontal-dark.svg" alt="FIELDGENIUS — Industrial Inspection Intelligence" width="420">
</p>

<h3 align="center">Every component has a history. Now, so does every inspection.</h3>

<p align="center">
  <strong>Offline-First, Multilingual, AI-Assisted Mobile Industrial Inspection &amp; Industrial Knowledge Memory</strong><br>
  Built for maintenance engineers, quality inspectors, and shop-floor technicians in small and medium manufacturing industries.
</p>

---

## Why FIELDGENIUS?

Shop-floor inspections in small and medium manufacturing plants often happen in basements, utility bays, or remote substations with unreliable internet connectivity—and are logged on paper or disconnected phone galleries by technicians speaking regional Indian languages. When the next shift inspects the same pump, valve, or motor, its visual and operational history is lost.

**FIELDGENIUS** solves this through **Industrial Knowledge Memory**: every photograph, equipment nameplate OCR reading, voice recording, original-language technician observation, OpenCV visual indicator, previous-vs-current comparison, technician decision, and corrective action is linked chronologically to a **Component ID**—and continues functioning offline.

---

## Application Showcase

| Desktop — Light Mode | Desktop — Dark Mode |
| :---: | :---: |
| ![FIELDGENIUS Light Mode Dashboard](docs/screenshots/dashboard-light.png) | ![FIELDGENIUS Dark Mode Dashboard](docs/screenshots/dashboard-dark.png) |

| Industrial Knowledge Memory (Timeline & Visual Diff) | Mobile Field Workstation (Dark Mode) |
| :---: | :---: |
| ![Industrial Knowledge Memory](docs/screenshots/knowledge-dark.png) | ![Mobile Dark Mode](docs/screenshots/mobile-dark.png) |

---

## Key Capabilities

### Core Features (Implemented & Verified)
- **Industrial Knowledge Memory (`/knowledge`):** Chronological per-component timeline (`First → Previous → Current`), automatic historical lookup during new inspections, SQLite **FTS5** maintenance playbook search & creation, and 3-mode **Previous-vs-Current Comparison** (**Side-by-Side**, **Interactive Drag Slider**, and **OpenCV ORB-Homography Visual Diff Overlay**).
- **Offline-First Progressive Web Architecture:** Service Worker (`fieldgenius-shell-v13`, 41 precached core assets + navigation fallback) + browser **IndexedDB** (`fieldgenius_offline_v1`) storing images, audio clips, inspection records, and a **duplicate-safe sync queue** keyed by `client_uuid`.
- **On-Device Offline OCR:** Locally vendored **Tesseract.js v5** (WASM + SIMD) with offline-cached English (`eng`) and Hindi (`hin`) models, automatic Component ID extraction, and editable text fields.
- **Offline Audio Recording & Original-Language Integrity:** Browser **MediaRecorder API** saves shop-floor voice notes locally in IndexedDB. Original technician observations and languages are preserved verbatim; optional translations are added via an inline composer and stored separately without altering source records.
- **Multilingual Architecture:** Complete **English (`en`)** and **Hindi (`hi`)** live UI localization (`316` 1:1 matched keys, works offline) backed by an honest 22 Scheduled Indian Languages + English capability registry and on-demand `tessdata_fast` OCR pack manager.
- **Transparent 3-Tier Visual Inspection:**
  1. **Local OpenCV (`5.1.0`) Baseline Visual Indicators:** CLAHE illumination normalization, focus/exposure checks, warm-hue coverage %, mathematically verified dark-contrast patch %, edge density %, annotated overlay, and previous-vs-current visual diff.
  2. **Optional Local ONNX Model Hook (`models/`):** Honestly reports when no trained defect classifier is installed—zero fabricated defect classes or fake confidence scores.
  3. **Optional Online Gemini Vision (`google-genai`):** Environment-key-only (`GEMINI_API_KEY`) enhancement that degrades gracefully offline or when unconfigured.
- **Dual PDF Inspection Reports:**
  - **Offline Client-Side PDF (`jsPDF`):** Runs 100% offline with browser canvas HarfBuzz text shaping for crisp Hindi/Devanagari typography and embedded photographs.
  - **Server-Side Archival PDF (`ReportLab`):** Embeds photographs, OpenCV overlays, previous-vs-current visual diff, OCR, observations, and separated analysis provenance.
- **Engineered Light, Dark & System Themes:** Anti-FOUC boot loading, accessible keyboard focus rings, adaptive SVG branding, and persistent preference across refreshes and offline browser restarts.

---

## System Architecture

```text
┌─────────────────────────────────────────────────────────────────────────┐
│                    Smartphone / Desktop Browser (PWA)                   │
│  Camera API · MediaRecorder · Tesseract.js (WASM) · jsPDF · Theme/i18n  │
│  Service Worker (fieldgenius-shell-v13) · IndexedDB (inspections/queue) │
└───────────────────────────────┬─────────────────────────────────────────┘
                                │ Duplicate-safe sync by client_uuid
                                │ (HTTPS / Localhost)
┌───────────────────────────────▼─────────────────────────────────────────┐
│                       Python Flask Local / Cloud API                    │
│  Blueprints: pages · health · inspection · knowledge · sync · report    │
│  OpenCV 5.1 (Baseline Indicators + ORB Homography) · ReportLab PDF      │
│  Optional: Local ONNX Model · Optional Online: Gemini Vision API        │
└───────────────────────────────┬─────────────────────────────────────────┘
                                │
┌───────────────────────────────▼─────────────────────────────────────────┐
│                   SQLite + FTS5 (instance/fieldgenius.db)               │
│        assets · inspections · knowledge_entries · knowledge_fts         │
└─────────────────────────────────────────────────────────────────────────┘
```

---

## Technology Stack

- **Frontend:** Vanilla HTML5, CSS3 (semantic Light/Dark/System variables), ES6+ JavaScript, MediaDevices Camera API, MediaRecorder API, IndexedDB, Service Worker, locally vendored `Tesseract.js 5.1.1` & `jsPDF 2.5.2`
- **Backend:** Python 3.12, `Flask 3.1.3`, SQLite + `FTS5`, `opencv-python-headless 5.1.0`, `NumPy`, `Pillow`, `ReportLab 5.1.3`, `python-dotenv`, `pyOpenSSL` / `cryptography`
- **Optional Online AI:** `google-genai` (never required for core workflows)

---

## Local Installation & Running

### 1. Clone & Create Virtual Environment (Windows PowerShell)

```powershell
git clone <YOUR_GITHUB_REPO_URL>
cd FIELDGENIUS

python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 2. Optional Environment Configuration

```powershell
Copy-Item .env.example .env
# Edit .env only if you want to add an optional GEMINI_API_KEY or customize FLASK_DEBUG / SECRET_KEY.
# Leave GEMINI_API_KEY blank for 100% offline/local operation.
```

### 3. Initialize Seed Data (Idempotent) & Vendor Offline Assets (If Not Present)

```powershell
.\.venv\Scripts\python.exe -m database.seed
.\.venv\Scripts\python.exe scripts/vendor_assets.py
```

### 4. Run FIELDGENIUS Locally

```powershell
# Standard Desktop / Localhost (full Camera, Mic, Service Worker & Offline support)
.\.venv\Scripts\python.exe app.py --host 127.0.0.1 --port 5000
# Open: http://127.0.0.1:5000
```

### 5. Testing on a Physical Android Smartphone

Android Chrome requires a **trusted secure context** for Camera, Microphone, and Service Worker offline caching:

- **Option A — USB Cable (`adb reverse`, Zero Certificate Setup — Recommended for Offline Testing):**
  1. Start Flask on `127.0.0.1:5000` (command above).
  2. Connect Android via USB with USB Debugging enabled and run:
     ```powershell
     adb reverse tcp:5000 tcp:5000
     ```
  3. Open `http://localhost:5000` in Android Chrome (natively trusted for Camera, Mic, and Service Worker Airplane Mode!).

- **Option B — Local Wi-Fi HTTPS:**
  ```powershell
  # Optional: generate SAN-enabled local dev CA & cert in gitignored instance/certs/
  .\.venv\Scripts\python.exe scripts/generate_local_ca.py --ip <YOUR_PC_LAN_IP>

  # Start over LAN HTTPS (Private Wi-Fi network only)
  .\.venv\Scripts\python.exe app.py --host 0.0.0.0 --port 5000 --https
  # Open on Android Chrome: https://<YOUR_PC_LAN_IP>:5000
  ```
  *(Note: On untrusted self-signed LAN certs, Chrome allows Camera & Mic after accepting the warning, but blocks Service Worker offline caching until served over `localhost` or a trusted public HTTPS domain.)*

---

## Honest Capability Matrix & Verification Status

| Capability | Verification Level | Notes |
| :--- | :--- | :--- |
| **Offline Shell, Navigation, IndexedDB, Offline PDF, Reconnect Sync** | **Physical Device Verified (Samsung Galaxy S24) + Automated Chrome CDP** | Verified physically in Airplane Mode on Samsung Galaxy S24 via USB `adb reverse` (`http://localhost:5000`) with `fieldgenius-shell-v13`, plus automated Chrome CDP with full browser restart. |
| **Physical Camera, Rear Lens, Audio Recording & Offline Inspection** | **Physical Device Verified (Samsung Galaxy S24)** | Verified on real Android hardware (`ANDR-T401` online `id=12` with photo + `77.7 KB` audio, and offline Airplane Mode `id=14` synced with `196.8 KB` photo, OpenCV overlay & diff). |
| **Light, Dark & System Themes** | **Physical Device Verified (Samsung Galaxy S24) + Automated Chrome CDP** | Zero-FOUC load, persistent across reloads/restarts, verified on Samsung Galaxy S24 and Chrome Desktop (`1366×900`) / Mobile (`390×844`). |
| **English & Hindi Live UI Switching (Online & Offline)** | **Physical Device Verified (Samsung Galaxy S24) + Automated Chrome CDP** | `316` 1:1 matched keys; original technician observations preserved verbatim with separate inline optional translations. |
| **Duplicate-Safe Synchronization (`client_uuid`)** | **Automated Chrome CDP & Backend Verified** | Confirmed `0` duplicate SQLite rows and `0` orphan upload files on repeated sync requests. |
| **Local Wi-Fi LAN HTTPS Airplane Mode (Self-Signed Dev Cert)** | **Browser Security Limitation** | Chrome blocks Service Workers on untrusted self-signed LAN dev certs; resolved via USB `adb reverse` (`http://localhost:5000`) locally or managed trusted HTTPS in production deployment. |
| **OpenCV Baseline Indicators & Visual Diff** | **Local Server Only (Automated + Sync Verified)** | Runs in Python on Flask (not browser WASM). Offline inspections queue cleanly and auto-analyze on sync. Not a trained ML defect classifier. |
| **22 Scheduled Indian Languages** | **EN + HI Full; 21 Planned** | Full registry + on-demand `tessdata_fast` OCR pack support; UI translations for the other 21 languages fall back transparently to English. |
| **Local Offline Speech-to-Text (`IndicConformer`)** | **Pluggable Hook (Not Installed)** | Offline `MediaRecorder` audio capture + manual text entry work today; optional ~629 MB ONNX ASR pack is not bundled. |
| **Optional Gemini Vision API** | **Integrated (Fallback Verified; Live Key Not Tested)** | Gracefully skips when offline or unconfigured; requires an active `GEMINI_API_KEY` for live online calls. |

---

## Cloud Deployment (₹0/month Free-Tier Ready)

FIELDGENIUS supports **dual-mode operation** without breaking local offline-first SQLite usage:

- **Local Mode (Default):** SQLite + FTS5 (`instance/fieldgenius.db`), local media (`instance/uploads/`), zero login friction (`AUTH_REQUIRED=false`).
- **Cloud Production Mode:** Gunicorn WSGI on **Render Free** (`render.yaml`), **Supabase PostgreSQL** (`database/migrations/pg/`, GIN `tsvector` full-text search), **Cloudflare R2 / S3** persistent media (`services/media_storage.py`), multi-user **Plant Workspaces** with `FG-XXXXXX` invite codes & CSRF protection (`services/auth.py`), and bundled Linux Hindi PDF font (`static/fonts/NotoSansDevanagari-Regular.ttf`).

See [CLOUD_DEPLOYMENT.md](CLOUD_DEPLOYMENT.md) for the complete Render + Supabase + Cloudflare R2 provisioning, data migration, backup, and rollback guide.

---

## Roadmap

1. **Live Cloud Provisioning & Public Acceptance Testing:** Connect Render + Supabase IPv4 Supavisor Pooler + Cloudflare R2 (or zero-card Supabase Storage S3) and run the post-deploy checklist in [CLOUD_DEPLOYMENT.md](CLOUD_DEPLOYMENT.md).
2. **Expanded Regional Indian Language Packs:** Verified UI dictionaries and real-nameplate OCR benchmarks across Marathi, Tamil, Telugu, Gujarati, Bengali, and Kannada.
3. **Domain-Trained Local ONNX Models:** Optional quantized visual anomaly detectors and local IndicConformer ASR add-on packs for air-gapped plants.

---

## Security & Privacy Notes

- Never commit `.env`, API keys, private TLS keys (`instance/certs/*`), SQLite databases (`instance/fieldgenius.db`), or private inspection media (`instance/uploads/*`) — all excluded via [.gitignore](.gitignore).
- Set `FLASK_DEBUG=false`, `FORCE_SECURE_COOKIES=true`, and a strong random `SECRET_KEY` before production hosting.
