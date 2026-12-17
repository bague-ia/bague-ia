"""Génération et normalisation d'échantillons audio WAV 16 kHz mono 16-bit (7 secondes)."""

from __future__ import annotations

import array
import io
import math
import subprocess
import sys
import wave
from pathlib import Path

from protocol import CHANNELS, DURATION_SECONDS, EXPECTED_PCM_BYTES, SAMPLE_RATE, SAMPLE_WIDTH_BYTES

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_SAMPLE_PATH = BASE_DIR / "sample_7s.wav"
DEFAULT_TTS_PHRASE = "Ajoute une tâche pour demain : acheter des piles CR2032 et du café."


def _resample_linear(samples: list[int], src_rate: int, dst_rate: int) -> list[int]:
    """Rééchantillonne une liste d'entiers 16-bit par interpolation linéaire (sans audioop)."""
    if src_rate == dst_rate or not samples:
        return samples
    ratio = src_rate / dst_rate
    out_len = max(1, int(round(len(samples) * dst_rate / src_rate)))
    out: list[int] = []
    last_idx = len(samples) - 1
    for i in range(out_len):
        pos = i * ratio
        idx = int(pos)
        frac = pos - idx
        s0 = samples[min(idx, last_idx)]
        s1 = samples[min(idx + 1, last_idx)]
        val = int(round(s0 + (s1 - s0) * frac))
        out.append(max(-32768, min(32767, val)))
    return out


def normalize_wav_bytes(raw_wav: bytes) -> bytes:
    """Convertit un WAV PCM en 16 kHz, mono, 16-bit, exactement 7 secondes."""
    with wave.open(io.BytesIO(raw_wav), "rb") as wf:
        src_channels = wf.getnchannels()
        src_width = wf.getsampwidth()
        src_rate = wf.getframerate()
        frames = wf.readframes(wf.getnframes())

    if src_width != 2:
        raise ValueError(f"Seul le PCM 16-bit est supporté (reçu {src_width * 8}-bit).")

    pcm = array.array("h")
    pcm.frombytes(frames)
    if sys.byteorder != "little":
        pcm.byteswap()

    if src_channels > 1:
        mono = [
            sum(pcm[i : i + src_channels]) // src_channels
            for i in range(0, len(pcm) - (len(pcm) % src_channels), src_channels)
        ]
    else:
        mono = list(pcm)

    resampled = _resample_linear(mono, src_rate, SAMPLE_RATE)

    target_samples = SAMPLE_RATE * DURATION_SECONDS
    if len(resampled) < target_samples:
        resampled.extend([0] * (target_samples - len(resampled)))
    else:
        resampled = resampled[:target_samples]

    out_arr = array.array("h", resampled)
    if sys.byteorder != "little":
        out_arr.byteswap()

    buf = io.BytesIO()
    with wave.open(buf, "wb") as out_wf:
        out_wf.setnchannels(CHANNELS)
        out_wf.setsampwidth(SAMPLE_WIDTH_BYTES)
        out_wf.setframerate(SAMPLE_RATE)
        out_wf.writeframes(out_arr.tobytes())

    data = buf.getvalue()
    assert len(data) == 44 + EXPECTED_PCM_BYTES, f"Taille WAV inattendue : {len(data)}"
    return data


def generate_windows_tts_wav(phrase: str, target_path: Path) -> bool:
    """Utilise System.Speech natif Windows (100 % gratuit) pour synthétiser une vraie voix."""
    if sys.platform != "win32":
        return False

    temp_raw = target_path.with_suffix(".raw.wav")
    safe_phrase = phrase.replace("'", "''")
    ps_script = (
        "Add-Type -AssemblyName System.Speech; "
        "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
        f"$s.SetOutputToWaveFile('{temp_raw}'); "
        f"$s.Speak('{safe_phrase}'); "
        "$s.Dispose()"
    )
    try:
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps_script],
            capture_output=True,
            text=True,
            timeout=20,
            check=False,
        )
        if proc.returncode != 0 or not temp_raw.exists():
            return False
        normalized = normalize_wav_bytes(temp_raw.read_bytes())
        target_path.write_bytes(normalized)
        return True
    except Exception:
        return False
    finally:
        if temp_raw.exists():
            temp_raw.unlink(missing_ok=True)


def generate_tone_wav(target_path: Path) -> bytes:
    """Génère un signal audio synthétique de 7s (repli si TTS indisponible)."""
    total_samples = SAMPLE_RATE * DURATION_SECONDS
    samples = array.array("h")
    for i in range(total_samples):
        t = i / SAMPLE_RATE
        # Bips doux à 440 Hz et 660 Hz pendant les 2 premières secondes, puis silence
        if t < 1.5:
            amp = int(8000 * math.sin(2.0 * math.pi * 440.0 * t))
        elif t < 2.5:
            amp = int(8000 * math.sin(2.0 * math.pi * 660.0 * t))
        else:
            amp = 0
        samples.append(amp)

    if sys.byteorder != "little":
        samples.byteswap()

    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(CHANNELS)
        wf.setsampwidth(SAMPLE_WIDTH_BYTES)
        wf.setframerate(SAMPLE_RATE)
        wf.writeframes(samples.tobytes())

    data = buf.getvalue()
    target_path.write_bytes(data)
    return data


def load_or_create_7s_wav(wav_path: Path | None = None, phrase: str = DEFAULT_TTS_PHRASE) -> tuple[bytes, str]:
    """Charge un fichier WAV (normalisé 7s 16kHz mono) ou génère un échantillon gratuit."""
    if wav_path is not None:
        if not wav_path.exists():
            raise FileNotFoundError(f"Fichier WAV introuvable : {wav_path}")
        return normalize_wav_bytes(wav_path.read_bytes()), f"fichier {wav_path.name}"

    if DEFAULT_SAMPLE_PATH.exists():
        return normalize_wav_bytes(DEFAULT_SAMPLE_PATH.read_bytes()), f"cache {DEFAULT_SAMPLE_PATH.name}"

    if generate_windows_tts_wav(phrase, DEFAULT_SAMPLE_PATH):
        return DEFAULT_SAMPLE_PATH.read_bytes(), f"voix Windows TTS ({DEFAULT_SAMPLE_PATH.name})"

    return generate_tone_wav(DEFAULT_SAMPLE_PATH), f"tonalité synthétique ({DEFAULT_SAMPLE_PATH.name})"


def record_mic_7s() -> bytes:
    """Enregistre 7 secondes depuis le microphone PC (nécessite `sounddevice` optionnel)."""
    try:
        import sounddevice as sd  # type: ignore[import-not-found]
    except ImportError as exc:
        raise RuntimeError(
            "Le mode microphone nécessite 'sounddevice' (pip install sounddevice). "
            "Utilisez le mode par défaut (voix TTS / WAV) sans installation supplémentaire."
        ) from exc

    frames = sd.rec(
        int(SAMPLE_RATE * DURATION_SECONDS),
        samplerate=SAMPLE_RATE,
        channels=CHANNELS,
        dtype="int16",
    )
    sd.wait()

    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(CHANNELS)
        wf.setsampwidth(SAMPLE_WIDTH_BYTES)
        wf.setframerate(SAMPLE_RATE)
        wf.writeframes(frames.tobytes())
    return buf.getvalue()
