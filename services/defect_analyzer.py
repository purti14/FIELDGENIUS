"""OpenCV baseline visual analysis and previous-vs-current image comparison.

STRICT HONESTY POLICY:
- All outputs from this module are measurable computer-vision baseline indicators
  (focus, exposure, hue-band regions, dark contrast patches, high-contrast edge density,
  and normalized pixel difference regions).
- Outputs are NEVER represented as confirmed defect classifications or trained ML
  accuracy metrics. A technician must always verify visual indicators.
- Trained local ONNX model predictions are kept in a strictly separate structure and
  reported as unavailable when no model exists in models/.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import cv2
import numpy as np

from config import Config

MAX_ANALYSIS_DIM = 960
# BGR palette matching FIELDGENIUS visual identity
COLOR_ORANGE_BGR = (50, 117, 232)    # #E87532 Safety Orange
COLOR_GRAPHITE_BGR = (36, 40, 37)    # #252824 Graphite
COLOR_OLIVE_BGR = (98, 125, 119)     # #777D62 Muted Olive
COLOR_IVORY_BGR = (233, 241, 243)    # #F3F1E9 Warm Ivory


def _load_and_resize(image_path: Path, max_dim: int = MAX_ANALYSIS_DIM) -> np.ndarray:
    """Read image from disk and resize proportionally if larger than max_dim."""
    img = cv2.imread(str(image_path))
    if img is None or img.size == 0:
        raise ValueError(f"Unable to decode image file: {image_path.name}")

    h, w = img.shape[:2]
    scale = min(1.0, max_dim / float(max(h, w)))
    if scale < 1.0:
        img = cv2.resize(img, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_AREA)
    return img


def _clahe_normalize_bgr(img_bgr: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Return CLAHE illumination-normalized BGR image and grayscale image."""
    lab = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2LAB)
    l_ch, a_ch, b_ch = cv2.split(lab)
    clahe = cv2.createCLAHE(clipLimit=2.2, tileGridSize=(8, 8))
    l_eq = clahe.apply(l_ch)
    norm_bgr = cv2.cvtColor(cv2.merge((l_eq, a_ch, b_ch)), cv2.COLOR_LAB2BGR)
    norm_gray = cv2.cvtColor(norm_bgr, cv2.COLOR_BGR2GRAY)
    return norm_bgr, norm_gray


def _draw_banner(canvas: np.ndarray, text: str) -> None:
    """Draw a clean Graphite header bar on top of an annotated image."""
    h, w = canvas.shape[:2]
    bar_h = max(28, int(h * 0.055))
    cv2.rectangle(canvas, (0, 0), (w, bar_h), COLOR_GRAPHITE_BGR, -1)
    cv2.rectangle(canvas, (0, bar_h - 3), (w, bar_h), COLOR_ORANGE_BGR, -1)
    cv2.putText(
        canvas,
        text,
        (12, int(bar_h * 0.72)),
        cv2.FONT_HERSHEY_SIMPLEX,
        max(0.45, min(0.65, w / 1200.0)),
        COLOR_IVORY_BGR,
        1,
        cv2.LINE_AA,
    )


def get_local_model_status() -> dict[str, Any]:
    """Report optional local ONNX model status without fabricating predictions."""
    onnx_files = sorted(Config.MODELS_DIR.glob("*.onnx")) if Config.MODELS_DIR.exists() else []
    if not onnx_files:
        return {
            "available": False,
            "status": "not_installed",
            "model_name": None,
            "predictions": [],
            "note": (
                "No trained local ONNX defect model is installed in models/. "
                "Only OpenCV baseline visual indicators were computed."
            ),
        }

    return {
        "available": True,
        "status": "model_detected_unconfigured",
        "model_name": onnx_files[0].name,
        "predictions": [],
        "note": (
            f"Detected {onnx_files[0].name} in models/. Custom class labels and "
            "preprocessing config are required before enabling model inference."
        ),
    }


