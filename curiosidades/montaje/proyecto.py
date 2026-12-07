"""Carga y valida un proyecto de Short: proyecto.json + frases.json + planos.json.

planos.json es una lista de planos indexados por palabra, por ejemplo:
    {"palabra_inicio": 13, "desfase": -0.02, "clip": "commons/x.jpg", "in": 0,
     "cx": 0.5, "cy": 0.5, "z0": 1.0, "z1": 1.1, "licencia": {...}}
Los cortes salen de los tiempos de Whisper de esa palabra; nada se escribe a mano en segundos.
"""
from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

from curiosidades.montaje import config as C


def norm_palabra(s: str) -> str:
    s = unicodedata.normalize("NFKD", s.lower()).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]", "", s)


def tokens_de(frases: list[str]) -> list[tuple[str, int]]:
    """Tokens del guion (separados por espacios, con puntuación) y su frase."""
    out = []
    for i, f in enumerate(frases):
        out += [(t, i) for t in f.split()]
    return out


def _genero(w: str) -> str:
    """«un»/«una» -> «uno», «cuatrocientas» -> «cuatrocientos», «veintiún» -> «veintiuno» (la voz concuerda en género)."""
    if w in ("un", "una"):
        return "uno"
    if w in ("veintiun", "veintiuna"):
        return "veintiuno"
    return re.sub(r"ientas$", "ientos", w)


def numero_hablado(txt: str) -> list[str]:
    """La parte entera del primer número de la cifra («+1.400.000», «−18», «×2,5», «1.000 → 5»), en palabras."""
    from num2words import num2words
    m = re.search(r"\d[\d.]*", txt)
    if not m:
        return []
    n = int(m.group(0).replace(".", ""))
    return [_genero(norm_palabra(p)) for p in num2words(n, lang="es").replace("-", " ").split()]


RELLENO_CIFRA = {"menos", "mas", "de", "casi", "unos", "unas", "cerca", "hasta"}


def cifra_dicha(tn: list[str], w: int, txt: str) -> bool:
    """¿La voz dice la cifra en la palabra w? Admite «menos de un...» y el ancla una palabra antes o después
    («un millón...» anclado en «millón»)."""
    hab = numero_hablado(txt)
    if not hab:
        return False
    g = [_genero(t) for t in tn]
    for a in range(max(0, w - 1), min(len(g), w + 3)):
        if g[a:a + len(hab)] == hab and all(t in RELLENO_CIFRA for t in g[w:a]):
            return True
        if a == w - 1 and g[a:a + len(hab)] == hab:
            return True
        if hab[0] == "uno" and g[a:a + len(hab) - 1] == hab[1:] and a in (w, w + 1):
            return True
    return False


class ProyectoInvalido(ValueError):
    pass


@dataclass
class Proyecto:
    dir: Path
    slug: str
    titulo: str
    frases: list[str]
    planos: list[dict]
    titulos: list[dict]
    cifras: list[dict]
    efectos: list[dict]
    medios: Path
    tomas: Path | None
    tomas_elegidas: list[str] | None
    musica: dict
    swoosh_gancho: bool = True
    tema: str = ""
    extra: dict = field(default_factory=dict)

    @property
    def tokens(self):
        return tokens_de(self.frases)


def _resolver(base: Path, p: str | None) -> Path | None:
    if p is None:
        return None
    q = Path(p)
    return q if q.is_absolute() else (base / q).resolve()


