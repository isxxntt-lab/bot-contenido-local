"""Buscador de metraje libre que prioriza VÍDEO.

Para cada frase de la hoja (campo "busqueda_video") busca en:
- NASA Image and Video Library (images-api.nasa.gov, dominio público, sin clave);
- Pexels y Pixabay (vídeo), solo si hay PEXELS_API_KEY / PIXABAY_API_KEY en el entorno (nunca en git).
Devuelve candidatos ordenados: primero vídeos, y solo después fotos (marcadas como "solo si no hay vídeo").
No descarga nada: el montador elige y baja el tramo (ffmpeg -ss/-t sobre la URL) y anota la licencia en planos.json.

Uso: python -m curiosidades.montaje.metraje <carpeta_con_hoja.json> --salida candidatos.json
"""
from __future__ import annotations

import argparse
import json
import os
import urllib.parse
import urllib.request

NASA = "https://images-api.nasa.gov/search"


def _get(url, headers=None):
    req = urllib.request.Request(url, headers=headers or {"User-Agent": "curiosidades-pipeline"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def nasa(consulta: str, tipo: str, n: int = 6) -> list[dict]:
    d = _get(f"{NASA}?q={urllib.parse.quote(consulta)}&media_type={tipo}&page_size={n}")
    out = []
    for it in d["collection"]["items"][:n]:
        da = it["data"][0]
        out.append(dict(tipo="video" if tipo == "video" else "foto", fuente="NASA", id=da["nasa_id"], titulo=da.get("title", ""),
                        fecha=da.get("date_created", "")[:10], centro=da.get("center"), coleccion=it["href"],
                        licencia="NASA (dominio público)", url=f"https://images.nasa.gov/details/{urllib.parse.quote(da['nasa_id'])}"))
    return out


def pexels(consulta: str, n: int = 6) -> list[dict]:
    k = os.environ.get("PEXELS_API_KEY")
    if not k:
        return []
    d = _get(f"https://api.pexels.com/videos/search?query={urllib.parse.quote(consulta)}&per_page={n}&orientation=portrait",
             {"Authorization": k, "User-Agent": "curiosidades-pipeline"})
    return [dict(tipo="video", fuente="Pexels", id=v["id"], titulo=v.get("url", ""), autor=v.get("user", {}).get("name"),
                 licencia="Licencia Pexels", url=v.get("url"), duracion=v.get("duration")) for v in d.get("videos", [])]


def pixabay(consulta: str, n: int = 6) -> list[dict]:
    k = os.environ.get("PIXABAY_API_KEY")
    if not k:
        return []
    d = _get(f"https://pixabay.com/api/videos/?key={k}&q={urllib.parse.quote(consulta)}&per_page={max(3, n)}")
    return [dict(tipo="video", fuente="Pixabay", id=v["id"], titulo=v.get("tags", ""), autor=v.get("user"),
                 licencia="Licencia Pixabay", url=v.get("pageURL"), duracion=v.get("duration")) for v in d.get("hits", [])]


def buscar(consulta: str, n: int = 6) -> list[dict]:
    """Vídeos primero (NASA, Pexels, Pixabay); las fotos van al final y solo como último recurso."""
    videos = []
    for f in (lambda: nasa(consulta, "video", n), lambda: pexels(consulta, n), lambda: pixabay(consulta, n)):
        try:
            videos += f()
        except Exception as e:  # una fuente caída no para la búsqueda
            videos.append(dict(error=str(e)))
    fotos = []
    try:
        fotos = nasa(consulta, "image", 3)
    except Exception as e:
        fotos.append(dict(error=str(e)))
    for x in fotos:
        x["nota"] = "foto: solo si de verdad no hay vídeo de esto (máx. 2 s, nunca dos seguidas)"
    return [v for v in videos if "error" not in v] + [x for x in fotos if "error" not in x]


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m curiosidades.montaje.metraje")
    ap.add_argument("proyecto")
    ap.add_argument("--salida", required=True)
    a = ap.parse_args(argv)
    hoja = json.load(open(os.path.join(a.proyecto, "hoja.json"), encoding="utf-8"))
    res = []
    for i, f in enumerate(hoja["frases"]):
        cands = []
        for q in f.get("busqueda_video", []):
            cands += [dict(consulta=q, **c) for c in buscar(q)]
        res.append(dict(frase=i, texto=f["texto"], candidatos=cands))
        print(i, f["texto"][:60], "->", sum(c["tipo"] == "video" for c in cands), "vídeos,", sum(c["tipo"] == "foto" for c in cands), "fotos", flush=True)
    json.dump(res, open(a.salida, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
