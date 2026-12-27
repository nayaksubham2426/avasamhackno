#!/usr/bin/env python3
"""
Persistent Local Whisper Transcription Server for Sambhav Avatar
----------------------------------------------------------------
Keeps faster-whisper ("tiny", cpu, int8) warm in RAM on http://127.0.0.1:8765
for 100% offline real-time mic & tab-audio signing.

Language & script safety:
  - Never uses unconstrained auto-detect (which misclassifies short Indian-English
    clips as Chinese/Arabic/Persian on Whisper tiny).
  - "en" / "auto" -> locked to English ("en"), Latin characters only.
  - "hi"          -> locked to Hindi ("hi"), Devanagari + Latin only.
  - "or"          -> Whisper tiny has no native "or" code; uses "en" phonetic
                     Latin transcription so it feeds directly into our 730+ Roman Odia
                     lexicon forms without throwing errors or outputting garbage script.
  - Filters low-confidence / high no_speech_prob hallucinations.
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

# Reject foreign-script hallucinations (Arabic/Persian/Urdu, CJK/Chinese/Japanese, Korean, Cyrillic, Thai, Hebrew, etc.)
_BAD_SCRIPT_RE = re.compile(
    r"[\u0400-\u04FF\u0590-\u05FF\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF"
    r"\u0E00-\u0E7F\u3040-\u30FF\u3400-\u4DBF\u4E00-\u9FFF\uAC00-\uD7AF"
    r"\uFB50-\uFDFF\uFE70-\uFEFF]"
)

_EN_PROMPT = (
    "Hello, namaste, good morning, good afternoon, thank you, sorry, welcome, bye, "
    "food, home, hospital, doctor, school, college, university, time, wait, want, "
    "understand, yes, no, correct, wrong, what is your name, how are you, are you fine."
)
_HI_PROMPT = (
    "नमस्ते, हेलो, गुड मॉर्निंग, धन्यवाद, माफ कीजिए, स्वागत, खाना, घर, डॉक्टर, "
    "अस्पताल, स्कूल, कॉलेज, समय, रुको, चाहिए, समझ, हाँ, नहीं, सही, गलत, क्या, कैसे।"
)


def resolve_lang(raw_lang: str):
    code = (raw_lang or "en").strip().lower().split("-")[0]
    if code == "hi":
        return "hi", _HI_PROMPT
    # Both "en", "auto", "", and "or" (unsupported in Whisper tiny) lock to "en"
    # so output is ALWAYS clean Latin text (never Chinese/Arabic/Persian/error).
    return "en", _EN_PROMPT


def sanitize_text(text: str, eff_lang: str) -> str:
    if not text:
        return ""
    if _BAD_SCRIPT_RE.search(text):
        return ""
    if eff_lang == "en":
        # Allow ASCII Latin, digits, spaces, and basic punctuation only
        cleaned = re.sub(r"[^A-Za-z0-9\s.,?!'\-:]", "", text)
    else:
        # Allow Devanagari + Latin + digits + basic punctuation
        cleaned = re.sub(r"[^\u0900-\u097FA-Za-z0-9\s.,?!'\-:।]", "", text)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    # Drop classic empty-noise hallucinations
    low = cleaned.lower().strip(".,!? ")
    if low in {"", "you", "bye", "mbc", "amara", "subtitles by", "thanks for watching", "thank you for watching"}:
        return ""
    # Require at least 2 alphanumeric chars
    if len(re.findall(r"[\u0900-\u097FA-Za-z0-9]", cleaned)) < 2:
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
        eff_lang, prompt = resolve_lang(lang)
        audio = decode_audio_16k(audio_path)
        if audio.size < 1600:
            return {"success": True, "available": True, "text": "", "language": eff_lang, "probability": 0.0, "ms": 0}
        peak = float(abs(audio).max()) if audio.size else 0.0
        if peak < 0.015:
            return {"success": True, "available": True, "text": "", "language": eff_lang, "probability": 0.0, "ms": int((time.time() - t0) * 1000)}

        model = get_model()
        with _transcribe_lock:
            segments, info = model.transcribe(
                audio,
                language=eff_lang,
                task="transcribe",
                initial_prompt=prompt,
                vad_filter=True,
                vad_parameters=dict(min_silence_duration_ms=250, speech_pad_ms=150),
                beam_size=1,
                temperature=0.0,
                condition_on_previous_text=False,
                no_speech_threshold=0.65,
            )
            parts = []
            for seg in segments:
                nsp = getattr(seg, "no_speech_prob", 0.0) or 0.0
                alp = getattr(seg, "avg_logprob", 0.0) or 0.0
                if nsp > 0.65 or alp < -1.25:
                    continue
                if seg.text and seg.text.strip():
                    parts.append(seg.text.strip())
            raw_text = " ".join(parts).strip()
        text = sanitize_text(raw_text, eff_lang)
        return {
            "success": True,
            "available": True,
            "text": text,
            "language": eff_lang,
            "probability": round(float(info.language_probability), 3),
            "ms": int((time.time() - t0) * 1000),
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
