# Formato: datos curiosos

Hay dos partes:

- **`curiosidades/montaje/`**: el pipeline que funciona. Es la receta del Short 10 v2.2 (voz D), ahora genérica.
  Lee una hoja v4_5 en JSON y unos planos indexados por palabra. Con eso monta voz, tiempos, imagen, destellos y mezcla.
  Entrega `video.mp4`, `licencias.md` e `informe.json`.
- **Stubs antiguos** (`guion.py`, `verificacion.py`, `visuales.py`, `voz.py` y `pipeline.py`): siguen levantando
  `NotImplementedError` (lo comprueba `tests/test_base.py`). El guion y la verificación los hace Guiones y Escenas,
  fuera de este paquete.

Nada de esto publica ni sube a YouTube o TikTok. Tampoco toca la tarea programada `BotContenidoLocal`.

## Estructura

```
curiosidades/
  montaje/
    __main__.py      CLI: voz -> palabras -> imagen -> destello -> mezcla -> MP4 + comprobaciones
    config.py        constantes del formato (voz D, pausas 0,30 s, Whisper medium float32, 19/14 LU, -19 LUFS)
    hoja.py          entrada: hoja v4_5 en JSON (Guiones y Escenas) con anclas por palabra
    proyecto.py      carga y validación (título y cifra cuando la voz los dice, cierre en «Suscríbete»...)
    voz.py           elegir toma por confianza de Whisper (semillas 42-45), recorte de silencio y montaje
    palabras.py      tiempos por palabra: Whisper medium float32 frase a frase y anclaje al borde de la toma
    render.py        imagen 1080x1920 30 fps (Anton blanco y contorno negro, pop 0->125->100 %), destello
    mezcla.py        voz + música continua (19 LU bajo la voz) + efectos (~14 LU) -> -19 LUFS
    reglas.py        reglas de metraje: vídeo en cada frase, fotos solo justificadas y como mucho 2 s
    metraje.py       buscador que prioriza vídeo (NASA; Pexels y Pixabay si hay clave en el entorno)
    licencias.py     licencias.md generado desde planos.json
    herramientas/importar_shots_v22.py   convierte el SHOTS del v2.2 a planos.json (solo para el Short 10)
  pc/
    generar_tomas.py / .ps1   Chatterbox Multilingual en el PC: voz D, semillas 42-45, BelowNormal
  proyectos/
    s10_aguas/            Short 10 (v2.2) en formato de repo: proyecto.json + frases.json + planos.json
    s09_tierra_lejos/     Short nuevo: hoja.json (= escenas_09.json, tal cual) + planos.json + entorno.json
```

## Cómo se ejecuta

Requisitos de la caja: Python 3.11 o superior con `faster-whisper`, `numpy`, `scipy`, `soundfile`, `num2words` y `pillow`.
También hacen falta ffmpeg 7 en el PATH, la fuente Anton y los sfx normalizados.

```
# 1) Tomas en el PC (Chatterbox, un proceso, BelowNormal, cerrojo /workspace/gpu_lock en la caja):
#    copiar curiosidades/pc/generar_tomas.py y frases.json a C:\Users\pc\tomas_<slug>\ y lanzar
powershell -File generar_tomas.ps1 -Carpeta C:\Users\pc\tomas_<slug>
#    -> out\D_<frase>_s<42..45>.wav ; copiarlas a la carpeta "tomas" de entorno.json

# 2) Montaje completo en la caja
PYTHONPATH=. python -m curiosidades.montaje curiosidades/proyectos/<slug> \
    --salida /home/box/pruebas_curiosidades/<slug> --trabajo /tmp/<slug>_work

# Por partes: --hasta voz | palabras | imagen | todo
# Para elegir planos con los tiempos reales: primero --hasta palabras y luego leer <trabajo>/voz_palabras.json
```

Variables de entorno opcionales: `CURIOSIDADES_FUENTE_ANTON`, `CURIOSIDADES_SFX`, `CURIOSIDADES_MUSICA` y
`CURIOSIDADES_HILOS`. Para el buscador de metraje: `PEXELS_API_KEY` y `PIXABAY_API_KEY`. Las claves nunca van en git.

Salida en `--salida`: `video.mp4`, `licencias.md`, `informe.json` (duración, SHA-256, LUFS, tiempos de títulos,
cifras, destellos y planos, y reglas de metraje) y `voz_palabras.json`.
El proceso termina con el código 3 si falla una comprobación final:

- el último dato acaba antes de «Suscríbete»;
- el cierre entra en esa palabra (±1 fotograma);
- no hay efectos prohibidos;
- el volumen está a -19 LUFS ±0,5.

Con Whisper medium hacen falta unos 7 GB de RAM: hay que lanzar los proyectos de uno en uno.

## Entrada: hoja v4_5 en JSON (`hoja.json` = `escenas_NN.json` de Guiones y Escenas)

