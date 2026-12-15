# FIELDGENIUS — Project Handoff & Context Checkpoint

- **Handoff Timestamp:** 2026-12-16 01:52 IST
- **Project Root:** `C:\FIELDGENIUS`
- **Current Version / Asset Tag:** `1.0.0-mvp` (`ASSET_VERSION = "20261216v9"`, Service Worker cache `fieldgenius-shell-v9`)
- **Development Checkpoint:** Days 1, 2, and 3 MVP implementation and automated/browser verification are **complete**. All core offline-first, multilingual (EN/HI), OpenCV baseline visual analysis, Previous-vs-Current comparison, Industrial Knowledge Memory, dual PDF (offline + server), optional Gemini Vision fallback, and duplicate-safe sync features are built and running cleanly.
- **Exact Next Action (Tomorrow):** Begin **Final Product Acceptance Testing** (Section 11) — starting with end-to-end human acceptance checks on desktop and physical Android smartphone testing over HTTPS (`--https`) before making any further feature additions.

---

## 1. Project Overview

- **Project Name:** **FIELDGENIUS** (*Industrial Inspection Intelligence*)
- **Purpose:** Offline-first, multilingual, AI-assisted mobile industrial inspection and equipment memory platform.
- **Target Users:** Maintenance engineers, quality inspectors, and shop-floor technicians in **small and medium manufacturing industries (SMEs)**.
- **Core Problem Solved:** Industrial inspections on factory floors are often isolated paper logs or disconnected photos taken in low/no-connectivity zones (plant utility bays, basements, remote substations) by technicians speaking diverse Indian languages. Historical context is routinely lost between shifts and technicians.
- **Key Differentiator — Industrial Knowledge Memory:** Instead of treating each inspection as an isolated event, FIELDGENIUS links every photograph, OCR nameplate reading, original-language voice/text observation, OpenCV visual indicator, previous-vs-current comparison, technician decision, and corrective action to an individual **Component ID** timeline — retrieving prior context automatically on every subsequent inspection.
- **Visual Identity:** *"Industrial Field Journal meets Modern Engineering Instrument"* — Warm Ivory (`#F3F1E9`), Graphite (`#252824`), Safety Orange (`#E87532`), Muted Olive (`#777D62`), Light Grey (`#DCDDD5`), White (`#FFFFFF`), custom octagonal hex-aperture SVG emblem + unified `FIELDGENIUS` wordmark.

---

## 2. Implementation Status (Days 1–3)

### Implemented & Verified
- **Day 1 — Foundation, Visual Identity, Multilingual Core & Offline Capture**
  - Git repo, Python 3.12 `.venv`, Flask app factory, SQLite + FTS5 schema & seed data.
  - Complete responsive UI across Desktop (`1366×900`), Tablet (`768×1024`), and Mobile (`390×844`) with custom `FIELDGENIUS` emblem + cohesive wordmark.
  - 22 Scheduled Indian Languages + English registry (`languages.json`) and Language Packs modal.
  - Complete **English (`en`)** and **Hindi (`hi`)** live UI switching (`309` 1:1 matched keys, immutable English fallback defaults, persisted in `localStorage`).
  - Locally vendored offline **Tesseract.js v5** (`eng` + `hin` `traineddata.gz`) and **jsPDF** precached by Service Worker (`fieldgenius-shell-v9`).
  - IndexedDB local-first storage (`inspections`, `sync_queue`, `assets_cache`, `knowledge_cache`).
  - 7-step Inspection Workstation (`/inspect`), Maintenance Logbook (`/history`), Timeline Knowledge Memory (`/knowledge`).
- **Day 2 — OpenCV Analysis, Knowledge Memory, Comparison & Pluggable ASR**
  - Local **OpenCV (`5.1.0`)** baseline preprocessing (CLAHE + bilateral denoise), focus/exposure checks, measurable visual indicators (warm-hue coverage %, dark contrast %, edge density %, annotated overlay).
  - Automated **Previous-vs-Current Image Comparison** (`ORB homography` alignment with safe direct-resize fallback + OpenCV visual difference overlay + interactive **Side-by-Side / Drag Slider / OpenCV Diff** viewer).
  - Strictly separated 3-tier analysis UI & schema (**OpenCV Baseline Indicators** vs. **Local ONNX Model** vs. **Optional Gemini Vision**).
  - Industrial Knowledge Memory retrieval (`/api/knowledge/component/<asset_tag>`), SQLite FTS5 playbook search, and playbook contribution form.
  - Non-destructive separate translations (`View Translation / Hide Translation / + Add Translation / Remove`) preserving original technician observations verbatim.
  - Pluggable local ASR architecture (`/api/asr/status`, `/api/asr/transcribe`) and on-demand Indian OCR pack downloader (`/api/languages/download-ocr`).
