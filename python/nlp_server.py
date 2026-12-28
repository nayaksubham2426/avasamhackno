#!/usr/bin/env python3
"""
Persistent Offline Python ML NLP Server for Sambhav Avatar
----------------------------------------------------------
Loads python/models/isl_nlp_model.joblib (trained by python/train_nlp.py)
and serves calibrated ISL concept predictions on http://127.0.0.1:8766
in ~2-5 ms, 100% offline (laptop & Raspberry Pi ready!).

Endpoints:
  GET  /health  -> { ok, ready, model_name, classes }
  POST /predict -> { text, lang } -> { concept, confidence, top3, is_oov, back_translation, ms }
"""
import json
import os
import pathlib
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import joblib
from nltk.tokenize import RegexpTokenizer

os.environ.setdefault("PYTHONIOENCODING", "utf-8")

HOST = "127.0.0.1"
PORT = 8766
MODEL_PATH = pathlib.Path(__file__).resolve().parent / "models" / "isl_nlp_model.joblib"

_TOKENIZER = RegexpTokenizer(r"[\u0900-\u097F\u0B00-\u0B7FA-Za-z0-9']+")
_FILLERS = {"um", "uh", "hmm", "er", "erm", "matlab", "मतलब", "ଆରେ", "अरे"}

# Human-readable back-translation phrases for hearing-speaker audio verification (TTS)
_BACK_TRANSLATION = {
    "GOOD MORNING": "Good morning",
    "GOOD AFTERNOON": "Good afternoon",
    "THANK YOU": "Thank you",
    "ARE YOU FINE": "Are you fine?",
    "DONT UNDERSTAND": "I don't understand",
    "WHAT IS YOUR NAME": "What is your name?",
    "I AM GOING TO SCHOOL": "I am going to school",
    "NAMASTE": "Namaste",
    "HELLO": "Hello",
    "BYE": "Goodbye",
    "WELCOME": "Welcome",
    "SORRY": "Sorry",
    "FOOD": "Food",
    "WANT": "Want",
    "I": "I",
    "ME": "Me",
    "YOU": "You",
    "GO": "Go",
    "HOME": "Home",
    "PERSON": "Person",
    "TIME": "Time",
    "HOSPITAL": "Hospital",
    "WAIT": "Wait",
    "GOOD": "Good",
    "BAD": "Bad",
    "CORRECT": "Correct",
    "WRONG": "Wrong",
    "YES": "Yes",
    "NO": "No",
    "DONT": "Don't",
    "UNDERSTAND": "Understand",
    "WHAT": "What",
    "HOW": "How",
    "MUSIC": "Music is playing",
    "LOVE": "Love",
    "HAPPY": "Happy",
    "SAD": "Sad",
    "SLEEP": "Sleep",
    "WATER": "Water",
    "FORGET": "I forgot",
    "AGAIN": "Again",
    "PLACE": "Place",
    "SHARE": "Share",
    "BUSY": "I am busy",
    "PLEASE": "Please",
    "LEARN": "Learn",
    "REMEMBER": "Remember",
    "PAY ATTENTION": "Pay attention",
    "WORK": "Work",
    "START": "Start",
}

_bundle = None
_e5 = None
_lock = threading.Lock()


def normalize_text(text: str) -> str:
    s = str(text or "").strip().lower().replace("’", "'").replace("।", " ")
    toks = [t for t in _TOKENIZER.tokenize(s) if t not in _FILLERS]
    return " ".join(toks)


def get_e5():
    global _e5
    if _e5 is None:
        with _lock:
            if _e5 is None:
                try:
                    import sys
                    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
                    from semantic_e5 import SemanticE5Matcher
                    m = SemanticE5Matcher()
                    if m.ready:
                        _e5 = m
                        print(f"[nlp_server] Loaded pre-trained multilingual-e5-small ONNX ({len(m.labels)} concepts)", flush=True)
                except Exception as e:
                    print(f"[nlp_server] E5 unavailable, using TF-IDF fallback: {e}", flush=True)
    return _e5


