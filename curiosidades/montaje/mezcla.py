"""Mezcla: voz D + Hip Hop 02 continuo a 19 LU bajo la voz + efectos a 14 LU, final a -19 LUFS.

La voz no cambia de tono ni de velocidad: solo paso alto, EQ suave y compresión.
La música no se agacha ni se corta. El swoosh de cada cambio de tema tiene el pico en
el corte del destello. Efectos en su palabra (clic_cifra, moneda_metalica...);
caja_registradora y tictac están prohibidos (se comprueba en proyecto.validar).
"""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

import numpy as np

from curiosidades.montaje import config as C

SR = C.SR


def run(*a):
    subprocess.run(a, check=True)


def lufs(f):
    e = subprocess.run(["ffmpeg", "-v", "info", "-i", str(f), "-af", "ebur128=peak=true", "-f", "null", "-"], capture_output=True, text=True).stderr
    return float(re.findall(r"I:\s+(-?[\d.]+) LUFS", e)[-1]), float(re.findall(r"Peak:\s+(-?[\d.]+) dBFS", e)[-1])


def rd(f, extra=()):
    x = np.frombuffer(subprocess.run(["ffmpeg", "-v", "error", *extra, "-i", str(f), "-ac", "2", "-ar", str(SR), "-f", "f32le", "-"],
                                     capture_output=True, check=True).stdout, np.float32)
    return x.reshape(-1, 2).copy()


def wr(x, f):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ar", str(SR), "-ac", "2", "-i", "-", "-c:a", "pcm_s24le", str(f)],
                   input=x.astype(np.float32).tobytes(), check=True)


