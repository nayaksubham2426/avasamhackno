#!/usr/bin/env python3
"""
Local Whisper CLI Fallback for Sambhav Avatar (Offline EN / HI / Roman Odia)
----------------------------------------------------------------------------
Called by api/transcribe.php if python/whisper_server.py is not running.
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
    return "en", _EN_PROMPT


def sanitize_text(text: str, eff_lang: str) -> str:
    if not text or _BAD_SCRIPT_RE.search(text):
        return ""
    if eff_lang == "en":
        cleaned = re.sub(r"[^A-Za-z0-9\s.,?!'\-:]", "", text)
    else:
        cleaned = re.sub(r"[^\u0900-\u097FA-Za-z0-9\s.,?!'\-:।]", "", text)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    low = cleaned.lower().strip(".,!? ")
    if low in {"", "you", "bye", "mbc", "amara", "subtitles by", "thanks for watching", "thank you for watching"}:
        return ""
    return cleaned if len(re.findall(r"[\u0900-\u097FA-Za-z0-9]", cleaned)) >= 2 else ""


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
    eff_lang, prompt = resolve_lang(sys.argv[2] if len(sys.argv) > 2 else "en")
    if not audio_path.exists():
        print(json.dumps({"success": False, "available": False, "error": "Audio file missing"}))
        return

    try:
        from faster_whisper import WhisperModel
    except Exception:
        print(json.dumps({
            "success": False,
            "available": False,
            "hint": "Install local offline STT with: pip install faster-whisper"
        }))
        return

    try:
        audio = decode_audio_16k(audio_path)
        if audio.size < 1600:
            print(json.dumps({"success": True, "available": True, "text": "", "language": eff_lang, "probability": 0.0}))
            return
        model = WhisperModel("tiny", device="cpu", compute_type="int8", cpu_threads=4, num_workers=1)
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
            if (getattr(seg, "no_speech_prob", 0.0) or 0.0) > 0.65 or (getattr(seg, "avg_logprob", 0.0) or 0.0) < -1.25:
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
