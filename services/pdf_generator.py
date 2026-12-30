"""Server-side archival PDF inspection report generator using ReportLab.

Matches FIELDGENIUS's Warm Ivory / Graphite / Safety Orange visual identity,
supports English + Hindi Unicode rendering via local system/bundled TTF fonts
(e.g. Nirmala.ttc on Windows or NotoSansDevanagari in static/fonts/), and strictly
separates OpenCV baseline indicators, local ONNX model status, optional Gemini
Vision observations, and technician final decisions.
"""

from __future__ import annotations

from io import BytesIO
from pathlib import Path
from typing import Any

from PIL import Image as PILImage
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    HRFlowable,
    Image as RLImage,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from config import Config
from services.media_storage import read_bytes as read_media_bytes

# FIELDGENIUS editorial palette
HEX_GRAPHITE = colors.HexColor("#252824")
HEX_ORANGE = colors.HexColor("#E87532")
HEX_OLIVE = colors.HexColor("#777D62")
HEX_IVORY = colors.HexColor("#F3F1E9")
HEX_GREY = colors.HexColor("#DCDDD5")
HEX_WHITE = colors.HexColor("#FFFFFF")
HEX_DANGER = colors.HexColor("#B33A2B")

_UNICODE_FONT_NAME: str | None = None
_FONT_INIT_DONE = False


def _register_unicode_font() -> str:
    """Register a local Unicode font supporting English + Devanagari/Indic scripts."""
    global _UNICODE_FONT_NAME, _FONT_INIT_DONE
    if _FONT_INIT_DONE:
        return _UNICODE_FONT_NAME or "Helvetica"
    _FONT_INIT_DONE = True

    candidates: list[tuple[Path, int]] = [
        (Config.BASE_DIR / "static" / "fonts" / "NotoSansDevanagari-Regular.ttf", 0),
        (Path(r"C:\Windows\Fonts\Nirmala.ttc"), 0),
        (Path(r"C:\Windows\Fonts\mangal.ttf"), 0),
        (Path("/usr/share/fonts/truetype/noto/NotoSansDevanagari-Regular.ttf"), 0),
    ]

    for font_path, subfont_idx in candidates:
        if font_path.exists():
            try:
                if font_path.suffix.lower() == ".ttc":
                    pdfmetrics.registerFont(
                        TTFont("FGUnicode", str(font_path), subfontIndex=subfont_idx)
                    )
                else:
                    pdfmetrics.registerFont(TTFont("FGUnicode", str(font_path)))
                _UNICODE_FONT_NAME = "FGUnicode"
                return "FGUnicode"
            except Exception:
                continue

    _UNICODE_FONT_NAME = "Helvetica"
    return "Helvetica"


def _xml_escape(text: Any) -> str:
    s = "" if text is None else str(text)
    return (
        s.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace("\n", "<br/>")
    )


def _scaled_image_from_bytes(
    raw_bytes: bytes | None, max_w_mm: float, max_h_mm: float
) -> RLImage | None:
    if not raw_bytes:
        return None
    try:
        with PILImage.open(BytesIO(raw_bytes)) as im:
            iw, ih = im.size
            fmt = (im.format or "").upper()
            if fmt not in ("JPEG", "PNG") or im.mode not in ("RGB", "L"):
                rgb = im.convert("RGB")
                out = BytesIO()
                rgb.save(out, format="JPEG", quality=88)
                img_stream = BytesIO(out.getvalue())
            else:
                img_stream = BytesIO(raw_bytes)
        if iw <= 0 or ih <= 0:
            return None
        max_w = max_w_mm * mm
        max_h = max_h_mm * mm
        scale = min(max_w / iw, max_h / ih)
        return RLImage(img_stream, width=iw * scale, height=ih * scale)
    except Exception:
        return None


