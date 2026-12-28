#!/usr/bin/env python3
"""
Persistent Local Whisper Transcription Server for Sambhav Avatar
----------------------------------------------------------------
Keeps faster-whisper ("tiny", cpu, int8) warm in RAM on http://127.0.0.1:8765
for offline fallback mic & real-time YouTube / tab-audio signing.

Anti-hallucination & anti-loop safeguards:
  - No initial_prompt (prevents Whisper tiny from parroting prompt words like "time"/"nahin").
  - repetition_penalty=1.25 + compression_ratio_threshold=1.8 kills "par par par" loops.
  - Strict foreign-script & repeated-word rejection.
  - "en" / "auto" -> locked to English ("en"), Latin only.
  - "hi"          -> locked to Hindi ("hi"), Devanagari + Latin only.
  - "or"          -> Whisper tiny has no native "or" code; uses "en" phonetic Latin.
"""
import json
import os
import pathlib
import re
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

os.environ.setdefault("PYTHONIOENCODING", "utf-8")
os.environ.setdefault("HF_HOME", r"C:\Users\DELL\.cache\huggingface")

MODEL_NAME = "tiny"
HOST = "127.0.0.1"
PORT = 8765

_model = None
_model_lock = threading.Lock()
_transcribe_lock = threading.Lock()

_BAD_SCRIPT_RE = re.compile(
    r"[\u0400-\u04FF\u0590-\u05FF\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF"
    r"\u0E00-\u0E7F\u3040-\u30FF\u3400-\u4DBF\u4E00-\u9FFF\uAC00-\uD7AF"
    r"\uFB50-\uFDFF\uFE70-\uFEFF]"
)

_STOP_HALLUCINATIONS = {
    "", "mbc", "amara", "subtitles by", "thanks for watching",
    "thank you for watching", "oh no", "la", "la la", "music",
    "applause", "subscribe", "like and subscribe", "oh my god",
}


def resolve_lang(raw_lang: str) -> str:
    code = (raw_lang or "en").strip().lower().split("-")[0]
    if code in ("hi", "or"):
        return "hi"
    return "en"


def _has_repetition_loop(text: str) -> bool:
    words = [re.sub(r"[^\u0900-\u097Fa-zA-Z0-9]", "", w.lower()) for w in text.split()]
    words = [w for w in words if w]
    if len(words) >= 3:
        # Reject if the same word repeats 3+ times total when dominant (e.g. "par par par", "nahin nahin nahin")
        counts = {}
        for w in words:
            counts[w] = counts.get(w, 0) + 1
        top = max(counts.values())
        if top >= 3 and top / len(words) >= 0.55:
            return True
        # Reject 2+ consecutive identical words when short
        consec = 1
        for i in range(1, len(words)):
            if words[i] == words[i - 1]:
                consec += 1
                if consec >= 3:
                    return True
            else:
                consec = 1
    # Collapse simple double-word stutter ("time time" -> check below)
    return False


def sanitize_text(text: str, eff_lang: str) -> str:
    if not text:
        return ""
    # Reject immediately if >15% of letters are foreign garbage scripts (Chinese/Arabic/Korean/Russian/etc.)
    bad_hits = _BAD_SCRIPT_RE.findall(text)
    alpha_all = re.findall(r"[^\W\d_]", text)
    if bad_hits and alpha_all and (len(bad_hits) / len(alpha_all)) > 0.15:
        return ""
    # Strip any stray foreign characters while preserving valid Devanagari / Odia / Latin words
    text = _BAD_SCRIPT_RE.sub(" ", text)
    if eff_lang == "en":
        cleaned = re.sub(r"[^A-Za-z0-9\s.,?!'\-:]", "", text)
    else:
        cleaned = re.sub(r"[^\u0900-\u097F\u0B00-\u0B7FA-Za-z0-9\s.,?!'\-:।]", "", text)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    if _has_repetition_loop(cleaned):
        return ""
    # Collapse adjacent duplicate words ("time time" -> "time")
    raw_words = cleaned.split()
    dedup = []
    for w in raw_words:
        if dedup and dedup[-1].lower().strip(".,!?") == w.lower().strip(".,!?"):
            continue
        dedup.append(w)
    cleaned = " ".join(dedup)
    low = cleaned.lower().strip(".,!? ")
    if low in _STOP_HALLUCINATIONS:
        return ""
    if len(re.findall(r"[\u0900-\u097F\u0B00-\u0B7FA-Za-z0-9]", cleaned)) < 2:
        return ""
    return cleaned


