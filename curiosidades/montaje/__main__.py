"""CLI del montaje: voz -> tiempos por palabra -> imagen -> destello -> mezcla -> MP4 + licencias.

No publica nada, no sube nada y no toca la tarea programada BotContenidoLocal.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

from curiosidades.montaje import config as C
from curiosidades.montaje import licencias, proyecto


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m curiosidades.montaje")
    ap.add_argument("proyecto", help="carpeta con proyecto.json, frases.json y planos.json")
    ap.add_argument("--salida", required=True, help="carpeta de entrega (video.mp4, licencias.md, informe.json)")
    ap.add_argument("--trabajo", default=None, help="carpeta para intermedios (por defecto <salida>/_work)")
    ap.add_argument("--medios", default=None, help="raíz de los clips (sustituye a 'medios' de proyecto.json)")
    ap.add_argument("--tomas", default=None, help="carpeta con D_<frase>_s<semilla>.wav")
    ap.add_argument("--palabras", default=None, help="usar estos tiempos por palabra en vez de Whisper (depuración)")
    ap.add_argument("--hasta", choices=["voz", "palabras", "imagen", "todo"], default="todo")
    ap.add_argument("--conservar-intermedios", action="store_true")
    ap.add_argument("--movimiento", choices=["fallar", "avisar", "no"], default=None,
                    help="comprobación de movimiento real (por defecto la de proyecto.json, y si no 'fallar')")
    ap.add_argument("--texto", choices=["fallar", "avisar", "no"], default=None,
                    help="comprobación OCR de texto en el metraje (subtítulos, rótulos, logos); por defecto la de proyecto.json, y si no 'fallar'")
    a = ap.parse_args(argv)

    p = proyecto.cargar(a.proyecto, medios=a.medios, tomas=a.tomas)
    sal = Path(a.salida)
    sal.mkdir(parents=True, exist_ok=True)
    tr = Path(a.trabajo) if a.trabajo else sal / "_work"
    tr.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    log = lambda *x: print(f"[{time.time() - t0:6.0f}s]", *x, flush=True)

    from curiosidades.montaje import voz, palabras
    # 1) voz
    if p.tomas_elegidas:
        elegidas, cand = p.tomas_elegidas, None
        log("voz: tomas fijadas en proyecto.json")
    else:
        log("voz: eligiendo tomas por confianza de Whisper (semillas 42-45)")
        elegidas, cand = voz.elegir_tomas(p.frases, p.tomas, tr / "eleccion_cache.json")
    wav = tr / "voz_comp.wav"
    inf = voz.montar(p.frases, p.tomas, elegidas, wav)
    inf["elegidas"] = elegidas
    if cand:
        inf["candidatos"] = cand
    json.dump(inf, open(tr / "voz_informe.json", "w"), ensure_ascii=False, indent=1)
    log("voz:", inf["duracion_s"], "s", elegidas)
    if a.hasta == "voz":
        return
    # 2) tiempos por palabra
    if a.palabras:
        vp = json.load(open(a.palabras))
        log("palabras: tomadas de", a.palabras)
    else:
        vp = palabras.whisper_palabras(wav, p.frases, inf)
        json.dump(vp, open(tr / "voz_palabras_whisper.json", "w"), ensure_ascii=False, indent=0)
        vp = palabras.refinar(vp, inf, wav)
        log("palabras: Whisper", C.WHISPER_MODELO, C.WHISPER_COMPUTE, "sin alinear:", vp["sin_alinear_whisper"])
    json.dump(vp, open(tr / "voz_palabras.json", "w"), ensure_ascii=False, indent=0)
    if a.hasta == "palabras":
        return
    # 3) imagen + destello
    from curiosidades.montaje import render, mezcla
    R = render.Render(p, vp)
    rep = R.informe()
    for x in rep["planos"]:
        if x["aviso"]:
            log("aviso plano", x["plano"], x["aviso"], x["dur"])
    from curiosidades.montaje import reglas
    fallos = reglas.comprobar(p.planos, R.BOUNDS, vp["palabras"], C.FPS, p.extra.get("frases_con_foto"))
    rep["reglas_metraje"] = dict(modo=p.extra.get("reglas_metraje", "fallar"), incumplimientos=fallos)
    json.dump(rep, open(tr / "planos_informe.json", "w"), ensure_ascii=False, indent=1)
    reglas.aplicar(fallos, rep["reglas_metraje"]["modo"])
    # movimiento real: nada de fotos con paneo/zoom disfrazadas de vídeo
    modo_mov = a.movimiento or p.extra.get("movimiento", "fallar")
    if modo_mov != "no":
        from curiosidades.montaje import movimiento
        medidas = movimiento.comprobar_planos(p.planos, R.BOUNDS, p.medios, C.FPS)
        f_mov = movimiento.fallos(medidas)
        rep["movimiento"] = dict(modo=modo_mov, umbrales=dict(cambio_local=movimiento.MOV_CAMBIO_LOCAL, celdas=movimiento.MOV_CELDAS, marco=movimiento.MOV_MARCO,
                                 fija_global_px=movimiento.MOV_FIJA_GLOBAL_PX), medidas=medidas, incumplimientos=f_mov)
        json.dump(rep, open(tr / "planos_informe.json", "w"), ensure_ascii=False, indent=1)
        for m in medidas:
            log("movimiento plano", m["plano"], m["clip"], m["veredicto"], "cambio", m["cambio_local"], "celdas", m["celdas_movimiento"])
        reglas.aplicar(f_mov, modo_mov)
    # texto en el metraje (OCR): subtítulos, rótulos, logos con texto, marcas de agua
    modo_txt = a.texto or p.extra.get("texto", "fallar")
    if modo_txt != "no":
        from curiosidades.montaje import texto
        try:
            medidas_t = texto.comprobar_planos(p.planos, R.BOUNDS, p.medios, C.FPS)
            f_txt = texto.fallos(medidas_t)
            rep["texto"] = dict(modo=modo_txt, umbrales=dict(fps=texto.TXT_FPS, conf=texto.TXT_CONF,
                                linea_palabras=texto.TXT_LINEA_PALABRAS, fraccion_min=texto.TXT_FRAC_MIN),
                                medidas=medidas_t, incumplimientos=f_txt)
        except texto.OCRNoDisponible as e:
            f_txt = [dict(regla=f"comprobación de texto no disponible: {e}")]
            rep["texto"] = dict(modo=modo_txt, error=str(e), incumplimientos=f_txt)
        json.dump(rep, open(tr / "planos_informe.json", "w"), ensure_ascii=False, indent=1)
        for m in rep["texto"].get("medidas", []):
            log("texto plano", m["plano"], m["clip"], "TEXTO" if m["texto"] else "limpio", f"{m['con_texto']}/{m['fotogramas']}")
        try:
            reglas.aplicar(f_txt, modo_txt)
        except reglas.MetrajeInvalido as e:
            # se deja constancia en informe.json de la entrega y se sale con 3
            informe = dict(proyecto=p.slug, titulo=p.titulo, video=None, planos=rep, rechazado=str(e), publicado=False)
            json.dump(informe, open(sal / "informe.json", "w"), ensure_ascii=False, indent=1, default=float)
            log("RECHAZADO:", e)
            sys.exit(3)
    R.encode(tr / "video_sin_audio.mp4")
    render.destello(tr / "video_sin_audio.mp4", tr / "video_destello.mp4", rep["cambios"])
    if not a.conservar_intermedios:
        (tr / "video_sin_audio.mp4").unlink()
    log("imagen lista; cambios de tema", rep["cambios"])
    if a.hasta == "imagen":
        return
    # 4) mezcla
    cortes = [(R.start_t(k), s.get("swoosh")) for k, s in enumerate(p.planos) if s.get("destello")]
    mz = mezcla.mezclar(wav, vp, cortes, p.efectos, p.musica, p.swoosh_gancho, tr / "mix", tr / "mix" / "mezcla.wav",
                        hasta=R.DUR if R.DUR > vp["duracion_s"] + 1e-3 else None)
    log("mezcla:", mz["LUFS"], "LUFS; música", mz["musica_bajo_voz_LU"], "LU bajo la voz")
    # 5) MP4
    mp4 = sal / "video.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(tr / "video_destello.mp4"), "-i", str(tr / "mix" / "mezcla.wav"),
                    "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "256k", "-ar", "48000",
                    "-movflags", "+faststart", str(mp4)], check=True)
    if not a.conservar_intermedios:
        (tr / "video_destello.mp4").unlink()
    dur = float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(mp4)]))
    # 6) comprobaciones del formato
    P = vp["palabras"]
    i_s = R.i_susc
    fin_ultimo_dato = P[i_s - 1]["t1"]
    checks = dict(
        ultimo_dato_antes_de_suscribete=fin_ultimo_dato < P[i_s]["t0"],
        cierre_entra_con_suscribete=abs(rep["suscribete"]["corte_cierre"] - P[i_s]["t0"]) <= 1.0 / C.FPS + 1e-6,
        efectos_prohibidos=[e["efecto"] for e in mz["efectos"] if any(x in e["efecto"] for x in C.EFECTOS_PROHIBIDOS)],
        lufs_ok=abs(mz["LUFS"] - C.LUFS_FINAL) <= 0.5,
    )
    efectos_usados = [e["efecto"] for e in mz["efectos"]]
    (sal / "licencias.md").write_text(licencias.generar(p, efectos_usados), encoding="utf-8")
    informe = dict(proyecto=p.slug, titulo=p.titulo, video=str(mp4), duracion_s=round(dur, 3), sha256=sha256(mp4), bytes=mp4.stat().st_size,
                   voz=dict(duracion_s=inf["duracion_s"], elegidas=elegidas, pausa=inf["pausa"]), fin_ultimo_dato_s=fin_ultimo_dato,
                   suscribete_s=P[i_s]["t0"], planos=rep, mezcla=mz, comprobaciones=checks, publicado=False)
    json.dump(informe, open(sal / "informe.json", "w"), ensure_ascii=False, indent=1, default=float)
    shutil.copy(tr / "voz_palabras.json", sal / "voz_palabras.json")
    log("listo:", mp4, round(dur, 3), "s", informe["sha256"])
    if not (checks["ultimo_dato_antes_de_suscribete"] and checks["cierre_entra_con_suscribete"] and not checks["efectos_prohibidos"] and checks["lufs_ok"]):
        log("AVISO: alguna comprobación del formato falló:", checks)
        sys.exit(3)


if __name__ == "__main__":
    main()