def build_inspection_pdf(
    inspection: dict[str, Any],
    asset: dict[str, Any] | None = None,
    previous_inspection: dict[str, Any] | None = None,
) -> bytes:
    """Generate a structured industrial inspection PDF and return raw PDF bytes."""
    font_name = _register_unicode_font()
    styles = getSampleStyleSheet()

    style_title = ParagraphStyle(
        "FGTitle",
        parent=styles["Heading1"],
        fontName=font_name,
        fontSize=17,
        leading=21,
        textColor=HEX_GRAPHITE,
        spaceAfter=2,
    )
    style_sub = ParagraphStyle(
        "FGSub",
        parent=styles["Normal"],
        fontName=font_name,
        fontSize=8.5,
        leading=12,
        textColor=HEX_OLIVE,
        spaceAfter=8,
    )
    style_section = ParagraphStyle(
        "FGSection",
        parent=styles["Heading2"],
        fontName=font_name,
        fontSize=11.5,
        leading=15,
        textColor=HEX_GRAPHITE,
        spaceBefore=12,
        spaceAfter=4,
    )
    style_body = ParagraphStyle(
        "FGBody",
        parent=styles["Normal"],
        fontName=font_name,
        fontSize=9.2,
        leading=13.5,
        textColor=HEX_GRAPHITE,
        spaceAfter=4,
    )
    style_meta = ParagraphStyle(
        "FGMeta",
        parent=styles["Normal"],
        fontName=font_name,
        fontSize=8.2,
        leading=11.5,
        textColor=HEX_OLIVE,
        spaceAfter=4,
    )
    style_banner = ParagraphStyle(
        "FGBanner",
        parent=styles["Normal"],
        fontName=font_name,
        fontSize=8.5,
        leading=11,
        textColor=HEX_DANGER,
    )

    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=16 * mm,
        rightMargin=16 * mm,
        topMargin=14 * mm,
        bottomMargin=14 * mm,
        title=f"FIELDGENIUS Inspection Report - {inspection.get('asset_tag', 'Component')}",
        author="FIELDGENIUS Industrial Inspection Intelligence",
    )

    story: list[Any] = []

    # 1. Brand Header Bar
    header_table = Table(
        [
            [
                Paragraph(
                    f"<b>FIELDGENIUS</b> &nbsp;|&nbsp; Industrial Inspection Intelligence",
                    ParagraphStyle(
                        "FGBrandHdr",
                        fontName=font_name,
                        fontSize=11,
                        textColor=HEX_IVORY,
                    ),
                ),
                Paragraph(
                    f"REPORT ID: {_xml_escape((inspection.get('client_uuid') or '')[:12].upper())}",
                    ParagraphStyle(
                        "FGBrandRight",
                        fontName=font_name,
                        fontSize=8.5,
                        alignment=2,
                        textColor=HEX_IVORY,
                    ),
                ),
            ]
        ],
        colWidths=[118 * mm, 60 * mm],
    )
    header_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), HEX_GRAPHITE),
                ("LINEBELOW", (0, 0), (-1, -1), 3, HEX_ORANGE),
                ("TOPPADDING", (0, 0), (-1, -1), 8),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
                ("LEFTPADDING", (0, 0), (-1, -1), 10),
                ("RIGHTPADDING", (0, 0), (-1, -1), 10),
            ]
        )
    )
    story.append(header_table)
    story.append(Spacer(1, 5 * mm))

    if inspection.get("is_sample"):
        demo_box = Table(
            [
                [
                    Paragraph(
                        "<b>DEMO / SAMPLE RECORD:</b> Created for demonstration and testing purposes — not actual plant inspection data.",
                        style_banner,
                    )
                ]
            ],
            colWidths=[178 * mm],
        )
        demo_box.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#FAF0EE")),
                    ("LINEBEFORE", (0, 0), (0, -1), 3, HEX_DANGER),
                    ("BOX", (0, 0), (-1, -1), 0.5, HEX_GREY),
                    ("TOPPADDING", (0, 0), (-1, -1), 6),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                    ("LEFTPADDING", (0, 0), (-1, -1), 8),
                ]
            )
        )
        story.append(demo_box)
        story.append(Spacer(1, 4 * mm))

    asset_tag = inspection.get("asset_tag") or "UNIDENTIFIED"
    story.append(Paragraph(f"Component Inspection Report — {_xml_escape(asset_tag)}", style_title))
    story.append(
        Paragraph(
            f"Captured: {_xml_escape(inspection.get('captured_at', ''))} &nbsp;&middot;&nbsp; "
            f"Sync Status: {_xml_escape((inspection.get('sync_status') or 'synced').upper())} &nbsp;&middot;&nbsp; "
            f"Original Language: {_xml_escape((inspection.get('observation_language') or 'en').upper())}",
            style_sub,
        )
    )

    # 2. Component & Inspection Metadata Grid
    meta_rows = [
        [
            Paragraph("<b>Component ID</b>", style_body),
            Paragraph(_xml_escape(asset_tag), style_body),
            Paragraph("<b>Technician</b>", style_body),
            Paragraph(_xml_escape(inspection.get("inspector_name", "Field Technician")), style_body),
        ],
        [
            Paragraph("<b>Equipment Name</b>", style_body),
            Paragraph(_xml_escape((asset or {}).get("name") or "Field Component"), style_body),
            Paragraph("<b>Category</b>", style_body),
            Paragraph(_xml_escape((asset or {}).get("category") or "Industrial Unit"), style_body),
        ],
        [
            Paragraph("<b>Plant Location</b>", style_body),
            Paragraph(_xml_escape((asset or {}).get("location") or "Plant Floor"), style_body),
            Paragraph("<b>Technician Decision</b>", style_body),
            Paragraph(
                f"<b>{_xml_escape((inspection.get('inspector_assessment') or 'monitor').replace('_', ' ').upper())}</b>",
                style_body,
            ),
        ],
    ]
    meta_table = Table(meta_rows, colWidths=[34 * mm, 55 * mm, 36 * mm, 53 * mm])
    meta_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), HEX_IVORY),
                ("GRID", (0, 0), (-1, -1), 0.5, HEX_GREY),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ]
        )
    )
    story.append(meta_table)

    # 3. Captured Photograph & OpenCV Annotated Overlay
    raw_img_bytes = read_media_bytes(inspection.get("image_url"))
    ann_img_bytes = read_media_bytes(inspection.get("annotated_image_url"))
    if raw_img_bytes or ann_img_bytes:
        story.append(Paragraph("01. Captured Imagery & Baseline Visual Overlay", style_section))
        story.append(HRFlowable(width="100%", thickness=1, color=HEX_GRAPHITE, spaceAfter=6))

        cells = []
        captions = []
        if raw_img_bytes:
            img_obj = _scaled_image_from_bytes(raw_img_bytes, 84, 62)
            if img_obj:
                cells.append(img_obj)
                captions.append(Paragraph("<b>Captured Component Photograph</b>", style_meta))
        if ann_img_bytes:
            ann_obj = _scaled_image_from_bytes(ann_img_bytes, 84, 62)
            if ann_obj:
                cells.append(ann_obj)
                captions.append(Paragraph("<b>OpenCV Baseline Indicators (Human Review)</b>", style_meta))

        if cells:
            col_w = [89 * mm] * len(cells)
            img_table = Table([captions, cells], colWidths=col_w)
            img_table.setStyle(
                TableStyle(
                    [
                        ("BOX", (0, 0), (-1, -1), 0.5, HEX_GREY),
                        ("INNERGRID", (0, 0), (-1, -1), 0.5, HEX_GREY),
                        ("BACKGROUND", (0, 0), (-1, 0), HEX_IVORY),
                        ("ALIGN", (0, 1), (-1, 1), "CENTER"),
                        ("TOPPADDING", (0, 0), (-1, -1), 5),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                    ]
                )
            )
            story.append(img_table)

    # 4. OCR & Technician Observations (Original Language Preserved)
    story.append(Paragraph("02. Nameplate OCR & Technician Observations", style_section))
    story.append(HRFlowable(width="100%", thickness=1, color=HEX_GRAPHITE, spaceAfter=6))

    ocr_text = (inspection.get("ocr_text") or "").strip()
    story.append(
        Paragraph(
            f"<b>OCR Output ({_xml_escape(inspection.get('ocr_language') or 'eng')}):</b> "
            f"{_xml_escape(ocr_text) if ocr_text else 'No OCR text recorded.'}",
            style_body,
        )
    )

    orig_lang = (inspection.get("observation_language") or "en").upper()
    orig_obs = (
        inspection.get("manual_notes") or inspection.get("voice_transcript") or ""
    ).strip()
    prov = inspection.get("observation_provenance") or {}
    audio_note = "Audio recording archived" if prov.get("audio_recorded") else "No audio attached"
    story.append(
        Paragraph(
            f"<b>Original Technician Observation (Language: {_xml_escape(orig_lang)} — Preserved Verbatim):</b><br/>"
            f"{_xml_escape(orig_obs) if orig_obs else 'No written observation recorded.'}",
            style_body,
        )
    )
    story.append(Paragraph(f"Audio Provenance: {_xml_escape(audio_note)}", style_meta))

    translated_notes = inspection.get("translated_notes") or {}
    if isinstance(translated_notes, dict) and translated_notes:
        story.append(
            Paragraph("<b>Optional Separate Translations (Original Unmodified):</b>", style_body)
        )
        for t_lang, t_val in translated_notes.items():
            t_txt = t_val if isinstance(t_val, str) else (t_val or {}).get("text", "")
            story.append(
                Paragraph(
                    f"&bull; <b>{_xml_escape(t_lang.upper())}:</b> {_xml_escape(t_txt)}",
                    style_body,
                )
            )

    # 5. Strictly Separated 3-Tier Visual Analysis
    story.append(Paragraph("03. Visual Analysis (Strictly Separated Provenance)", style_section))
    story.append(HRFlowable(width="100%", thickness=1, color=HEX_GRAPHITE, spaceAfter=6))

    cv = inspection.get("local_cv_indicators")
    if isinstance(cv, dict) and cv.get("indicators"):
        q = cv.get("quality") or {}
        ind = cv.get("indicators") or {}
        story.append(
            Paragraph(
                f"<b>Tier 1 — OpenCV Baseline Visual Indicators (NOT Confirmed Defect ML):</b><br/>"
                f"Focus: {_xml_escape(q.get('focus_status', 'ok'))} ({_xml_escape(q.get('sharpness_score', ''))}) &nbsp;|&nbsp; "
                f"Exposure: {_xml_escape(q.get('exposure_status', 'ok'))} ({_xml_escape(q.get('brightness_mean', ''))}) &nbsp;|&nbsp; "
                f"Warm-Hue Coverage: {_xml_escape(ind.get('warm_hue_coverage_pct', 0))}% ({_xml_escape(ind.get('warm_hue_region_count', 0))} region(s)) &nbsp;|&nbsp; "
                f"Dark Contrast: {_xml_escape(ind.get('dark_contrast_coverage_pct', 0))}% &nbsp;|&nbsp; "
                f"Edge Density: {_xml_escape(ind.get('edge_density_pct', 0))}%",
                style_body,
            )
        )
        story.append(Paragraph(_xml_escape(cv.get("disclaimer", "")), style_meta))
    else:
        story.append(
            Paragraph(
                "<b>Tier 1 — OpenCV Baseline Visual Indicators:</b> Not yet computed for this record.",
                style_body,
            )
        )

    local_model = inspection.get("local_model_predictions") or {}
    story.append(
        Paragraph(
            f"<b>Tier 2 — Local Trained ONNX Model:</b> "
            f"{_xml_escape(local_model.get('note') or 'No local ONNX defect model installed in models/. No confidence scores fabricated.')}",
            style_body,
        )
    )

    gemini = inspection.get("gemini_observations")
    if isinstance(gemini, dict) and gemini.get("summary"):
        story.append(
            Paragraph(
                f"<b>Tier 3 — Gemini Vision Observations (Optional Online Enhancement — {_xml_escape(gemini.get('model', 'Gemini'))}):</b><br/>"
                f"{_xml_escape(gemini.get('summary', ''))}",
                style_body,
            )
        )
        if gemini.get("inspection_points"):
            for pt in gemini["inspection_points"][:5]:
                story.append(Paragraph(f"&bull; {_xml_escape(pt)}", style_body))
        story.append(
            Paragraph(
                "Gemini Vision output is an optional online visual aid and does not replace certified inspection or human judgment.",
                style_meta,
            )
        )
    else:
        story.append(
            Paragraph(
                "<b>Tier 3 — Gemini Vision Observations (Optional Online):</b> Not run (offline or API key not configured; not required).",
                style_body,
            )
        )

    # 6. Historical Comparison (Previous vs. Current)
    diff_img_bytes = read_media_bytes(inspection.get("comparison_diff_url"))
    prev_img_bytes = read_media_bytes((previous_inspection or {}).get("image_url"))
    cv_comp = (cv or {}).get("comparison_vs_previous") if isinstance(cv, dict) else None
    if previous_inspection or diff_img_bytes or cv_comp:
        story.append(Paragraph("04. Historical Comparison (Previous vs. Current)", style_section))
        story.append(HRFlowable(width="100%", thickness=1, color=HEX_GRAPHITE, spaceAfter=6))

        if cv_comp:
            story.append(
                Paragraph(
                    f"<b>Visual Difference Indicators:</b> {_xml_escape(cv_comp.get('changed_area_pct', 0))}% of frame "
                    f"({_xml_escape(cv_comp.get('change_region_count', 0))} highlighted region(s), "
                    f"alignment: {_xml_escape(cv_comp.get('alignment_method', 'direct'))}).<br/>"
                    f"{_xml_escape(cv_comp.get('human_review_note', ''))}",
                    style_body,
                )
            )

        comp_cells = []
        comp_caps = []
        if prev_img_bytes:
            p_im = _scaled_image_from_bytes(prev_img_bytes, 56, 44)
            if p_im:
                comp_cells.append(p_im)
                comp_caps.append(Paragraph("<b>Previous Inspection</b>", style_meta))
        if raw_img_bytes:
            c_im = _scaled_image_from_bytes(raw_img_bytes, 56, 44)
            if c_im:
                comp_cells.append(c_im)
                comp_caps.append(Paragraph("<b>Current Inspection</b>", style_meta))
        if diff_img_bytes:
            d_im = _scaled_image_from_bytes(diff_img_bytes, 56, 44)
            if d_im:
                comp_cells.append(d_im)
                comp_caps.append(Paragraph("<b>OpenCV Diff Overlay</b>", style_meta))

        if comp_cells:
            col_w = [178 * mm / len(comp_cells)] * len(comp_cells)
            ct = Table([comp_caps, comp_cells], colWidths=col_w)
            ct.setStyle(
                TableStyle(
                    [
                        ("BOX", (0, 0), (-1, -1), 0.5, HEX_GREY),
                        ("INNERGRID", (0, 0), (-1, -1), 0.5, HEX_GREY),
                        ("BACKGROUND", (0, 0), (-1, 0), HEX_IVORY),
                        ("ALIGN", (0, 1), (-1, 1), "CENTER"),
                        ("TOPPADDING", (0, 0), (-1, -1), 4),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                    ]
                )
            )
            story.append(ct)

    # 7. Technician Final Decision & Corrective Action
    story.append(Paragraph("05. Technician Final Decision & Corrective Action", style_section))
    story.append(HRFlowable(width="100%", thickness=1, color=HEX_GRAPHITE, spaceAfter=6))

    decision_label = (inspection.get("inspector_assessment") or "monitor").replace("_", " ").upper()
    action_text = (inspection.get("corrective_action") or "").strip() or "No corrective action recorded."
    decision_box = Table(
        [
            [
                Paragraph(
                    f"<b>Final Human Assessment:</b> {_xml_escape(decision_label)}<br/>"
                    f"<b>Corrective Action / Next Step:</b> {_xml_escape(action_text)}",
                    style_body,
                )
            ]
        ],
        colWidths=[178 * mm],
    )
    decision_box.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), HEX_IVORY),
                ("LINEBEFORE", (0, 0), (0, -1), 3.5, HEX_ORANGE),
                ("BOX", (0, 0), (-1, -1), 0.5, HEX_GREY),
                ("TOPPADDING", (0, 0), (-1, -1), 7),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
                ("LEFTPADDING", (0, 0), (-1, -1), 9),
            ]
        )
    )
    story.append(decision_box)
    story.append(Spacer(1, 5 * mm))
    story.append(
        Paragraph(
            "Generated locally by FIELDGENIUS Industrial Inspection Intelligence. "
            "Original technician observations are preserved verbatim alongside separated visual indicators.",
            style_meta,
        )
    )

    doc.build(story)
    return buffer.getvalue()
