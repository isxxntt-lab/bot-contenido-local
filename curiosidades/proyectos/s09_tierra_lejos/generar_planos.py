"""Genera curiosidades/proyectos/s09_tierra_lejos/planos.json (v2: solo vídeo de cámara real NASA)."""
import json, urllib.parse
SEG = json.load(open('/home/box/pruebas_curiosidades/s09_tierra_lejos_v2/_medios/nasa/_segmentos.json'))
DESC = {
 "tierra_iss_67a": "La Tierra desde la Estación Espacial, vídeo 4K real («Earth in 4K – Expedition 67-68 Edition»)",
 "tierra_iss_65a": "La Tierra con la estructura de la Estación Espacial en primer plano, vídeo 4K real («Earth from Space in 4K – Expedition 65 Edition»)",
 "cupula": "Astronauta en la cúpula de la Estación Espacial y la Tierra por la ventana («Step Inside the International Space Station», 4K, sin narrador)",
 "amanecer_65b": "Amanecer orbital real visto desde la Estación Espacial («Earth from Space in 4K – Expedition 65 Edition»)",
 "flotando_iss": "Astronauta flotando dentro de la Estación Espacial («Step Inside the International Space Station», 4K)",
 "a2w_luna_tierra": "La Luna vista desde Orion en Artemis II (abril de 2026), vídeo real («Welcome Home, Artemis II»)",
 "apollo8_luna_tv": "Superficie lunar en la transmisión de TV del Apolo 8 (diciembre de 1968), compilación KSC 1969",
 "apollo8_lanzamiento": "Despegue del Saturno V del Apolo 8 (21-12-1968), compilación KSC 1969",
 "apollo8_tierra_tv": "La Tierra en la transmisión de TV del Apolo 8 (1968), compilación KSC 1969",
 "apollo8_tripulacion": "La tripulación del Apolo 8 camino de la plataforma (1968), compilación KSC 1969",
 "marte_descenso": "Descenso real de Perseverance sobre Marte, cámaras de a bordo (18-2-2021)",
 "marte_aterrizaje": "Aterrizaje real de Perseverance en Marte: el robot bajando del módulo de descenso y el polvo (cámaras de a bordo)",
 "voyager_lanzamiento": "Lanzamiento real de la Voyager 1 en un Titan IIIE-Centaur (5-9-1977)",
 "voyager_disco_sala": "El Disco de Oro y la sonda Voyager en la sala limpia del JPL (1977), película real",
 "ciudades_noche_b": "Luces de ciudades de noche desde la Estación Espacial, vídeo 4K real («Earth in 4K – Expedition 67-68 Edition»)",
 "tierra65_e": "El borde de la Tierra y su atmósfera desde la Estación Espacial, vídeo 4K real («Earth from Space in 4K – Expedition 65 Edition»)",
 "tierra65_b": "Nubes sobre el océano desde la Estación Espacial, vídeo 4K real («Earth from Space in 4K – Expedition 65 Edition»)",
 "tierra21_d": "Océano y nubes desde la Estación Espacial, vídeo 4K real («4K Earth Views Extended Cut for Earth Day 2021»)",
}
def P(i, clip, t, cx=0.5, cy=0.5, z1=1.05, z0=1.0, **kw):
    s = SEG[clip]
    url = "https://images.nasa.gov/details/" + urllib.parse.quote(s["nasa_id"])
    d = dict(ancla_palabra={"i": i}, clip=f"nasa/{clip}.mp4", **{"in": t}, cx=cx, cy=cy, z0=z0, z1=z1, origen="camara_real",
             licencia=dict(fuente="NASA", descripcion=f"{DESC[clip]} (desde {s['desde'] + t:.1f} s del original)", autor="NASA",
                           licencia="NASA (dominio público)", url=url))
    d.update(kw)
    return d
