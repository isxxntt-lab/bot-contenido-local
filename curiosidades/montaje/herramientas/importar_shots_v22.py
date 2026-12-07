"""Convierte los SHOTS escritos a mano del Short 10 v2.2 (shots_v22.py + licencias.md) en planos.json.

Uso único (ya aplicado): python -m curiosidades.montaje.herramientas.importar_shots_v22 <dir_v22_work> <licencias.md> <salida.json>
"""
import importlib.util
import json
import re
import sys


def main(work, lic_md, out):
    spec = importlib.util.spec_from_file_location("shots_v22", f"{work}/shots_v22.py")
    SH = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(SH)
    filas = [l for l in open(lic_md, encoding="utf-8") if l.startswith("| ") and not l.startswith("| Planos") and not l.startswith("|---")]
    por_clip, por_plano = {}, {}
    for l in filas:
        c = [x.strip() for x in l.strip().strip("|").split("|")]
        planos = [int(x) for x in re.findall(r"\d+", c[0])]
        if c[1].startswith("clips/"):
            por_clip[c[1]] = dict(fuente="Pexels", descripcion=c[2], autor=c[3], licencia="Licencia Pexels", url=c[4])
        else:
            lic = {"Public domain": "Dominio público"}.get(c[3], c[3])
            for k in planos:
                por_plano[k] = dict(fuente="Wikimedia Commons", descripcion=c[1], autor=c[2], licencia=lic, url=c[4])
    planos = []
    for k, s in enumerate(SH.SHOTS):
        st = s["st"] or (0, 0.0)
        d = {"palabra_inicio": st[0], "desfase": st[1], "clip": s["f"], "in": s["ss"], "cx": s["cx"], "cy": s.get("cy", .5), "z0": s["z0"], "z1": s["z1"]}
        if s.get("kind"):
            d["tipo"] = s["kind"]
        if s.get("flash"):
            d["destello"] = True
        if s.get("boton"):
            d["boton"] = True
        d["licencia"] = por_clip[s["f"]] if s["f"].startswith("clips/") else por_plano[k]
        planos.append(d)
    json.dump({"planos": planos}, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main(*sys.argv[1:4])