- **Day 3 — Dual PDF Reports, Optional Gemini Vision, Duplicate-Safe Sync & Offline Proof**
  - **Offline Client-Side PDF (`jsPDF`):** Runs completely offline in airplane mode with browser native HarfBuzz canvas shaping for Hindi/Indic Unicode scripts.
  - **Server-Side Archival PDF (`ReportLab`):** Embeds captured photos, OpenCV annotated overlays, previous-vs-current diff overlays, OCR, original observations, separate translations, and separated analysis sections (`Nirmala.ttc` Unicode font).
  - **Optional Online Gemini Vision (`google-genai`):** Environment-key-only (`GEMINI_API_KEY`) opt-in endpoint with graceful non-blocking offline/unconfigured handling.
  - **Duplicate-Safe Synchronization (`POST /api/sync/inspection` + `static/js/sync.js`):** Single-flight queue processor syncing idempotently by `client_uuid`, preserving pending records on interruption/failure, auto-syncing on reconnect, and supporting manual `Sync Now`.
  - Clearly badged **`DEMO / SAMPLE`** records (`is_sample = 1`) preserved for testing/demo.

### Partially Tested / Device-Dependent
- **Live Hardware Camera Stream (`getUserMedia` rear camera)** & **Live Hardware Microphone (`MediaRecorder`)**: Code is implemented and wired, and file upload fallback + offline JS state handling are tested; live physical camera & mic hardware capture must be verified interactively on a real Android phone over HTTPS tomorrow.
- **Optional Gemini Vision Live Online Call**: Verified graceful fallback when `GEMINI_API_KEY` is blank and when offline; live API response parsing has not been tested against a live paid/active `GEMINI_API_KEY` yet.
- **On-Demand Regional OCR Pack Download (`/api/languages/download-ocr`)**: Endpoint and UI download button are implemented; `eng` and `hin` are vendored and tested offline, while other Indian packs (`ben`, `tam`, `tel`, `mar`, etc.) have not yet been individually downloaded and tested on real labels.

### Pending / Out of 3-Day MVP Scope (By Design)
- Full UI translation dictionaries for the remaining 21 scheduled Indian languages (registered honestly as `Planned (Fallback: EN)`).
- Optional local **AI4Bharat IndicConformer-600M Int8 ONNX (~629 MB)** ASR model pack installation (deferred as optional local-server add-on; offline `MediaRecorder` audio + manual text entry works for all 22+1 languages today).
- Custom trained local defect `.onnx` model in `models/` (folder is intentionally empty; app honestly reports no local model installed).

---

## 3. Technology Stack (Verified Installed Versions)

### Frontend
- Vanilla **HTML5**, **CSS3**, **JavaScript (ES6+)** (zero bundler required)
- **Browser APIs:** MediaDevices Camera API (`facingMode: "environment"` + file input fallback), `MediaRecorder` API (offline audio capture), optional Web Speech API (`SpeechRecognition`), **IndexedDB** (`fieldgenius_offline_v1`), **Service Worker** (`fieldgenius-shell-v9`)
- **Locally Vendored Offline Libraries (`static/vendor/`):**
  - `tesseract.js` `5.1.1` + `tesseract.js-core` `5.1.1` (WASM + SIMD) + `eng.traineddata.gz` (`1.98 MB`) + `hin.traineddata.gz` (`923 KB`)
  - `jsPDF` `2.5.2` (`jspdf.umd.min.js`, `366 KB`)