def mezclar(voz_wav: Path, vp: dict, cortes_tema: list[float], efectos: list[dict], musica: dict, swoosh_gancho: bool,
            dir_mix: Path, salida: Path, bajo=C.MUSICA_BAJO_VOZ_LU, sfx_lu=C.EFECTOS_BAJO_VOZ_LU, hasta: float | None = None) -> dict:
    dir_mix.mkdir(parents=True, exist_ok=True)
    P = vp["palabras"]
    DUR = hasta if hasta is not None else vp["duracion_s"]
    N = int(round(DUR * SR))
    SFXD = C.SFX_DIR

    def fit(x):
        return np.pad(x[:N], ((0, max(0, N - len(x))), (0, 0)))
    # 1) voz
    run("ffmpeg", "-v", "error", "-y", "-i", str(voz_wav), "-af",
        "highpass=f=70,equalizer=f=160:t=o:w=1.2:g=2.5,acompressor=threshold=-20dB:ratio=2.5:attack=8:release=120:makeup=2,aresample=48000",
        "-ac", "2", str(dir_mix / "voz_proc.wav"))
    v = fit(rd(dir_mix / "voz_proc.wav"))
    lv, _ = lufs(dir_mix / "voz_proc.wav")
    # 2) música continua: punto de entrada que no deje caer la base en ningún hueco de la voz
    mus_path = Path(musica["archivo"]) if Path(musica["archivo"]).is_absolute() else C.MUSICA_DIR / musica["archivo"]
    mus_full = rd(mus_path)
    mdur = len(mus_full) / SR
    Pwin = [w for w in P if w["t0"] < DUR]
    gaps = [(Pwin[i]["t1"], min(Pwin[i + 1]["t0"], DUR)) for i in range(len(Pwin) - 1) if min(Pwin[i + 1]["t0"], DUR) - Pwin[i]["t1"] > 0.15] \
        + [(min(Pwin[-1]["t1"], DUR) if Pwin else 0.0, DUR)]

    def win_db(x, a, b):
        seg = x[int(a * SR):int(b * SR)]
        return 20 * np.log10(np.sqrt(np.mean(seg ** 2)) + 1e-9) if len(seg) else 0

    def peor_hueco(off):
        m = mus_full[int(off * SR):int(off * SR) + N]
        if len(m) < N:
            return -99
        med = np.median([win_db(m, t, t + 0.1) for t in np.arange(0, DUR - 0.1, 0.5)])
        return min(min(win_db(m, t, min(b, t + 0.1)) for t in np.arange(a, b - 0.05, 0.05)) if b - a > 0.06 else win_db(m, a, b) for a, b in gaps) - med
    off = musica.get("offset", "auto")
    if off == "auto":
        cands = ([27.85, 22.9] if "funkee" in str(mus_path).lower() else [24.1, 0.0]) + list(np.arange(0, mdur - DUR - 1, 0.25))
        res = [(round(peor_hueco(o), 2), o) for o in cands]
        ok = [r for r in res if r[0] >= -10]
        OFF = ok[0][1] if ok else max(res)[1]
        PEOR = dict((o, r) for r, o in res)[OFF]
    else:
        OFF = float(off)
        PEOR = round(peor_hueco(OFF), 2)
    run("ffmpeg", "-v", "error", "-y", "-ss", f"{OFF:.3f}", "-t", f"{DUR:.3f}", "-i", str(mus_path), "-af",
        f"afade=t=in:d=0.08,afade=t=out:st={DUR - 0.7:.3f}:d=0.7,aresample=48000", "-ac", "2", str(dir_mix / "musica_tramo.wav"))
    m = fit(rd(dir_mix / "musica_tramo.wav"))
    lm, _ = lufs(dir_mix / "musica_tramo.wav")
    gm = 10 ** ((lv - bajo - lm) / 20)
    # 3) efectos: RMS de la parte activa del efecto = RMS de la voz hablada - sfx_lu
    habla = np.concatenate([v[int(w["t0"] * SR):int(w["t1"] * SR)] for w in P])
    rv = np.sqrt(np.mean(habla ** 2))

    def pico(f):
        x = rd(SFXD / f"{f}.wav").mean(1)
        e = np.convolve(x ** 2, np.ones(960) / 960, "same")
        return e.argmax() / SR
    # swoosh_gancho: True (swoosh_cambio_1) o el nombre del efecto que pide la hoja
    sg = swoosh_gancho if isinstance(swoosh_gancho, str) else "swoosh_cambio_1"
    eventos = [(sg, 0.0, f"«{P[0]['tok']}»: primer segundo")] if swoosh_gancho else []
    sw = musica.get("swoosh_cambio", "swoosh_cambio_2")
    for n, c in enumerate(cortes_tema):   # cada corte: t o (t, swoosh pedido por la hoja)
        t, f = (c, sw) if isinstance(c, (int, float)) else (c[0], c[1] or sw)
        eventos.append((f, max(0, t - pico(f)), f"cambio de tema {n + 1} (pico del swoosh en el corte, {t:.2f} s)"))
    for e in efectos:
        wi = e["palabra"]
        eventos.append((e["efecto"], max(0.0, P[wi]["t0"] - 0.01), f"«{P[wi]['tok']}»: {e.get('motivo', '')}"))
    eventos.sort(key=lambda e: e[1])
    usados, descartes = [], []
    for e in eventos:   # como mucho uno cada 1,5 s (mandan los swoosh de cambio de tema)
        if usados and e[1] - usados[-1][1] < 1.5 and "cambio" not in e[2]:
            descartes.append(e)
            continue
        usados.append(e)
    sfx = np.zeros_like(v)
    info = []
    for f, t, why in usados:
        x = rd(SFXD / f"{f}.wav")
        env = np.abs(x).max(1)
        act = x[env > env.max() * 0.1]
        g = 10 ** (-sfx_lu / 20) * rv / (np.sqrt(np.mean(act ** 2)) + 1e-9)
        s = int(t * SR)
        seg = x[:max(0, min(len(x), N - s))] * g
        sfx[s:s + len(seg)] += seg
        info.append(dict(efecto=f + ".wav", t=round(t, 2), motivo=why, ganancia_dB=round(20 * np.log10(g), 1)))
    mix = v + m * gm + sfx
    pre = dir_mix / "_pre.wav"
    wr(mix, pre)
    li, _ = lufs(pre)
    g = 10 ** ((C.LUFS_FINAL - li) / 20)
    wr(mix * g, pre)
    run("ffmpeg", "-v", "error", "-y", "-i", str(pre), "-af", "alimiter=limit=0.79:attack=3:release=50:level=false", "-ar", "48000", "-c:a", "pcm_s24le", str(salida))
    wr(v * g, dir_mix / "voz_en_mezcla.wav")
    wr(m * gm * g, dir_mix / "musica_en_mezcla.wav")
    I, TP = lufs(salida)
    lmv, _ = lufs(dir_mix / "musica_en_mezcla.wav")
    lvv, _ = lufs(dir_mix / "voz_en_mezcla.wav")
    rep = dict(salida=str(salida), musica=mus_path.name, entrada_musica_s=round(float(OFF), 2), peor_hueco_dB=float(PEOR),
               musica_bajo_voz_LU=round(lvv - lmv, 1), efectos_bajo_voz_LU=sfx_lu, efectos=info,
               descartados=[dict(efecto=e[0], t=round(e[1], 2), motivo=e[2]) for e in descartes],
               cortes_tema=[round(c if isinstance(c, (int, float)) else c[0], 3) for c in cortes_tema], LUFS=I, pico_dBFS=TP)
    json.dump(rep, open(dir_mix / "mezcla.json", "w"), ensure_ascii=False, indent=1, default=float)
    for f in ("_pre.wav", "voz_proc.wav", "musica_tramo.wav"):
        (dir_mix / f).unlink(missing_ok=True)
    return rep
