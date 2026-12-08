"""Pruebas del pipeline de curiosidades (curiosidades/montaje) sin medios ni GPU."""
from pathlib import Path

import pytest

from curiosidades.montaje import hoja, licencias, proyecto, reglas

RAIZ = Path(__file__).resolve().parent.parent
PROY = RAIZ / "curiosidades" / "proyectos"
FRASES = ["La Luna: está lejos.", "Desde allí se ve la Tierra.", "Suscríbete para más curiosidades."]


def _hoja(**extra):
    h = {
        "formato": "hoja_curiosidades", "version": "v4_5", "slug": "x", "titulo": "X",
        "frases": [{"texto": f, "busqueda_video": ["q"]} for f in FRASES],
        "anclas": {"titulos": [{"lineas": ["LA", "LUNA"], "ancla": {"frase": 0, "palabra": 0}}],
                   "destellos": [{"frase": 1, "palabra": 0}], "cierre": {"frase": 2, "palabra": 0}},
        "fuentes": [{"dato": "d", "urls": ["https://a", "https://b"]}],
    }
    h.update(extra)
    return h


def _plano(ancla, clip="v.mp4", **kw):
    return dict(ancla=ancla, clip=clip, licencia=dict(fuente="NASA", licencia="NASA (dominio público)", autor="NASA"), **kw)


def test_resolver_anclas():
    assert hoja.resolver({"frase": 1, "palabra": 0}, FRASES) == 4
    assert hoja.resolver({"frase": 1, "texto": "tierra"}, FRASES) == 9
    assert hoja.resolver(5, FRASES) == 5
    with pytest.raises(hoja.HojaInvalida):
        hoja.resolver({"frase": 0, "texto": "marte"}, FRASES)


def test_a_proyecto_destello_y_cierre():
    planos = [_plano(0), _plano({"frase": 1, "palabra": 0}), _plano({"frase": 2, "palabra": 0})]
    pj, frases, out = hoja.a_proyecto(_hoja(), planos)
    assert frases == FRASES
    assert out[1]["destello"] and out[1]["palabra_inicio"] == 4
    assert out[2]["boton"] and out[2]["palabra_inicio"] == 10
    assert pj["titulos"][0]["palabra"] == 0


def test_hoja_exige_dos_fuentes_y_plano_en_destello():
    with pytest.raises(hoja.HojaInvalida):
        hoja.a_proyecto(_hoja(fuentes=[{"dato": "d", "urls": ["https://a"]}]), [_plano(0)])
    with pytest.raises(hoja.HojaInvalida):
        hoja.a_proyecto(_hoja(), [_plano(0), _plano({"frase": 2, "palabra": 0})])


def _palabras():
    out, t = [], 0.0
    for i, f in enumerate(FRASES):
        for w in f.split():
            out.append(dict(tok=w, t0=t, t1=t + 0.4, frase=i))
            t += 0.5
    return out


def test_reglas_metraje():
    pal = _palabras()  # 14 palabras, 7 s
    planos = [dict(clip="a.mp4"), dict(clip="b.jpg"), dict(clip="c.jpg"), dict(clip="d.mp4")]
    bounds = [(0, 60), (60, 150), (150, 180), (180, 210)]
    fallos = reglas.comprobar(planos, bounds, pal, 30)
    txt = " ".join(f["regla"] for f in fallos)
    assert "falta 'sin_video'" in txt and "imagen fija 3.00 s" in txt and "dos fotos seguidas" in txt
    with pytest.raises(reglas.MetrajeInvalido):
        reglas.aplicar(fallos, "fallar")
    reglas.aplicar(fallos, "avisar")
    ok = [dict(clip="a.mp4", origen="camara_real"), dict(clip="b.jpg", sin_video="no hay vídeo"), dict(clip="d.mp4", origen="camara_real")]
    assert reglas.comprobar(ok, [(0, 60), (60, 110), (110, 210)], pal, 30) == []


