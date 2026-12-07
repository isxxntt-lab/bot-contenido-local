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
    ok = [dict(clip="a.mp4"), dict(clip="b.jpg", sin_video="no hay vídeo"), dict(clip="d.mp4")]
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
