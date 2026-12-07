"""licencias.md generado desde planos.json (cada plano lleva su licencia)."""
from __future__ import annotations

from collections import OrderedDict

from curiosidades.montaje.proyecto import Proyecto


def generar(p: Proyecto, efectos_usados: list[str]) -> str:
    clips: "OrderedDict[str, dict]" = OrderedDict()
    for k, s in enumerate(p.planos):
        c = clips.setdefault(s["clip"], dict(planos=[], **s["licencia"]))
        c["planos"].append(k)
    by = sorted({f"{c['autor']} ({c['licencia']})" for c in clips.values() if c["licencia"].startswith("CC BY")})
    fuentes = sorted({c.get("fuente", "") for c in clips.values()} - {""})
    L = [f"# Licencias: «{p.titulo}» ({p.slug})", "",
         "Generado por `curiosidades/montaje/licencias.py` desde `planos.json`. Solo metraje libre "
         "(Pexels, Pixabay, Commons CC0/CC BY/dominio público, NASA/NOAA, propio o gráficos por código). "
         "Sin CC BY-SA, sin NC y sin imágenes generadas por IA. Se quita el audio original de los clips. Nada se publica sin el OK de Santiago.", "",
         "## Texto para la descripción", "",
         "> Imágenes: " + "; ".join(fuentes) + (". Atribuciones CC BY: " + "; ".join(by) if by else "") +
         ". Música: «Hip Hop 02», Lily J (Mixkit). Efectos: Mixkit. Voz sintética: Chatterbox.", "",
         "## Planos", "", "| Planos | Archivo | Descripción | Autor | Licencia | Ficha |", "|---|---|---|---|---|---|"]
    for clip, c in clips.items():
        L.append(f"| {', '.join(map(str, c['planos']))} | {clip} | {c.get('descripcion', '')} | {c.get('autor', '')} | {c['licencia']} | {c.get('url', '')} |")
    L += ["", "## Títulos, cifras, destello y audio", "",
          "- Títulos, cifras y botón dibujados por código (Pillow) con Anton (SIL OFL 1.1), blancos con contorno negro; sin barras ni contadores.",
          "- Destello blanco con desenfoque de 0,26 s: filtro de ffmpeg (receta de `plantillas_v2/transicion.sh`).",
          f"- Música: «{p.musica.get('archivo')}» (Mixkit Stock Music Free License), continua, a 19 LU bajo la voz.",
          "- Efectos (Mixkit Sound Effects Free License): " + ", ".join(sorted(set(efectos_usados))) + ". Sin caja_registradora ni tictac.",
          "- Voz: Chatterbox Multilingual V3, voz D (exaggeration 0,90, cfg 0,30, temperature 0,8); sin cambios de tono ni de velocidad.", ""]
    return "\n".join(L)
