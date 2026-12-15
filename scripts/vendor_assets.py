"""Download locally vendored offline browser assets for FIELDGENIUS.

Vendors:
  - Tesseract.js v5 (tesseract.min.js, worker.min.js, core WASM JS bundles)
  - Fast English (eng) and Hindi (hin) OCR traineddata.gz packs
  - jsPDF UMD bundle (for Day 3 100% offline client-side PDF generation)
"""

from __future__ import annotations

import urllib.request
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
TESS_DIR = BASE_DIR / "static" / "vendor" / "tesseract"
JSPDF_DIR = BASE_DIR / "static" / "vendor" / "jspdf"

ASSETS: list[tuple[Path, str]] = [
    (
        TESS_DIR / "tesseract.min.js",
        "https://cdn.jsdelivr.net/npm/tesseract.js@5.1.1/dist/tesseract.min.js",
    ),
    (
        TESS_DIR / "worker.min.js",
        "https://cdn.jsdelivr.net/npm/tesseract.js@5.1.1/dist/worker.min.js",
    ),
    (
        TESS_DIR / "tesseract-core-lstm.wasm.js",
        "https://cdn.jsdelivr.net/npm/tesseract.js-core@5.1.1/tesseract-core-lstm.wasm.js",
    ),
    (
        TESS_DIR / "tesseract-core-simd-lstm.wasm.js",
        "https://cdn.jsdelivr.net/npm/tesseract.js-core@5.1.1/tesseract-core-simd-lstm.wasm.js",
    ),
    (
        TESS_DIR / "tesseract-core-lstm.wasm",
        "https://cdn.jsdelivr.net/npm/tesseract.js-core@5.1.1/tesseract-core-lstm.wasm",
    ),
    (
        TESS_DIR / "tesseract-core-simd-lstm.wasm",
        "https://cdn.jsdelivr.net/npm/tesseract.js-core@5.1.1/tesseract-core-simd-lstm.wasm",
    ),
    (
        TESS_DIR / "eng.traineddata.gz",
        "https://tessdata.projectnaptha.com/4.0.0_fast/eng.traineddata.gz",
    ),
    (
        TESS_DIR / "hin.traineddata.gz",
        "https://tessdata.projectnaptha.com/4.0.0_fast/hin.traineddata.gz",
    ),
    (
        JSPDF_DIR / "jspdf.umd.min.js",
        "https://cdn.jsdelivr.net/npm/jspdf@2.5.2/dist/jspdf.umd.min.js",
    ),
]


def download_all() -> None:
    TESS_DIR.mkdir(parents=True, exist_ok=True)
    JSPDF_DIR.mkdir(parents=True, exist_ok=True)

    for dest, url in ASSETS:
        if dest.exists() and dest.stat().st_size > 1000:
            print(f"[SKIP] {dest.relative_to(BASE_DIR)} ({dest.stat().st_size:,} bytes)")
            continue
        print(f"[GET ] {dest.relative_to(BASE_DIR)} <- {url}")
        req = urllib.request.Request(url, headers={"User-Agent": "FIELDGENIUS-AssetVendor/1.0"})
        with urllib.request.urlopen(req, timeout=60) as resp:
            data = resp.read()
        dest.write_bytes(data)
        print(f"[OK  ] {dest.relative_to(BASE_DIR)} ({len(data):,} bytes)")


if __name__ == "__main__":
    download_all()
    print("All offline vendor assets ready.")
