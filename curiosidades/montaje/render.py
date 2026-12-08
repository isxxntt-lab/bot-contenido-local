"""Imagen del Short (sin audio), estilo del Short 10 v2.2.

- Planos desde planos.json, con el corte en la palabra (Whisper) más su desfase.
- Fotos y vídeos con un único movimiento de cámara (z0 -> z1; «punch» = ease-out rápido).
- Títulos grandes (Anton, blanco con contorno negro grueso y sombra) que entran en su palabra.
- Cifras grandes con pop 0 -> 125 % en 0,12 s y vuelta a 100 % en 0,10 s. Sin barras ni contadores.
- Botón SUSCRÍBETE con el mismo pop, en el primer fotograma de «Suscríbete».
- Destello blanco + desenfoque de 0,26 s en cada cambio de tema (filtro ffmpeg, ``destello``).
"""
from __future__ import annotations

import json
import math
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from curiosidades.montaje import config as C
from curiosidades.montaje.proyecto import Proyecto, norm_palabra

W, H, FPS = C.W, C.H, C.FPS


def ease(u):
    return 0.5 - 0.5 * math.cos(math.pi * min(max(u, 0), 1))


def ease_out3(u):
    u = min(max(u, 0), 1)
    return 1 - (1 - u) ** 3


def cam_box(sw, sh, cx, cy, z):
    bh = min(sh, sw * 16 / 9) / z
    bw = bh * 9 / 16
    x0 = min(max(cx * sw - bw / 2, 0), sw - bw)
    y0 = min(max(cy * sh - bh / 2, 0), sh - bh)
    return (x0, y0, x0 + bw, y0 + bh)


def pop_scale(j):
    """0 -> 125 % en 0,12 s y vuelta a 100 % en 0,10 s."""
    t = j / FPS
    if t <= 0:
        return 0.0
    if t < 0.12:
        return 1.25 * (t / 0.12)
    if t < 0.22:
        return 1.25 - 0.25 * ((t - 0.12) / 0.10)
    return 1.0


def duracion_final(vp: dict, cola: float | None = None) -> float:
    """Duración del vídeo: fin de la última palabra («curiosidades.») + cola (0,5 s), o la de la voz si es mayor.
    En la cola siguen la imagen del último plano y la música (con su fundido final)."""
    cola = C.COLA_TRAS_CIERRE if cola is None else cola
    fin = max((w["t1"] for w in vp["palabras"]), default=0.0)
    return round(max(vp["duracion_s"], fin + cola), 3)


def shadowed(lay, blur=16, dy=6, k=0.8):
    sh = lay.getchannel("A").filter(ImageFilter.GaussianBlur(blur)).point(lambda v: int(v * k))
    out = Image.new("RGBA", lay.size, (0, 0, 0, 0))
    shadow = Image.new("RGBA", lay.size, (0, 0, 0, 255))
    shadow.putalpha(sh)
    out.alpha_composite(shadow, (0, dy))
    out.alpha_composite(lay)
    return out


