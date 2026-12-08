"""Comprobación de texto en el metraje (8-12-2026): subtítulos, rótulos, logos con texto y marcas de agua.

Se analiza el clip de ORIGEN, en el tramo que usa cada plano ("in" + duración), antes de montar: nuestras
propias capas (títulos, cifras, botón) no existen ahí, así que no se confunden con texto del metraje.

Método:
1. Fotogramas a 2 por segundo, escalados a 1280 px de ancho (o el ancho original si es menor).
2. OCR con Tesseract (eng+spa), modo de segmentación 11 (texto disperso), sobre la imagen normal y sobre su
   negativo (subtítulos oscuros sobre fondo claro).
3. Una palabra cuenta si tiene confianza >= TXT_CONF y al menos 3 letras. Un fotograma tiene texto si tiene
   alguna línea de Tesseract con >= TXT_LINEA_PALABRAS palabras válidas.
4. El plano se rechaza si >= TXT_FRAC_MIN de los fotogramas muestreados tienen texto (y al menos uno).

Límites: Tesseract no lee bien marcas de agua muy tenues ni logotipos muy estilizados.
"""
from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import numpy as np

TXT_FPS = 2.0
TXT_ANCHO = 1280
TXT_CONF = 70.0
TXT_LETRAS_MIN = 3
TXT_PALABRAS = 2
TXT_LINEA_PALABRAS = 2      # palabras válidas en la MISMA línea de Tesseract para que un fotograma tenga texto
TXT_FRAC_MIN = 0.25
TXT_ALTO_MAX_FRAC = 0.12    # altura máxima de una palabra respecto al alto del fotograma


class OCRNoDisponible(RuntimeError):
    pass


def _fotogramas(clip: Path, t_in: float, dur: float) -> list[np.ndarray]:
    pr = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height",
                         "-of", "csv=p=0", str(clip)], capture_output=True, text=True, check=True)
    w, h = map(int, pr.stdout.strip().split(",")[:2])
    ow = min(TXT_ANCHO, w)
    oh = int(round(ow * h / w / 2) * 2)
    out = subprocess.run(["ffmpeg", "-v", "error", "-i", str(clip), "-ss", f"{t_in:.3f}", "-t", f"{max(dur, 0.5):.3f}",
                          "-vf", f"fps={TXT_FPS},scale={ow}:{oh}:flags=area,format=gray", "-f", "rawvideo", "-"],
                         capture_output=True, check=True).stdout
    n = len(out) // (ow * oh)
    return list(np.frombuffer(out[:n * ow * oh], np.uint8).reshape(n, oh, ow))


_VOCALES = set("aeiouáéíóúüAEIOUÁÉÍÓÚÜ")


def _valida(t: str, conf: float, w: int, h: int, H: int) -> bool:
    letras = re.sub(r"[^A-Za-zÁÉÍÓÚÜÑáéíóúüñ]", "", t)
    if conf < TXT_CONF or len(letras) < TXT_LETRAS_MIN:
        return False
    if len(letras) < 0.6 * len(t.replace(" ", "")):
        return False
    if not (_VOCALES & set(letras)) and "y" not in letras.lower():
        return False
    if h > TXT_ALTO_MAX_FRAC * H or h < 6:
        return False
    if w / max(h, 1) < 0.35 * len(letras) or w / max(h, 1) > 2.2 * len(letras):
        return False
    return True


def _ocr(img: np.ndarray) -> list[list[str]]:
    """Líneas de texto con al menos TXT_LINEA_PALABRAS palabras válidas.

    Palabra válida: confianza >= TXT_CONF, >= 3 letras, alguna vocal, caja de altura razonable y proporción
    de palabra. Las palabras se agrupan por la línea que da Tesseract (block, par, line): los subtítulos y
    rótulos son varias palabras seguidas en una línea; las texturas (hielo, vapor) dan palabras sueltas
    repartidas por el fotograma, cada una en su propia 'línea'.
    """
    try:
        import pytesseract
    except ImportError as e:  # pragma: no cover
        raise OCRNoDisponible("falta pytesseract") from e
    if shutil.which("tesseract") is None:
        raise OCRNoDisponible("falta el ejecutable tesseract")
    H = img.shape[0]
    lineas = []
    for im in (img, 255 - img):
        d = pytesseract.image_to_data(im, lang="eng+spa", config="--psm 11", output_type=pytesseract.Output.DICT)
        grupos: dict = {}
        for j, t in enumerate(d["text"]):
            t = t.strip()
            if not t or not _valida(t, float(d["conf"][j]), d["width"][j], d["height"][j], H):
                continue
            k = (d["block_num"][j], d["par_num"][j], d["line_num"][j])
            grupos.setdefault(k, []).append(t)
        for v in grupos.values():
            if len(v) >= TXT_LINEA_PALABRAS:
                lineas.append(v)
    vistos, out = set(), []
    for v in lineas:
        k = " ".join(v).lower()
        if k not in vistos:
            vistos.add(k)
            out.append(v)
    return out


def _hay_texto(lineas: list[list[str]]) -> bool:
    return bool(lineas)


def medir(clip: str | Path, t_in: float, dur: float) -> dict:
    fr = _fotogramas(Path(clip), t_in, dur)
    det = []
    for i, f in enumerate(fr):
        lin = _ocr(f)
        if _hay_texto(lin):
            det.append(dict(t=round(t_in + i / TXT_FPS, 2), lineas=[" ".join(l) for l in lin][:6]))
    frac = len(det) / len(fr) if fr else 0.0
    rechazar = bool(det) and frac >= TXT_FRAC_MIN
    return dict(fotogramas=len(fr), con_texto=len(det), fraccion=round(frac, 3), texto=rechazar, detecciones=det[:6])


def comprobar_planos(planos: list[dict], bounds: list[tuple[int, int]], medios: Path, fps: int) -> list[dict]:
    from curiosidades.montaje.reglas import es_foto
    out, cache = [], {}
    for k, s in enumerate(planos):
        if es_foto(s["clip"]):
            continue
        dur = (bounds[k][1] - bounds[k][0]) / fps
        clave = (s["clip"], round(float(s.get("in", 0)), 3), round(dur, 3))
        if clave not in cache:
            cache[clave] = medir(Path(medios) / s["clip"], float(s.get("in", 0)), dur)
        r = dict(cache[clave])
        r.update(plano=k, clip=s["clip"], dur=round(dur, 3), **{"in": s.get("in", 0)})
        out.append(r)
    return out


def fallos(medidas: list[dict]) -> list[dict]:
    out = []
    for m in medidas:
        if m["texto"]:
            ej = "; ".join(" / ".join(d["lineas"]) for d in m["detecciones"][:2])
            out.append(dict(plano=m["plano"], clip=m["clip"], dur=m["dur"],
                            regla=f"texto en el metraje ({m['con_texto']}/{m['fotogramas']} fotogramas): {ej}"))
    return out