def get_model():
    global _model
    if _model is None:
        with _model_lock:
            if _model is None:
                from faster_whisper import WhisperModel
                t0 = time.time()
                _model = WhisperModel(MODEL_NAME, device="cpu", compute_type="int8", cpu_threads=4, num_workers=1)
                print(f"[whisper_server] Loaded {MODEL_NAME} (int8 CPU) in {time.time() - t0:.2f}s", flush=True)
    return _model


def decode_audio_16k(path: pathlib.Path):
    import av
    import numpy as np

    container = av.open(str(path))
    try:
        resampler = av.AudioResampler(format="s16", layout="mono", rate=16000)
        chunks = []
        for frame in container.decode(audio=0):
            for out in resampler.resample(frame):
                chunks.append(out.to_ndarray().reshape(-1))
        for out in resampler.resample(None):
            chunks.append(out.to_ndarray().reshape(-1))
    finally:
        container.close()

    if not chunks:
        return np.zeros((0,), dtype=np.float32)
    return np.concatenate(chunks).astype(np.float32) / 32768.0


def transcribe_file(audio_path: pathlib.Path, lang: str = "en"):
    if not audio_path.exists():
        return {"success": False, "available": True, "error": "Audio file missing"}
    try:
        t0 = time.time()
        eff_lang = resolve_lang(lang)
        is_indic = eff_lang == "hi"
        audio = decode_audio_16k(audio_path)
        if audio.size < 2400:
            return {"success": True, "available": True, "text": "", "language": eff_lang, "probability": 0.0, "ms": 0}
        peak = float(abs(audio).max()) if audio.size else 0.0
        # Reject quiet background songs, TV, and room hum (real voice peaks ~0.20-0.95)
        if peak < 0.06:
            return {"success": True, "available": True, "text": "", "language": eff_lang, "probability": 0.0, "ms": int((time.time() - t0) * 1000)}

        # Normalize modest speech up cleanly without boosting background noise
        if 0.06 <= peak < 0.25:
            gain = min(0.65 / peak, 3.2)
            audio = (audio * gain).clip(-1.0, 1.0)

        model = get_model()
        with _transcribe_lock:
            segments, info = model.transcribe(
                audio,
                language=eff_lang,
                task="transcribe",
                vad_filter=False,
                without_timestamps=True,
                beam_size=1,
                best_of=1,
                temperature=0.0,
                repetition_penalty=1.22,
                compression_ratio_threshold=2.2 if is_indic else 1.85,
                condition_on_previous_text=False,
                no_speech_threshold=0.62 if is_indic else 0.58,
            )
            parts = []
            dropped = []
            max_nsp = 0.65 if is_indic else 0.58
            min_alp = -1.65 if is_indic else -1.00
            max_cr = 2.25 if is_indic else 2.00
            for seg in segments:
                nsp = getattr(seg, "no_speech_prob", 0.0) or 0.0
                alp = getattr(seg, "avg_logprob", 0.0) or 0.0
                cr = getattr(seg, "compression_ratio", 0.0) or 0.0
                stxt = (seg.text or "").strip()
                if nsp > max_nsp or alp < min_alp or cr > max_cr:
                    if stxt:
                        dropped.append(f"{stxt!r}(nsp={nsp:.2f},alp={alp:.2f},cr={cr:.2f})")
                    continue
                if stxt:
                    parts.append(stxt)
            raw_text = " ".join(parts).strip()
        text = sanitize_text(raw_text, eff_lang)
        ms = int((time.time() - t0) * 1000)
        drop_info = f" dropped=[{'; '.join(dropped)}]" if dropped else ""
        print(f"[whisper] lang={lang}->{eff_lang} peak={peak:.3f} ms={ms} raw={raw_text!r} out={text!r}{drop_info}", flush=True)
        return {
            "success": True,
            "available": True,
            "text": text,
            "language": eff_lang,
            "probability": round(float(info.language_probability), 3),
            "ms": ms,
            "daemon": True,
        }
    except Exception as e:
        return {"success": False, "available": True, "error": str(e)}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        return

    def _send(self, code, payload):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path.startswith("/health"):
            self._send(200, {"ok": True, "ready": _model is not None, "model": MODEL_NAME})
        else:
            self._send(404, {"ok": False, "error": "Not found"})

    def do_POST(self):
        if not self.path.startswith("/transcribe"):
            self._send(404, {"success": False, "error": "Not found"})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length) if length > 0 else b"{}"
            data = json.loads(raw.decode("utf-8"))
            audio_path = pathlib.Path(data.get("path", ""))
            lang = str(data.get("lang", "en"))
            res = transcribe_file(audio_path, lang)
            self._send(200, res)
        except Exception as e:
            self._send(500, {"success": False, "available": True, "error": str(e)})


def main():
    get_model()
    srv = ThreadingHTTPServer((HOST, PORT), Handler)
    print(f"[whisper_server] Listening on http://{HOST}:{PORT}", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
