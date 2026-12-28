/**
 * Dual-Source Web Audio Arbiter (100% Offline External Mic + Internal Tab Audio)
 * ------------------------------------------------------------------------------
 * Intelligently monitors & streams BOTH:
 *   1. External Microphone (getUserMedia with echoCancellation + noiseSuppression)
 *      -> VAD-gated MediaRecorder chunks for local offline Whisper (NO Google cloud needed!)
 *   2. Internal Device/Tab Audio (getDisplayMedia audio track, optional)
 *      -> Analyzed ONLY (NEVER routed to ctx.destination -> zero speaker echo!)
 *
 * Features:
 *   - 100% Offline Mic: emits standalone WebM/Opus chunks whenever speech is heard,
 *     flushing early on ~650ms pause (or every 2.2s max) for responsive live signing.
 *   - Pause / Resume: explicit pauseInternalAudio() / resumeInternalAudio() lets
 *     the user pause YouTube signing anytime and speak in between to interrupt.
 *   - Speech vs Music/Noise Gate: checks 300-3400 Hz speech-band ratio AND
 *     syllable-level amplitude modulation variance so steady music/hum is ignored.
 *   - Echo Bleed Guard: ignores weak mic energy while internal audio is loud.
 */
(function (global) {
  "use strict";

  class AudioArbiter {
    constructor(options = {}) {
      this.onState = options.onState || null;                 // ({ mode, activeSource, extLevel, intLevel, isMusic, extSpeech, intSpeech, intPaused, message })
      this.onInternalChunk = options.onInternalChunk || null; // (blob) => void
      this.onExternalChunk = options.onExternalChunk || null; // (blob) => void (100% offline mic!)
      this.ctx = null;
      this.extStream = null;
      this.intStream = null;
      this.extAnalyser = null;
      this.intAnalyser = null;
      this.rafId = null;

      this.extSmooth = 0;
      this.intSmooth = 0;
      this.extHistory = [];
      this.intHistory = [];
      this.lastExtSpeechMs = 0;
      this.lastIntSpeechMs = 0;
      this.hangTimeMs = 1200; // smooth anti-flapping hold after external voice stops
      this.mode = "IDLE";

      // Internal tab audio recorder state
      this.intRecorder = null;
      this.intChunkTimer = null;
      this.intStopTimer = null;
      this.intChunkActive = false;
      this.intPaused = false;
      this.chunkMs = 1600;
      this._chunkSawSpeech = false;
      this._chunkStartedMs = 0;
      this._lastIntSpeechInChunkMs = 0;
      this._chunkWasInterrupted = false;
      this._discardCurrentChunk = false;

      // External offline mic recorder state
      this.extRecorder = null;
      this.extChunkTimer = null;
      this.extStopTimer = null;
      this.extChunkActive = false;
      this.extChunkMs = 1800;
      this._extChunkSawSpeech = false;
      this._extChunkStartedMs = 0;
      this._extLastSpeechInChunkMs = 0;

      this.extRunning = false;
      this.intRunning = false;
      this._lastEmitMs = 0;
    }

    _ensureContext() {
      if (!this.ctx) {
        const AC = global.AudioContext || global.webkitAudioContext;
        if (!AC) throw new Error("Web Audio API unavailable in this browser.");
        this.ctx = new AC();
      }
      if (this.ctx.state === "suspended") {
        this.ctx.resume().catch(() => {});
      }
      return this.ctx;
    }

    _pickMime() {
      if (typeof MediaRecorder === "undefined") return "";
      if (MediaRecorder.isTypeSupported("audio/webm;codecs=opus")) return "audio/webm;codecs=opus";
      if (MediaRecorder.isTypeSupported("audio/webm")) return "audio/webm";
      return "";
    }

    async startExternalMic() {
      if (this.extRunning) return { ok: true };
      if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
        return { ok: false, error: "Microphone API not available in this browser." };
      }
      try {
        const ctx = this._ensureContext();
        const stream = await navigator.mediaDevices.getUserMedia({
          audio: {
            echoCancellation: true,
            noiseSuppression: true,
            autoGainControl: true,
            channelCount: 1,
          },
        });
        this.extStream = stream;
        const src = ctx.createMediaStreamSource(stream);
        this.extAnalyser = ctx.createAnalyser();
        this.extAnalyser.fftSize = 1024;
        this.extAnalyser.smoothingTimeConstant = 0.55;
        src.connect(this.extAnalyser);
        this.extRunning = true;
        this.extHistory = [];
        this._startExternalRecorder(stream);
        this._startLoop();
        return { ok: true };
      } catch (err) {
        return { ok: false, error: err && err.name ? err.name : String(err) };
      }
    }

    _startExternalRecorder(stream) {
      if (!this.onExternalChunk || typeof MediaRecorder === "undefined") return;
      this.extChunkActive = true;
      const recordCycle = () => {
        if (!this.extRunning || !this.extChunkActive) return;
        let rec;
        try {
          const mime = this._pickMime();
          rec = mime ? new MediaRecorder(stream, { mimeType: mime }) : new MediaRecorder(stream);
        } catch (_) {
          return;
        }
        const chunks = [];
        this._extChunkSawSpeech = false;
        this._extChunkStartedMs = performance.now();
        this._extLastSpeechInChunkMs = 0;

        rec.ondataavailable = (e) => {
          if (e.data && e.data.size > 0) chunks.push(e.data);
        };
        rec.onstop = () => {
          const sawSpeech = this._extChunkSawSpeech;
          if (chunks.length && sawSpeech && this.onExternalChunk) {
            this.onExternalChunk(new Blob(chunks, { type: rec.mimeType || "audio/webm" }));
          }
          if (this.extRunning && this.extChunkActive) {
            this.extChunkTimer = setTimeout(recordCycle, 35);
          }
        };
        this.extRecorder = rec;
        try {
          rec.start();
          this.extStopTimer = setTimeout(() => {
            if (rec.state === "recording") {
              try { rec.stop(); } catch (_) {}
            }
          }, this.extChunkMs);
        } catch (_) {}
      };
      recordCycle();
    }

    stopExternalMic() {
      this.extRunning = false;
      this.extChunkActive = false;
      if (this.extChunkTimer) {
        clearTimeout(this.extChunkTimer);
        this.extChunkTimer = null;
      }
      if (this.extStopTimer) {
        clearTimeout(this.extStopTimer);
        this.extStopTimer = null;
      }
      // Stops current recording; if speech happened, onstop still flushes final chunk!
      if (this.extRecorder && this.extRecorder.state === "recording") {
        try { this.extRecorder.stop(); } catch (_) {}
      }
      this.extRecorder = null;
      if (this.extStream) {
        this.extStream.getTracks().forEach((t) => t.stop());
        this.extStream = null;
      }
      this.extAnalyser = null;
      this.extSmooth = 0;
      this.extHistory = [];
      this._maybeStopLoop();
    }

    async startInternalAudio() {
      if (this.intRunning) return { ok: true };
      if (!navigator.mediaDevices || !navigator.mediaDevices.getDisplayMedia) {
        return { ok: false, error: "getDisplayMedia not supported in this browser." };
      }
      try {
        const ctx = this._ensureContext();
        const stream = await navigator.mediaDevices.getDisplayMedia({
          video: true, // required by Chrome to display "Share tab audio" checkbox
          audio: {
            echoCancellation: false,
            noiseSuppression: false,
            autoGainControl: false,
          },
        });
        const audioTracks = stream.getAudioTracks();
        if (!audioTracks.length) {
          stream.getTracks().forEach((t) => t.stop());
          return { ok: false, error: "No audio track shared — tick 'Share tab audio' in the popup." };
        }
        stream.getVideoTracks().forEach((t) => t.stop());

        const audioOnly = new MediaStream(audioTracks);
        this.intStream = audioOnly;
        const src = ctx.createMediaStreamSource(audioOnly);
        this.intAnalyser = ctx.createAnalyser();
        this.intAnalyser.fftSize = 1024;
        this.intAnalyser.smoothingTimeConstant = 0.55;
        // Analyze ONLY — never connect to ctx.destination (zero speaker echo!)
        src.connect(this.intAnalyser);

        audioTracks[0].onended = () => {
          this.stopInternalAudio();
          this._emit("IDLE", "Internal audio sharing stopped.", { intPaused: false });
        };

        this.intRunning = true;
        this.intPaused = false;
        this.intHistory = [];
        this._startInternalRecorder(audioOnly);
        this._startLoop();
        return { ok: true };
      } catch (err) {
        return { ok: false, error: err && err.name ? err.name : String(err) };
      }
    }

    pauseInternalAudio() {
      if (!this.intRunning || this.intPaused) return;
      this.intPaused = true;
      this._discardCurrentChunk = true;
      this.intChunkActive = false;
      if (this.intChunkTimer) {
        clearTimeout(this.intChunkTimer);
        this.intChunkTimer = null;
      }
      if (this.intStopTimer) {
        clearTimeout(this.intStopTimer);
        this.intStopTimer = null;
      }
      if (this.intRecorder && this.intRecorder.state === "recording") {
        try { this.intRecorder.stop(); } catch (_) {}
      }
      this.intRecorder = null;
      this._chunkSawSpeech = false;
      this._emit("INTERNAL_PAUSED", "Internal audio paused — speak to interrupt.", {
        activeSource: this.extRunning ? "EXTERNAL" : "NONE",
        intPaused: true,
        intSpeech: false,
      });
    }

    resumeInternalAudio() {
      if (!this.intRunning || !this.intPaused || !this.intStream) return;
      this.intPaused = false;
      this._discardCurrentChunk = false;
      this.intHistory = [];
      this.lastIntSpeechMs = 0;
      this._startInternalRecorder(this.intStream);
      this._emit("IDLE", "Internal audio resumed — listening live.", {
        activeSource: "NONE",
        intPaused: false,
      });
    }

    _startInternalRecorder(stream) {
      if (!this.onInternalChunk || typeof MediaRecorder === "undefined") return;
      this.intChunkActive = true;
      const recordCycle = () => {
        if (!this.intRunning || !this.intChunkActive || this.intPaused) return;
        let rec;
        try {
          const mime = this._pickMime();
          rec = mime ? new MediaRecorder(stream, { mimeType: mime }) : new MediaRecorder(stream);
        } catch (_) {
          return;
        }
        const chunks = [];
        this._chunkSawSpeech = false;
        this._chunkStartedMs = performance.now();
        this._lastIntSpeechInChunkMs = 0;
        this._chunkWasInterrupted = false;
        this._discardCurrentChunk = false;

        rec.ondataavailable = (e) => {
          if (e.data && e.data.size > 0) chunks.push(e.data);
        };
        rec.onstop = () => {
          const sawSpeech = this._chunkSawSpeech;
          const interrupted = this._chunkWasInterrupted;
          const discard = this._discardCurrentChunk;
          const extNow = this.mode === "INTERVENTION" || this.mode === "EXTERNAL_SPEECH";
          if (
            chunks.length &&
            !discard &&
            !this.intPaused &&
            !interrupted &&
            !extNow &&
            sawSpeech &&
            this.onInternalChunk
          ) {
            this.onInternalChunk(new Blob(chunks, { type: rec.mimeType || "audio/webm" }));
          }
          if (this.intRunning && this.intChunkActive && !this.intPaused) {
            this.intChunkTimer = setTimeout(recordCycle, 40);
          }
        };
        this.intRecorder = rec;
        try {
          rec.start();
          this.intStopTimer = setTimeout(() => {
            if (rec.state === "recording") {
              try { rec.stop(); } catch (_) {}
            }
          }, this.chunkMs);
        } catch (_) {}
      };
      recordCycle();
    }

    stopInternalAudio() {
      this.intRunning = false;
      this.intPaused = false;
      this.intChunkActive = false;
      this._discardCurrentChunk = true;
      if (this.intChunkTimer) {
        clearTimeout(this.intChunkTimer);
        this.intChunkTimer = null;
      }
      if (this.intStopTimer) {
        clearTimeout(this.intStopTimer);
        this.intStopTimer = null;
      }
      if (this.intRecorder && this.intRecorder.state === "recording") {
        try { this.intRecorder.stop(); } catch (_) {}
      }
      this.intRecorder = null;
      if (this.intStream) {
        this.intStream.getTracks().forEach((t) => t.stop());
        this.intStream = null;
      }
      this.intAnalyser = null;
      this.intSmooth = 0;
      this.intHistory = [];
      this._chunkSawSpeech = false;
      this._chunkWasInterrupted = false;
      this._maybeStopLoop();
    }

    _analyze(analyser, history, isInternal) {
      if (!analyser || !this.ctx) return { rms: 0, speechRatio: 0, variance: 0, isSpeech: false, isMusic: false };
      const freq = new Uint8Array(analyser.frequencyBinCount);
      const time = new Uint8Array(analyser.fftSize);
      analyser.getByteFrequencyData(freq);
      analyser.getByteTimeDomainData(time);

      let sumSq = 0;
      for (let i = 0; i < time.length; i++) {
        const v = (time[i] - 128) / 128;
        sumSq += v * v;
      }
      const rms = Math.sqrt(sumSq / time.length);

      const binHz = this.ctx.sampleRate / analyser.fftSize;
      let speechE = 0;
      let totalE = 0;
      for (let i = 1; i < freq.length; i++) {
        const hz = i * binHz;
        const e = freq[i] * freq[i];
        totalE += e;
        if (hz >= 300 && hz <= 3400) speechE += e;
      }
      const speechRatio = totalE > 1 ? speechE / totalE : 0;

      history.push(rms);
      if (history.length > 45) history.shift();
      const mean = history.reduce((a, b) => a + b, 0) / history.length;
      const variance = history.reduce((a, b) => a + (b - mean) * (b - mean), 0) / history.length;

      // Tuned for both laptop mics and softer YouTube/tab Hindi & Odia audio
      const loudEnough = isInternal ? rms > 0.0085 : rms > 0.013;
      const minRatio = isInternal ? 0.25 : 0.30;
      const minVar = isInternal ? 0.00005 : 0.00008;
      const strongRms = isInternal ? 0.026 : 0.032;
      const isSpeech = loudEnough && speechRatio >= minRatio && (variance >= minVar || rms > strongRms);
      const isMusic = loudEnough && !isSpeech;
      return { rms, speechRatio, variance, isSpeech, isMusic };
    }

    _startLoop() {
      if (this.rafId) return;
      const tick = () => {
        if (!this.extRunning && !this.intRunning) {
          this.rafId = null;
          return;
        }
        const now = performance.now();
        const ext = this._analyze(this.extAnalyser, this.extHistory, false);
        const intl = this.intPaused
          ? { rms: 0, speechRatio: 0, variance: 0, isSpeech: false, isMusic: false }
          : this._analyze(this.intAnalyser, this.intHistory, true);

        this.extSmooth = this.extSmooth * 0.72 + ext.rms * 0.28;
        this.intSmooth = this.intSmooth * 0.72 + intl.rms * 0.28;

        const extValidSpeech = ext.isSpeech && !(intl.rms > 0.06 && ext.rms < intl.rms * 0.65);

        if (extValidSpeech) {
          this.lastExtSpeechMs = now;
          this._extChunkSawSpeech = true;
          this._extLastSpeechInChunkMs = now;
          if (this.intRunning && !this.intPaused) this._chunkWasInterrupted = true;
        }
        // Early snappy utterance flush: if user finished speaking and paused ~600ms, send chunk immediately!
        if (
          this.extRunning &&
          this.extRecorder &&
          this.extRecorder.state === "recording" &&
          this._extChunkSawSpeech &&
          this._extLastSpeechInChunkMs > 0 &&
          now - this._extLastSpeechInChunkMs > 600 &&
          now - this._extChunkStartedMs > 550
        ) {
          if (this.extStopTimer) {
            clearTimeout(this.extStopTimer);
            this.extStopTimer = null;
          }
          try { this.extRecorder.stop(); } catch (_) {}
        }

        if (intl.isSpeech && !this.intPaused) {
          this.lastIntSpeechMs = now;
          this._chunkSawSpeech = true;
          this._lastIntSpeechInChunkMs = now;
        }
        // Early snappy flush for internal YouTube/tab audio on ~460ms pause -> cuts latency nearly in half!
        if (
          this.intRunning &&
          !this.intPaused &&
          this.intRecorder &&
          this.intRecorder.state === "recording" &&
          this._chunkSawSpeech &&
          this._lastIntSpeechInChunkMs > 0 &&
          now - this._lastIntSpeechInChunkMs > 460 &&
          now - this._chunkStartedMs > 550
        ) {
          if (this.intStopTimer) {
            clearTimeout(this.intStopTimer);
            this.intStopTimer = null;
          }
          try { this.intRecorder.stop(); } catch (_) {}
        }

        const extActive = now - this.lastExtSpeechMs < this.hangTimeMs && this.extRunning;
        const intActive = now - this.lastIntSpeechMs < 750 && this.intRunning && !this.intPaused;

        let newMode = "IDLE";
        let message = this.extRunning
          ? "Offline mic listening…"
          : (this.intRunning && !this.intPaused ? "Listening to internal audio…" : "Listening…");
        let activeSource = "NONE";

        if (this.intPaused && !extActive) {
          newMode = "INTERNAL_PAUSED";
          activeSource = "NONE";
          message = this.extRunning ? "Offline mic ready (internal audio paused)" : "Internal audio paused — speak to interrupt.";
        } else if (extActive && intActive) {
          newMode = "INTERVENTION";
          activeSource = "EXTERNAL";
          message = "Your mic is active (internal audio paused for you)";
        } else if (extActive) {
          newMode = "EXTERNAL_SPEECH";
          activeSource = "EXTERNAL";
          message = "Listening to your voice (offline)…";
        } else if (intActive) {
          newMode = "INTERNAL_SPEECH";
          activeSource = "INTERNAL";
          message = "Catching internal audio live…";
        } else if (intl.isMusic || ext.isMusic) {
          newMode = "MUSIC_IGNORED";
          activeSource = "NONE";
          message = "Music / steady noise detected — ignored";
        }

        const changed = newMode !== this.mode;
        this.mode = newMode;
        if (changed || now - this._lastEmitMs > 220) {
          this._lastEmitMs = now;
          this._emit(newMode, message, {
            activeSource,
            extLevel: this.extSmooth,
            intLevel: this.intSmooth,
            isMusic: newMode === "MUSIC_IGNORED",
            extSpeech: extActive,
            intSpeech: intActive,
            intPaused: this.intPaused,
          });
        }

        this.rafId = requestAnimationFrame(tick);
      };
      this.rafId = requestAnimationFrame(tick);
    }

    _maybeStopLoop() {
      if (!this.extRunning && !this.intRunning && this.rafId) {
        cancelAnimationFrame(this.rafId);
        this.rafId = null;
        this.mode = "IDLE";
      }
    }

    _emit(mode, message, extra = {}) {
      if (this.onState) {
        this.onState(Object.assign({ mode, message }, extra));
      }
    }

    dispose() {
      this.stopExternalMic();
      this.stopInternalAudio();
      if (this.ctx) {
        this.ctx.close().catch(() => {});
        this.ctx = null;
      }
    }
  }

  global.SambhavAvatarAudioArbiter = AudioArbiter;
})(window);