### Backend (`Python 3.12.10` inside `C:\FIELDGENIUS\.venv`)
- `Flask 3.1.3` — Web server, Jinja2 templates, modular blueprints
- `SQLite` (Python stdlib) + **FTS5** virtual table with triggers
- `opencv-python-headless 5.1.0.95` + `numpy 2.5.5` — Local image preprocessing, baseline visual indicators, ORB-homography image comparison
- `Pillow 13.0.0` — Image sizing and PDF image embedding
- `reportlab 5.1.3` — Pure-Python archival PDF generation (with Windows `C:\Windows\Fonts\Nirmala.ttc` Unicode font support)
- `python-dotenv 1.2.4` — Environment variable loading (`.env`, never hardcoded)
- `google-genai 3.9.0` — Optional online Gemini Vision API SDK
- `pyOpenSSL 26.5.1` — Ad-hoc local HTTPS (`--https`) for Android Wi-Fi testing

---

## 4. Project Structure

```text
C:\FIELDGENIUS\
├── app.py                          # Flask app factory, cache-control headers, blueprint registration, --https CLI
├── config.py                       # App paths, ASSET_VERSION, SEND_FILE_MAX_AGE_DEFAULT=0, optional GEMINI_API_KEY
├── requirements.txt                # Pinned Python dependencies
├── .env.example                    # Safe environment variable template (no hardcoded keys)
├── .gitignore                      # Excludes .venv/, .env, __pycache__/, instance/
├── README.md                       # Setup, Android HTTPS testing, and judge demo guide
├── PROJECT_HANDOFF.md              # This context handoff document
├── models/
│   └── README.md                   # Optional drop-in location for local *.onnx or IndicConformer ASR packs
├── scripts/
│   └── vendor_assets.py            # Reproducible downloader for offline Tesseract.js + eng/hin + jsPDF assets
├── database/
│   ├── __init__.py
│   ├── schema.sql                  # Full SQLite + FTS5 schema & sync triggers
│   ├── db.py                       # Connection helpers & non-destructive ALTER TABLE migrations
│   └── seed.py                     # Idempotent seeder (4 industrial assets + 4 starter playbooks)
├── routes/
│   ├── __init__.py
│   ├── pages.py                    # HTML views (/, /inspect, /history, /knowledge) + root-scoped /sw.js
│   ├── health_api.py               # /api/health (capabilities & counts) + /api/bootstrap (IndexedDB hydration)
│   ├── inspection_api.py           # /api/inspections, /analyze, /gemini-analyze, /translations, /uploads/<file>
│   ├── knowledge_api.py            # /api/knowledge/component/<tag>, /search (FTS5), /entries
│   ├── sync_api.py                 # /api/sync/status, /api/sync/inspection (duplicate-safe upsert)
│   ├── report_api.py               # /api/reports/<client_uuid>/pdf (ReportLab archival PDF)
│   ├── asr_api.py                  # /api/asr/status, /api/asr/transcribe (pluggable local ASR)
│   └── language_api.py             # /api/languages, /api/languages/download-ocr
├── services/
│   ├── __init__.py
│   ├── defect_analyzer.py          # OpenCV preprocessing, baseline visual indicators, ORB-homography diff
│   ├── knowledge_engine.py         # Component timeline aggregator, serializer, FTS5 playbook search/add
│   ├── pdf_generator.py            # Server-side ReportLab PDF report builder
│   ├── gemini_advisor.py           # Optional online Gemini Vision service (google-genai)
│   └── asr_engine.py               # Pluggable IndicConformer ONNX local ASR status & hook
├── templates/
│   ├── base.html                   # Responsive shell (sidebar/tablet/bottom nav), brand SVG, language modal
│   ├── dashboard.html              # Editorial Field Journal dashboard, ledger, recent activity, field guide
│   ├── inspect.html                # 7-step numbered industrial inspection workstation
│   ├── history.html                # Industrial Maintenance Logbook with search & PDF export
│   └── knowledge.html              # Timeline Knowledge Memory, comparator board, FTS5 playbook search/add
├── static/
│   ├── icon.svg                    # Precision octagonal hex-aperture brand emblem
│   ├── manifest.json               # PWA manifest
│   ├── sw.js                       # Service Worker (v9: cache-first vendor binaries, network-first app/i18n)
│   ├── css/styles.css              # Warm Ivory / Graphite / Safety Orange responsive design system
│   ├── i18n/
│   │   ├── languages.json          # 22 scheduled Indian languages + English capability registry
│   │   ├── en.json                 # Complete English UI dictionary (309 keys)
│   │   └── hi.json                 # Complete Hindi UI dictionary (309 keys, 1:1 parity)
│   ├── js/
│   │   ├── storage_idb.js          # IndexedDB offline store + sync_queue + sample record detection
│   │   ├── i18n.js                 # Global i18n engine (FG_I18N.ready, immutable EN defaults, switchSeq guard)
│   │   ├── translations_ui.js      # Shared View/Hide/Add/Remove optional translation drawer controls
│   │   ├── pdf_local.js            # 100% offline jsPDF generator with native canvas HarfBuzz shaping
│   │   ├── sync.js                 # Single-flight duplicate-safe sync engine (online auto-sync + Sync Now)
│   │   ├── network.js              # Connectivity monitor, SW registration, Pending Sync badge updater
│   │   ├── compare.js              # 3-mode comparator (Side-by-Side, Drag Slider, OpenCV Visual Diff)
│   │   ├── camera.js               # Rear Camera API + file fallback + client JPEG resize
│   │   ├── audio_recorder.js       # Offline MediaRecorder + local ASR hook + optional browser dictation
│   │   ├── ocr.js                  # Locally cached offline Tesseract.js worker + Component ID extractor
│   │   ├── dashboard.js            # Dashboard merged IndexedDB/SQLite hydrator
│   │   ├── inspect.js              # 7-step workstation controller (OpenCV, Gemini, match, save, offline PDF)
│   │   ├── history.js              # Maintenance logbook controller
│   │   └── knowledge.js            # Timeline Knowledge Memory & FTS5 playbook controller
│   └── vendor/
│       ├── tesseract/              # tesseract.min.js, worker.min.js, WASM cores, eng/hin traineddata.gz
│       └── jspdf/                  # jspdf.umd.min.js
└── instance/                       # Runtime data (gitignored)
    ├── fieldgenius.db              # SQLite database
    ├── uploads/                    # Captured photos, OpenCV annotated & diff overlays, audio clips
    └── reports/                    # Reserved server report directory
```

