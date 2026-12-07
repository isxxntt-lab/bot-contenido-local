"""Entrada del pipeline: la hoja v4_5 en JSON que entrega Guiones y Escenas (escenas_NN.json), leída tal cual.

Esquema completo: README.md de /home/box/curiosidades/hojas_json (copia del resumen en curiosidades/README.md).
Lo que usa el montaje:
 - formato "hoja_curiosidades", slug, titulo, frases[].texto (+ palabras[], que debe cuadrar con las frases);
 - anclas.titulos (lineas, dur|dur_s), anclas.cifras (txt|valor_pantalla, lab|etiqueta, dur|dur_s, sfx),
   anclas.destellos (cada cambio de tema = destello blanco con desenfoque), anclas.cierre («Suscríbete»);
 - efectos (swoosh del gancho, swoosh de cada cambio -> pico en el corte, otros efectos en su palabra);
 - fuentes (cada dato con 2 URL o más); frases[].foto_permitida (única excepción de foto).
 frases[].transicion.tipo se ignora: el cambio de tema es siempre el destello.
Un ancla es ancla_palabra {"i": índice global, "norm": ...} (manda si está), {"frase": i, "palabra": j},
{"frase": i, "texto": "palabra"} o un índice global entero. Los planos (planos.json) usan "palabra_inicio",
"ancla" o "ancla_palabra" con el mismo formato; planos_plantilla() saca el esqueleto desde los subplanos.
"""
from __future__ import annotations

from curiosidades.montaje.proyecto import norm_palabra


class HojaInvalida(ValueError):
    pass


def _ancla(x):
    """El ancla de un elemento de la hoja: ancla_palabra (con i global) manda; si no, ancla; si no, el propio elemento."""
    if isinstance(x, dict):
        if isinstance(x.get("ancla_palabra"), dict):
            return x["ancla_palabra"]
        if "ancla" in x:
            return x["ancla"]
    return x


def resolver(ancla, frases: list[str]) -> int:
    if isinstance(ancla, dict) and isinstance(ancla.get("i"), int):
        i = ancla["i"]
        toks = [t for f in frases for t in f.split()]
        if not (0 <= i < len(toks)):
            raise HojaInvalida(f"ancla {ancla}: índice fuera de la locución")
        if "norm" in ancla and norm_palabra(toks[i]) != ancla["norm"]:
            raise HojaInvalida(f"ancla {ancla}: la palabra {i} es «{toks[i]}», no «{ancla['norm']}»")
        return i
    if isinstance(ancla, int):
        return ancla
    i = ancla["frase"]
    base = sum(len(f.split()) for f in frases[:i])
    toks = frases[i].split()
    if "palabra" in ancla:
        j = ancla["palabra"]
    else:
        objetivo = norm_palabra(ancla["texto"])
        j = next((q for q, t in enumerate(toks) if norm_palabra(t) == objetivo), None)
        if j is None:
            raise HojaInvalida(f"ancla {ancla}: «{ancla['texto']}» no está en la frase {i} («{frases[i]}»)")
    if not (0 <= j < len(toks)):
        raise HojaInvalida(f"ancla {ancla}: palabra fuera de la frase {i}")
    return base + j


def _nombre_efecto(e: dict) -> str:
    n = e.get("efecto") or e.get("archivo") or ""
    return n[:-4] if n.endswith(".wav") else n


