/**
 * FIELDGENIUS 100% Offline Client-Side PDF Report Generator (jsPDF)
 * Runs completely on-device with zero internet or server dependency using the
 * locally vendored /static/vendor/jspdf/jspdf.umd.min.js bundle.
 *
 * Multilingual Indic Unicode Strategy:
 *  - Any text containing non-Latin scripts (Hindi Devanagari, Tamil, Bengali, etc.)
 *    is rendered through the browser's native HarfBuzz text shaping engine onto a
 *    high-DPI canvas plate and embedded cleanly into the PDF, ensuring accurate
 *    matra and conjunct rendering offline.
 */

window.FG_PDF_LOCAL = (function () {
  const PAGE_W = 210; // A4 mm
  const PAGE_H = 297;
  const MARGIN = 14;
  const CONTENT_W = PAGE_W - MARGIN * 2;

  function hasNonLatin(text) {
    return /[^\u0000-\u00FF]/.test(String(text || ""));
  }

  function blobToDataUrl(blob) {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(reader.result);
      reader.onerror = () => reject(reader.error);
      reader.readAsDataURL(blob);
    });
  }

  async function resolveImageDataUrl(record, urlField = "image_url", blobField = "image_blob") {
    if (!record) return null;
    if (record[blobField] instanceof Blob) {
      try {
        return await blobToDataUrl(record[blobField]);
      } catch (_e) {
        return null;
      }
    }
    const url = record[urlField];
    if (!url) return null;
    try {
      const resp = await fetch(url);
      if (!resp.ok) return null;
      const blob = await resp.blob();
      return await blobToDataUrl(blob);
    } catch (_e) {
      return null;
    }
  }

  function renderUnicodeBlockToCanvasDataUrl(text, maxWidthMm, fontSizePt = 10, bold = false) {
    const pxPerMm = 6; // Crisp high-DPI rendering
    const canvasW = Math.round(maxWidthMm * pxPerMm);
    const fontPx = Math.round(fontSizePt * 2.1);
    const lineH = Math.round(fontPx * 1.48);

    const measureCanvas = document.createElement("canvas");
    const mctx = measureCanvas.getContext("2d");
    const fontSpec = `${bold ? "700" : "400"} ${fontPx}px "Nirmala UI", "Noto Sans Devanagari", "Segoe UI", sans-serif`;
    mctx.font = fontSpec;

    const paragraphs = String(text || "").split(/\r?\n/);
    const lines = [];
    paragraphs.forEach((para) => {
      const words = para.split(/\s+/);
      let current = "";
      words.forEach((word) => {
        const test = current ? `${current} ${word}` : word;
        if (mctx.measureText(test).width > canvasW - 16 && current) {
          lines.push(current);
          current = word;
        } else {
          current = test;
        }
      });
      if (current) lines.push(current);
    });

    if (!lines.length) lines.push("");

    const canvasH = lines.length * lineH + 14;
    const canvas = document.createElement("canvas");
    canvas.width = canvasW;
    canvas.height = canvasH;
    const ctx = canvas.getContext("2d");
    ctx.fillStyle = "#FFFFFF";
    ctx.fillRect(0, 0, canvasW, canvasH);
    ctx.font = fontSpec;
    ctx.fillStyle = "#252824";
    ctx.textBaseline = "top";

    lines.forEach((line, idx) => {
      ctx.fillText(line, 4, 6 + idx * lineH);
    });

    return {
      dataUrl: canvas.toDataURL("image/png"),
      heightMm: canvasH / pxPerMm,
    };
  }

  async function generateAndDownload(record, previousRecord = null) {
    const jspdfNs = window.jspdf;
    if (!jspdfNs || typeof jspdfNs.jsPDF !== "function") {
      throw new Error("Offline PDF engine (jsPDF) is not loaded.");
    }

    const doc = new jspdfNs.jsPDF({ orientation: "portrait", unit: "mm", format: "a4" });
    let y = 14;

    function ensureSpace(neededMm) {
      if (y + neededMm > PAGE_H - 16) {
        doc.addPage();
        y = 16;
      }
    }

    function addSectionHeading(title) {
      ensureSpace(12);
      y += 3;
      doc.setFont("helvetica", "bold");
      doc.setFontSize(11);
      doc.setTextColor(37, 40, 36);
      doc.text(title, MARGIN, y);
      y += 2;
      doc.setDrawColor(37, 40, 36);
      doc.setLineWidth(0.5);
      doc.line(MARGIN, y, PAGE_W - MARGIN, y);
      y += 5;
    }

    function addTextBlock(label, value) {
      const cleanVal = String(value || "").trim() || "—";
      if (label) {
        ensureSpace(7);
        doc.setFont("helvetica", "bold");
        doc.setFontSize(9.2);
        doc.setTextColor(119, 125, 98);
        doc.text(label, MARGIN, y);
        y += 4.5;
      }

      if (hasNonLatin(cleanVal)) {
        const plate = renderUnicodeBlockToCanvasDataUrl(cleanVal, CONTENT_W, 9.5, false);
        ensureSpace(plate.heightMm + 3);
        doc.addImage(plate.dataUrl, "PNG", MARGIN, y, CONTENT_W, plate.heightMm);
        y += plate.heightMm + 2.5;
      } else {
        doc.setFont("helvetica", "normal");
        doc.setFontSize(9.5);
        doc.setTextColor(37, 40, 36);
        const wrapped = doc.splitTextToSize(cleanVal, CONTENT_W);
        ensureSpace(wrapped.length * 4.6 + 2);
        doc.text(wrapped, MARGIN, y);
        y += wrapped.length * 4.6 + 2.5;
      }
    }

    // 1. FIELDGENIUS Brand Header
    doc.setFillColor(37, 40, 36); // Graphite
    doc.rect(MARGIN, y, CONTENT_W, 13, "F");
    doc.setFillColor(232, 117, 50); // Safety Orange accent line
    doc.rect(MARGIN, y + 12, CONTENT_W, 1.4, "F");
    doc.setFont("helvetica", "bold");
    doc.setFontSize(12);
    doc.setTextColor(243, 241, 233);
    doc.text("FIELDGENIUS  |  INDUSTRIAL INSPECTION INTELLIGENCE", MARGIN + 4, y + 8);
    doc.setFont("helvetica", "normal");
    doc.setFontSize(8);
    doc.text(
      `ID: ${(record.client_uuid || "").slice(0, 10).toUpperCase()}`,
      PAGE_W - MARGIN - 4,
      y + 8,
      { align: "right" }
    );
    y += 18;

    // Demo / Sample banner if applicable
    if (record.is_sample) {
      doc.setFillColor(250, 240, 238);
      doc.setDrawColor(179, 58, 43);
      doc.rect(MARGIN, y, CONTENT_W, 9, "FD");
      doc.setFont("helvetica", "bold");
      doc.setFontSize(8.2);
      doc.setTextColor(179, 58, 43);
      doc.text(
        "DEMO / SAMPLE RECORD — Created for demonstration & testing (not actual plant data).",
        MARGIN + 3,
        y + 5.8
      );
      y += 12;
    }

    // Title & Metadata
    const assetTag = record.asset_tag || "COMPONENT";
    doc.setFont("helvetica", "bold");
    doc.setFontSize(15);
    doc.setTextColor(37, 40, 36);
    doc.text(`Inspection Report — ${assetTag}`, MARGIN, y);
    y += 6;

    doc.setFont("helvetica", "normal");
    doc.setFontSize(8.5);
    doc.setTextColor(119, 125, 98);
    const dtText = record.captured_at ? new Date(record.captured_at).toLocaleString() : "";
    const modeNote = navigator.onLine ? "Generated On-Device" : "Generated Offline (Airplane Mode)";
    doc.text(
      `Date: ${dtText}  |  Sync: ${(record.sync_status || "pending_sync").toUpperCase()}  |  ${modeNote}`,
      MARGIN,
      y
    );
    y += 6;

    // Metadata box
    doc.setFillColor(243, 241, 233);
    doc.setDrawColor(220, 221, 213);
    doc.rect(MARGIN, y, CONTENT_W, 14, "FD");
    doc.setFont("helvetica", "bold");
    doc.setFontSize(8.8);
    doc.setTextColor(37, 40, 36);
    doc.text(`Component ID: ${assetTag}`, MARGIN + 3, y + 5.5);
    doc.text(`Technician: ${record.inspector_name || "Field Technician"}`, MARGIN + 92, y + 5.5);
    doc.text(
      `Decision: ${(record.inspector_assessment || "monitor").replace(/_/g, " ").toUpperCase()}`,
      MARGIN + 3,
      y + 11
    );
    doc.text(
      `Original Obs. Language: ${(record.observation_language || "en").toUpperCase()}`,
      MARGIN + 92,
      y + 11
    );
    y += 18;

    // 2. Captured Images (Current + Previous Comparison if available)
    const currImg = await resolveImageDataUrl(record, "image_url", "image_blob");
    const prevImg = previousRecord
      ? await resolveImageDataUrl(previousRecord, "image_url", "image_blob")
      : null;

    if (currImg || prevImg) {
      addSectionHeading(
        prevImg ? "01. Previous vs. Current Component Photographs" : "01. Captured Component Photograph"
      );
      ensureSpace(64);
      if (prevImg && currImg) {
        const boxW = (CONTENT_W - 6) / 2;
        const boxH = 54;
        doc.setFont("helvetica", "bold");
        doc.setFontSize(8);
        doc.setTextColor(119, 125, 98);
        doc.text("PREVIOUS INSPECTION", MARGIN, y);
        doc.setTextColor(232, 117, 50);
        doc.text("CURRENT INSPECTION", MARGIN + boxW + 6, y);
        y += 3;
        doc.addImage(prevImg, "JPEG", MARGIN, y, boxW, boxH);
        doc.addImage(currImg, "JPEG", MARGIN + boxW + 6, y, boxW, boxH);
        y += boxH + 5;
      } else if (currImg) {
        doc.addImage(currImg, "JPEG", MARGIN, y, 88, 62);
        y += 66;
      }
    }

    // 3. OCR & Original Technician Observations
    addSectionHeading("02. Nameplate OCR & Technician Observations");
    addTextBlock(
      `OCR Extraction (${record.ocr_language || "eng"}):`,
      record.ocr_text || "No OCR text recorded."
    );
    addTextBlock(
      `Original Technician Observation (Language: ${(record.observation_language || "en").toUpperCase()} — Preserved Verbatim):`,
      record.manual_notes || record.voice_transcript || "No written observation recorded."
    );

    const hasAudio = Boolean(record.audio_blob || record.audio_url || record.observation_provenance?.audio_recorded);
    addTextBlock("Audio Recording Status:", hasAudio ? "Offline audio note recorded and preserved." : "No audio recorded.");

    const translations = record.translated_notes && typeof record.translated_notes === "object"
      ? Object.entries(record.translated_notes)
      : [];
    if (translations.length > 0) {
      translations.forEach(([lang, val]) => {
        const txt = typeof val === "string" ? val : val?.text || "";
        addTextBlock(`Optional Separate Translation (${lang.toUpperCase()} — Original Preserved):`, txt);
      });
    }

    // 4. Strictly Separated 3-Tier Visual Analysis
    addSectionHeading("03. Visual Analysis (Separated Provenance)");

    const cv = record.local_cv_indicators;
    if (cv && cv.indicators) {
      const q = cv.quality || {};
      const ind = cv.indicators;
      const comp = cv.comparison_vs_previous;
      let cvSummary =
        `Focus: ${q.focus_status || "ok"} (${q.sharpness_score ?? ""}) | ` +
        `Exposure: ${q.exposure_status || "ok"} (${q.brightness_mean ?? ""}) | ` +
        `Warm-Hue Coverage: ${ind.warm_hue_coverage_pct}% (${ind.warm_hue_region_count} region(s)) | ` +
        `Dark Contrast: ${ind.dark_contrast_coverage_pct}% | Edge Density: ${ind.edge_density_pct}%. ` +
        `Disclaimer: OpenCV baseline indicators require human verification (NOT trained ML defect detection).`;
      if (comp) {
        cvSummary += ` Visual Diff vs Previous: ${comp.changed_area_pct}% (${comp.alignment_method}).`;
      }
      addTextBlock("Tier 1 — OpenCV Baseline Visual Indicators:", cvSummary);
    } else {
      addTextBlock(
        "Tier 1 — OpenCV Baseline Visual Indicators:",
        "Pending local server analysis (captured offline)."
      );
    }

    addTextBlock(
      "Tier 2 — Local Trained ONNX Model:",
      record.local_model_predictions?.note ||
        "No trained local ONNX defect model installed in models/. No confidence scores fabricated."
    );

    const gem = record.gemini_observations;
    if (gem && gem.summary) {
      const pts = Array.isArray(gem.inspection_points) ? " " + gem.inspection_points.join(" • ") : "";
      addTextBlock(
        `Tier 3 — Gemini Vision Observations (Optional Online — ${gem.model || "Gemini"}):`,
        `${gem.summary}${pts}`
      );
    } else {
      addTextBlock(
        "Tier 3 — Gemini Vision Observations (Optional Online):",
        "Not run (offline or API key not configured; optional enhancement)."
      );
    }

    // 5. Technician Decision & Corrective Action
    addSectionHeading("04. Technician Decision & Corrective Action");
    addTextBlock(
      "Final Assessment:",
      (record.inspector_assessment || "monitor").replace(/_/g, " ").toUpperCase()
    );
    addTextBlock(
      "Corrective Action / Next Step:",
      record.corrective_action || "No corrective action recorded."
    );

    const dateStamp = (record.captured_at || new Date().toISOString()).slice(0, 10);
    const filename = `FIELDGENIUS_${assetTag.replace(/[^A-Za-z0-9_-]/g, "_")}_${dateStamp}_offline.pdf`;
    doc.save(filename);
    return filename;
  }

  return {
    generateAndDownload,
  };
})();