Guiones y Escenas entrega las hojas en `/home/box/curiosidades/hojas_json/escenas_NN.json`, con el esquema descrito en su `README.md` y el validador `validar.py`.
Para montar un Short, se copia la hoja tal cual a `curiosidades/proyectos/<slug>/hoja.json`.

`hoja.py` lee estos campos:

- `formato`, `slug`, `titulo`, `frases[].texto` y `palabras[]`. Las palabras tienen que cuadrar con las frases.
- `anclas.titulos`: `lineas`, `dur`/`dur_s`.
  Si el ancla cae en «La» de «La estación espacial», el título entra con la palabra que lo dice («estación»).
  El ajuste queda en `ajustes_hoja`.
- `anclas.cifras`: `txt`/`valor_pantalla`, `lab`/`etiqueta`, `dur`/`dur_s`, `sfx`.
  Se comprueba que la voz dice la cifra en esa palabra: «+1.400.000» con «un millón cuatrocientas mil», «< 1» con «menos de un»…
- `anclas.destellos`: cada cambio de tema lleva el **destello blanco con desenfoque**, siempre.
  `frases[].transicion.tipo` se ignora; no hay giro rígido.
- `anclas.cierre`: el plano con botón entra con «Suscríbete».
- `efectos`:
  - el swoosh de la palabra 0 es el del gancho;
  - el swoosh de cada cambio de tema se cuadra con su pico en el corte;
  - los demás suenan en su palabra.
- `fuentes`: cada dato necesita 2 URL o más; si no, la hoja se rechaza.
- `frases[].foto_permitida`: la única frase donde puede ir la foto excepcional.

Anclas: `ancla_palabra` `{"i": índice global, "norm": ...}` manda; se comprueba que `norm` coincide.
También valen `{"frase": i, "palabra": j}`, `{"frase": i, "texto": "palabra"}` o un índice global entero.

`hoja.planos_plantilla(hoja)` saca el esqueleto de `planos.json` desde `frases[].busqueda_video_detalle.subplanos`.
Da un plano por subplano, con su búsqueda en inglés y sus alternativas. Después se rellenan clip, `in`, encuadre y licencia.

## Planos (`planos.json`)

Lista de planos indexados por palabra (`ancla` o `palabra_inicio`). No se escriben a mano en código.

```json
{"ancla": {"frase": 4, "palabra": 0}, "clip": "nasa/luna_aproximacion.mp4", "in": 3.0,
 "cx": 0.5, "cy": 0.5, "z0": 1.0, "z1": 1.06,
 "licencia": {"fuente": "NASA", "descripcion": "...", "autor": "NASA/GSFC", "licencia": "NASA (dominio público)", "url": "https://images.nasa.gov/details/..."}}
```

- Una foto solo se acepta con `"sin_video": "<por qué no hay vídeo>"`.
- `licencias.md` se genera desde el campo `licencia` de cada plano.
- Licencias aceptadas: las de `config.LICENCIAS_LIBRES` (Pexels, Pixabay, CC0, CC BY, dominio público, NASA/NOAA, propio, código).

## Reglas fijas del formato

- **Voz:** Chatterbox Multilingual voz D (exaggeration 0,90, cfg 0,30, temperature 0,8 y la misma referencia).
  - De 4 semillas, se queda la toma con más confianza de Whisper.
  - Nunca pitch-shift ni time-stretch.
- **Pausa:** 0,30 s fija entre frases. Solo se recorta silencio.
- **Títulos y cifras:** Anton, blanco con contorno negro, pop 0->125 % en 0,12 s y vuelta a 100 % en 0,10 s,
  con `click_cifra`. Sin barras ni contadores. En pantalla solo aparece lo que la voz nombra en ese momento.
- **Cambio de tema:** destello blanco con desenfoque (~0,26 s) y swoosh con el pico en el corte.
  - Cero tictac.
  - Para dinero, `moneda_metalica.wav`, nunca `caja_registradora.wav`.
- **Música:** Hip Hop 02 continua, a 19 LU bajo la voz. Efectos a ~14 LU. Mezcla a -19 LUFS.
- **Cierre:** «Suscríbete para más curiosidades». El último dato acaba antes y el cierre entra con esa palabra.
- **Metraje** (`reglas.py`; `reglas_metraje`: `fallar` por defecto, `avisar` solo para re-renderizar material antiguo):
  - Cada frase lleva vídeo real en movimiento de lo que dice la voz.
  - Única excepción: UNA foto por Short (por ejemplo, el Pálido punto azul del 09), solo si no existe vídeo de ella.
    Dura 2 s como mucho, lleva un vídeo justo antes y otro justo después, y cae en una frase con `foto_permitida`.
  - Ningún tramo de más de 2 s con imagen fija.
  - Si no hay vídeo de un dato, se cambia el plano; no se rellena.
