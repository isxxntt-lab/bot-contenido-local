"""Voz D: elige una toma por frase (semillas 42-45) y monta la locución.

Reglas: NUNCA pitch-shift ni time-stretch. Solo se recorta silencio de los bordes de
cada toma, se iguala la ganancia por frase y se ponen pausas fijas de 0,30 s.
Elección: Whisper medium float32; se queda la toma con mayor confianza (media de la
probabilidad por palabra) entre las que transcriben el texto casi igual que la mejor.
Las tomas se generan en el PC con ``curiosidades/pc/generar_tomas.py``.
"""
from __future__ import annotations

import difflib
import glob
import json
import os
import re
import subprocess
import unicodedata
from pathlib import Path

import numpy as np
import soundfile as sf

from curiosidades.montaje import config as C

SR = C.SR


def norm(s: str) -> list[str]:
    from num2words import num2words
    s = re.sub(r"(?<=\d)[.,](?=\d{3})", "", s)
    s = s.replace("-", " ").replace("%", " por ciento")
    s = re.sub(r"\d+", lambda m: num2words(int(m.group()), lang="es"), s.lower())
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z ]", " ", s).split()


def sim(a: str, b: str) -> float:
    return difflib.SequenceMatcher(None, norm(a), norm(b)).ratio()


def load(p) -> np.ndarray:
    x, sr = sf.read(str(p), dtype="float32", always_2d=True)
    x = x.mean(1)
    if sr != SR:
        x = np.frombuffer(subprocess.run(
            ["ffmpeg", "-v", "error", "-i", str(p), "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"],
            capture_output=True, check=True).stdout, np.float32).copy()
    return x


def trim(x: np.ndarray, th: float = -42, m: float = 0.02) -> np.ndarray:
    """Corta solo silencio de los bordes. No toca el interior ni la velocidad."""
    n = int(0.01 * SR)
    e = 20 * np.log10(np.convolve(np.abs(x), np.ones(n) / n, "same") + 1e-9)
    z = np.where(e > th)[0]
    if not len(z):
        return x
    a = max(0, z[0] - int(m * SR))
    b = min(len(x), z[-1] + int(m * SR))
    y = x[a:b].copy()
    f = int(0.008 * SR)
    y[:f] *= np.linspace(0, 1, f)
    y[-f:] *= np.linspace(1, 0, f)
    return y


def rms_db(x: np.ndarray) -> float:
    n = int(0.05 * SR)
    e = np.sqrt(np.convolve(x ** 2, np.ones(n) / n, "same"))
    v = e[e > np.percentile(e, 50)]
    return 20 * np.log10(np.mean(v) + 1e-9)


_wm = {}


def whisper():
    if "m" not in _wm:
        from faster_whisper import WhisperModel
        _wm["m"] = WhisperModel(C.WHISPER_MODELO, device="cpu", compute_type=C.WHISPER_COMPUTE, cpu_threads=C.WHISPER_HILOS)
    return _wm["m"]


def a16k(x: np.ndarray) -> np.ndarray:
    from scipy.signal import resample_poly
    return resample_poly(x, 1, 3).astype(np.float32)


def transcribir(x: np.ndarray, palabras: bool = False, prompt: str | None = None):
    seg, _ = whisper().transcribe(a16k(x), language="es", beam_size=5, condition_on_previous_text=False,
                                  word_timestamps=palabras, initial_prompt=prompt)
    return list(seg)


def puntuar_toma(texto: str, x: np.ndarray) -> dict:
    segs = transcribir(x, palabras=True, prompt=texto)
    hyp = " ".join(s.text.strip() for s in segs)
    probs = [w.probability for s in segs for w in (s.words or [])]
    return dict(asr=hyp, sim=round(sim(texto, hyp), 3), confianza=round(float(np.mean(probs)) if probs else 0.0, 4),
                confianza_min=round(float(np.min(probs)) if probs else 0.0, 4))


def elegir_tomas(frases: list[str], tomas: Path, informe_previo: Path | None = None) -> tuple[list[str], dict]:
    """Por frase: Whisper sobre cada semilla; gana la mayor confianza entre las de parecido >= mejor - 0,02."""
    cache = json.load(open(informe_previo)) if informe_previo and Path(informe_previo).exists() else {}
    elegidas, cand = [], {}
    for i, t in enumerate(frases):
        fs = sorted(glob.glob(str(tomas / f"D_{i:02d}_s*.wav")))
        if not fs:
            raise SystemExit(f"faltan tomas de la frase {i} en {tomas}")
        cand[i] = []
        for f in fs:
            key = f"{i}:{os.path.basename(f)}"
            r = cache.get(key) or puntuar_toma(t, trim(load(f)))
            cache[key] = r
            cand[i].append(dict(f=os.path.basename(f), **r))
            print(f"  frase {i} {os.path.basename(f)} parecido={r['sim']:.3f} confianza={r['confianza']:.3f} | {r['asr']}", flush=True)
        best = max(c["sim"] for c in cand[i])
        ok = [c for c in cand[i] if c["sim"] >= best - 0.02]
        elegidas.append(max(ok, key=lambda c: (c["confianza"], c["confianza_min"]))["f"])
    if informe_previo:
        json.dump(cache, open(informe_previo, "w"), ensure_ascii=False, indent=1)
    return elegidas, cand


def montar(frases: list[str], tomas: Path, elegidas: list[str], salida_wav: Path, pausa: float = C.PAUSA_FRASES) -> dict:
    """Une las tomas elegidas con pausas fijas. Devuelve el informe con los tiempos de cada frase."""
    xs = [trim(load(tomas / n)) for n in elegidas]
    ref_db = np.median([rms_db(x) for x in xs])
    parts, tiempos, t = [], [], 0.0
    for i, (name, x) in enumerate(zip(elegidas, xs)):
        y = x * 10 ** ((ref_db - rms_db(x)) / 20)
        parts.append(y)
        tiempos.append(dict(frase=i, texto=frases[i], toma=name, t0=round(t, 3), t1=round(t + len(y) / SR, 3), pausa_despues=None))
        t += len(y) / SR
        if i < len(xs) - 1:
            parts.append(np.zeros(int(pausa * SR), np.float32))
            tiempos[-1]["pausa_despues"] = pausa
            t += pausa
    y = np.concatenate(parts)
    y = y * min(1.0, 0.89 / np.max(np.abs(y)))
    sf.write(str(salida_wav), y, SR, subtype="PCM_24")
    nw = sum(len(f.split()) for f in frases)
    habla = sum(len(x) for x in xs) / SR
    return dict(duracion_s=round(len(y) / SR, 3), palabras=nw, ppm=round(nw / (len(y) / SR) * 60, 1),
                ppm_solo_habla=round(nw / habla * 60, 1), pausa=pausa, variante="D",
                recorte="solo silencio de bordes + pausa fija; sin pitch ni stretch",
                **{k: v for k, v in C.VOZ_D.items() if k != "referencia"}, frases=tiempos)
