#!/usr/bin/env python3
"""
Persistent Local Whisper Transcription Server for Sambhav Avatar
----------------------------------------------------------------
Keeps faster-whisper ("small", cpu, int8) warm in RAM on http://127.0.0.1:8765
so real-time YouTube / internal tab audio chunks transcribe in ~0.5-1.5s instead
of reloading the 460MB model on every single chunk.

Endpoints:
  GET  /health      -> {"ok": true, "ready": true, "model": "small"}
  POST /transcribe  -> JSON {"path": "...", "lang": "auto|en|hi|or"}
"""
import json
import os
import pathlib
import sys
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


def transcribe_file(audio_path: pathlib.Path, lang: str = "auto"):
    if not audio_path.exists():
        return {"success": False, "available": True, "error": "Audio file missing"}
    try:
        t0 = time.time()
        audio = decode_audio_16k(audio_path)
        if audio.size < 1600:
            return {"success": True, "available": True, "text": "", "language": lang, "probability": 0.0, "ms": 0}
        # Skip near-silent chunks quickly
        peak = float(abs(audio).max()) if audio.size else 0.0
        if peak < 0.015:
            return {"success": True, "available": True, "text": "", "language": lang, "probability": 0.0, "ms": int((time.time() - t0) * 1000)}

        model = get_model()
        language_arg = None if lang in ("auto", "") else lang.split("-")[0]
        with _transcribe_lock:
            segments, info = model.transcribe(
                audio,
                language=language_arg,
                vad_filter=True,
                vad_parameters=dict(min_silence_duration_ms=250, speech_pad_ms=150),
                beam_size=1,
                condition_on_previous_text=False,
                no_speech_threshold=0.6,
            )
            text = " ".join(seg.text.strip() for seg in segments if seg.text.strip()).strip()
        return {
            "success": True,
            "available": True,
            "text": text,
            "language": info.language,
            "probability": round(float(info.language_probability), 3),
            "ms": int((time.time() - t0) * 1000),
            "daemon": True,
        }
    except Exception as e:
        return {"success": False, "available": True, "error": str(e)}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        return  # quiet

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
            lang = str(data.get("lang", "auto"))
            res = transcribe_file(audio_path, lang)
            self._send(200, res)
        except Exception as e:
            self._send(500, {"success": False, "available": True, "error": str(e)})


def main():
    # Preload model immediately so the very first chunk is instant
    get_model()
    srv = ThreadingHTTPServer((HOST, PORT), Handler)
    print(f"[whisper_server] Listening on http://{HOST}:{PORT}", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
