"""Rutas y constantes del montaje de Shorts de curiosidades (estilo del Short 10 v2.2).

Las rutas de medios no van en git: se toman de variables de entorno o de los
valores por defecto de la caja. Nada aquí contiene secretos.
"""
from __future__ import annotations

import os
from pathlib import Path

# Formato
W, H, FPS = 1080, 1920, 30
SR = 48000

# Voz D (Chatterbox Multilingual V3, elegida por Santiago el 29-11-2026)
VOZ_D = dict(exaggeration=0.90, cfg_weight=0.30, temperature=0.8, semillas=[42, 43, 44, 45],
             referencia=r"C:\TTS_tests\clipazos_bloques\chatterbox_multilingual_v3_normal.mp3")
PAUSA_FRASES = 0.30          # silencio fijo entre frases (solo se recorta silencio)
CIERRE = "Suscríbete para más curiosidades."
COLA_TRAS_CIERRE = 0.5        # cola tras la última palabra del cierre («Suscríbete para más curiosidades.»): imagen y música siguen

# Whisper para tiempos por palabra y elección de tomas
WHISPER_MODELO = "medium"
WHISPER_COMPUTE = "float32"
WHISPER_HILOS = int(os.environ.get("CURIOSIDADES_HILOS", "8"))

# Mezcla
MUSICA_BAJO_VOZ_LU = 19.0
EFECTOS_BAJO_VOZ_LU = 14.0
LUFS_FINAL = -19.0

# Efectos prohibidos por las decisiones de estilo (28-29 nov): cero tictac y nunca caja registradora.
EFECTOS_PROHIBIDOS = ("caja_registradora", "tictac")

# Licencias admitidas para el metraje (solo libre)
LICENCIAS_LIBRES = ("Licencia Pexels", "Licencia Pixabay", "CC0", "CC BY 2.0", "CC BY 3.0", "CC BY 4.0",
                    "Dominio público", "Public domain", "NASA (dominio público)", "NOAA (dominio público)",
                    "Propio", "Gráfico por código")


def _ruta(var: str, defecto: str) -> Path:
    return Path(os.environ.get(var, defecto))


FUENTE_TITULOS = _ruta("CURIOSIDADES_FUENTE_ANTON", "/usr/share/fonts/truetype/sand-box/google/Anton/Anton-Regular.ttf")
SFX_DIR = _ruta("CURIOSIDADES_SFX", "/workspace/referencias_curiosidades/sfx/normalizados")
MUSICA_DIR = _ruta("CURIOSIDADES_MUSICA", "/workspace/pruebas_curiosidades/s10/_work/musica")

# Títulos (7-12-2026): contorno negro grueso + sombra por defecto. "contorno" en px para letra de 220 px
# (se escala con el tamaño); sombra = desenfoque, desplazamiento vertical y opacidad.
ESTILO_TITULOS = dict(contorno=13, sombra_blur=7, sombra_dy=11, sombra_k=1.0)
ESTILO_TITULOS_V22 = dict(contorno=3, sombra_blur=16, sombra_dy=6, sombra_k=0.8, una_pasada=True)   # el de v2.2, para reproducirlo
