/**
 * FIELDGENIUS Offline Camera Capture Module (Step 02)
 * Uses Browser MediaDevices API (rear environment camera preferred) with
 * native file-input fallback (<input type="file" accept="image/*" capture="environment">).
 * Normalizes captured image into a compact JPEG Blob ready for IndexedDB & OCR.
 */

window.FG_CAMERA = (function () {
  let mediaStream = null;
  let currentBlob = null;
  let currentPreviewUrl = null;
  let camState = "idle";
  let lastSizeKb = 0;

  const MAX_DIMENSION = 1280;

  function tr(key, fallback) {
    return window.FG_I18N ? window.FG_I18N.t(key, fallback) : fallback;
  }

  function renderCameraStatus() {
    if (camState === "live") {
      setStatus(tr("inspect.cam_live", "Live rear camera active."), "signal");
    } else if (camState === "captured") {
      setStatus(
        `${tr("inspect.cam_captured", "Photograph captured locally.")} (${lastSizeKb} KB)`,
        "signal"
      );
    } else if (camState === "error") {
      setStatus(tr("inspect.cam_error", "Camera stream unavailable; use file upload."), "error");
    } else {
      setStatus(tr("inspect.cam_idle", "Camera idle."));
    }
  }

  function setStatus(message, type = "normal") {
    const el = document.getElementById("fg-camera-status");
    if (!el) return;
    el.className = "instrument-status";
    if (type === "signal") el.classList.add("instrument-status--signal");
    if (type === "error") el.classList.add("instrument-status--error");
    el.textContent = message;
  }

  function stopStream() {
    if (mediaStream) {
      mediaStream.getTracks().forEach((track) => track.stop());
      mediaStream = null;
    }
    const video = document.getElementById("fg-camera-video");
    if (video) {
      video.srcObject = null;
      video.hidden = true;
    }
    const btnCapture = document.getElementById("fg-btn-capture");
    const btnStop = document.getElementById("fg-btn-stop-cam");
    if (btnCapture) btnCapture.disabled = true;
    if (btnStop) btnStop.disabled = true;
  }

  function showPreview(blob) {
    if (currentPreviewUrl) URL.revokeObjectURL(currentPreviewUrl);
    currentBlob = blob;
    currentPreviewUrl = URL.createObjectURL(blob);

    const preview = document.getElementById("fg-camera-preview");
    const placeholder = document.getElementById("fg-camera-placeholder");
    const btnClear = document.getElementById("fg-btn-clear-photo");

    if (preview) {
      preview.src = currentPreviewUrl;
      preview.hidden = false;
    }
    if (placeholder) placeholder.hidden = true;
    if (btnClear) btnClear.disabled = false;

    camState = "captured";
    lastSizeKb = Math.round(blob.size / 1024);
    renderCameraStatus();

    window.dispatchEvent(
      new CustomEvent("fg:photo-changed", {
        detail: { blob: currentBlob, previewUrl: currentPreviewUrl },
      })
    );
  }

  function clearPhoto() {
    if (currentPreviewUrl) URL.revokeObjectURL(currentPreviewUrl);
    currentBlob = null;
    currentPreviewUrl = null;

    const preview = document.getElementById("fg-camera-preview");
    const placeholder = document.getElementById("fg-camera-placeholder");
    const btnClear = document.getElementById("fg-btn-clear-photo");
    const fileInput = document.getElementById("fg-photo-file");

    if (preview) {
      preview.removeAttribute("src");
      preview.hidden = true;
    }
    if (placeholder && !mediaStream) placeholder.hidden = false;
    if (btnClear) btnClear.disabled = true;
    if (fileInput) fileInput.value = "";

    camState = "idle";
    lastSizeKb = 0;
    renderCameraStatus();
    window.dispatchEvent(
      new CustomEvent("fg:photo-changed", { detail: { blob: null, previewUrl: null } })
    );
  }

  async function startCamera() {
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      camState = "error";
      renderCameraStatus();
      return;
    }

    stopStream();
    const video = document.getElementById("fg-camera-video");
    const preview = document.getElementById("fg-camera-preview");
    const placeholder = document.getElementById("fg-camera-placeholder");

    try {
      mediaStream = await navigator.mediaDevices.getUserMedia({
        video: {
          facingMode: { ideal: "environment" },
          width: { ideal: 1280 },
          height: { ideal: 960 },
        },
        audio: false,
      });

      if (preview) preview.hidden = true;
      if (placeholder) placeholder.hidden = true;
      if (video) {
        video.srcObject = mediaStream;
        video.hidden = false;
        await video.play();
      }

      document.getElementById("fg-btn-capture").disabled = false;
      document.getElementById("fg-btn-stop-cam").disabled = false;
      camState = "live";
      renderCameraStatus();
    } catch (_err) {
      camState = "error";
      renderCameraStatus();
    }
  }

  function captureFromVideo() {
    const video = document.getElementById("fg-camera-video");
    const canvas = document.getElementById("fg-camera-canvas");
    if (!video || !canvas || !mediaStream) return;

    const vw = video.videoWidth || 1280;
    const vh = video.videoHeight || 960;
    const scale = Math.min(1, MAX_DIMENSION / Math.max(vw, vh));
    canvas.width = Math.round(vw * scale);
    canvas.height = Math.round(vh * scale);

    const ctx = canvas.getContext("2d");
    ctx.drawImage(video, 0, 0, canvas.width, canvas.height);

    canvas.toBlob(
      (blob) => {
        if (!blob) return;
        stopStream();
        showPreview(blob);
      },
      "image/jpeg",
      0.86
    );
  }

  function handleFileFallback(file) {
    if (!file || !file.size) {
      if (window.FG_STORAGE) {
        window.FG_STORAGE.showToast("Selected image file is empty or unreadable.");
      }
      return;
    }
    stopStream();

    const img = new Image();
    const tempUrl = URL.createObjectURL(file);
    img.onload = () => {
      const canvas = document.getElementById("fg-camera-canvas");
      const scale = Math.min(1, MAX_DIMENSION / Math.max(img.width, img.height));
      canvas.width = Math.round(img.width * scale);
      canvas.height = Math.round(img.height * scale);
      const ctx = canvas.getContext("2d");
      ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
      URL.revokeObjectURL(tempUrl);

      canvas.toBlob(
        (blob) => {
          showPreview(blob || file);
        },
        "image/jpeg",
        0.86
      );
    };
    img.onerror = () => {
      URL.revokeObjectURL(tempUrl);
      if (window.FG_STORAGE) {
        window.FG_STORAGE.showToast("Could not decode the selected image file. Please choose a valid JPG, PNG, or WebP photo.");
      }
    };
    img.src = tempUrl;
  }

  function init() {
    const btnStart = document.getElementById("fg-btn-start-cam");
    const btnCapture = document.getElementById("fg-btn-capture");
    const btnStop = document.getElementById("fg-btn-stop-cam");
    const btnClear = document.getElementById("fg-btn-clear-photo");
    const fileInput = document.getElementById("fg-photo-file");

    if (!btnStart) return;

    btnStart.addEventListener("click", startCamera);
    btnCapture.addEventListener("click", captureFromVideo);
    btnStop.addEventListener("click", () => {
      stopStream();
      if (!currentBlob) {
        document.getElementById("fg-camera-placeholder").hidden = false;
        camState = "idle";
    lastSizeKb = 0;
    renderCameraStatus();
      } else {
        document.getElementById("fg-camera-preview").hidden = false;
      }
    });
    btnClear.addEventListener("click", clearPhoto);
    fileInput.addEventListener("change", (e) => {
      if (e.target.files && e.target.files[0]) {
        handleFileFallback(e.target.files[0]);
      }
    });

    window.addEventListener("fg:language-changed", renderCameraStatus);
    window.addEventListener("pagehide", stopStream);
  }

  document.addEventListener("DOMContentLoaded", init);

  return {
    getCurrentBlob: () => currentBlob,
    getCurrentPreviewUrl: () => currentPreviewUrl,
    clearPhoto,
    stopStream,
  };
})();
