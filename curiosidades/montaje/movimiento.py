"""Comprobación de movimiento real (7-12-2026): rechaza fotos con paneo/zoom (Ken Burns) aunque vengan como vídeo.

Idea: un paneo, zoom, giro o traslación de una imagen fija es, fotograma a fotograma, una homografía exacta.
Si se compensa esa homografía global, no queda nada. En un vídeo de cámara real sí queda algo: objetos que se
mueven por su cuenta (personas, nubes, agua, llamas), paralaje o cambios de luz.

Método, por plano y solo en el tramo que se usa ("in" + duración del plano):
1. Fotogramas a 10 fps, en gris, a 320 px de ancho; se comparan pares separados 0,2 s (MOV_SALTO = 2).
2. Movimiento global: flujo óptico de Farneback en una rejilla de puntos con textura -> homografía por RANSAC
   -> refinada con ECC (alineación fotométrica subpíxel). Se descarta un 8 % de borde.
3. Con el fotograma anterior deformado sobre el siguiente se miden dos residuos:
   - cambio_local: fracción de la imagen donde la diferencia de intensidad CON SIGNO, promediada en 15x15 px,
     supera 2/255. Antes se ajusta ganancia y desplazamiento de brillo (parpadeo de película, exposición automática).
     El grano, la compresión y el remuestreo de un zoom digital sobre una foto nítida son de media cero y se
     cancelan al promediar; un cambio real (algo que se mueve o cambia) deja una mancha coherente.
   - celdas_movimiento: segundo flujo de Farneback entre el fotograma compensado y el siguiente, con comprobación
     ida y vuelta (< 0,5 px) para quitar ruido; fracción de celdas de 24 px donde más de la mitad de los puntos
     con textura se mueven > 0,5 px por su cuenta.
4. Recuadro: fracción del fotograma ocupada por bandas estáticas y planas pegadas al borde (pillarbox/letterbox
   digital, iconos): una imagen dentro de un recuadro no es el fotograma de una cámara -> "ken_burns" (MOV_MARCO).
5. Mediana de todos los pares del plano. Veredicto:
   - "real" si celdas_movimiento >= MOV_CELDAS o cambio_local >= MOV_CAMBIO_LOCAL;
   - si no, "fija" (casi sin movimiento global) o "ken_burns" (solo paneo/zoom/traslación de una imagen fija).

Límites (documentados en curiosidades/README.md):
- No distingue animaciones, renders 3D o ilustraciones animadas: tienen movimiento propio. Eso lo cubre la regla de
  "origen" de reglas.py (cada plano declara "origen": "camara_real" y la curación lo comprueba a mano).
- Una cámara real que se mueve sobre una escena casi plana y quieta (dron alto sobre un salar, la Tierra desde la
  ISS sin nubes que cambien) es geométricamente igual que un paneo sobre una foto y puede no pasar. Se trata como
  "imagen fija" a efectos de la regla, y hay que elegir otro tramo del clip.
"""
from __future__ import annotations

import subprocess
from pathlib import Path

import numpy as np

# Umbrales calibrados (tabla en curiosidades/README.md, «Comprobación de movimiento»).
MOV_FPS = 10
MOV_ANCHO = 320
MOV_SALTO = 2               # pares de fotogramas separados 0,2 s
MOV_UMBRAL_DIF = 2.0        # diferencia de intensidad con signo (0-255, media 15x15) que cuenta como cambio
MOV_CAMBIO_LOCAL = 0.035    # fracción de imagen con cambio tras compensar el movimiento global
MOV_CELDAS = 0.012          # fracción de celdas de 24 px con movimiento propio coherente
MOV_FIJA_GLOBAL_PX = 0.10   # por debajo de esto, sin movimiento global: imagen fija
MOV_MARCO = 0.20            # fracción del fotograma ocupada por bandas estáticas pegadas al borde: imagen dentro de un recuadro
MOV_MARCO_RANGO = 2.0       # una columna/fila cuenta como banda si ningún píxel varía más de esto (0-255) en todo el plano
MOV_MARCO_PLANO = 9.0       # ... y su valor es casi uniforme (desviación típica a lo largo de la banda <= esto)


def _fotogramas(clip: Path, t_in: float, dur: float, fps: int = MOV_FPS, ancho: int = MOV_ANCHO) -> np.ndarray:
    pr = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height",
                         "-of", "csv=p=0", str(clip)], capture_output=True, text=True, check=True)
    w, h = map(int, pr.stdout.strip().split(",")[:2])
    hh = int(round(ancho * h / w / 2) * 2)
    out = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t_in:.3f}", "-t", f"{max(dur, 0.5):.3f}", "-i", str(clip),
                          "-vf", f"fps={fps},scale={ancho}:{hh}:flags=area,format=gray", "-f", "rawvideo", "-"],
                         capture_output=True, check=True).stdout
    n = len(out) // (ancho * hh)
    return np.frombuffer(out[:n * ancho * hh], np.uint8).reshape(n, hh, ancho)


