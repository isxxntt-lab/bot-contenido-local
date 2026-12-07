"""Reglas de metraje (7-12-2026): vídeo real en movimiento en cada frase.

- Una foto solo si de verdad no hay vídeo de eso: el plano debe llevar "sin_video": "<motivo>".
  Única excepción permitida por Short: UNA foto, de 2 s como mucho, con un vídeo justo antes y otro justo después
  (p. ej. el Pálido punto azul del 09). Si la hoja marca frases con foto_permitida, la foto tiene que caer en una de ellas.
- Nunca dos fotos seguidas.
- Ningún tramo de más de 2 s con imagen fija.
- Cada frase tiene al menos un plano de vídeo mientras se dice.
- Cada plano de vídeo declara "origen": "camara_real" (y la curación lo verifica mirando el clip). Presentadores,
  ilustraciones, renders 3D y animaciones no valen aunque se muevan: la comprobación de movimiento
  (movimiento.py) no los distingue de un vídeo real, así que se excluyen por declaración.
Modo "fallar" (por defecto) o "avisar" (solo para re-renderizar material antiguo, p. ej. el Short 10 v2.2).
"""
from __future__ import annotations

from pathlib import Path

EXT_FOTO = {".jpg", ".jpeg", ".png", ".webp", ".tif", ".tiff", ".bmp"}
MAX_FIJA_S = 2.0
ORIGEN_VALIDO = "camara_real"
ORIGENES_PROHIBIDOS = {"presentador", "ilustracion", "render", "render_3d", "animacion", "cgi", "recreacion"}


class MetrajeInvalido(ValueError):
    pass


def es_foto(clip: str) -> bool:
    return Path(clip).suffix.lower() in EXT_FOTO


def comprobar(planos: list[dict], bounds: list[tuple[int, int]], palabras: list[dict], fps: int,
              frases_con_foto: list[int] | None = None) -> list[dict]:
    """Devuelve la lista de incumplimientos (vacía si todo cumple)."""
    fallos = []
    fotos = [k for k, s in enumerate(planos) if es_foto(s["clip"])]
    if len(fotos) > 1:
        fallos.append(dict(plano=fotos[1], regla=f"más de una foto en el Short ({len(fotos)}: planos {fotos}); solo se permite una",
                           clip=planos[fotos[1]]["clip"]))
    for k, s in enumerate(planos):
        if not es_foto(s["clip"]):
            continue
        d = (bounds[k][1] - bounds[k][0]) / fps
        if not s.get("sin_video"):
            fallos.append(dict(plano=k, regla="foto sin justificar (falta 'sin_video')", clip=s["clip"], dur=round(d, 3)))
        if d > MAX_FIJA_S + 1e-6:
            fallos.append(dict(plano=k, regla=f"imagen fija {d:.2f} s > {MAX_FIJA_S} s", clip=s["clip"], dur=round(d, 3)))
        if k > 0 and es_foto(planos[k - 1]["clip"]):
            fallos.append(dict(plano=k, regla=f"dos fotos seguidas (planos {k - 1} y {k})", clip=s["clip"], dur=round(d, 3)))
        if k == 0 or k == len(planos) - 1:
            fallos.append(dict(plano=k, regla="la foto necesita un vídeo justo antes y otro justo después", clip=s["clip"], dur=round(d, 3)))
        if frases_con_foto is not None:
            w = s.get("palabra_inicio")
            fr = palabras[w]["frase"] if isinstance(w, int) and 0 <= w < len(palabras) else None
            if fr not in frases_con_foto:
                fallos.append(dict(plano=k, regla=f"foto en la frase {fr}, que no tiene foto_permitida en la hoja", clip=s["clip"], dur=round(d, 3)))
    for k, s in enumerate(planos):
        if es_foto(s["clip"]):
            continue
        o = s.get("origen")
        if o != ORIGEN_VALIDO:
            motivo = (f"origen '{o}' no permitido: solo vídeo de cámara real (nada de presentadores, ilustraciones, renders 3D ni animaciones)"
                      if o else "falta 'origen': 'camara_real' (declara que es vídeo de cámara real, no presentador, ilustración, render ni animación)")
            fallos.append(dict(plano=k, regla=motivo, clip=s["clip"]))
    # cada frase con al menos un plano de vídeo mientras suena
    frases = sorted({w["frase"] for w in palabras})
    for f in frases:
        ws = [w for w in palabras if w["frase"] == f]
        a, b = int(round(ws[0]["t0"] * fps)), int(round(ws[-1]["t1"] * fps))
        con_video = any(not es_foto(s["clip"]) and bounds[k][0] < b and bounds[k][1] > a for k, s in enumerate(planos))
        if not con_video:
            fallos.append(dict(frase=f, regla="frase sin ningún plano de vídeo", texto=" ".join(w["tok"] for w in ws)))
    return fallos


def aplicar(fallos: list[dict], modo: str = "fallar") -> None:
    if not fallos:
        return
    txt = "; ".join(f"{'plano ' + str(x['plano']) if 'plano' in x else 'frase ' + str(x['frase'])}: {x['regla']}" for x in fallos)
    if modo == "fallar":
        raise MetrajeInvalido("el metraje incumple las reglas de vídeo: " + txt)
    print("AVISO metraje:", txt, flush=True)
