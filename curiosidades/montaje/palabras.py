"""Tiempos por palabra con Whisper medium float32 sobre la voz montada.

Cada token del guion (con su puntuación) recibe t0/t1. Se alinean las palabras de
Whisper con el texto (cifras en letras), se interpolan los huecos y después se
anclan los inicios de frase al borde real de cada toma (no entran en la pausa).
"""
from __future__ import annotations

import difflib
import re
import subprocess
import unicodedata

import numpy as np
import soundfile as sf

from curiosidades.montaje import voz as V


def _nw(s: str) -> list[str]:
    from num2words import num2words
    s = re.sub(r"(\d+)[.,](\d{3})", r"\1\2", s)
    s = re.sub(r"\d+", lambda m: num2words(int(m.group()), lang="es"), s)
    return re.sub(r"[^a-zñ ]", "", unicodedata.normalize("NFKD", s.lower()).encode("ascii", "ignore").decode()).split()


def _alinear(toks: list[str], ww: list[tuple], lo0: float, hi0: float) -> tuple[list[tuple[float, float]], int]:
    """Tokens del texto <- palabras de Whisper (cifras en letras); huecos interpolados por letras."""
    A, AT = [], []
    for w, s, e in ww:
        parts = _nw(w) or [""]
        for j, p in enumerate(parts):
            d = (e - s) / len(parts)
            A.append(p)
            AT.append((s + j * d, s + (j + 1) * d))
    Bn = [(_nw(t) or [""])[0] for t in toks]
    sm = difflib.SequenceMatcher(None, Bn, A, autojunk=False)
    tim = [None] * len(Bn)
    for blk in sm.get_matching_blocks():
        for q in range(blk.size):
            tim[blk.a + q] = AT[blk.b + q]
    nmiss = sum(t is None for t in tim)
    k = 0
    while k < len(Bn):
        if tim[k] is not None:
            k += 1
            continue
        j = k
        while j < len(Bn) and tim[j] is None:
            j += 1
        lo = tim[k - 1][1] if k else lo0
        hi = tim[j][0] if j < len(Bn) else hi0
        if hi <= lo:
            hi = lo + 0.05 * (j - k)
        ln = [max(1, len(Bn[q])) for q in range(k, j)]
        tot, acc = sum(ln), lo
        for q, l_ in zip(range(k, j), ln):
            d = (hi - lo) * l_ / tot
            tim[q] = (acc, acc + d)
            acc += d
        k = j
    return tim, nmiss


def whisper_palabras(wav, frases: list[str], informe_voz: dict) -> dict:
    """Whisper medium float32 frase a frase (tramo de cada frase, con su texto como prompt) y desplazado al t0 de la frase."""
    x = V.load(wav)
    dur = len(x) / V.SR
    words, nmiss, texto_w = [], 0, []
    gi = 0
    for f in informe_voz["frases"]:
        i = f["frase"]
        y = x[int(round(f["t0"] * V.SR)):int(round(f["t1"] * V.SR))]
        segs = V.transcribir(y, palabras=True, prompt=f.get("texto", frases[i]))
        ww = [(w.word.strip(), f["t0"] + w.start, f["t0"] + w.end) for s in segs for w in s.words]
        texto_w += [w for w, *_ in ww]
        toks = frases[i].split()
        tim, nm = _alinear(toks, ww, f["t0"], f["t1"])
        nmiss += nm
        for t, (s, e) in zip(toks, tim):
            words.append(dict(i=gi, w=re.sub(r"[¡!¿?,.…:]", "", t), tok=t, t0=round(s, 4), t1=round(e, 4), frase=i))
            gi += 1
    for q in range(1, len(words)):
        if words[q]["t0"] < words[q - 1]["t0"]:
            words[q]["t0"] = round(words[q - 1]["t0"] + 0.01, 4)
    return dict(voz=str(wav), duracion_s=round(dur, 3), palabras=words, whisper=" ".join(texto_w), sin_alinear_whisper=nmiss)


def refinar(vp: dict, informe_voz: dict, wav) -> dict:
    """Ancla el inicio de cada frase al borde real de su toma (no adelanta sobre la pausa)."""
    P = vp["palabras"]
    N = len(P)
    fr = {f["frase"]: f for f in informe_voz["frases"]}
    x, sr = sf.read(str(wav))
    x = x.mean(1) if x.ndim > 1 else x
    n = int(0.01 * sr)
    e = 20 * np.log10(np.sqrt(np.convolve(x ** 2, np.ones(n) / n, "same")) + 1e-9)
    thr = e.max() - 42
    notas = []

    def onset(a, b):
        i = int(max(0, a) * sr)
        j = int(min(len(e), max(i + 1, b * sr)))
        q = np.where(e[i:j] > thr)[0]
        return (i + q[0]) / sr if len(q) else a

    for i, w in enumerate(P):
        f = fr[w["frase"]]
        if i == 0 or P[i - 1]["frase"] != w["frase"]:
            lo = f["t0"]
            hi = min(w["t1"] - 0.02, f["t1"] - 0.05)
            t = onset(lo, max(lo + 0.04, hi))
            t = max(lo, min(t, w["t0"] if w["t0"] >= lo else lo + 0.01))
            if abs(t - w["t0"]) > 0.01:
                notas.append((w["tok"], w["t0"], round(t, 4), "inicio_frase"))
            w["t0"] = round(t, 4)
        if w["t0"] < f["t0"]:
            notas.append((w["tok"], w["t0"], f["t0"], "clamp_t0"))
            w["t0"] = round(f["t0"], 4)
        if w["t1"] > f["t1"]:
            w["t1"] = round(f["t1"], 4)
    for q in range(N):
        if q and P[q]["t0"] < P[q - 1]["t0"] + 0.01:
            P[q]["t0"] = round(P[q - 1]["t0"] + 0.01, 4)
        nxt = P[q + 1]["t0"] if q + 1 < N else vp["duracion_s"]
        if P[q]["t1"] <= P[q]["t0"]:
            P[q]["t1"] = round(P[q]["t0"] + 0.05, 4)
        if P[q]["t1"] > nxt - 0.01:
            P[q]["t1"] = round(max(P[q]["t0"] + 0.05, nxt - 0.01), 4)
    vp["refinado"] = "inicios de frase anclados al borde de cada toma (sin entrar en la pausa)"
    vp["ajustes_refinado"] = notas
    return vp