---

## 5. Database (`instance/fieldgenius.db`)

- **Engine:** SQLite with `PRAGMA foreign_keys = ON` and **FTS5** full-text search.
- **Tables & Relationships:**
  1. `assets` (`id`, `asset_tag` UNIQUE, `name`, `category`, `location`, `manufacturer`, `model_number`, `notes`, `created_at`) — Registered equipment units; new custom scanned Component IDs are auto-registered on inspection save.
  2. `inspections` (`id`, `client_uuid` UNIQUE, `asset_id` → `assets.id`, `asset_tag`, `inspector_name`, `captured_at`, `synced_at`, `sync_status`, `created_offline`, `image_path`, `annotated_image_path`, `comparison_diff_path`, `previous_inspection_id` → `inspections.id`, `audio_path`, `audio_mime_type`, `ocr_text`, `ocr_language`, `observation_language`, `voice_transcript`, `manual_notes`, `translated_notes_json`, `local_cv_indicators_json`, `local_model_predictions_json`, `gemini_observations_json`, `inspector_assessment`, `corrective_action`, `is_sample`, `created_at`).
  3. `knowledge_entries` (`id`, `title`, `asset_category`, `asset_tag`, `symptom_keywords`, `probable_cause`, `recommended_action`, `safety_precautions`, `source`, `created_at`).
  4. `knowledge_fts` (FTS5 virtual table synchronized via `AFTER INSERT / UPDATE / DELETE` triggers on `knowledge_entries`).
- **Non-Destructive Migrations:** Managed in `database/db.py` (`INSPECTION_MIGRATIONS`) via `PRAGMA table_info(inspections)` + conditional `ALTER TABLE`, preserving all existing records and FTS5 triggers.
- **Current Live Counts (Preserved — Do Not Delete Without Explicit User Request):**
  - `assets`: **4** (`PUMP-A104`, `VALVE-B207`, `MTR-C312`, `HEX-D088`)
  - `knowledge_entries`: **4** seeded maintenance playbooks
  - `inspections`: **5** demo/sample records (`4 × PUMP-A104` EN/HI + `1 × MTR-C312` offline-sync test), **all 5 flagged `is_sample = 1`** and clearly badged `DEMO / SAMPLE` in UI and PDF reports.

---

## 6. Flask API Endpoints

