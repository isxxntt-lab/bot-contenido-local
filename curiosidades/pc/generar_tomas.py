"""Genera las tomas de voz D con Chatterbox Multilingual en el PC de Santiago.

Voz D (elegida por Santiago el 29-11-2026): exaggeration 0.90, cfg 0.30,
temperature 0.8, referencia chatterbox_multilingual_v3_normal.mp3, semillas 42-45.
Escribe out/D_<frase>_s<semilla>.wav. No instala nada, no cambia tono ni velocidad.
Un solo proceso, prioridad BelowNormal (la pone este script y el .ps1).

Uso (en el PC):  python generar_tomas.py frases.json [carpeta_salida]
"""
import json
import os
import sys
import time

if os.name == "nt":
    try:
        import ctypes
        ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x00004000)
    except Exception:
        pass
os.environ.setdefault("HF_HOME", r"C:\TTS_tests\hf-cache")
from pathlib import Path

import numpy as np
import soundfile as sf
import torch

PROMPT = os.environ.get("VOZ_D_REFERENCIA", r"C:\TTS_tests\clipazos_bloques\chatterbox_multilingual_v3_normal.mp3")
SEMILLAS = [42, 43, 44, 45]
EXAG, CFG, TEMP = 0.90, 0.30, 0.8


def main():
    frases = json.load(open(sys.argv[1], encoding="utf-8"))
    out = Path(sys.argv[2] if len(sys.argv) > 2 else Path(sys.argv[1]).parent / "out")
    out.mkdir(parents=True, exist_ok=True)
    from chatterbox.mtl_tts import ChatterboxMultilingualTTS
    print("Cargando modelo...", flush=True)
    model = ChatterboxMultilingualTTS.from_pretrained(device="cuda", t3_model="v3")
    model.prepare_conditionals(PROMPT, exaggeration=EXAG)
    kw = dict(exaggeration=EXAG, cfg_weight=CFG, temperature=TEMP)
    for semilla in SEMILLAS:
        for i, txt in enumerate(frases):
            dest = out / f"D_{i:02d}_s{semilla}.wav"
            if dest.exists() and dest.stat().st_size > 1000:
                print(f"skip {dest.name}", flush=True)
                continue
            torch.manual_seed(semilla)
            np.random.seed(semilla)
            t1 = time.time()
            with torch.inference_mode():
                wav = model.generate(txt, language_id="es", **kw)
            a = wav.squeeze(0).cpu().numpy().astype(np.float32)
            sf.write(str(dest), a, int(model.sr))
            print(f"{dest.name} {len(a) / model.sr:.2f}s ({time.time() - t1:.1f}s) | {txt[:70]}", flush=True)
    print("DONE", flush=True)


if __name__ == "__main__":
    main()