def get_bundle():
    global _bundle
    if _bundle is None:
        with _lock:
            if _bundle is None and MODEL_PATH.exists():
                _bundle = joblib.load(MODEL_PATH)
                print(
                    f"[nlp_server] Loaded {_bundle.get('model_name')} "
                    f"({len(_bundle.get('classes', []))} classes) from {MODEL_PATH.name}",
                    flush=True,
                )
    return _bundle


def predict_text(raw_text: str, lang: str = "auto", threshold: float = 0.812):
    t0 = time.time()
    norm = normalize_text(raw_text)
    if not norm:
        return {"success": True, "available": True, "empty": True, "concept": None, "confidence": 0.0, "is_oov": True, "top3": [], "ms": 0.0}

    # 1) Primary: Pre-trained multilingual-e5-small ONNX Transformer (understands 100+ languages semantically!)
    e5 = get_e5()
    if e5 is not None:
        res_e5 = e5.predict(norm, threshold=threshold)
        if res_e5:
            top3 = res_e5["top3"]
            s1 = top3[0]["confidence"]
            s2 = top3[1]["confidence"] if len(top3) > 1 else 0.0
            gap = s1 - s2
            is_oov = (s1 < threshold) or (gap < 0.007 and s1 < 0.84)
            concept = top3[0]["concept"] if not is_oov else None
            ms = round((time.time() - t0) * 1000.0, 2)
            return {
                "success": True,
                "available": True,
                "empty": False,
                "input": raw_text,
                "normalized": norm,
                "language": lang,
                "model": "multilingual-e5-small-onnx",
                "concept": concept,
                "confidence": s1,
                "gap": round(gap, 4),
                "is_oov": is_oov,
                "top3": top3,
                "back_translation": _BACK_TRANSLATION.get(concept, "") if concept else "",
                "ms": ms,
            }

    # 2) Fallback: Trained TF-IDF LogisticRegression model
    bundle = get_bundle()
    if bundle is None:
        return {"success": False, "available": False, "error": "Model missing — run python python/train_nlp.py"}
    pipe = bundle["pipeline"]
    classes = bundle["classes"]

    if hasattr(pipe, "predict_proba"):
        probs = pipe.predict_proba([norm])[0]
        order = probs.argsort()[::-1][:3]
        top3 = [{"concept": str(classes[i]), "confidence": round(float(probs[i]), 4)} for i in order]
        best = top3[0]
        is_oov = best["confidence"] < 0.28
    else:
        pred = str(pipe.predict([norm])[0])
        best = {"concept": pred, "confidence": 0.75}
        top3 = [best]
        is_oov = False

    ms = round((time.time() - t0) * 1000.0, 2)
    concept = best["concept"] if not is_oov else None
    return {
        "success": True,
        "available": True,
        "empty": False,
        "input": raw_text,
        "normalized": norm,
        "language": lang,
        "model": bundle.get("model_name"),
        "concept": concept,
        "confidence": best["confidence"],
        "is_oov": is_oov,
        "top3": top3,
        "back_translation": _BACK_TRANSLATION.get(concept, "") if concept else "",
        "ms": ms,
    }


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
            e5 = get_e5()
            b = get_bundle()
            self._send(200, {
                "ok": (e5 is not None) or (b is not None),
                "ready": (e5 is not None) or (b is not None),
                "model": "multilingual-e5-small-onnx" if e5 is not None else (b.get("model_name") if b else None),
                "fallback": b.get("model_name") if b else None,
                "classes": len(e5.labels) if e5 is not None else (len(b.get("classes", [])) if b else 0),
            })
        else:
            self._send(404, {"ok": False, "error": "Not found"})

    def do_POST(self):
        if not self.path.startswith("/predict"):
            self._send(404, {"success": False, "error": "Not found"})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length) if length > 0 else b"{}"
            data = json.loads(raw.decode("utf-8"))
            res = predict_text(
                str(data.get("text", "")),
                str(data.get("lang", "auto")),
                float(data.get("threshold", 0.812)),
            )
            self._send(200, res)
        except Exception as e:
            self._send(500, {"success": False, "available": True, "error": str(e)})


def main():
    get_e5()
    get_bundle()
    srv = ThreadingHTTPServer((HOST, PORT), Handler)
    print(f"[nlp_server] Listening on http://{HOST}:{PORT}", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
