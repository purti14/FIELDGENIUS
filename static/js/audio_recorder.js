/**
 * FIELDGENIUS Offline Microphone Recorder + Pluggable Local ASR / Optional Dictation (Step 04)
 * - Primary recording uses MediaRecorder API (100% offline, saves raw audio Blob to IndexedDB).
 * - Clearly updates provenance indicators: Audio Recorded / Transcribed / Manual / Translated.
 * - Optional local server ASR (/api/asr/transcribe) & optional browser dictation are non-blocking.
 */

window.FG_AUDIO = (function () {
  let mediaRecorder = null;
  let audioStream = null;
  let chunks = [];
  let currentAudioBlob = null;
  let currentAudioUrl = null;
  let currentMimeType = "";
  let timerInterval = null;
  let elapsedSec = 0;
  let usedTranscription = false;

  let recognition = null;
  let speechActive = false;
  let audioState = "idle";
  let lastAudioKb = 0;

  function renderAudioState() {
    if (audioState === "recording") {
      setAudioStatus(tr("inspect.audio_recording", "Recording offline audio locally..."));
    } else if (audioState === "saved") {
      setAudioStatus(
        `${tr("inspect.audio_saved", "Audio recorded offline.")} (${lastAudioKb} KB, ${formatTimer(elapsedSec)})`
      );
    } else if (audioState === "error") {
      setAudioStatus(tr("inspect.audio_error", "Microphone access unavailable or denied."));
    } else {
      setAudioStatus(tr("inspect.audio_idle", "No audio recorded."));
    }
  }

  function tr(key, fallback) {
    return window.FG_I18N ? window.FG_I18N.t(key, fallback) : fallback;
  }

  function formatTimer(sec) {
    const mm = String(Math.floor(sec / 60)).padStart(2, "0");
    const ss = String(sec % 60).padStart(2, "0");
    return `${mm}:${ss}`;
  }

  function updateProvenanceBadges() {
    const audioEl = document.getElementById("fg-prov-audio");
    const transEl = document.getElementById("fg-prov-transcript");
    const btnAsr = document.getElementById("fg-btn-asr-local");

    if (audioEl) {
      audioEl.textContent = currentAudioBlob
        ? tr("inspect.prov_audio_recorded", "Audio: Recorded (Offline)")
        : tr("inspect.prov_audio_none", "Audio: None");
      audioEl.className = currentAudioBlob ? "badge badge--active" : "badge badge--muted";
    }
    if (transEl) {
      transEl.textContent = usedTranscription
        ? tr("inspect.prov_transcript_assisted", "Transcript: Speech-Assisted")
        : tr("inspect.prov_transcript_manual", "Transcript: Manual Entry");
      transEl.className = usedTranscription ? "badge badge--signal" : "badge badge--muted";
    }
    if (btnAsr) {
      btnAsr.disabled = !currentAudioBlob;
    }
  }

  function chooseMimeType() {
    if (!window.MediaRecorder || !MediaRecorder.isTypeSupported) return "";
    const candidates = [
      "audio/webm;codecs=opus",
      "audio/webm",
      "audio/ogg;codecs=opus",
      "audio/mp4",
    ];
    return candidates.find((m) => MediaRecorder.isTypeSupported(m)) || "";
  }

  function setAudioStatus(msg) {
    const el = document.getElementById("fg-audio-status");
    if (el) el.textContent = msg;
  }

  function stopTracks() {
    if (audioStream) {
      audioStream.getTracks().forEach((t) => t.stop());
      audioStream = null;
    }
    clearInterval(timerInterval);
    timerInterval = null;
  }

  async function startRecording() {
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia || !window.MediaRecorder) {
      setAudioStatus(tr("inspect.audio_error", "Microphone recording unavailable in this browser."));
      return;
    }

    try {
      audioStream = await navigator.mediaDevices.getUserMedia({ audio: true });
      chunks = [];
      currentMimeType = chooseMimeType();

      mediaRecorder = currentMimeType
        ? new MediaRecorder(audioStream, { mimeType: currentMimeType })
        : new MediaRecorder(audioStream);

      mediaRecorder.ondataavailable = (event) => {
        if (event.data && event.data.size > 0) chunks.push(event.data);
      };

      mediaRecorder.onstop = () => {
        const mime = mediaRecorder.mimeType || currentMimeType || "audio/webm";
        currentMimeType = mime;
        currentAudioBlob = new Blob(chunks, { type: mime });

        if (currentAudioUrl) URL.revokeObjectURL(currentAudioUrl);
        currentAudioUrl = URL.createObjectURL(currentAudioBlob);

        const player = document.getElementById("fg-audio-player");
        if (player) {
          player.src = currentAudioUrl;
          player.hidden = false;
        }
        document.getElementById("fg-btn-rec-clear").disabled = false;
        audioState = "saved";
        lastAudioKb = Math.round(currentAudioBlob.size / 1024);
        renderAudioState();
        updateProvenanceBadges();
        stopTracks();
      };

      mediaRecorder.start(250);
      elapsedSec = 0;
      const timerEl = document.getElementById("fg-audio-timer");
      if (timerEl) {
        timerEl.textContent = "00:00";
        timerEl.classList.add("recording");
      }
      timerInterval = setInterval(() => {
        elapsedSec += 1;
        if (timerEl) timerEl.textContent = formatTimer(elapsedSec);
      }, 1000);

      document.getElementById("fg-btn-rec-start").disabled = true;
      document.getElementById("fg-btn-rec-stop").disabled = false;
      audioState = "recording";
      renderAudioState();
    } catch (_err) {
      stopTracks();
      audioState = "error";
      renderAudioState();
    }
  }

  function stopRecording() {
    const timerEl = document.getElementById("fg-audio-timer");
    if (timerEl) timerEl.classList.remove("recording");
    document.getElementById("fg-btn-rec-start").disabled = false;
    document.getElementById("fg-btn-rec-stop").disabled = true;

    if (mediaRecorder && mediaRecorder.state !== "inactive") {
      mediaRecorder.stop();
    } else {
      stopTracks();
    }
  }

  function clearAudio() {
    if (currentAudioUrl) URL.revokeObjectURL(currentAudioUrl);
    currentAudioBlob = null;
    currentAudioUrl = null;
    currentMimeType = "";
    elapsedSec = 0;
    usedTranscription = false;

    const player = document.getElementById("fg-audio-player");
    const timerEl = document.getElementById("fg-audio-timer");
    if (player) {
      player.removeAttribute("src");
      player.hidden = true;
    }
    if (timerEl) {
      timerEl.textContent = "00:00";
      timerEl.classList.remove("recording");
    }
    document.getElementById("fg-btn-rec-clear").disabled = true;
    audioState = "idle";
    lastAudioKb = 0;
    renderAudioState();
    updateProvenanceBadges();
  }

  async function runLocalServerAsr() {
    if (!currentAudioBlob) return;
    const btnAsr = document.getElementById("fg-btn-asr-local");
    const obsLang = document.getElementById("fg-obs-lang")?.value || "hi";
    const notesEl = document.getElementById("fg-manual-notes");

    if (btnAsr) btnAsr.disabled = true;
    setAudioStatus(`${tr("inspect.asr_checking", "Checking local speech recognition...")} (${obsLang})`);

    try {
      const formData = new FormData();
      formData.append("audio", currentAudioBlob, "observation.webm");
      formData.append("language", obsLang);

      const resp = await fetch("/api/asr/transcribe", { method: "POST", body: formData });
      const data = await resp.json();

      if (data.transcribed && data.transcript) {
        usedTranscription = true;
        if (notesEl) {
          notesEl.value = notesEl.value
            ? `${notesEl.value.trim()} ${data.transcript}`
            : data.transcript;
        }
        setAudioStatus(`${tr("inspect.asr_transcribed", "Transcribed locally.")} (${data.engine}, ${data.language})`);
      } else {
        setAudioStatus(
          data.message || tr("inspect.speech_notice", "Local ASR add-on is not installed.")
        );
      }
    } catch (_err) {
      setAudioStatus(
        tr("inspect.asr_offline", "Server unreachable (Offline). Original audio is preserved locally.")
      );
    } finally {
      updateProvenanceBadges();
    }
  }

  function toggleOptionalBrowserSpeech() {
    const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;
    const btn = document.getElementById("fg-btn-speech-opt");
    const notesEl = document.getElementById("fg-manual-notes");
    const obsLangEl = document.getElementById("fg-obs-lang");

    if (!SpeechRec) {
      setAudioStatus(
        tr("inspect.speech_unsupported", "Optional browser speech-to-text is not supported in this browser.")
      );
      return;
    }

    if (speechActive && recognition) {
      recognition.stop();
      return;
    }

    const langCode = obsLangEl ? obsLangEl.value : "en";
    const meta = window.FG_I18N ? window.FG_I18N.getLangMeta(langCode) : null;
    const bcp47 = meta?.speech_bcp47 || "en-IN";

    recognition = new SpeechRec();
    recognition.lang = bcp47;
    recognition.interimResults = false;
    recognition.continuous = true;

    recognition.onstart = () => {
      speechActive = true;
      if (btn) btn.textContent = tr("inspect.btn_speech_stop", "Stop Dictation");
      setAudioStatus(`${tr("inspect.speech_listening", "Optional browser dictation listening...")} (${bcp47})`);
    };

    recognition.onresult = (event) => {
      let transcript = "";
      for (let i = event.resultIndex; i < event.results.length; i += 1) {
        if (event.results[i].isFinal) {
          transcript += event.results[i][0].transcript + " ";
        }
      }
      if (transcript.trim() && notesEl) {
        usedTranscription = true;
        notesEl.value = notesEl.value
          ? `${notesEl.value.trim()} ${transcript.trim()}`
          : transcript.trim();
        updateProvenanceBadges();
      }
    };

    recognition.onerror = (event) => {
      setAudioStatus(
        `${tr("inspect.speech_error", "Browser dictation unavailable.")} (${event.error})`
      );
    };

    recognition.onend = () => {
      speechActive = false;
      if (btn) btn.textContent = tr("inspect.btn_speech_optional", "Optional Browser Dictation");
    };

    try {
      recognition.start();
    } catch (_err) {
      speechActive = false;
    }
  }

  function init() {
    const btnStart = document.getElementById("fg-btn-rec-start");
    const btnStop = document.getElementById("fg-btn-rec-stop");
    const btnClear = document.getElementById("fg-btn-rec-clear");
    const btnAsr = document.getElementById("fg-btn-asr-local");
    const btnSpeech = document.getElementById("fg-btn-speech-opt");

    if (!btnStart) return;

    btnStart.addEventListener("click", startRecording);
    btnStop.addEventListener("click", stopRecording);
    btnClear.addEventListener("click", clearAudio);
    if (btnAsr) btnAsr.addEventListener("click", runLocalServerAsr);
    if (btnSpeech) btnSpeech.addEventListener("click", toggleOptionalBrowserSpeech);

    updateProvenanceBadges();
    window.addEventListener("fg:language-changed", () => {
      updateProvenanceBadges();
      renderAudioState();
    });
    window.addEventListener("pagehide", stopTracks);
  }

  document.addEventListener("DOMContentLoaded", init);

  return {
    getCurrentBlob: () => currentAudioBlob,
    getMimeType: () => currentMimeType,
    wasTranscribed: () => usedTranscription,
    clearAudio,
  };
})();