def cargar(dir_proyecto: str | Path, medios: str | None = None, tomas: str | None = None) -> Proyecto:
    """Lee hoja.json (formato de Guiones y Escenas, v4_5) o proyecto.json (índices globales) + planos.json.

    Las rutas locales (medios, tomas) salen de entorno.json, de proyecto.json o de la línea de órdenes.
    """
    d = Path(dir_proyecto).resolve()
    entorno = json.load(open(d / "entorno.json", encoding="utf-8")) if (d / "entorno.json").exists() else {}
    planos = json.load(open(d / "planos.json", encoding="utf-8"))
    if isinstance(planos, dict):
        planos = planos["planos"]
    if (d / "hoja.json").exists():
        from curiosidades.montaje import hoja as _hoja
        pj, frases, planos = _hoja.a_proyecto(json.load(open(d / "hoja.json", encoding="utf-8")), planos)
        pj.update(entorno)
    else:
        pj = json.load(open(d / "proyecto.json", encoding="utf-8"))
        pj.update(entorno)
        frases = json.load(open(d / pj.get("frases", "frases.json"), encoding="utf-8"))
    if not (medios or pj.get("medios")):
        raise ProyectoInvalido("falta la carpeta de medios (--medios o entorno.json)")
    p = Proyecto(
        dir=d, slug=pj["slug"], titulo=pj["titulo"], frases=frases, planos=planos,
        titulos=pj.get("titulos", []), cifras=pj.get("cifras", []), efectos=pj.get("efectos", []),
        medios=Path(medios) if medios else _resolver(d, pj["medios"]),
        tomas=Path(tomas) if tomas else _resolver(d, pj.get("voz", {}).get("tomas")),
        tomas_elegidas=pj.get("voz", {}).get("elegidas"),
        musica=pj.get("musica", {"archivo": "hip_hop_02_lily_j.mp3", "offset": "auto"}),
        swoosh_gancho=pj.get("swoosh_gancho", True), tema=pj.get("tema", ""), extra=pj,
    )
    validar(p)
    return p


def validar(p: Proyecto) -> None:
    """Reglas fijas del formato. Lanza ProyectoInvalido con todos los fallos juntos."""
    err = []
    toks = p.tokens
    nw = len(toks)
    tn = [norm_palabra(t) for t, _ in toks]
    if p.frases[-1].strip() != C.CIERRE:
        err.append(f"la última frase debe ser «{C.CIERRE}»")
    i_susc = next((i for i, t in enumerate(tn) if t.startswith("suscr")), None)
    if i_susc is None:
        err.append("falta «Suscríbete» en el guion")
    # planos
    prev = -1
    for k, s in enumerate(p.planos):
        w = s.get("palabra_inicio")
        if not isinstance(w, int) or not (0 <= w < nw):
            err.append(f"plano {k}: palabra_inicio fuera de rango ({w})")
            continue
        if w < prev:
            err.append(f"plano {k}: palabra_inicio {w} antes que el plano anterior ({prev})")
        prev = w
        if k == 0 and w != 0:
            err.append("el primer plano debe empezar en la palabra 0")
        if not s.get("clip"):
            err.append(f"plano {k}: falta clip")
        lic = s.get("licencia") or {}
        if lic.get("licencia") not in C.LICENCIAS_LIBRES:
            err.append(f"plano {k}: licencia no libre o sin indicar ({lic.get('licencia')!r})")
        if s.get("boton") and w != i_susc:
            err.append(f"plano {k}: el cierre con botón debe entrar con «Suscríbete» (palabra {i_susc}), no en {w}")
    if p.planos and not p.planos[-1].get("boton"):
        err.append("el último plano debe ser el cierre (boton: true)")
    # títulos: su primera palabra la dice la voz en ese momento
    for t in p.titulos:
        w = t["palabra"]
        primera = norm_palabra(t["lineas"][0].split()[0])
        if not (0 <= w < nw) or tn[w] != primera:
            err.append(f"título {t['lineas']}: la palabra {w} es «{toks[w][0] if 0 <= w < nw else '?'}», no «{primera}»")
    # cifras: la cifra empieza justo cuando la voz la dice
    for c in p.cifras:
        w = c["palabra"]
        if not cifra_dicha(tn, w, c["txt"]):
            err.append(f"cifra {c['txt']}: la voz no la dice en la palabra {w} ({' '.join(t for t, _ in toks[w:w + 4])})")
    for e in p.efectos:
        if any(x in e["efecto"] for x in C.EFECTOS_PROHIBIDOS):
            err.append(f"efecto prohibido: {e['efecto']}")
        if i_susc is not None and e["palabra"] >= i_susc:
            err.append(f"efecto {e['efecto']} después de «Suscríbete»")
    if err:
        raise ProyectoInvalido("; ".join(err))
