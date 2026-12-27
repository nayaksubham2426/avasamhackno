#!/usr/bin/env python3
"""
Local Whisper Backend for Odia / Hindi / English & Internal Tab Audio
---------------------------------------------------------------------
Called by api/transcribe.php on XAMPP.
Decodes webm/wav/ogg directly to 16 kHz mono float32 via PyAV (compatible with av 19+)
before passing numpy array to faster-whisper WhisperModel("small").
"""
import json
import pathlib
import sys


def decode_audio_16k(path: pathlib.Path):
    import av
    import numpy as np

    container = av.open(str(path))
    try:
        resampler = av.AudioResampler(format="s16", layout="mono", rate=16000)
        chunks = []
        for frame in container.decode(audio=0):
            for out in resampler.resample(frame):
                arr = out.to_ndarray()
                chunks.append(arr.reshape(-1))
        for out in resampler.resample(None):
            chunks.append(out.to_ndarray().reshape(-1))
    finally:
        container.close()

    if not chunks:
        return np.zeros((0,), dtype=np.float32)
    pcm = np.concatenate(chunks).astype(np.float32) / 32768.0
    return pcm


def main():
    if len(sys.argv) < 2:
        print(json.dumps({"success": False, "available": False, "error": "No audio file path supplied"}))
        return

    audio_path = pathlib.Path(sys.argv[1])
    lang = sys.argv[2] if len(sys.argv) > 2 else "auto"
    if not audio_path.exists():
        print(json.dumps({"success": False, "available": False, "error": "Audio file missing"}))
        return

    try:
        from faster_whisper import WhisperModel
    except Exception:
        print(json.dumps({
            "success": False,
            "available": False,
            "hint": "Install optional local multilingual STT with: pip install faster-whisper"
        }))
        return

    try:
        audio = decode_audio_16k(audio_path)
        if audio.size < 1600:
            print(json.dumps({"success": True, "available": True, "text": "", "language": lang, "probability": 0.0}))
            return
        model = WhisperModel("tiny", device="cpu", compute_type="int8", cpu_threads=4, num_workers=1)
        language_arg = None if lang in ("auto", "") else lang.split("-")[0]
        segments, info = model.transcribe(
            audio,
            language=language_arg,
            vad_filter=True,
            vad_parameters=dict(min_silence_duration_ms=400),
            beam_size=1,
        )
        text = " ".join(seg.text.strip() for seg in segments if seg.text.strip()).strip()
        print(json.dumps({
            "success": True,
            "available": True,
            "text": text,
            "language": info.language,
            "probability": round(float(info.language_probability), 3),
        }, ensure_ascii=False))
    except Exception as e:
        print(json.dumps({"success": False, "available": True, "error": str(e)}))


if __name__ == "__main__":
    main()