| Method & Route | Purpose |
| :--- | :--- |
| `GET /`, `/inspect`, `/history`, `/knowledge` | Serve responsive HTML views |
| `GET /sw.js` | Serve Service Worker from root `/` scope (`Service-Worker-Allowed: /`) |
| `GET /uploads/<path:filename>` | Serve saved inspection photos, OpenCV overlays, diffs, and audio clips |
| `GET /api/health` | Server reachability, OpenCV version, cached OCR packs, local model/ASR status, optional Gemini config status, DB counts |
| `GET /api/bootstrap` | Hydrate client IndexedDB cache with assets, playbooks, and synced inspections |
| `POST /api/inspections/analyze` | Run OpenCV baseline visual indicators + optional comparison vs. previous photo |
| `POST /api/inspections/gemini-analyze` | Optional online Gemini Vision observations (graceful fallback if offline or unconfigured) |
| `POST /api/inspections` | Save / idempotently upsert inspection by `client_uuid` + auto-link previous record + run OpenCV & diff |
| `GET /api/inspections` | List inspections newest-first (optional `?asset_tag=` filter) |
| `GET /api/inspections/<client_uuid>` | Retrieve single inspection record |
| `POST /api/inspections/<client_uuid>/translations` | Store optional separate translation note without altering original observation |
| `DELETE /api/inspections/<client_uuid>/translations/<lang>` | Remove optional translation note while preserving original observation |
| `GET /api/knowledge/component/<asset_tag>` | Full Industrial Knowledge Memory timeline, comparison data, and FTS5 playbooks |
| `GET /api/knowledge/search` | FTS5 full-text playbook search (`?q=&asset_tag=`) |
| `POST /api/knowledge/entries` | Contribute new maintenance playbook (auto-indexed by FTS5) |
| `GET /api/reports/<client_uuid>/pdf` | Generate & download server-side ReportLab archival PDF |
| `GET /api/sync/status` | Server sync reachability & latest sync timestamp |
| `POST /api/sync/inspection` | Duplicate-safe synchronization of one queued offline inspection by `client_uuid` |
| `GET /api/asr/status` | Local ASR provider status (reports optional IndicConformer add-on status honestly) |
| `POST /api/asr/transcribe` | Pluggable local ASR transcription endpoint (preserves audio & never blocks when add-on absent) |
| `GET /api/languages` | 22+1 language registry enriched with live local OCR pack & ASR cache status |
| `POST /api/languages/download-ocr` | Download official `tessdata_fast` Indian OCR pack into `static/vendor/tesseract/` |

---

## 7. Language Support

- **Interface Localization (`en` & `hi` Complete):** `309` 1:1 matched keys in `static/i18n/en.json` and `static/i18n/hi.json` (`0` duplicates, `0` Devanagari in `en.json`). Persisted in `localStorage` (`fg_ui_language`), protected against async switch races (`switchSeq`), with immutable English DOM defaults (`dataset.i18nDefault`) so fallback never sticks in Hindi.
- **22 Scheduled Indian Languages + English Registry:** All 23 entries in `static/i18n/languages.json` explicitly distinguish `Implemented`, `Cached Offline`, `Downloadable`, `Devanagari Fallback (Untested)`, `Not in Fast OCR`, `Offline Audio + Manual`, and `Optional IndicConformer`.
- **OCR Language Packs:** `eng.traineddata.gz` and `hin.traineddata.gz` are vendored locally and precached for offline OCR (`eng`, `hin`, `eng+hin`). Other official `tessdata_fast` Indian packs can be downloaded on demand via the Language Packs modal when online.
- **Observation Independence & Optional Translations:** UI language selection NEVER changes `fg_observation_language` or alters recorded technician notes. Recorded notes display in framed `.obs-quote-block` containers labeled `Original Technician Note — Recorded in <Language>`. Separate translations live in `translated_notes` / `translated_notes_json` with collapsible `View Translation / Hide Translation / + Add Translation / Remove` controls.

---

## 8. Offline Functionality & Synchronization

- **Works 100% Offline (After First Load & SW Precache):**
  - Navigating `/`, `/inspect`, `/history`, `/knowledge` via Service Worker (`fieldgenius-shell-v9`).
  - Camera capture / photo upload fallback & local Blob storage in IndexedDB (`fieldgenius_offline_v1`).
  - Offline `MediaRecorder` audio recording stored as audio Blob in IndexedDB.
  - Offline English & Hindi OCR using locally cached Tesseract.js WASM + `.traineddata.gz`.
  - Saving inspections locally to IndexedDB (`inspections` + `sync_queue` with `sync_status: "pending_sync"`).
  - Viewing historical records, playbooks, and side-by-side Previous-vs-Current image comparisons from IndexedDB cache.
  - Generating & downloading full PDF inspection reports (`jsPDF` + native browser canvas Indic text shaping).