class Render:
    def __init__(self, p: Proyecto, vp: dict):
        self.p = p
        self.WORDS = vp["palabras"]
        self.DUR_VOZ = vp["duracion_s"]
        self.DUR = duracion_final(vp)
        self.NW = len(self.WORDS)
        self.TOTAL_F = int(round(self.DUR * FPS))
        self.SHOTS = p.planos
        self._tf = {}
        self._img = {}
        self._bt = None
        self.i_susc = next(i for i, w in enumerate(self.WORDS) if norm_palabra(w["tok"]).startswith("suscr"))
        self.BOUNDS = self.shot_bounds()
        self.CAMBIO_F = [self.BOUNDS[k][0] for k, s in enumerate(self.SHOTS) if s.get("destello")]
        self.TW = self.title_windows()
        # estilo de los títulos: por defecto contorno negro grueso + sombra marcada (legibles sobre fondos claros);
        # proyecto.json puede fijar "estilo_titulos" (el Short 10 v2.2 usa el estilo antiguo para reproducirse igual)
        self.estilo = dict(C.ESTILO_TITULOS, **(p.extra.get("estilo_titulos") or {}))

    # ---- tiempos, todo POR PALABRA ----
    def wt0(self, i):
        return self.WORDS[i]["t0"]

    def fr_of(self, t):   # primer fotograma del título/cifra (>= t0 - 0,02)
        return int(math.ceil(round((t - 0.02) * FPS, 6)))

    def start_t(self, k):
        s = self.SHOTS[k]
        if k == 0:
            return 0.0
        return self.wt0(s["palabra_inicio"]) + s.get("desfase", -0.02)

    def shot_bounds(self):
        ts = [self.start_t(k) for k in range(len(self.SHOTS))]
        b = []
        for k, t in enumerate(ts):
            f0 = int(round(t * FPS))
            f1 = self.TOTAL_F if k == len(ts) - 1 else int(round(ts[k + 1] * FPS))
            b.append((f0, f1))
        return b

    def title_windows(self):
        out = []
        for n, t in enumerate(self.p.titulos):
            f0 = max(0, self.fr_of(self.wt0(t["palabra"])))
            f1 = f0 + int(round(t["dur"] * FPS))
            out.append((t["lineas"], f0, f1, n > 0))
        return out

    def cambios(self):
        return [round(f / FPS, 3) for f in self.CAMBIO_F]

    # ---- texto ----
    def tfont(self, sz):
        if sz not in self._tf:
            self._tf[sz] = ImageFont.truetype(str(C.FUENTE_TITULOS), sz)
        return self._tf[sz]

    def title_layer(self, lines, prog, alpha, fuerte=True, yc=0.42, esc=1.0):
        lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(lay)
        L = max(len(l) for l in lines)
        sz = int((300 if L <= 4 else (220 if L <= 9 else (190 if L <= 11 else 170))) * esc)
        f = self.tfont(sz)
        lh = sz * 1.06
        y = H * yc - (len(lines) - 1) * lh / 2
        for ln in lines:
            widths = [d.textlength(ch, font=f) for ch in ln]
            s = min(1.0, (W - 80) / sum(widths))
            if s < 1.0:
                f2 = self.tfont(int(sz * s))
                widths = [d.textlength(ch, font=f2) for ch in ln]
            else:
                f2 = f
            room = max(0.0, (W - 80 - sum(widths)) / max(1, len(ln) - 1))
            if fuerte:   # letras separadas que se juntan en 0,4 s (ease-out)
                t_max = min(0.55 * f2.size, max(0.12 * f2.size, (1.25 * W - sum(widths)) / max(1, len(ln) - 1)))
                track = (1 - min(max(prog, 0), 1)) ** 3 * t_max
            else:
                track = (1 - ease(prog)) * min(26.0, room)
            total = sum(widths) + track * (len(ln) - 1)
            x0 = W / 2 - total / 2
            # dos pasadas: primero todos los contornos y después todos los rellenos, para que el contorno
            # grueso de una letra no tape a la de al lado cuando se juntan
            cont = max(1, int(round(self.estilo["contorno"] * f2.size / 220)))
            if self.estilo.get("una_pasada"):   # estilo v2.2 tal cual (contorno fino, letra a letra)
                x = x0
                for ch, wch in zip(ln, widths):
                    d.text((x, y), ch, font=f2, fill=(255, 255, 255, 255), anchor="lm", stroke_width=self.estilo["contorno"], stroke_fill=(15, 15, 15, 255))
                    x += wch + track
                y += lh
                continue
            for pasada in ("contorno", "relleno"):
                x = x0
                for ch, wch in zip(ln, widths):
                    if pasada == "contorno":
                        d.text((x, y), ch, font=f2, fill=(10, 10, 10, 255), anchor="lm", stroke_width=cont, stroke_fill=(10, 10, 10, 255))
                    else:
                        d.text((x, y), ch, font=f2, fill=(255, 255, 255, 255), anchor="lm")
                    x += wch + track
            y += lh
        e = self.estilo
        out = shadowed(lay, blur=e["sombra_blur"], dy=e["sombra_dy"], k=e["sombra_k"])
        if alpha < 1:
            out.putalpha(out.getchannel("A").point(lambda v: int(v * alpha)))
        return out

    def draw_titles(self, fr, f):
        # Entrada de los títulos: exactamente el mismo pop que la cifra del s10 v2.2 (pop_scale):
        # escala uniforme 0 -> 125 % en 0,12 s y vuelta a 100 % en 0,10 s, igual en X e Y.
        # Antes había un zoom 0,93 -> 1 y un tracking que juntaba las letras en 0,4 s; eso estiraba
        # «ESTACIÓN ESPACIAL» en vertical/horizontal de forma rara y se quitó (8-12-2026).
        for lines, f0, f1, fuerte in self.TW:
            if f0 <= f < f1:
                sc = pop_scale(f - f0)
                if sc < 0.02:
                    continue
                alpha = min(1.0, (f1 - f) / FPS / 0.2)
                lay = self.title_layer(lines, 1.0, alpha, fuerte)
                lw, lh = max(1, int(W * sc)), max(1, int(H * sc))
                lay = lay.resize((lw, lh), Image.BICUBIC)
                tmp = Image.new("RGBA", (W, H), (0, 0, 0, 0))
                tmp.alpha_composite(lay, ((W - lw) // 2, (H - lh) // 2))
                fr.alpha_composite(tmp)

    def draw_nums(self, fr, f):
        for n in self.p.cifras:
            f0 = self.fr_of(self.wt0(n["palabra"]))
            f1 = f0 + int(round(n.get("dur", 2.1) * FPS))
            for c in self.CAMBIO_F:      # la cifra no cruza un cambio de tema
                if f0 < c < f1:
                    f1 = c
            if not (f0 <= f < f1):
                continue
            sc = pop_scale(f - f0)
            a = min(1.0, (f1 - f) / 4.0)
            if sc < 0.02:
                continue
            lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            d = ImageDraw.Draw(lay)
            sn, sl, gap, yb = 340, 130, 24, 440
            lab = n.get("lab", "")
            wn = d.textlength(n["txt"], font=self.tfont(sn))
            wl = d.textlength(lab, font=self.tfont(sl)) if lab else 0
            tot = wn + (gap + wl if lab else 0)
            if tot > W - 100:
                k = (W - 100) / tot
                sn, sl = int(sn * k), int(sl * k)
                wn = d.textlength(n["txt"], font=self.tfont(sn))
                wl = d.textlength(lab, font=self.tfont(sl)) if lab else 0
                tot = wn + (gap + wl if lab else 0)
            x0 = (W - tot) / 2
            d.text((x0, yb), n["txt"], font=self.tfont(sn), fill=(255, 255, 255, 255), anchor="ls", stroke_width=9, stroke_fill=(10, 10, 10, 255))
            if lab:
                d.text((x0 + wn + gap, yb), lab, font=self.tfont(sl), fill=(255, 255, 255, 255), anchor="ls", stroke_width=6, stroke_fill=(10, 10, 10, 255))
            if n.get("sub"):
                d.text((W / 2, yb + 105), n["sub"], font=self.tfont(105), fill=(255, 255, 255, 255), anchor="ms", stroke_width=6, stroke_fill=(10, 10, 10, 255))
            lay = shadowed(lay)
            if a < 1:
                lay.putalpha(lay.getchannel("A").point(lambda v: int(v * a)))
            cx, cy = W / 2, yb - 100
            lw, lh = int(W * sc), int(H * sc)
            tmp = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            tmp.alpha_composite(lay.resize((lw, lh), Image.BICUBIC), (int(cx - cx * sc), int(cy - cy * sc)))
            fr.alpha_composite(tmp)

    def draw_boton(self, fr, f):
        f0 = self.fr_of(self.wt0(self.i_susc))     # «Suscríbete»
        if f < f0:
            return
        if self._bt is None:
            lay = Image.new("RGBA", (820, 230), (0, 0, 0, 0))
            d = ImageDraw.Draw(lay)
            d.rounded_rectangle([10, 10, 810, 220], radius=40, fill=(230, 33, 23, 255), outline=(255, 255, 255, 255), width=6)
            d.text((410, 118), "SUSCRÍBETE", font=self.tfont(130), fill=(255, 255, 255, 255), anchor="mm")
            self._bt = shadowed(lay, blur=14, dy=8)
        sc = pop_scale(f - f0)
        b = self._bt.resize((max(1, int(self._bt.width * sc)), max(1, int(self._bt.height * sc))), Image.BICUBIC)
        fr.alpha_composite(b, (W // 2 - b.width // 2, int(H * 0.60) - b.height // 2))

    # ---- imagen de cada plano ----
    def frames(self, s, n):
        p = self.p.medios / s["clip"]
        zmax = max(s["z0"], s["z1"])
        if p.suffix.lower() in (".jpg", ".jpeg", ".png"):
            if p not in self._img:
                im = Image.open(p).convert("RGB")
                sw, sh = im.size
                need = 1920 * zmax * 1.05
                have = min(sh, sw * 16 / 9)
                if have > need * 1.15:
                    k = need / have
                    im = im.resize((int(sw * k), int(sh * k)), Image.LANCZOS)
                self._img[p] = im
            for _ in range(n):
                yield self._img[p], s["cx"]
            return
        w, h = [int(x) for x in subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height", "-of", "csv=p=0", str(p)]).decode().split(",")[:2]]
        cw = min(w, int(h * 9 / 16 * 1.25))
        x0 = int(min(max(s["cx"] * w - cw / 2, 0), w - cw))
        ncx = (s["cx"] * w - x0) / cw
        oh = min(h, 2160)
        ow = int(round(cw * oh / h / 2) * 2)
        pr = subprocess.Popen(["ffmpeg", "-v", "error", "-ss", str(s["in"]), "-i", str(p), "-vf", f"crop={cw}:{h}:{x0}:0,scale={ow}:{oh}:flags=lanczos,fps=30",
                               "-frames:v", str(n), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)
        last = None
        for _ in range(n):
            b = pr.stdout.read(ow * oh * 3)
            if len(b) == ow * oh * 3:
                last = Image.frombytes("RGB", (ow, oh), b)
            yield last, ncx
        pr.stdout.close()
        pr.wait()

    def plano_frames(self, k):
        s = self.SHOTS[k]
        f0, f1 = self.BOUNDS[k]
        n = f1 - f0
        for j, (src, cx) in enumerate(self.frames(s, n)):
            uu = j / max(1, n - 1)
            u = ease_out3(min(1.0, uu / 0.45)) if s.get("tipo") == "punch" else ease(uu)
            sw, sh = src.size
            z = s["z0"] + (s["z1"] - s["z0"]) * u
            pan = s.get("pan", (0, 0))
            box = cam_box(sw, sh, cx + pan[0] * u, s.get("cy", .5) + pan[1] * u, z)
            yield src.resize((W, H), Image.LANCZOS, box=box).convert("RGBA")

    def compose(self, fr, k, f):
        if self.SHOTS[k].get("boton"):
            self.draw_boton(fr, f)
        self.draw_nums(fr, f)
        self.draw_titles(fr, f)
        return fr

    def encode(self, salida: Path, ks=None):
        ks = list(range(len(self.SHOTS))) if ks is None else ks
        enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
                                "-c:v", "libx264", "-preset", "medium", "-crf", "17", "-pix_fmt", "yuv420p", str(salida)], stdin=subprocess.PIPE)
        for k in ks:
            f0, f1 = self.BOUNDS[k]
            for j, fr in enumerate(self.plano_frames(k)):
                enc.stdin.write(self.compose(fr, k, f0 + j).convert("RGB").tobytes())
            print(f"plano {k:02d} {f0 / FPS:6.2f}-{f1 / FPS:6.2f} ({(f1 - f0) / FPS:.2f}s) {self.SHOTS[k]['clip']}", flush=True)
        enc.stdin.close()
        if enc.wait() != 0:
            raise RuntimeError("ffmpeg falló al codificar la imagen")

    def first_word(self, k):
        t = self.start_t(k)
        return next((w for w in range(self.NW) if self.wt0(w) >= t - 0.001), 0)

    def informe(self) -> dict:
        rep = []
        for k, (f0, f1) in enumerate(self.BOUNDS):
            d = (f1 - f0) / FPS
            s = self.SHOTS[k]
            a = self.first_word(k)
            b = self.first_word(k + 1) - 1 if k + 1 < len(self.BOUNDS) else self.NW - 1
            rep.append(dict(plano=k, t0=round(f0 / FPS, 3), t1=round(f1 / FPS, 3), dur=round(d, 3), clip=s["clip"], palabra_inicio=s["palabra_inicio"],
                            texto=" ".join(w["tok"] for w in self.WORDS[a:b + 1]),
                            aviso="LARGO" if d > 2.55 else ("CORTO" if d < 1.45 else "")))
        tit = [dict(titulo=" ".join(l), palabra=self.WORDS[self.p.titulos[n]["palabra"]]["tok"], t_palabra=self.wt0(self.p.titulos[n]["palabra"]),
                    entra=round(f0 / FPS, 3), sale=round(f1 / FPS, 3)) for n, (l, f0, f1, _) in enumerate(self.TW)]
        cif = []
        for n in self.p.cifras:
            f0 = self.fr_of(self.wt0(n["palabra"]))
            f1 = f0 + int(round(n.get("dur", 2.1) * FPS))
            for c in self.CAMBIO_F:
                if f0 < c < f1:
                    f1 = c
            cif.append(dict(cifra=(n["txt"] + " " + n.get("lab", "") + " " + n.get("sub", "")).strip(), palabra=self.WORDS[n["palabra"]]["tok"],
                            t_palabra=self.wt0(n["palabra"]), entra=round(f0 / FPS, 3), sale=round(f1 / FPS, 3)))
        return dict(duracion=self.DUR, fotogramas=self.TOTAL_F, cambios=self.cambios(), planos=rep, titulos=tit, cifras=cif,
                    suscribete=dict(t_palabra=self.wt0(self.i_susc), boton=round(self.fr_of(self.wt0(self.i_susc)) / FPS, 3),
                                    corte_cierre=round(self.BOUNDS[-1][0] / FPS, 3)))


def destello(entrada: Path, salida: Path, cambios: list[float]):
    """Destello blanco + desenfoque de 0,26 s centrado en cada corte de tema (receta de plantillas_v2)."""
    if not cambios:
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(entrada), "-c", "copy", str(salida)], check=True)
        return

    def bet(a, b):
        return "+".join(f"between(t,{T + a:.4f},{T + b:.4f})" for T in cambios)
    bri = "+".join(f"0.6*max(0,1-abs(t-{T:.4f})/0.10)" for T in cambios)
    fx = (f"gblur=sigma=3:enable='{bet(-0.13, -0.07)}',"
          f"gblur=sigma=9:enable='{bet(-0.07, 0.07)}',"
          f"gblur=sigma=3:enable='{bet(0.07, 0.13)}',"
          f"eq=brightness='{bri}':eval=frame,format=yuv420p")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(entrada), "-vf", fx, "-c:v", "libx264", "-preset", "medium", "-crf", "17", "-an",
                    "-movflags", "+faststart", str(salida)], check=True)