def analyze_component_image(
    image_path: Path, annotated_output_path: Path | None = None
) -> dict[str, Any]:
    """Run OpenCV preprocessing and extract transparent baseline visual indicators.

    Returns a dict with:
      - local_cv_indicators: measurable OpenCV metrics & candidate indicator boxes
      - local_model_predictions: separate status for optional local ONNX models
    """
    img = _load_and_resize(image_path)
    h, w = img.shape[:2]
    total_pixels = float(h * w)

    # 1. Image quality checks on raw frame
    raw_gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    sharpness = float(cv2.Laplacian(raw_gray, cv2.CV_64F).var())
    brightness = float(np.mean(raw_gray))
    contrast = float(np.std(raw_gray))

    if sharpness >= 120.0:
        focus_label = "sharp"
    elif sharpness >= 45.0:
        focus_label = "acceptable"
    else:
        focus_label = "low_focus"

    if brightness < 60.0:
        exposure_label = "underexposed"
    elif brightness > 205.0:
        exposure_label = "overexposed"
    else:
        exposure_label = "balanced"

    # 2. Preprocessing: illumination normalization + edge-preserving denoise
    norm_bgr, norm_gray = _clahe_normalize_bgr(img)
    denoised_bgr = cv2.bilateralFilter(norm_bgr, d=7, sigmaColor=50, sigmaSpace=50)

    # 3. Indicator A: Warm orange-brown / rust-like hue regions (HSV)
    hsv = cv2.cvtColor(denoised_bgr, cv2.COLOR_BGR2HSV)
    lower_warm = np.array([4, 65, 35], dtype=np.uint8)
    upper_warm = np.array([24, 255, 225], dtype=np.uint8)
    warm_mask = cv2.inRange(hsv, lower_warm, upper_warm)

    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
    warm_mask = cv2.morphologyEx(warm_mask, cv2.MORPH_OPEN, kernel)
    warm_mask = cv2.morphologyEx(warm_mask, cv2.MORPH_CLOSE, kernel)

    warm_contours, _ = cv2.findContours(warm_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    min_region_area = max(120.0, total_pixels * 0.0012)
    warm_boxes: list[dict[str, int | float]] = []
    warm_area_px = 0.0
    for cnt in warm_contours:
        area = cv2.contourArea(cnt)
        if area >= min_region_area:
            x, y, bw, bh = cv2.boundingRect(cnt)
            warm_area_px += area
            warm_boxes.append(
                {
                    "x": int(x),
                    "y": int(y),
                    "w": int(bw),
                    "h": int(bh),
                    "area_pct": round((area / total_pixels) * 100.0, 2),
                }
            )
    warm_boxes.sort(key=lambda b: b["area_pct"], reverse=True)
    warm_pct = round((warm_area_px / total_pixels) * 100.0, 2)

    # 4. Indicator B: Local dark contrast / staining patches relative to illumination background
    # Estimate smooth scene illumination at 1/8 scale so genuine large dark stains are not
    # hollowed out, then open with a 9x9 ellipse to suppress thin frame borders/text strokes
    # and measure actual foreground pixel areas (not enclosed hollow contour polygons).
    bg_small = cv2.resize(
        raw_gray,
        (max(16, w // 8), max(16, h // 8)),
        interpolation=cv2.INTER_AREA,
    )
    bg_sigma = max(8.0, min(bg_small.shape[:2]) * 0.25)
    bg_small = cv2.GaussianBlur(bg_small, (0, 0), sigmaX=bg_sigma)
    local_bg = cv2.resize(bg_small, (w, h), interpolation=cv2.INTER_LINEAR)
    dark_diff = cv2.subtract(local_bg, raw_gray)
    _, dark_mask = cv2.threshold(dark_diff, 34, 255, cv2.THRESH_BINARY)
    dark_kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9))
    dark_mask = cv2.morphologyEx(dark_mask, cv2.MORPH_OPEN, dark_kernel)
    num_dark_labels, _, dark_stats, _ = cv2.connectedComponentsWithStats(
        dark_mask, connectivity=8
    )
    valid_dark_areas = [
        float(dark_stats[label, cv2.CC_STAT_AREA])
        for label in range(1, num_dark_labels)
        if dark_stats[label, cv2.CC_STAT_AREA] >= min_region_area
    ]
    dark_area_px = sum(valid_dark_areas)
    dark_region_count = len(valid_dark_areas)
    dark_pct = round((dark_area_px / total_pixels) * 100.0, 2)

    # 5. Indicator C: High-contrast linear edge density (surface scratches/cracks candidates)
    blurred_gray = cv2.GaussianBlur(norm_gray, (3, 3), 0)
    edges = cv2.Canny(blurred_gray, 75, 175)
    edge_density_pct = round((float(np.count_nonzero(edges)) / total_pixels) * 100.0, 2)

    edge_dilated = cv2.dilate(edges, np.ones((3, 3), np.uint8), iterations=1)
    edge_contours, _ = cv2.findContours(edge_dilated, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    elongated_boxes: list[dict[str, int | float]] = []
    for cnt in edge_contours:
        arc = cv2.arcLength(cnt, False)
        if arc < max(60.0, min(h, w) * 0.12):
            continue
        x, y, bw, bh = cv2.boundingRect(cnt)
        aspect = max(bw, bh) / float(max(1, min(bw, bh)))
        if aspect >= 2.8 and max(bw, bh) < max(h, w) * 0.85:
            elongated_boxes.append(
                {"x": int(x), "y": int(y), "w": int(bw), "h": int(bh), "aspect": round(aspect, 1)}
            )
    elongated_boxes.sort(key=lambda b: b["w"] * b["h"], reverse=True)

    # 6. Render annotated indicator overlay (transparent labeling, no fake defect names)
    annotated = img.copy()
    for box in warm_boxes[:8]:
        cv2.rectangle(
            annotated,
            (int(box["x"]), int(box["y"])),
            (int(box["x"] + box["w"]), int(box["y"] + box["h"])),
            COLOR_ORANGE_BGR,
            2,
        )
        cv2.putText(
            annotated,
            f"WARM HUE {box['area_pct']}%",
            (int(box["x"]), max(38, int(box["y"]) - 6)),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.42,
            COLOR_ORANGE_BGR,
            1,
            cv2.LINE_AA,
        )

    for box in elongated_boxes[:5]:
        cv2.rectangle(
            annotated,
            (int(box["x"]), int(box["y"])),
            (int(box["x"] + box["w"]), int(box["y"] + box["h"])),
            COLOR_OLIVE_BGR,
            1,
        )

    _draw_banner(annotated, "OPENCV BASELINE VISUAL INDICATORS - HUMAN VERIFICATION REQUIRED")

    if annotated_output_path is not None:
        annotated_output_path.parent.mkdir(parents=True, exist_ok=True)
        cv2.imwrite(str(annotated_output_path), annotated, [cv2.IMWRITE_JPEG_QUALITY, 86])

    # Build neutral, factual summary points
    summary_notes: list[str] = []
    if focus_label == "low_focus":
        summary_notes.append("Image sharpness is low — consider retaking closer or steadier photo.")
    if exposure_label != "balanced":
        summary_notes.append(f"Frame lighting appears {exposure_label} (mean luminance {brightness:.0f}/255).")
    if warm_pct >= 0.5:
        summary_notes.append(
            f"Warm orange-brown hue regions cover {warm_pct}% of frame ({len(warm_boxes)} region(s)) — verify visually for surface oxidation or lighting tint."
        )
    else:
        summary_notes.append("Minimal warm orange-brown colour concentration detected (<0.5% of frame).")
    if dark_pct >= 2.5:
        summary_notes.append(
            f"Localized dark contrast patches cover {dark_pct}% of frame ({dark_region_count} region(s)) — check for shadow, oil, or surface residue."
        )
    summary_notes.append(
        f"High-contrast edge density is {edge_density_pct}% ({len(elongated_boxes)} elongated linear contour indicator(s))."
    )

    indicators = {
        "analysis_type": "opencv_baseline_indicators",
        "opencv_version": getattr(cv2, "__version__", "unknown"),
        "disclaimer": (
            "OpenCV baseline visual indicators only — NOT confirmed defect detection or "
            "trained AI classification. Technician review is required."
        ),
        "image_dimensions": {"width": w, "height": h},
        "quality": {
            "focus_status": focus_label,
            "sharpness_score": round(sharpness, 1),
            "exposure_status": exposure_label,
            "brightness_mean": round(brightness, 1),
            "contrast_std": round(contrast, 1),
        },
        "indicators": {
            "warm_hue_coverage_pct": warm_pct,
            "warm_hue_region_count": len(warm_boxes),
            "dark_contrast_coverage_pct": dark_pct,
            "dark_contrast_region_count": dark_region_count,
            "edge_density_pct": edge_density_pct,
            "elongated_edge_indicators": len(elongated_boxes),
        },
        "regions": {
            "warm_hue_boxes": warm_boxes[:8],
            "elongated_edge_boxes": elongated_boxes[:5],
        },
        "summary_notes": summary_notes,
    }

    return {
        "local_cv_indicators": indicators,
        "local_model_predictions": get_local_model_status(),
    }


def compare_component_images(
    prev_image_path: Path,
    curr_image_path: Path,
    diff_output_path: Path | None = None,
) -> dict[str, Any]:
    """Compare previous and current inspection photos using OpenCV.

    Aligns images via ORB feature homography when sufficient reliable matches exist,
    falling back safely to normalized direct resize when camera angles differ.
    Reports possible visual differences as indicators for human review only.
    """
    prev_img = _load_and_resize(prev_image_path, max_dim=840)
    curr_img = _load_and_resize(curr_image_path, max_dim=840)

    target_h, target_w = curr_img.shape[:2]
    prev_resized = cv2.resize(prev_img, (target_w, target_h), interpolation=cv2.INTER_AREA)

    prev_norm_bgr, prev_gray = _clahe_normalize_bgr(prev_resized)
    curr_norm_bgr, curr_gray = _clahe_normalize_bgr(curr_img)

    # Attempt ORB homography alignment to compensate for slight handheld camera shift
    alignment_method = "resized_direct"
    aligned_prev_bgr = prev_norm_bgr
    aligned_prev_gray = prev_gray
    valid_mask = np.full((target_h, target_w), 255, dtype=np.uint8)

    try:
        orb = cv2.ORB_create(nfeatures=800)
        kp1, des1 = orb.detectAndCompute(prev_gray, None)
        kp2, des2 = orb.detectAndCompute(curr_gray, None)
        if des1 is not None and des2 is not None and len(kp1) >= 16 and len(kp2) >= 16:
            matcher = cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=True)
            matches = sorted(matcher.match(des1, des2), key=lambda m: m.distance)
            good = [m for m in matches[:80] if m.distance < 48]
            if len(good) >= 14:
                src_pts = np.float32([kp1[m.queryIdx].pt for m in good]).reshape(-1, 1, 2)
                dst_pts = np.float32([kp2[m.trainIdx].pt for m in good]).reshape(-1, 1, 2)
                matrix, inliers = cv2.findHomography(src_pts, dst_pts, cv2.RANSAC, 5.0)
                if matrix is not None and inliers is not None and int(inliers.sum()) >= 12:
                    warped_bgr = cv2.warpPerspective(prev_norm_bgr, matrix, (target_w, target_h))
                    warped_gray = cv2.warpPerspective(prev_gray, matrix, (target_w, target_h))
                    warped_mask = cv2.warpPerspective(valid_mask, matrix, (target_w, target_h))
                    overlap_ratio = float(np.count_nonzero(warped_mask)) / float(target_h * target_w)
                    if overlap_ratio >= 0.65:
                        aligned_prev_bgr = warped_bgr
                        aligned_prev_gray = warped_gray
                        valid_mask = warped_mask
                        alignment_method = "orb_homography"
    except Exception:
        alignment_method = "resized_direct"

    # Compute illumination-normalized grayscale + chromatic difference inside valid overlap
    blur_prev = cv2.GaussianBlur(aligned_prev_gray, (5, 5), 0)
    blur_curr = cv2.GaussianBlur(curr_gray, (5, 5), 0)
    gray_diff = cv2.absdiff(blur_prev, blur_curr)

    lab_prev = cv2.cvtColor(aligned_prev_bgr, cv2.COLOR_BGR2LAB)
    lab_curr = cv2.cvtColor(curr_norm_bgr, cv2.COLOR_BGR2LAB)
    chroma_diff = cv2.addWeighted(
        cv2.absdiff(lab_prev[:, :, 1], lab_curr[:, :, 1]),
        0.5,
        cv2.absdiff(lab_prev[:, :, 2], lab_curr[:, :, 2]),
        0.5,
        0,
    )
    combined_diff = cv2.max(gray_diff, cv2.convertScaleAbs(chroma_diff, alpha=2.0))
    combined_diff = cv2.bitwise_and(combined_diff, combined_diff, mask=valid_mask)

    _, change_mask = cv2.threshold(combined_diff, 32, 255, cv2.THRESH_BINARY)
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
    change_mask = cv2.morphologyEx(change_mask, cv2.MORPH_OPEN, kernel)
    change_mask = cv2.morphologyEx(change_mask, cv2.MORPH_CLOSE, kernel)

    valid_pixels = float(max(1, np.count_nonzero(valid_mask)))
    contours, _ = cv2.findContours(change_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    min_change_area = max(140.0, valid_pixels * 0.0015)

    change_boxes: list[dict[str, int | float]] = []
    changed_px = 0.0
    filtered_mask = np.zeros_like(change_mask)
    for cnt in contours:
        area = cv2.contourArea(cnt)
        if area >= min_change_area:
            changed_px += area
            cv2.drawContours(filtered_mask, [cnt], -1, 255, -1)
            x, y, bw, bh = cv2.boundingRect(cnt)
            change_boxes.append(
                {
                    "x": int(x),
                    "y": int(y),
                    "w": int(bw),
                    "h": int(bh),
                    "area_pct": round((area / valid_pixels) * 100.0, 2),
                }
            )
    change_boxes.sort(key=lambda b: b["area_pct"], reverse=True)
    changed_area_pct = round((changed_px / valid_pixels) * 100.0, 2)
    mean_shift = round(float(np.mean(combined_diff[valid_mask > 0])), 1)

    # Render Safety Orange visual change overlay on current photo
    overlay = curr_img.copy()
    tint = overlay.copy()
    tint[filtered_mask > 0] = COLOR_ORANGE_BGR
    overlay = cv2.addWeighted(tint, 0.42, overlay, 0.58, 0)

    for box in change_boxes[:8]:
        cv2.rectangle(
            overlay,
            (int(box["x"]), int(box["y"])),
            (int(box["x"] + box["w"]), int(box["y"] + box["h"])),
            COLOR_ORANGE_BGR,
            2,
        )

    _draw_banner(
        overlay,
        f"POSSIBLE VISUAL DIFFERENCES VS PREVIOUS ({changed_area_pct}%) - HUMAN REVIEW",
    )

    if diff_output_path is not None:
        diff_output_path.parent.mkdir(parents=True, exist_ok=True)
        cv2.imwrite(str(diff_output_path), overlay, [cv2.IMWRITE_JPEG_QUALITY, 86])

    if changed_area_pct < 0.5:
        review_note = (
            f"Minimal visual difference detected ({changed_area_pct}% of frame). "
            "Always confirm critical surfaces directly."
        )
    else:
        review_note = (
            f"Possible visual differences highlighted across {changed_area_pct}% of frame "
            f"({len(change_boxes)} region(s), alignment: {alignment_method}). "
            "Differences may reflect lighting, camera angle, or surface change — technician verification required."
        )

    return {
        "alignment_method": alignment_method,
        "changed_area_pct": changed_area_pct,
        "mean_difference_intensity": mean_shift,
        "change_region_count": len(change_boxes),
        "change_regions": change_boxes[:8],
        "human_review_note": review_note,
        "disclaimer": (
            "OpenCV image comparison highlights visual differences only; it does not confirm "
            "defect progression or mechanical severity without human inspection."
        ),
    }