planos = [
 P(0, "tierra65_b", 8.0, cx=0.62),           # gancho: Tierra nítida en movimiento
 P(6, "tierra_iss_65a", 14.0),                 # ESTACIÓN ESPACIAL: estructura de la ISS y la Tierra
 P(11, "cupula", 12.0),                        # la fotografía desde 400 km: Tierra por la cúpula
 P(16, "tierra_iss_67a", 3.0),                 # da una vuelta al planeta
 P(23, "tierra65_e", 2.0),                     # cada 90 minutos
 P(29, "amanecer_65b", 10.0),                  # 16 amaneceres
 P(33, "flotando_iss", 2.0),                   # habitada desde 2000: astronauta flotando
 P(43, "a2w_luna_tierra", 4.0),                # LA LUNA (Artemis II)
 P(50, "apollo8_luna_tv", 90.0),               # 384.000 km: superficie lunar
 P(55, "apollo8_luna_tv", 104.0),              # desde allí
 P(60, "apollo8_lanzamiento", 12.0),           # Nochebuena de 1968: Saturno V del Apolo 8
 P(66, "apollo8_tierra_tv", 33.0, cx=0.72, cy=0.3, z0=1.3, z1=1.36),             # fotografió la Tierra (TV del Apolo 8)
 P(71, "apollo8_luna_tv", 125.0),              # horizonte lunar (no hay vídeo real de la salida de la Tierra: aviso)
 P(76, "apollo8_tripulacion", 3.1, cx=0.6),            # eran los primeros humanos
 P(81, "apollo8_luna_tv", 118.0),              # en dar la vuelta a la Luna
 P(87, "marte_descenso", 60.0, cy=0.41, z0=1.22, z1=1.28),                # MARTE
 P(92, "marte_aterrizaje", 2.0, cx=0.27),      # un robot
 P(97, "marte_descenso", 118.0, cy=0.41, z0=1.22, z1=1.28),               # desde su superficie
 P(103, "marte_descenso", 88.0, cy=0.41, z0=1.22, z1=1.28),               # +150 millones de km
 P(108, "marte_descenso", 130.0, cy=0.41, z0=1.22, z1=1.28),              # desde allí
 P(113, "marte_aterrizaje", 7.0, cx=0.73, cy=0.41, z0=1.22, z1=1.28),     # estrella del atardecer: no hay vídeo real (aviso)
 P(119, "voyager_lanzamiento", 11.0),          # VOYAGER 1: lanzamiento
 P(123, "voyager_disco_sala", 2.0),            # 1990... (disco de oro)
 P(127, "voyager_disco_sala", 26.0),           # giró su cámara: la sonda
 P(133, "voyager_lanzamiento", 7.0),           # desde 6.000 millones de km
 P(140, "voyager_disco_sala", 22.0),           # en esa foto
 dict(ancla_palabra={"i": 146}, clip="nasa/PIA23645.jpg", **{"in": 0}, cx=0.5, cy=0.5, z0=1.0, z1=1.12,
      sin_video="Foto histórica de la Voyager 1 (1990): no existe vídeo de ella. Única excepción: ≤2 s, entre dos vídeos.",
      licencia=dict(fuente="NASA", descripcion="«Pale Blue Dot Revisited» (2020): la Tierra como un punto azul fotografiada por la Voyager 1 el 14-2-1990",
                    autor="NASA/JPL-Caltech", licencia="NASA (dominio público)", url="https://images.nasa.gov/details/PIA23645")),
 P(153, "voyager_lanzamiento", 9.6),           # ni siquiera llena un píxel: el cohete se reduce a un punto
 P(155, "ciudades_noche_b", 9.0),              # todas las personas
 P(163, "cupula", 18.0),                       # caben en ese puntito: la Tierra por la cúpula
 P(170, "tierra21_d", 3.0),                    # Suscríbete
]
json.dump({"planos": planos}, open('/home/box/repos/bot-contenido-local/curiosidades/proyectos/s09_tierra_lejos/planos.json', 'w'), ensure_ascii=False, indent=1)
print(len(planos))
