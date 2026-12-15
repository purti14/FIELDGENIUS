# FIELDGENIUS — Industrial Inspection Intelligence

**Offline-first, multilingual, AI-assisted mobile industrial inspection & Industrial Knowledge Memory platform** designed for small and medium manufacturing industries.

> *"Every component has a history. Now, so does every inspection."*

---

## Core Capabilities

- **Offline-First Hybrid Architecture:** After initial load and Service Worker (`fieldgenius-shell-v9`) precaching, FIELDGENIUS continues working with zero internet or server connectivity — supporting navigation across all 4 pages, camera capture, offline `MediaRecorder` audio recording, cached English/Hindi OCR (`Tesseract.js`), local IndexedDB storage, historical retrieval, side-by-side image comparison, and on-device PDF report generation (`jsPDF`).
- **Industrial Knowledge Memory:** Connects every photograph, nameplate OCR reading, original-language observation, audio recording, OpenCV visual indicator, previous-vs-current comparison, technician decision, and corrective action to each component's chronological timeline (backed by **SQLite + FTS5** and mirrored in **IndexedDB**).
- **Previous-vs-Current Image Comparison:** Interactive **Side-by-Side**, **Drag Slider**, and **OpenCV Visual Difference Overlay** (`ORB homography` alignment + CLAHE illumination normalization) framed transparently as human-review indicators.
- **Honest 3-Tier Visual Analysis Separation:**
  1. **OpenCV Baseline Visual Indicators** (local, offline — focus, exposure, warm-hue region coverage %, dark contrast %, edge density %, annotated overlay; explicitly labeled *NOT confirmed ML defect detection*).
  2. **Optional Local Trained ONNX Model** (`models/*.onnx` hook — reports `Not installed` when absent; zero fabricated confidence scores).
  3. **Optional Online Gemini Vision Observations** (`google-genai` via environment `GEMINI_API_KEY` — strictly optional, never required for core offline workflow).
- **Multilingual Indian Language Architecture (22 Scheduled Languages + English):**
  - Complete **English (`en`)** and **Hindi (`hi`)** interface switching (`309` 1:1 matched dictionary keys) with immutable English DOM fallbacks and persistence across refreshes.
  - All 22 scheduled Indian languages + English registered in the **Language Packs** manager with transparent capability badges (`Implemented`, `Cached Offline`, `Downloadable`, `Planned`, `Optional Add-on`) and on-demand offline `tessdata_fast` OCR pack downloads when online.
  - **Immutable Original Observations:** Original technician notes and audio recordings are never overwritten when switching UI languages; optional separate translations support `View Translation / Hide Translation / Add / Remove`.
- **Dual PDF Reports (Offline + Archival Server):**
  - **Offline Browser PDF (`jsPDF`):** Works in airplane mode; renders Hindi/Indic scripts via native browser HarfBuzz canvas shaping.
  - **Server Archival PDF (`ReportLab`):** Embeds raw photos, OpenCV annotated overlays, previous-vs-current diff overlays, and separated analysis sections.
- **Duplicate-Safe Synchronization:** Queued offline IndexedDB records sync idempotently by `client_uuid` to `POST /api/sync/inspection` with automatic retry on reconnect and manual `Sync Now` trigger — preserving pending records until explicit server confirmation.

---

## Quick Start (Windows PowerShell)

### 1. Environment Setup
```powershell
cd c:\FIELDGENIUS
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### 2. Download Offline Browser Assets (Already Vendored)
If re-provisioning from a fresh clone:
```powershell
.\.venv\Scripts\python.exe scripts/vendor_assets.py
```

### 3. Initialize & Seed Database (Idempotent)
```powershell
.\.venv\Scripts\python.exe -m database.seed
```

### 4. Optional: Configure Gemini Vision (Online Enhancement Only)
Copy `.env.example` to `.env` and set `GEMINI_API_KEY`:
```env
GEMINI_API_KEY=your_key_here
GEMINI_MODEL=gemini-2.5-flash
```
Leave `GEMINI_API_KEY` blank to run 100% locally/offline with zero external API calls. Never hardcode API keys.

### 5. Run FIELDGENIUS

**Desktop / Local Testing:**
```powershell
.\.venv\Scripts\python.exe app.py --host 127.0.0.1 --port 5000
# Open: http://127.0.0.1:5000
```

**Android Smartphone Testing Over Local Wi-Fi (HTTPS Required for Camera, Mic & Service Worker):**
```powershell
.\.venv\Scripts\python.exe app.py --host 0.0.0.0 --port 5000 --https
# Open on phone: https://<your-pc-lan-ip>:5000
# Accept the local development self-signed certificate warning once.
```

---

## Live Demonstration Script (For Judges)

1. **Dashboard (`/`):** Highlight the editorial *"Industrial Field Journal"* identity, registered plant assets, clearly badged `Demo / Sample` records, instant **English ↔ Hindi** switching, and **`View Translation / Hide Translation`** preserving original Hindi observations verbatim.
2. **7-Step Inspection Workstation (`/inspect`):**
   - Capture a component photo (or use file fallback) and run **Offline OCR** (`eng`, `hin`, or `eng+hin`) to auto-extract a Component ID.
   - Record an **Offline Audio Note** via `MediaRecorder` and type/edit an observation in English or Hindi.
   - Run **OpenCV Visual Analysis** (Step 05) to show measurable focus, lighting, warm-hue, and edge indicators strictly separated from Local ONNX (not installed) and Optional Gemini Vision.
   - Review **Historical Knowledge Match** (Step 06) and save the inspection (Step 07).
3. **Industrial Knowledge Memory (`/knowledge`):** Switch between **Side-by-Side**, **Interactive Drag Slider**, and **OpenCV Visual Diff Overlay**, and scroll through the vertical chronological timeline & FTS5 engineering playbooks.
4. **Offline Mode Proof:** Stop Flask (or toggle Offline in DevTools), reload `/`, navigate to `/inspect`, run offline OCR, save an inspection to IndexedDB (`Pending Sync` increments), and click **`PDF Report (Offline)`** to download a complete PDF with zero server connection.
5. **Reconnect & Duplicate-Safe Sync:** Restart Flask, click **`Pending Sync`** in the top bar — watch pending records flush to `0 Pending Sync`, gain OpenCV overlays automatically, and remain duplicate-free on repeated sync clicks.

---

## Known Limitations & Roadmap Beyond MVP

- **UI Translations for Remaining 21 Scheduled Indian Languages:** Registered in `static/i18n/languages.json` with honest `Planned (Fallback: EN)` status; complete UI localization is currently implemented and tested for **English (`en`)** and **Hindi (`hi`)**.
- **Optional Local IndicConformer ASR (~629 MB ONNX):** Architected via `services/asr_engine.py` and `/api/asr/transcribe` as an optional local-server add-on; offline `MediaRecorder` audio recording + manual editing works immediately for all 22 languages + English without requiring the large model download.
- **Fast 8-Bit Hindi OCR (`hin.traineddata.gz`):** Tested on Devanagari/English labels; complex Hindi conjuncts/matras may have occasional minor typos, so Step 03 keeps extracted OCR text fully editable.
- **No Certified ML Defect Classifier Included:** `models/` ships empty by default; OpenCV metrics are strictly visual indicators requiring technician verification.
- **Physical Android Hardware Permissions:** Smartphone live rear camera and microphone streams require HTTPS (`--https`) and interactive user permission approval on the physical device.
