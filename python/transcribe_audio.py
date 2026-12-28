#!/usr/bin/env python3
"""
Local Whisper CLI Fallback for Sambhav Avatar (Offline EN / HI / Roman Odia)
"""
import json
import pathlib
import re
import sys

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
    return "hi" if (raw_lang or "en").strip().lower().split("-")[0] in ("hi", "or") else "en"


def _has_repetition_loop(text: str) -> bool:
    words = [re.sub(r"[^\u0900-\u097Fa-zA-Z0-9]", "", w.lower()) for w in text.split()]
    words = [w for w in words if w]
    if len(words) >= 3:
        counts = {}
        for w in words:
            counts[w] = counts.get(w, 0) + 1
        if max(counts.values()) >= 3 and max(counts.values()) / len(words) >= 0.55:
            return True
    return False


def sanitize_text(text: str, eff_lang: str) -> str:
    if not text:
        return ""
    bad_hits = _BAD_SCRIPT_RE.findall(text)
    alpha_all = re.findall(r"[^\W\d_]", text)
    if bad_hits and alpha_all and (len(bad_hits) / len(alpha_all)) > 0.15:
        return ""
    text = _BAD_SCRIPT_RE.sub(" ", text)
    if eff_lang == "en":
        cleaned = re.sub(r"[^A-Za-z0-9\s.,?!'\-:]", "", text)
    else:
        cleaned = re.sub(r"[^\u0900-\u097F\u0B00-\u0B7FA-Za-z0-9\s.,?!'\-:।]", "", text)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    if _has_repetition_loop(cleaned):
        return ""
    dedup = []
    for w in cleaned.split():
        if dedup and dedup[-1].lower().strip(".,!?") == w.lower().strip(".,!?"):
            continue
        dedup.append(w)
    cleaned = " ".join(dedup)
    if cleaned.lower().strip(".,!? ") in _STOP_HALLUCINATIONS:
        return ""
    return cleaned if len(re.findall(r"[\u0900-\u097F\u0B00-\u0B7FA-Za-z0-9]", cleaned)) >= 2 else ""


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


def main():
    if len(sys.argv) < 2:
        print(json.dumps({"success": False, "available": False, "error": "No audio file path supplied"}))
        return
    audio_path = pathlib.Path(sys.argv[1])
    eff_lang = resolve_lang(sys.argv[2] if len(sys.argv) > 2 else "en")
    is_indic = eff_lang == "hi"
    if not audio_path.exists():
        print(json.dumps({"success": False, "available": False, "error": "Audio file missing"}))
        return
    try:
        from faster_whisper import WhisperModel
    except Exception:
        print(json.dumps({"success": False, "available": False, "hint": "Install faster-whisper"}))
        return
    try:
        audio = decode_audio_16k(audio_path)
        if audio.size < 2400:
            print(json.dumps({"success": True, "available": True, "text": "", "language": eff_lang, "probability": 0.0}))
            return
        peak = float(abs(audio).max()) if audio.size else 0.0
        if peak < 0.06:
            print(json.dumps({"success": True, "available": True, "text": "", "language": eff_lang, "probability": 0.0}))
            return
        if 0.06 <= peak < 0.25:
            audio = (audio * min(0.65 / peak, 3.2)).clip(-1.0, 1.0)
        model = WhisperModel("tiny", device="cpu", compute_type="int8", cpu_threads=4, num_workers=1)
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
        max_nsp = 0.65 if is_indic else 0.58
        min_alp = -1.65 if is_indic else -1.00
        max_cr = 2.25 if is_indic else 2.00
        parts = []
        for seg in segments:
            if (getattr(seg, "no_speech_prob", 0.0) or 0.0) > max_nsp or (getattr(seg, "avg_logprob", 0.0) or 0.0) < min_alp or (getattr(seg, "compression_ratio", 0.0) or 0.0) > max_cr:
                continue
            if seg.text and seg.text.strip():
                parts.append(seg.text.strip())
        text = sanitize_text(" ".join(parts).strip(), eff_lang)
        print(json.dumps({
            "success": True,
            "available": True,
            "text": text,
            "language": eff_lang,
            "probability": round(float(info.language_probability), 3),
        }, ensure_ascii=False))
    except Exception as e:
        print(json.dumps({"success": False, "available": True, "error": str(e)}))


if __name__ == "__main__":
    main()
