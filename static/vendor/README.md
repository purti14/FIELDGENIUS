# Local Offline Vendor Assets

This directory holds locally cached browser libraries precached by `static/sw.js` so FIELDGENIUS operates with zero CDN dependencies when offline:

- `tesseract/`: Locally hosted Tesseract.js, worker, WASM core, and `eng.traineddata.gz`
- `jspdf/`: Locally hosted `jspdf.umd.min.js` for 100% offline PDF report generation