@pytest.mark.parametrize("nombre", ["s10_aguas", "s09_tierra_lejos"])
def test_proyectos_del_repo_validan(nombre):
    p = proyecto.cargar(PROY / nombre, medios="/no/hace/falta")
    assert p.frases[-1] == "Suscríbete para más curiosidades."
    assert p.planos[-1]["boton"]
    md = licencias.generar(p, ["swoosh_cambio_2", "click_cifra"])
    assert "caja_registradora" not in md.split("Sin caja_registradora")[0]


def test_validar_detecta_titulo_y_efecto_prohibido():
    p = proyecto.cargar(PROY / "s10_aguas", medios="/x")
    p.titulos = [dict(lineas=["MARTE"], palabra=0, dur=1.5)]
    p.efectos = [dict(efecto="caja_registradora", palabra=3)]
    with pytest.raises(proyecto.ProyectoInvalido) as e:
        proyecto.validar(p)
    assert "MARTE" in str(e.value) and "prohibido" in str(e.value)


def test_hoja_de_guiones_y_escenas_tal_cual():
    """escenas_09.json (Guiones y Escenas) se lee sin tocar: anclas por índice, swoosh en los cortes, foto permitida."""
    import json
    h = json.load(open(PROY / "s09_tierra_lejos" / "hoja.json", encoding="utf-8"))
    planos = hoja.planos_plantilla(h)
    assert planos and all(isinstance(s["ancla_palabra"]["i"], int) for s in planos)
    for s in planos:
        s["clip"] = "x.mp4"
    pj, frases, out = hoja.a_proyecto(h, planos)
    destellos = [s for s in out if s.get("destello")]
    assert [s["palabra_inicio"] for s in destellos] == [43, 87, 119]
    assert all(s.get("swoosh", "").startswith("swoosh_cambio") for s in destellos)
    assert pj["swoosh_gancho"] == "swoosh_cambio_1"
    assert not any(e["efecto"].startswith("swoosh") for e in pj["efectos"])
    assert pj["frases_con_foto"] == [10]
    # «La estación espacial»: el título entra con «estación», no con «La»
    assert {t["lineas"][0]: t["palabra"] for t in pj["titulos"]}["ESTACIÓN"] == 7


def test_ancla_por_indice_comprueba_norm():
    with pytest.raises(hoja.HojaInvalida):
        hoja.resolver({"i": 1, "norm": "marte"}, FRASES)
    assert hoja.resolver({"i": 1, "norm": "luna"}, FRASES) == 1


def test_cifras_habladas():
    tn = [proyecto.norm_palabra(t) for t in "a un millón cuatrocientas mil muestras menos de un segundo dos veces y media".split()]
    assert proyecto.cifra_dicha(tn, 2, "+1.400.000")
    assert proyecto.cifra_dicha(tn, 6, "< 1")
    assert proyecto.cifra_dicha(tn, 10, "×2,5")
    assert not proyecto.cifra_dicha(tn, 10, "69")


def test_unica_foto_entre_dos_videos():
    pal = _palabras()
    dos = [dict(clip="a.mp4"), dict(clip="b.jpg", sin_video="x"), dict(clip="c.mp4"), dict(clip="d.jpg", sin_video="x"), dict(clip="e.mp4")]
    b = [(0, 40), (40, 80), (80, 120), (120, 160), (160, 210)]
    assert any("más de una foto" in f["regla"] for f in reglas.comprobar(dos, b, pal, 30))
    al_final = [dict(clip="a.mp4"), dict(clip="b.jpg", sin_video="x")]
    assert any("justo antes y otro justo después" in f["regla"] for f in reglas.comprobar(al_final, [(0, 150), (150, 210)], pal, 30))
    fuera = [dict(clip="a.mp4", palabra_inicio=0), dict(clip="b.jpg", sin_video="x", palabra_inicio=4), dict(clip="c.mp4", palabra_inicio=6)]
    assert any("foto_permitida" in f["regla"] for f in reglas.comprobar(fuera, [(0, 60), (60, 100), (100, 210)], pal, 30, frases_con_foto=[2]))