- **Requires Local Flask Server (No Internet Needed):** Python OpenCV baseline analysis & ORB-homography visual diff, SQLite persistence, FTS5 server queries, server ReportLab archival PDF.
- **Requires Internet (Optional Only):** Gemini Vision API (`GEMINI_API_KEY`), downloading additional OCR language packs, optional browser cloud dictation.
- **Duplicate-Safe Synchronization:** `static/js/sync.js` locks single-flight, uploads queued items by `client_uuid` to `POST /api/sync/inspection`, removes a record from `sync_queue` ONLY upon explicit HTTP `200/201` server confirmation, records retry attempts/errors on interruption without deleting local records, and auto-runs on `window.online` or manual click on the top-bar `Pending Sync` button.

---

## 9. Testing Status (Actual Verified Results Only)

### Verified Passing Tests
- **i18n & Route Integrity Audit:** `309` matched EN/HI keys, `0` duplicates, `0` Devanagari in `en.json`, `0` missing template keys, `Cache-Control: no-cache` on app assets, `immutable` on `/static/vendor/*`, all Flask routes & assets HTTP `200 OK`.
- **Backend OpenCV & API QA:** OpenCV warm-hue detection (`0.0% → 2.77%`), ORB-homography diff (`2.79%`, `1` region), invalid upload `400` rejection, idempotent 3× sync creating strictly `1` DB row (`0` duplicates), ReportLab PDF (`331,088` bytes, valid `%PDF-`), Gemini Vision graceful fallback (`api_key_not_configured`), non-destructive separate translation `POST` + `DELETE` leaving original Hindi text verbatim, SQLite FTS5 search (`rust`).
- **Live Browser EN ↔ HI Round-Trip & Persistence (`0` Console Errors):** Tested across `/`, `/inspect`, `/history`, `/knowledge?asset=PUMP-A104`, and Language Packs modal with reloads; verified `.fg-lang-btn` strictly shows `"Packs"` in EN and `"पैक"` in HI across all 4 pages, and `View Translation / Hide Translation / Remove` preserves original Hindi notes.
- **Live Browser Offline OCR:** Tested both English (`sample_pump_prev.png` → `PUMP-A104`, `sample_motor_offline.png` → `MTR-C312`) and Hindi+English (`sample_hindi_nameplate.png` → `PUMP-A104` + Devanagari lines; minor matra inaccuracies typical of 8-bit `tessdata_fast` confirmed why OCR text stays editable).
- **True Server-Stopped Offline Mode & Reconnect Sync (`0` Console Errors):** Killed Flask completely → reloaded `/` & navigated `/inspect`, `/history`, `/knowledge` from SW cache → verified orange `Offline` badge → ran offline OCR (`MTR-C312`) → verified graceful offline Gemini & OpenCV notices → saved to IndexedDB (`2 → 3 Pending Sync`) → downloaded **`46,276`-byte offline `jsPDF` report** → restarted Flask → synced `3 → 0 Pending Sync` with automatic OpenCV enrichment (`Warm hue 0.47%, Edge density 2.38%`) → repeated sync confirmed `0` duplicates → downloaded **`145,869`-byte server Archival PDF** (HTTP `200`).
- **Responsive Viewports (`0` Console Errors):** Desktop (`1366×900`), Tablet (`768×1024`, overflow bug caught and fixed via `minmax(0, 1fr)`), Mobile (`390×844`).

### Known Limitations & Unverified Items
- **Physical Android Hardware Camera & Microphone over HTTPS:** Not yet tested on a physical Android phone (requires interactive hardware permission approval over `--https`).
- **Live Online Gemini Vision API Call:** Not yet tested with a real `GEMINI_API_KEY` (only blank-key and offline fallbacks verified).
- **ReportLab Devanagari Matra Shaping:** Server ReportLab embeds `Nirmala.ttc` Unicode glyphs without HarfBuzz shaping; offline browser `jsPDF` renders properly shaped Hindi via browser canvas.
- **Remaining 21 Indian Languages:** UI translations are planned (fallback EN); only `eng` and `hin` OCR packs have been tested on sample images.
- **Local IndicConformer ASR:** Optional ~629 MB ONNX add-on is not installed; offline `MediaRecorder` audio + manual observation entry is active.