def a_proyecto(hoja: dict, planos: list[dict]) -> tuple[dict, list[str], list[dict]]:
    """Convierte hoja + planos al formato interno (proyecto.json, frases, planos con índices globales).

    Lee tal cual las hojas escenas_NN.json de Guiones y Escenas (anclas por índice de palabra en ancla_palabra.i).
    Los cambios de tema llevan siempre el destello blanco con desenfoque: frases[].transicion.tipo se ignora.
    """
    if hoja.get("formato") != "hoja_curiosidades":
        raise HojaInvalida("hoja.json: falta \"formato\": \"hoja_curiosidades\"")
    frases = [f["texto"] if isinstance(f, dict) else f for f in hoja["frases"]]
    if hoja.get("palabras"):
        toks = [t for f in frases for t in f.split()]
        if len(toks) != len(hoja["palabras"]):
            raise HojaInvalida(f"la hoja trae {len(hoja['palabras'])} palabras y las frases suman {len(toks)}")
    errs = [f"fuente con menos de 2 URL: {x.get('dato')}" for x in hoja.get("fuentes", []) if len(x.get("urls", [])) < 2]
    if not hoja.get("fuentes"):
        errs.append("la hoja no trae fuentes (cada dato debe estar verificado en 2 fuentes)")
    if errs:
        raise HojaInvalida("; ".join(errs))
    an = hoja.get("anclas", {})
    toks = [t for f in frases for t in f.split()]
    frase_de = [i for i, f in enumerate(frases) for _ in f.split()]
    ajustes = []
    titulos = []
    for t in an.get("titulos", an.get("titulo", [])):
        w = resolver(_ancla(t), frases)
        # en pantalla solo lo que la voz nombra en ese momento: si el ancla cae en «La» de «La estación...»,
        # el título entra con la palabra que lo dice (misma frase)
        primera = norm_palabra(t["lineas"][0].split()[0])
        if norm_palabra(toks[w]) != primera:
            for q in range(w + 1, min(w + 10, len(toks))):
                if frase_de[q] == frase_de[w] and norm_palabra(toks[q]) == primera:
                    ajustes.append(f"título {t['lineas']}: de la palabra {w} («{toks[w]}») a la {q} («{toks[q]}»)")
                    w = q
                    break
        titulos.append(dict(lineas=t["lineas"], palabra=w, dur=t.get("dur", t.get("dur_s", 1.5))))
    cifras, efectos = [], []
    for c in an.get("cifras", []):
        d = {k: v for k, v in c.items() if k in ("txt", "lab", "sub", "dur")}
        d.setdefault("txt", c.get("valor_pantalla"))
        d.setdefault("lab", c.get("etiqueta", ""))
        d.setdefault("dur", c.get("dur_s", 2.1))
        d["palabra"] = resolver(_ancla(c), frases)
        cifras.append(d)
        if c.get("sfx"):
            efectos.append(dict(efecto=_nombre_efecto({"efecto": c["sfx"]}), palabra=d["palabra"], motivo=f"cifra {d['txt']}"))
    destellos = {resolver(_ancla(d), frases) for d in an.get("destellos", [])}
    cierre = resolver(_ancla(an["cierre"]), frases) if "cierre" in an else None
    swoosh_gancho = hoja.get("swoosh_gancho", True)
    swoosh_corte = {}
    for e in hoja.get("efectos", []):
        n, w = _nombre_efecto(e), resolver(_ancla(e), frases)
        if n.startswith("swoosh") and w == 0:
            swoosh_gancho = n            # el swoosh del primer segundo
        elif n.startswith("swoosh") and w in destellos:
            swoosh_corte[w] = n          # la mezcla lo cuadra con el pico en el corte
        elif not any(x["efecto"] == n and x["palabra"] == w for x in efectos):
            efectos.append(dict(efecto=n, palabra=w, motivo=e.get("motivo", "")))
    out = []
    for s in planos:
        s = dict(s)
        if "ancla" in s or "ancla_palabra" in s:
            a = _ancla(s)
            s.pop("ancla", None)
            s.pop("ancla_palabra", None)
            s["palabra_inicio"] = resolver(a, frases)
        if s["palabra_inicio"] in destellos:
            s["destello"] = True
            if s["palabra_inicio"] in swoosh_corte:
                s["swoosh"] = swoosh_corte[s["palabra_inicio"]]
        if cierre is not None and s["palabra_inicio"] == cierre:
            s["boton"] = True
            s.setdefault("desfase", 0.0)   # entra en el fotograma de «Suscríbete»
        out.append(s)
    faltan = destellos - {s["palabra_inicio"] for s in out}
    if faltan:
        raise HojaInvalida(f"ningún plano empieza en el destello de las palabras {sorted(faltan)}")
    fotos = [i for i, f in enumerate(hoja["frases"]) if isinstance(f, dict) and f.get("foto_permitida")]
    pj = dict(slug=hoja["slug"], titulo=hoja["titulo"], titulos=titulos, cifras=cifras, efectos=efectos,
              swoosh_gancho=swoosh_gancho, musica=hoja.get("musica") or {"archivo": "hip_hop_02_lily_j.mp3", "offset": "auto"},
              reglas_metraje=hoja.get("reglas_metraje", "fallar"), fuentes=hoja.get("fuentes", []),
              frases_con_foto=fotos, ajustes_hoja=ajustes)
    return pj, frases, out


def planos_plantilla(hoja: dict) -> list[dict]:
    """Esqueleto de planos.json desde los subplanos de la hoja: un plano por subplano, con su búsqueda en inglés.

    Falta rellenar clip, in, encuadre y licencia (a mano o con metraje.py)."""
    out = []
    for f in hoja["frases"]:
        det = f.get("busqueda_video_detalle") or {}
        subs = det.get("subplanos") or [dict(ancla_palabra=dict(i=f["palabra_ini"]), consulta_en=(f.get("busqueda_video") or [""])[0])]
        for sp in subs:
            out.append(dict(ancla_palabra=dict(i=sp["ancla_palabra"]["i"]), frase=f.get("id"), tipo=sp.get("tipo", "video"),
                            consulta_en=sp.get("consulta_en"), alternativas=[a.get("consulta_en") for a in sp.get("alternativas", [])],
                            clip="", **({"dur_max_s": sp["dur_max_s"]} if "dur_max_s" in sp else {})))
    return out