def test_origen_camara_real_obligatorio():
    pal = _palabras()
    b = [(0, 100), (100, 210)]
    sin = reglas.comprobar([dict(clip="a.mp4"), dict(clip="b.mp4", origen="camara_real")], b, pal, 30)
    assert [f["plano"] for f in sin] == [0] and "falta 'origen'" in sin[0]["regla"]
    for o in ("presentador", "ilustracion", "render_3d", "animacion"):
        f = reglas.comprobar([dict(clip="a.mp4", origen=o), dict(clip="b.mp4", origen="camara_real")], b, pal, 30)
        assert f and "no permitido" in f[0]["regla"]


# --- comprobación de movimiento real (movimiento.py) con vídeos sintéticos ---

def _textura(h=360, w=640, semilla=1):
    import numpy as np
    cv2 = pytest.importorskip("cv2")
    r = np.random.default_rng(semilla)
    img = cv2.GaussianBlur(r.uniform(0, 255, (h, w)).astype(np.float32), (0, 0), 3)
    for _ in range(60):   # formas con bordes nítidos, como una foto
        x, y = int(r.integers(0, w)), int(r.integers(0, h))
        cv2.circle(img, (x, y), int(r.integers(5, 30)), float(r.uniform(0, 255)), -1)
    img = (img - img.min()) / (img.max() - img.min()) * 230 + 10
    return img.astype(np.float32)