def _par(a8: np.ndarray, b8: np.ndarray) -> tuple[float, float, float]:
    """(global_px, cambio_local, celdas_movimiento) entre dos fotogramas."""
    import cv2
    a, b = a8.astype(np.float32), b8.astype(np.float32)
    H, W = a.shape
    m = int(0.08 * min(H, W))
    ys, xs = np.mgrid[m:H - m:6, m:W - m:6]
    tex = np.hypot(cv2.Sobel(a, cv2.CV_32F, 1, 0), cv2.Sobel(a, cv2.CV_32F, 0, 1))[ys, xs] > 15
    Hi = np.eye(3, dtype=np.float32)
    glob = 0.0
    if tex.sum() >= 30:
        flow = cv2.calcOpticalFlowFarneback(a8, b8, None, 0.5, 4, 21, 3, 5, 1.2, 0)
        p0 = np.stack([xs[tex], ys[tex]], 1).astype(np.float32)
        Hm, _ = cv2.findHomography(p0, p0 + flow[ys[tex], xs[tex]], cv2.RANSAC, 1.0)
        if Hm is not None:
            Hi = np.linalg.inv(Hm).astype(np.float32)
    try:
        _, Hi = cv2.findTransformECC(b, a, Hi, cv2.MOTION_HOMOGRAPHY,
                                     (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 60, 1e-6), None, 5)
    except cv2.error:
        pass
    if tex.sum() >= 30:
        Hm = np.linalg.inv(Hi).astype(np.float32)
        glob = float(np.median(np.linalg.norm(cv2.perspectiveTransform(p0[None], Hm)[0] - p0, axis=1)))
    wa = cv2.warpPerspective(a, Hi, (W, H), flags=cv2.INTER_LINEAR + cv2.WARP_INVERSE_MAP)
    val = cv2.warpPerspective(np.ones_like(a8), Hi, (W, H), flags=cv2.INTER_NEAREST + cv2.WARP_INVERSE_MAP) > 0
    val = cv2.erode(val.astype(np.uint8), np.ones((9, 9), np.uint8)) > 0
    val[:m] = val[-m:] = False
    val[:, :m] = val[:, -m:] = False
    if val.sum() < 100:
        return glob, 0.0, 0.0
    # ganancia y desplazamiento de brillo (parpadeo de película, exposición automática) fuera: no es movimiento
    A = np.stack([wa[val], np.ones(int(val.sum()), np.float32)], 1)
    gan, off = np.linalg.lstsq(A, b[val], rcond=None)[0]
    # diferencia CON SIGNO suavizada 15x15: el ruido, el grano, la compresión y el remuestreo de un zoom digital
    # sobre una foto nítida son de media cero y se cancelan; lo que cambia de verdad (algo que se mueve, se
    # enciende o cambia de forma) deja una mancha coherente que sobrevive
    dif = np.abs(cv2.blur(wa * gan + off - b, (15, 15)))[val]
    cambio = float(np.mean(dif > MOV_UMBRAL_DIF))
    # movimiento propio coherente tras compensar el global
    wa8 = np.clip(wa, 0, 255).astype(np.uint8)
    ff = cv2.calcOpticalFlowFarneback(wa8, b8, None, 0.5, 3, 15, 3, 5, 1.2, 0)
    fb = cv2.calcOpticalFlowFarneback(b8, wa8, None, 0.5, 3, 15, 3, 5, 1.2, 0)
    t2 = (np.hypot(cv2.Sobel(b, cv2.CV_32F, 1, 0), cv2.Sobel(b, cv2.CV_32F, 0, 1)) > 20) & val
    yy, xx = np.nonzero(t2)
    if len(yy) < 50:
        return glob, cambio, 0.0
    if len(yy) > 4000:
        sel = np.random.default_rng(0).choice(len(yy), 4000, replace=False)
        yy, xx = yy[sel], xx[sel]
    v = ff[yy, xx]
    x2 = np.clip(np.round(xx + v[:, 0]).astype(int), 0, W - 1)
    y2 = np.clip(np.round(yy + v[:, 1]).astype(int), 0, H - 1)
    mv = (np.linalg.norm(v, axis=1) > 0.5) & (np.linalg.norm(v + fb[y2, x2], axis=1) < 0.5)
    shape = ((H + 23) // 24, (W + 23) // 24)
    c, t = np.zeros(shape), np.zeros(shape)
    np.add.at(c, (yy // 24, xx // 24), mv)
    np.add.at(t, (yy // 24, xx // 24), 1)
    frac = np.where(t >= 15, c / np.maximum(t, 1), 0.0)
    return glob, cambio, float(np.mean(frac > 0.5))


def marco(fr: np.ndarray) -> float:
    """Fracción del fotograma ocupada por bandas estáticas y planas pegadas a los bordes (pillarbox/letterbox).

    Una cámara real sobre el espacio o la noche siempre tiene algo de ruido o de movimiento en alguna parte de cada
    columna: solo una banda digital (negro puro, iconos, pantalla dentro de pantalla) es idéntica en todo el plano.
    Si el contenido está enmarcado así, lo que se ve es un recuadro con una imagen o un vídeo reencuadrado, no el
    fotograma de una cámara, y su zoom o giro suave es el de una imagen dentro del recuadro.
    """
    if len(fr) < 3:
        return 0.0
    f = fr.astype(np.float32)
    H, W = f.shape[1:]
    est = (f.max(0) - f.min(0)) <= MOV_MARCO_RANGO
    med = np.median(f, 0)
    col = est.all(0) & (med.std(0) <= MOV_MARCO_PLANO)
    fil = est.all(1) & (med.std(1) <= MOV_MARCO_PLANO)

    def tramo(v):
        k = 0
        for x in v:
            if not x:
                break
            k += 1
        return k
    L, R, T, B = tramo(col), tramo(col[::-1]), tramo(fil), tramo(fil[::-1])
    return float(1 - (max(W - L - R, 0) * max(H - T - B, 0)) / (W * H))


def veredicto(global_px: float, cambio_local: float, celdas: float, marco_frac: float = 0.0) -> tuple[str, str]:
    if marco_frac >= MOV_MARCO:
        return "ken_burns", "imagen dentro de un recuadro (bandas estáticas pegadas al borde): pantalla dentro de pantalla"
    if celdas >= MOV_CELDAS or cambio_local >= MOV_CAMBIO_LOCAL:
        return "real", "movimiento o cambio propio tras compensar la cámara"
    if global_px < MOV_FIJA_GLOBAL_PX:
        return "fija", "no se mueve nada"
    return "ken_burns", "solo paneo/zoom/traslación uniforme de una imagen fija"


def medir_fotogramas(fr: np.ndarray, salto: int = MOV_SALTO) -> dict:
    if len(fr) <= salto:
        return dict(veredicto="fija", motivo="demasiado corto para medir", pares=0, global_px=0.0, cambio_local=0.0, celdas_movimiento=0.0, marco=0.0)
    r = np.array([_par(fr[i], fr[i + salto]) for i in range(len(fr) - salto)])
    g, c, ce = (float(np.median(r[:, j])) for j in range(3))
    mc = marco(fr)
    v, mot = veredicto(g, c, ce, mc)
    return dict(veredicto=v, motivo=mot, pares=len(r), global_px=round(g, 3), cambio_local=round(c, 3), celdas_movimiento=round(ce, 3),
                marco=round(mc, 3))


def medir(clip: str | Path, t_in: float, dur: float) -> dict:
    return medir_fotogramas(_fotogramas(Path(clip), t_in, dur))


def comprobar_planos(planos: list[dict], bounds: list[tuple[int, int]], medios: Path, fps: int) -> list[dict]:
    """Mide cada plano de vídeo en el tramo que se usa. Las fotos las gobierna reglas.py."""
    from curiosidades.montaje.reglas import es_foto
    out = []
    for k, s in enumerate(planos):
        if es_foto(s["clip"]):
            continue
        dur = (bounds[k][1] - bounds[k][0]) / fps
        r = medir(Path(medios) / s["clip"], float(s.get("in", 0)), dur)
        r.update(plano=k, clip=s["clip"], dur=round(dur, 3), **{"in": s.get("in", 0)})
        out.append(r)
    return out


def fallos(medidas: list[dict]) -> list[dict]:
    return [dict(plano=m["plano"], regla=f"sin movimiento real ({m['veredicto']}: {m['motivo']}; cambio local {m['cambio_local']} "
                 f"< {MOV_CAMBIO_LOCAL}, celdas con movimiento {m['celdas_movimiento']} < {MOV_CELDAS}, global {m['global_px']} px, "
                 f"marco {m.get('marco', 0.0)}{' >= ' + str(MOV_MARCO) if m.get('marco', 0.0) >= MOV_MARCO else ''})",
                 clip=m["clip"], dur=m["dur"])
            for m in medidas if m["veredicto"] != "real"]