---

## 10. How to Run

From `C:\FIELDGENIUS` in Windows PowerShell:

```powershell
# Optional: Activate virtual environment (or invoke .\.venv\Scripts\python.exe directly)
.\.venv\Scripts\Activate.ps1

# Optional: Idempotent database init / seed check
.\.venv\Scripts\python.exe -m database.seed

# 1) Run locally for Desktop / Browser testing
.\.venv\Scripts\python.exe app.py --host 127.0.0.1 --port 5000
# Open: http://127.0.0.1:5000

# 2) Run over Local HTTPS for Physical Android Smartphone Testing on Wi-Fi
# (HTTPS is required by Android Chrome for Camera, Microphone, and Service Worker)
.\.venv\Scripts\python.exe app.py --host 0.0.0.0 --port 5000 --https
# Open on Android phone: https://<YOUR_PC_LAN_IP>:5000
# Accept the local dev self-signed certificate prompt once.
```

*(Optional online AI enhancement: copy `.env.example` to `.env` and set `GEMINI_API_KEY=<key>` before launching. Leave blank for 100% offline/local operation.)*

---

## 11. Tomorrow's Tasks — Final Product Acceptance Testing

Execute end-to-end human acceptance testing across every workflow before considering any new features:

1. **New Component Registration:** Enter a brand-new custom Component ID (e.g., `COMP-X500`) in Step 01 and verify auto-registration in SQLite `assets` and appearance in Dashboard & Knowledge Memory selector.
2. **Camera Capture & Inspection:** Test live rear camera capture + file upload fallback + Step 03 OCR + Step 05 OpenCV baseline visual analysis.
3. **Technician Observation Recording:** Record offline audio via `MediaRecorder` (verify playback) + enter original-language text (English & Hindi) + test `View Translation / Hide Translation / Add / Remove`.
4. **PDF Report Generation:** Download and visually inspect both **PDF Report (Offline)** (`jsPDF`, verifying Hindi shaping) and **Archival PDF** (`ReportLab`, verifying images, OpenCV overlays, and demo/real labeling).
5. **Historical Inspection Retrieval:** Log a second inspection for the same component and verify Step 06 Historical Knowledge Match and `/knowledge` timeline ordering (`First → Previous → Current`).
6. **Previous/Current Image Comparison:** Test all 3 modes (**Side-by-Side**, **Interactive Drag Slider**, **OpenCV Visual Diff Overlay**).
7. **Offline Workflow Testing:** Disable network (or stop Flask) after load and verify full capture, OCR, audio recording, IndexedDB save, Knowledge Memory browsing, and offline PDF export.
8. **Reconnection & Duplicate-Safe Sync:** Restore connectivity, verify `Pending Sync → 0`, verify OpenCV indicators populate on synced offline records, and confirm repeated sync creates zero duplicates.
9. **Android Camera & Microphone Testing Over HTTPS:** Launch with `--host 0.0.0.0 --port 5000 --https`, open on a physical Android smartphone over Wi-Fi, verify rear camera capture, offline `MediaRecorder` audio recording, touch ergonomics, and bottom navigation.

---

## 12. Important Development Instructions

- **Preserve the existing working architecture** — work incrementally; do not rewrite working modules from scratch.
- **Avoid unnecessary redesigns** — keep the approved Warm Ivory / Graphite / Safety Orange *"Industrial Field Journal"* visual identity and cohesive `FIELDGENIUS` branding.
- **Do not remove existing features** — preserve all Flask routes, SQLite + FTS5 triggers, non-destructive migrations, IndexedDB stores, Service Worker caching, and sample/demo record badges.
- **Do not fabricate AI capabilities or accuracy** — keep OpenCV baseline indicators, optional Local ONNX model status, optional Gemini Vision observations, and Technician Final Decisions strictly separated and honestly labeled.
- **Always test changes before declaring them complete** — report actual passing and failing checks without inventing results.
- **Gate on Acceptance Testing:** Do not add new features until Section 11's final product acceptance testing is completed and signed off.