def _ken_burns(img, n=20, zoom=0.004, dx=1.5):
    import numpy as np
    cv2 = pytest.importorskip("cv2")
    h, w = img.shape
    out = []
    for i in range(n):
        z = 1 + zoom * i
        M = np.float32([[z, 0, (1 - z) * w / 2 + dx * i], [0, z, (1 - z) * h / 2 + 0.27 * dx * i]])
        f = cv2.warpAffine(img, M, (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REFLECT)
        out.append(cv2.resize(f, (320, 180), interpolation=cv2.INTER_AREA))
    return np.clip(np.array(out), 0, 255).astype(np.uint8)


def test_movimiento_rechaza_paneo_zoom_de_foto():
    from curiosidades.montaje import movimiento
    r = movimiento.medir_fotogramas(_ken_burns(_textura()))
    assert r["veredicto"] == "ken_burns", r
    assert movimiento.fallos([dict(r, plano=3, clip="foto_con_zoom.mp4", dur=2.0)])


def test_movimiento_rechaza_imagen_fija():
    from curiosidades.montaje import movimiento
    r = movimiento.medir_fotogramas(_ken_burns(_textura(), zoom=0.0, dx=0.0))
    assert r["veredicto"] == "fija", r


def test_movimiento_acepta_objetos_que_se_mueven_solos():
    import numpy as np
    cv2 = pytest.importorskip("cv2")
    from curiosidades.montaje import movimiento
    fondo = _ken_burns(_textura(), zoom=0.002, dx=1.0).astype(np.float32)   # la cámara también panea
    pieza = _textura(60, 60, semilla=7)
    vid = []
    for i, f in enumerate(fondo):
        f = f.copy()
        for j, (x, y) in enumerate([(20 + 6 * i, 30), (200 - 5 * i, 90), (120, 10 + 4 * i), (60 + 3 * i, 110 - 3 * i)]):
            p = cv2.resize(pieza, (40, 40))
            f[y:y + 40, x:x + 40] = p[: f[y:y + 40, x:x + 40].shape[0], : f[y:y + 40, x:x + 40].shape[1]]
        vid.append(f)
    r = movimiento.medir_fotogramas(np.clip(np.array(vid), 0, 255).astype(np.uint8))
    assert r["veredicto"] == "real", r


def test_movimiento_no_confunde_parpadeo_con_movimiento():
    import numpy as np
    from curiosidades.montaje import movimiento
    kb = _ken_burns(_textura()).astype(np.float32)
    ganancia = 1 + 0.06 * np.sin(np.arange(len(kb)) * 2.1)   # parpadeo de película escaneada
    r = movimiento.medir_fotogramas(np.clip(kb * ganancia[:, None, None] + 3, 0, 255).astype(np.uint8))
    assert r["veredicto"] == "ken_burns", r


def test_estilo_de_titulos_por_defecto_es_grueso_con_sombra():
    from curiosidades.montaje import config as C
    import json
    assert C.ESTILO_TITULOS["contorno"] >= 10 and C.ESTILO_TITULOS["sombra_k"] >= 0.9
    s10 = json.loads((PROY / "s10_aguas" / "proyecto.json").read_text(encoding="utf-8"))
    assert s10["estilo_titulos"] == {k: v for k, v in C.ESTILO_TITULOS_V22.items()}


# --- cola tras «Suscríbete» y pop uniforme de los títulos (8-12-2026) ---

def test_cola_de_medio_segundo_tras_el_cierre():
    from curiosidades.montaje import config as C, render
    assert C.COLA_TRAS_CIERRE == 0.5
    pal = [dict(tok="Suscríbete", t0=53.13, t1=53.74), dict(tok="curiosidades.", t0=54.23, t1=54.77)]
    assert render.duracion_final(dict(duracion_s=54.881, palabras=pal)) == 55.27
    assert render.duracion_final(dict(duracion_s=60.0, palabras=pal)) == 60.0   # nunca se acorta


def test_pop_de_titulos_igual_al_de_la_cifra_y_sin_tracking():
    import inspect
    from curiosidades.montaje import render
    src = inspect.getsource(render.Render.draw_titles)
    codigo = "\n".join(l for l in src.splitlines() if not l.strip().startswith("#"))
    assert "pop_scale(" in codigo and "zoom" not in codigo
    # pop_scale: 0 -> 125 % en 0,12 s, vuelta a 100 % en 0,10 s
    fps = render.FPS
    assert render.pop_scale(0) == 0.0
    vals = [render.pop_scale(j) for j in range(0, 12)]
    assert abs(max(vals) - 1.25) < 0.05 and vals.index(max(vals)) in (3, 4)   # pico 125 % hacia 0,12 s
    assert all(abs(v - 1.0) < 1e-6 for v in vals[7:])                          # 100 % desde 0,22 s
    lay = inspect.getsource(render.Render.title_layer)
    assert "track" in lay   # el tracking sigue en title_layer, pero draw_titles lo llama con prog=1 (track 0)
    assert "self.title_layer(lines, 1.0" in src


# --- comprobación OCR de texto en el metraje (8-12-2026) ---

S09V1 = Path("/home/box/pruebas_curiosidades/s09_tierra_lejos/_medios/nasa")
S09V2 = Path("/home/box/pruebas_curiosidades/s09_tierra_lejos_v2/_medios/nasa")


def _ocr_ok():
    import shutil
    pytest.importorskip("pytesseract")
    if shutil.which("tesseract") is None:
        pytest.skip("falta tesseract")


@pytest.mark.skipif(not (S09V1 / "earthrise_anim.mp4").exists(), reason="sin el Earthrise del s09 v1")
def test_texto_rechaza_earthrise_s09v1_con_subtitulos():
    _ocr_ok()
    from curiosidades.montaje import texto
    r = texto.medir(S09V1 / "earthrise_anim.mp4", 26.6, 1.3)   # plano 13 del s09 v1 (25,9-27,2 s)
    assert r["texto"], r
    assert any("Anders" in l for d in r["detecciones"] for l in d["lineas"]), r
    assert texto.fallos([dict(r, plano=13, clip="nasa/earthrise_anim.mp4", dur=1.3)])


@pytest.mark.parametrize("clip,t_in,dur", [
    ("cupula.mp4", 12.0, 2.0),
    ("tierra65_b.mp4", 8.0, 2.0),
    ("amanecer_65b.mp4", 10.0, 2.0),
])
def test_texto_deja_pasar_clips_nasa_limpios(clip, t_in, dur):
    if not (S09V2 / clip).exists():
        pytest.skip(f"sin {clip}")
    _ocr_ok()
    from curiosidades.montaje import texto
    r = texto.medir(S09V2 / clip, t_in, dur)
    assert not r["texto"], r
    assert texto.fallos([dict(r, plano=0, clip=clip, dur=dur)]) == []


def test_texto_integrado_en_render_con_opcion_y_salida_3():
    import inspect
    from curiosidades.montaje import __main__ as m
    src = inspect.getsource(m.main)
    assert '"--texto"' in src and '"fallar", "avisar", "no"' in src
    assert "texto.comprobar_planos(" in src and 'rep["texto"]' in src
    assert "sys.exit(3)" in src


# --- imagen dentro de un recuadro (Luna y Marte del s09 v2, 8-12-2026) ---

def _con_objetos():
    import numpy as np
    cv2 = pytest.importorskip("cv2")
    fondo = _ken_burns(_textura(), zoom=0.002, dx=1.0).astype(np.float32)
    pieza = _textura(60, 60, semilla=7)
    vid = []
    for i, f in enumerate(fondo):
        f = f.copy()
        for (x, y) in [(20 + 6 * i, 30), (200 - 5 * i, 90), (120, 10 + 4 * i), (60 + 3 * i, 110 - 3 * i)]:
            p = cv2.resize(pieza, (40, 40))
            f[y:y + 40, x:x + 40] = p[: f[y:y + 40, x:x + 40].shape[0], : f[y:y + 40, x:x + 40].shape[1]]
        vid.append(f)
    return np.clip(np.array(vid), 0, 255).astype(np.uint8)


def test_movimiento_rechaza_imagen_dentro_de_un_recuadro():
    from curiosidades.montaje import movimiento
    vid = _con_objetos()
    assert movimiento.medir_fotogramas(vid)["veredicto"] == "real"          # sin recuadro pasa
    enm = vid.copy()
    enm[:, :, :40] = 0            # banda negra izquierda exacta (12,5 %)
    enm[:, :, -40:] = 0           # y derecha
    r = movimiento.medir_fotogramas(enm)
    assert r["marco"] >= movimiento.MOV_MARCO and r["veredicto"] == "ken_burns", r
    assert "recuadro" in r["motivo"] and movimiento.fallos([dict(r, plano=7, clip="luna.mp4", dur=2.5)])


def test_movimiento_marco_no_confunde_cielo_negro_con_ruido():
    import numpy as np
    from curiosidades.montaje import movimiento
    vid = _con_objetos().copy()
    rng = np.random.default_rng(3)
    vid[:, :, :80] = rng.integers(0, 6, vid[:, :, :80].shape).astype(np.uint8)   # espacio negro con ruido de sensor
    assert movimiento.marco(vid) < movimiento.MOV_MARCO


LUNA_MARTE = Path("/home/box/pruebas_curiosidades/s09_tierra_lejos_v2/_medios/nasa")


@pytest.mark.skipif(not (LUNA_MARTE / "a2w_luna_tierra.mp4").exists(), reason="sin los clips del s09 v2")
@pytest.mark.parametrize("clip,t_in,dur,debe", [
    ("a2w_luna_tierra.mp4", 4.0, 2.567, "ken_burns"),     # Luna 14,77-17,33 s
    ("marte_descenso.mp4", 60.0, 2.167, "ken_burns"),     # Marte 28,53-30,7 s
    ("tierra_iss_65a.mp4", 14.0, 2.1, "real"),
    ("ciudades_noche_b.mp4", 9.0, 1.7, "real"),           # noche negra pero sin bandas digitales
    ("cupula.mp4", 12.0, 2.067, "real"),
])
def test_movimiento_luna_y_marte_del_s09v2(clip, t_in, dur, debe):
    pytest.importorskip("cv2")
    from curiosidades.montaje import movimiento
    assert movimiento.medir(LUNA_MARTE / clip, t_in, dur)["veredicto"] == debe
