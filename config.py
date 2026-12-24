"""
config.py
---------
Configuración por defecto del programa. En la primera ejecución se genera
`config.json` con estos valores; edítalo para cambiar pesos, umbrales, ligas
o criterios de selección sin tocar el código. Los valores de config.json se
fusionan sobre estos (lo que no definas allí usa el valor por defecto).
"""
import copy
import json
import os

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(BASE_DIR, "config.json")

# ---------------------------------------------------------------------------
# Ligas soportadas (códigos de ESPN). "extras" = otras competiciones del mismo
# equipo (copas / torneos internacionales) que se revisan para calendario.
# ---------------------------------------------------------------------------
LIGAS = {
    "eng.1": {"nombre": "Premier League (Inglaterra)", "descenso": 3, "clasificacion": 4,
              "partidos_totales": 38, "football_data": "E0",
              "extras": ["uefa.champions", "uefa.europa", "uefa.europa.conf", "eng.fa", "eng.league_cup"]},
    "esp.1": {"nombre": "LaLiga (España)", "descenso": 3, "clasificacion": 4,
              "partidos_totales": 38, "football_data": "SP1",
              "extras": ["uefa.champions", "uefa.europa", "uefa.europa.conf", "esp.copa_del_rey"]},
    "ita.1": {"nombre": "Serie A (Italia)", "descenso": 3, "clasificacion": 4,
              "partidos_totales": 38, "football_data": "I1",
              "extras": ["uefa.champions", "uefa.europa", "uefa.europa.conf", "ita.coppa_italia"]},
    "ger.1": {"nombre": "Bundesliga (Alemania)", "descenso": 2, "clasificacion": 4,
              "partidos_totales": 34, "football_data": "D1",
              "extras": ["uefa.champions", "uefa.europa", "uefa.europa.conf", "ger.dfb_pokal"]},
    "fra.1": {"nombre": "Ligue 1 (Francia)", "descenso": 2, "clasificacion": 4,
              "partidos_totales": 34, "football_data": "F1",
              "extras": ["uefa.champions", "uefa.europa", "uefa.europa.conf", "fra.coupe_de_france"]},
    # Perú y Argentina: el descenso se define por tabla acumulada / promedios, que la
    # fuente no publica. Por eso "descenso" = 0 (no se infiere urgencia por descenso desde
    # la tabla del torneo corto). Cárgala en data/contextos_manuales.json si aplica.
    "per.1": {"nombre": "Liga 1 (Perú)", "descenso": 0, "clasificacion": 4,
              "partidos_totales": 17, "football_data": None,
              "extras": ["conmebol.libertadores", "conmebol.sudamericana"]},
    "arg.1": {"nombre": "Liga Profesional (Argentina)", "descenso": 0, "clasificacion": 8,
              "partidos_totales": 16, "football_data": None,
              "extras": ["conmebol.libertadores", "conmebol.sudamericana"]},
    "bra.1": {"nombre": "Brasileirão Serie A", "descenso": 4, "clasificacion": 12,
              "partidos_totales": 38, "football_data": None,
              "extras": ["conmebol.libertadores", "conmebol.sudamericana", "bra.copa_do_brazil"]},
    "mex.1": {"nombre": "Liga MX (México)", "descenso": 0, "clasificacion": 10,
              "partidos_totales": 17, "football_data": None, "extras": []},
    "uefa.champions": {"nombre": "UEFA Champions League", "descenso": 0, "clasificacion": 8,
                       "partidos_totales": 8, "football_data": None, "extras": [], "copa": True},
    "conmebol.libertadores": {"nombre": "Copa Libertadores", "descenso": 0, "clasificacion": 0,
                              "partidos_totales": 6, "football_data": None, "extras": [], "copa": True},
}

NOMBRES_COMPETICIONES = {
    "uefa.champions": "UEFA Champions League", "uefa.europa": "UEFA Europa League",
    "uefa.europa.conf": "UEFA Conference League", "eng.fa": "FA Cup",
    "eng.league_cup": "Carabao Cup", "esp.copa_del_rey": "Copa del Rey",
    "ita.coppa_italia": "Coppa Italia", "ger.dfb_pokal": "DFB Pokal",
    "fra.coupe_de_france": "Coupe de France", "conmebol.libertadores": "Copa Libertadores",
    "conmebol.sudamericana": "Copa Sudamericana", "bra.copa_do_brazil": "Copa do Brasil",
}

# Competiciones que se consideran "partido grande" para reglas de calendario.
COMPETICIONES_IMPORTANTES = {
    "uefa.champions", "uefa.europa", "uefa.europa.conf",
    "conmebol.libertadores", "conmebol.sudamericana",
}

# ---------------------------------------------------------------------------
# Ciudades: (lat, lon, altitud_m). Se usan para viajes, altura y clima.
# Puedes agregar más en config.json -> "ciudades_extra": {"Ciudad": [lat, lon, alt]}
# ---------------------------------------------------------------------------
CIUDADES = {
    # Perú
    "Lima": (-12.046, -77.043, 154), "Callao": (-12.05, -77.13, 5), "Cusco": (-13.532, -71.967, 3399),
    "Cuzco": (-13.532, -71.967, 3399), "Arequipa": (-16.409, -71.537, 2335), "Trujillo": (-8.112, -79.029, 34),
    "Chiclayo": (-6.771, -79.84, 29), "Piura": (-5.194, -80.632, 29), "Huancayo": (-12.065, -75.205, 3259),
    "Juliaca": (-15.5, -70.133, 3825), "Puno": (-15.84, -70.02, 3827), "Cajamarca": (-7.164, -78.5, 2750),
    "Ayacucho": (-13.16, -74.224, 2761), "Huanuco": (-9.93, -76.24, 1894), "Tarapoto": (-6.48, -76.37, 356),
    "Iquitos": (-3.749, -73.253, 106), "Pucallpa": (-8.38, -74.55, 154), "Moquegua": (-17.19, -70.93, 1410),
    "Tacna": (-18.01, -70.25, 562), "Chimbote": (-9.07, -78.59, 10), "Huaraz": (-9.53, -77.53, 3052),
    "Andahuaylas": (-13.656, -73.387, 2926), "Cerro de Pasco": (-10.68, -76.26, 4380), "Sullana": (-4.9, -80.68, 60),
    "Ica": (-14.07, -75.73, 406), "Abancay": (-13.63, -72.88, 2377), "Jaen": (-5.71, -78.81, 729),
    "Moyobamba": (-6.03, -76.97, 860), "Tumbes": (-3.57, -80.45, 7), "Chincha Alta": (-13.41, -76.13, 97),
    # Bolivia
    "La Paz": (-16.5, -68.15, 3640), "El Alto": (-16.5, -68.19, 4150), "Cochabamba": (-17.39, -66.16, 2558),
    "Santa Cruz de la Sierra": (-17.78, -63.18, 416), "Sucre": (-19.03, -65.26, 2810),
    "Potosi": (-19.58, -65.75, 4090), "Oruro": (-17.97, -67.11, 3735), "Tarija": (-21.53, -64.73, 1854),
    # Ecuador
    "Quito": (-0.18, -78.47, 2850), "Guayaquil": (-2.19, -79.89, 4), "Cuenca": (-2.9, -79.0, 2560),
    "Ambato": (-1.24, -78.62, 2577), "Manta": (-0.95, -80.73, 6),
    # Colombia
    "Bogota": (4.71, -74.07, 2640), "Medellin": (6.25, -75.56, 1495), "Cali": (3.45, -76.53, 1018),
    "Barranquilla": (10.96, -74.8, 18), "Pasto": (1.21, -77.28, 2527), "Tunja": (5.53, -73.36, 2820),
    "Manizales": (5.07, -75.52, 2150), "Bucaramanga": (7.12, -73.12, 959), "Pereira": (4.81, -75.69, 1411),
    # Chile
    "Santiago": (-33.45, -70.67, 570), "Valparaiso": (-33.05, -71.62, 10), "Vina del Mar": (-33.02, -71.55, 10),
    "Concepcion": (-36.83, -73.05, 12), "Calama": (-22.46, -68.93, 2260), "Antofagasta": (-23.65, -70.4, 40),
    "Coquimbo": (-29.95, -71.34, 30), "La Serena": (-29.9, -71.25, 30), "Temuco": (-38.74, -72.6, 360),
    "Rancagua": (-34.17, -70.74, 500),
    # Argentina
    "Buenos Aires": (-34.6, -58.38, 25), "Avellaneda": (-34.66, -58.37, 15), "La Plata": (-34.92, -57.95, 26),
    "Rosario": (-32.95, -60.65, 25), "Cordoba": (-31.42, -64.18, 390), "Mendoza": (-32.89, -68.84, 746),
    "Santa Fe": (-31.63, -60.7, 15), "Tucuman": (-26.81, -65.22, 500), "San Miguel de Tucuman": (-26.81, -65.22, 500),
    "Mar del Plata": (-38.0, -57.55, 20), "Santiago del Estero": (-27.8, -64.26, 187), "San Juan": (-31.54, -68.52, 650),
    "Lanus": (-34.7, -58.39, 20), "Bahia Blanca": (-38.72, -62.27, 20), "Salta": (-24.78, -65.42, 1152),
    # Brasil
    "Sao Paulo": (-23.55, -46.63, 760), "Rio de Janeiro": (-22.91, -43.17, 5), "Belo Horizonte": (-19.92, -43.94, 850),
    "Porto Alegre": (-30.03, -51.23, 10), "Salvador": (-12.97, -38.5, 8), "Recife": (-8.05, -34.9, 4),
    "Fortaleza": (-3.73, -38.52, 21), "Curitiba": (-25.43, -49.27, 935), "Brasilia": (-15.79, -47.88, 1172),
    "Goiania": (-16.68, -49.25, 749), "Manaus": (-3.12, -60.02, 92), "Belem": (-1.46, -48.5, 10),
    "Santos": (-23.96, -46.33, 2), "Florianopolis": (-27.6, -48.55, 3), "Braganca Paulista": (-22.95, -46.54, 817),
    "Cuiaba": (-15.6, -56.1, 165), "Campinas": (-22.9, -47.06, 685), "Mirassol": (-20.82, -49.52, 580),
    # Otros Sudamérica
    "Montevideo": (-34.9, -56.16, 43), "Asuncion": (-25.26, -57.58, 43), "Caracas": (10.48, -66.9, 900),
    # México
    "Mexico City": (19.43, -99.13, 2240), "Ciudad de Mexico": (19.43, -99.13, 2240),
    "Guadalajara": (20.67, -103.35, 1566), "Zapopan": (20.72, -103.39, 1580), "Monterrey": (25.69, -100.32, 540),
    "San Nicolas de los Garza": (25.74, -100.3, 512), "Toluca": (19.28, -99.66, 2660), "Puebla": (19.04, -98.2, 2135),
    "Tijuana": (32.51, -117.04, 20), "Pachuca": (20.1, -98.76, 2400), "Leon": (21.12, -101.68, 1815),
    "Queretaro": (20.59, -100.39, 1820), "Torreon": (25.54, -103.41, 1120), "Aguascalientes": (21.88, -102.29, 1888),
    "San Luis Potosi": (22.15, -100.98, 1860), "Mazatlan": (23.24, -106.41, 10),
    # Inglaterra
    "London": (51.507, -0.128, 11), "Manchester": (53.48, -2.24, 38), "Liverpool": (53.41, -2.98, 70),
    "Birmingham": (52.49, -1.89, 140), "Newcastle": (54.98, -1.61, 30), "Newcastle upon Tyne": (54.98, -1.61, 30),
    "Leeds": (53.8, -1.55, 63), "Brighton": (50.86, -0.08, 20), "Falmer": (50.86, -0.08, 20),
    "Nottingham": (52.95, -1.15, 61), "Bournemouth": (50.72, -1.88, 20), "Southampton": (50.9, -1.4, 15),
    "Wolverhampton": (52.59, -2.13, 140), "Sunderland": (54.91, -1.38, 20), "Burnley": (53.79, -2.24, 120),
    "Brentford": (51.49, -0.29, 10), "Leicester": (52.62, -1.14, 60), "Ipswich": (52.06, 1.16, 20),
    "Sheffield": (53.38, -1.47, 75), "Coventry": (52.41, -1.51, 90), "Hull": (53.74, -0.33, 5),
    "Middlesbrough": (54.58, -1.23, 10),
    # España
    "Madrid": (40.42, -3.70, 657), "Getafe": (40.31, -3.73, 623), "Villarreal": (39.94, -0.1, 50),
    "Barcelona": (41.39, 2.17, 12), "Valencia": (39.47, -0.38, 15), "Sevilla": (37.39, -5.98, 7),
    "Seville": (37.39, -5.98, 7), "Bilbao": (43.26, -2.93, 19), "San Sebastian": (43.32, -1.98, 5),
    "Donostia": (43.32, -1.98, 5), "Vigo": (42.24, -8.72, 30), "Pamplona": (42.81, -1.64, 450),
    "Girona": (41.98, 2.82, 70), "Las Palmas": (28.12, -15.43, 8), "Palma": (39.57, 2.65, 13),
    "Palma de Mallorca": (39.57, 2.65, 13), "Vitoria": (42.85, -2.67, 525), "Vitoria-Gasteiz": (42.85, -2.67, 525),
    "Oviedo": (43.36, -5.85, 230), "A Coruna": (43.36, -8.41, 20), "La Coruna": (43.36, -8.41, 20),
    "Manises": (39.49, -0.46, 60), "Leganes": (40.33, -3.76, 665), "Gijon": (43.54, -5.66, 10), "Valladolid": (41.65, -4.72, 690), "Elche": (38.27, -0.7, 86), "Cornella de Llobregat": (41.35, 2.07, 25),
    # Italia
    "Milan": (45.46, 9.19, 120), "Milano": (45.46, 9.19, 120), "Turin": (45.07, 7.69, 239), "Torino": (45.07, 7.69, 239),
    "Rome": (41.9, 12.5, 21), "Roma": (41.9, 12.5, 21), "Naples": (40.85, 14.27, 17), "Napoli": (40.85, 14.27, 17),
    "Florence": (43.77, 11.25, 50), "Firenze": (43.77, 11.25, 50), "Bergamo": (45.7, 9.67, 249),
    "Bologna": (44.49, 11.34, 54), "Genoa": (44.41, 8.93, 20), "Genova": (44.41, 8.93, 20), "Lecce": (40.35, 18.17, 49),
    "Cagliari": (39.22, 9.11, 4), "Udine": (46.06, 13.24, 113), "Verona": (45.44, 10.99, 59), "Como": (45.81, 9.09, 201),
    "Parma": (44.8, 10.33, 55), "Reggio Emilia": (44.7, 10.63, 58), "Pisa": (43.72, 10.4, 4), "Cremona": (45.13, 10.02, 45),
    "Monza": (45.58, 9.27, 162), "Frosinone": (41.64, 13.35, 291), "Venice": (45.44, 12.33, 1), "Venezia": (45.44, 12.33, 1),
    "Empoli": (43.72, 10.95, 27), "Salerno": (40.68, 14.77, 4), "Sassuolo": (44.55, 10.78, 121),
    # Alemania
    "Munich": (48.14, 11.58, 520), "Munchen": (48.14, 11.58, 520), "Berlin": (52.52, 13.4, 34),
    "Dortmund": (51.51, 7.47, 86), "Gelsenkirchen": (51.51, 7.1, 60), "Leverkusen": (51.03, 6.98, 60),
    "Leipzig": (51.34, 12.37, 113), "Frankfurt": (50.11, 8.68, 112), "Stuttgart": (48.78, 9.18, 245),
    "Hamburg": (53.55, 9.99, 10), "Bremen": (53.08, 8.8, 12), "Wolfsburg": (52.42, 10.79, 63),
    "Freiburg": (47.99, 7.84, 278), "Mainz": (50.0, 8.27, 89), "Monchengladbach": (51.18, 6.44, 70),
    "Cologne": (50.94, 6.96, 53), "Koln": (50.94, 6.96, 53), "Augsburg": (48.37, 10.9, 494),
    "Sinsheim": (49.25, 8.88, 159), "Heidenheim": (48.68, 10.15, 491), "Bochum": (51.48, 7.22, 100), "Kiel": (54.32, 10.13, 5),
    # Francia
    "Paris": (48.86, 2.35, 35), "Marseille": (43.3, 5.37, 12), "Lyon": (45.76, 4.84, 170), "Decines-Charpieu": (45.77, 4.98, 190),
    "Lille": (50.63, 3.06, 20), "Villeneuve-d'Ascq": (50.61, 3.13, 30), "Monaco": (43.74, 7.42, 50), "Nice": (43.7, 7.27, 20),
    "Rennes": (48.11, -1.68, 30), "Lens": (50.43, 2.83, 40), "Nantes": (47.22, -1.55, 20), "Strasbourg": (48.57, 7.75, 142),
    "Toulouse": (43.6, 1.44, 146), "Brest": (48.39, -4.49, 50), "Reims": (49.26, 4.03, 83), "Auxerre": (47.8, 3.57, 130),
    "Angers": (47.47, -0.55, 40), "Le Havre": (49.49, 0.11, 10), "Lorient": (47.75, -3.37, 10), "Metz": (49.12, 6.18, 180),
    # Resto de Europa
    "Lisbon": (38.72, -9.14, 50), "Lisboa": (38.72, -9.14, 50), "Porto": (41.15, -8.61, 90), "Braga": (41.55, -8.42, 190),
    "Amsterdam": (52.37, 4.9, 0), "Eindhoven": (51.44, 5.47, 17), "Rotterdam": (51.92, 4.48, 0), "Glasgow": (55.86, -4.25, 40),
    "Istanbul": (41.01, 28.98, 40), "Athens": (37.98, 23.73, 70), "Piraeus": (37.94, 23.65, 10), "Brussels": (50.85, 4.35, 60),
    "Bruges": (51.21, 3.22, 10), "Brugge": (51.21, 3.22, 10), "Salzburg": (47.8, 13.04, 424), "Prague": (50.08, 14.44, 235),
    "Copenhagen": (55.68, 12.57, 10), "Zagreb": (45.81, 15.98, 158), "Belgrade": (44.79, 20.45, 117), "Bern": (46.95, 7.45, 540),
    "Basel": (47.56, 7.59, 260), "Kyiv": (50.45, 30.52, 179), "Bodo": (67.28, 14.4, 10), "Oslo": (59.91, 10.75, 23),
    "Stockholm": (59.33, 18.07, 28), "Warsaw": (52.23, 21.01, 100), "Budapest": (47.5, 19.04, 100), "Baku": (40.41, 49.87, -28),
}

# ---------------------------------------------------------------------------
# Configuración por defecto
# ---------------------------------------------------------------------------
DEFAULT_CONFIG = {
    "zona_horaria": "America/Lima",
    # Noticias de todo el mundo (Google News RSS + GDELT), sin claves.
    "noticias_global": {
        "activo": True, "usar_gdelt": True, "max_gdelt": 12, "ediciones_por_equipo": 2, "minimo_antes_gdelt": 3,
        "max_titulares_equipo": 12, "max_partidos": 80, "hilos": 3, "cache_minutos": 90,
    },
    # Lectura opcional de titulares con Gemini (clave gratuita en la variable GEMINI_API_KEY).
    "gemini": {
        "activo": True, "modelo": "", "max_llamadas": 45, "segundos_entre_llamadas": 6.5, "max_titulares_por_equipo": 10,
    },
    # Página web estática (carpeta docs/) que se publica en GitHub Pages.
    "sitio": {"carpeta": "docs", "titulo": "Scout de valor", "refresco_segundos": 600, "alerta_vieja_horas": 4,
              "dias_adelante": 15},
    # Seguimiento de resultados (aciertos, ROI, CLV) y avisos opcionales por Telegram.
    "seguimiento": {"activo": True, "max_resolver_por_corrida": 40},
    "telegram": {"activo": True},
    # Valuebets de la API oficial de SureBet.com (token en el secreto SUREBET_API_TOKEN; sin él usa el token de prueba público).
    "surebet": {"activo": True},
    "ligas_activas": ["eng.1", "esp.1", "ita.1", "ger.1", "fra.1", "per.1", "arg.1", "bra.1", "mex.1", "eng.2", "ned.1", "por.1", "tur.1", "bel.1", "sco.1",
                      "usa.1", "col.1", "chi.1", "uru.1", "ecu.1", "jpn.1", "fra.2", "ita.2", "ger.2", "esp.2", "bra.2", "ksa.1", "aus.1",
                      "uefa.champions", "uefa.europa", "uefa.europa.conf", "conmebol.libertadores", "conmebol.sudamericana", "concacaf.champions",
                      "gre.1", "rus.1", "sui.1", "aut.1", "den.1", "swe.1", "nor.1", "rou.1", "isr.1", "cyp.1", "eng.3", "sco.2",
                      "bol.1", "par.1", "ven.1", "per.2", "arg.2", "col.2", "mex.2", "crc.1", "hon.1", "gua.1",
                      "chn.1", "ind.1", "tha.1", "idn.1", "rsa.1"],
    "ligas": LIGAS,
    "ventana_dias": 3,
    "minutos_minimos_antes_inicio": 20,
    "max_partidos_por_corrida": 220,
    "hilos": 4,
    "red": {
        "timeout_conexion": 6, "timeout_lectura": 15, "reintentos": 3, "backoff": 1.2,
        "pausa_min": 0.15, "pausa_max": 0.5, "cache_vencida_max_horas": 48,
        "cache_ttl_min": {"scoreboard": 20, "standings": 180, "schedule": 240, "summary": 45,
                          "news": 60, "football_data": 360, "clima": 120},
    },
    "respaldo": {"usar_cache_horas": 24, "usar_demo_si_falla_todo": True},
    "valor": {
        "metodo_margen": "potencia",     # "potencia" | "proporcional"
        "beta_contexto": 0.8,             # cuánto mueve el Context Score la probabilidad
        "max_ajuste_pp": 5.0,             # tope de ajuste por resultado, en puntos porcentuales
        "peso_no_validado": 0.5,          # los contextos que el backtest no pudo validar pesan la mitad
        "fraccion_kelly": 0.25, "kelly_max_pct": 3.0,
    },
    "simulacion": {
        "activo": True,                 # simula cada partido seleccionado (Monte Carlo)
        "mundos": 120, "partidos_por_mundo": 250,   # 30.000 partidos simulados por selección
        "sensibilidad_contexto": 0.005, "sigma_forma": 0.10, "sigma_ritmo": 0.12,
        "prob_roja_equipo": 0.07, "efecto_marcador": 0.12,
        "usar_como_filtro": True,       # True = oculta las selecciones frágiles según la simulación
        "robustez_minima_pct": 55.0, "tolerancia_acuerdo_pp": 3.0,
    },
    "seleccion": {
        "ev_minimo_pct": 3.0, "edge_minimo_pp": 1.5, "context_score_minimo": 10.0,
        "min_contextos_a_favor": 2, "cuota_min": 1.45, "cuota_max": 6.0,
        "completitud_minima": 0.35, "max_overround_pct": 12.0, "max_selecciones": 25,
    },
    "umbrales": {
        "racha_derrotas": 3, "racha_invicta": 10, "racha_empates": 3, "goleada_dif": 3,
        "dias_cansancio": 3.6, "ventaja_descanso_dias": 2.0, "dias_paron": 13, "dias_trampa": 4,
        "dias_prorroga": 5, "dias_resaca": 6, "km_viaje_largo": 700, "altura_minima": 2400,
        "altura_base_baja": 1500, "temp_calor": 30, "temp_humedo": 27, "humedad_alta": 75,
        "lluvia_mm": 4.0, "fechas_inicio": 3, "puntos_margen_urgencia": 3,
        "progreso_minimo_urgencia": 0.35, "progreso_sin_nada": 0.70, "dias_noticias": 10,
        "dias_revancha": 180, "h2h_minimo": 4,
    },
    "reglas": {
        # 1. Rachas y estado de ánimo
        "rebote_presion": {"activa": True, "peso": 6},
        "vestuario_golpeado": {"activa": True, "peso": 8},
        "desgaste_racha_invicta": {"activa": True, "peso": 4},
        "euforia_relajacion": {"activa": True, "peso": 4},
        "reaccion_goleada": {"activa": True, "peso": 5},
        "dinamica_empates": {"activa": True, "peso": 6},
        # 2. Calendario, descanso y partidos grandes
        "desgaste_entre_semana": {"activa": True, "peso": 7},
        "resaca_clasico": {"activa": True, "peso": 5},
        "partido_trampa": {"activa": True, "peso": 7},
        "desgaste_prorroga": {"activa": True, "peso": 5},
        "paron_largo": {"activa": True, "peso": 4},
        "inicio_torneo": {"activa": True, "peso": 5},
        # 3. Tabla, urgencia y motivación
        "urgencia_descenso": {"activa": True, "peso": 7},
        "sin_nada_en_juego": {"activa": True, "peso": 8},
        "objetivo_cumplido": {"activa": True, "peso": 8},
        "pelea_titulo_clasificacion": {"activa": True, "peso": 5},
        "duelo_desigual_motivacion": {"activa": True, "peso": 6},
        # 4. Localía, viajes y entorno
        "localia_publico": {"activa": True, "peso": 6},
        "viaje_largo": {"activa": True, "peso": 5},
        "altura_clima": {"activa": True, "peso": 9},
        "condiciones_cancha": {"activa": True, "peso": 5},
        "ambiente_hostil_sancion": {"activa": True, "peso": 6},
        # 5. Plantel, técnicos y noticias
        "tecnico_nuevo": {"activa": True, "peso": 6},
        "presion_externa": {"activa": True, "peso": 5},
        "congestion_calendario": {"activa": True, "peso": 4},
        "descanso_relativo": {"activa": True, "peso": 4},
        "sequia_goleadora": {"activa": True, "peso": 3},
        "solidez_defensiva": {"activa": True, "peso": 3},
        "calendario_festivo": {"activa": True, "peso": 2},
        "tecnico_cuerda_floja": {"activa": True, "peso": 4},
        "regreso_figura": {"activa": True, "peso": 5},
        "baja_sensible": {"activa": True, "peso": 8},
        "semana_convulsionada": {"activa": True, "peso": 7},
        # 6. Enfrentamiento directo y estilos
        "historial_paternidad": {"activa": True, "peso": 6},
        "choque_estilos": {"activa": True, "peso": 5},
        "revancha_directa": {"activa": True, "peso": 4},
    },
    "clasicos": [
        ["Real Madrid", "Barcelona"], ["Atletico Madrid", "Real Madrid"], ["Sevilla", "Real Betis"],
        ["Athletic Club", "Real Sociedad"], ["Valencia", "Villarreal"],
        ["Manchester United", "Manchester City"], ["Liverpool", "Everton"], ["Liverpool", "Manchester United"],
        ["Arsenal", "Tottenham Hotspur"], ["Chelsea", "Tottenham Hotspur"], ["Newcastle United", "Sunderland"],
        ["Internazionale", "AC Milan"], ["Juventus", "Internazionale"], ["Roma", "Lazio"],
        ["Juventus", "Torino"], ["Napoli", "Juventus"], ["Genoa", "Sampdoria"],
        ["Bayern Munich", "Borussia Dortmund"], ["Borussia Dortmund", "Schalke 04"], ["Hamburg SV", "Werder Bremen"],
        ["Paris Saint-Germain", "Marseille"], ["Lyon", "Saint-Etienne"], ["Lens", "Lille"], ["Nice", "Monaco"],
        ["Alianza Lima", "Universitario"], ["Sporting Cristal", "Universitario"], ["Alianza Lima", "Sporting Cristal"],
        ["Melgar", "Cienciano"], ["Cusco FC", "Cienciano"],
        ["Boca Juniors", "River Plate"], ["Racing Club", "Independiente"], ["Rosario Central", "Newell's Old Boys"],
        ["San Lorenzo", "Huracan"], ["Estudiantes", "Gimnasia La Plata"],
        ["Flamengo", "Fluminense"], ["Flamengo", "Vasco da Gama"], ["Corinthians", "Palmeiras"],
        ["Sao Paulo", "Corinthians"], ["Gremio", "Internacional"], ["Atletico Mineiro", "Cruzeiro"],
        ["America", "Guadalajara"], ["Pumas UNAM", "America"], ["Monterrey", "Tigres UANL"],
    ],
    # Estadios con césped sintético conocidos (se suma al dato de ESPN "grass").
    "estadios_sinteticos": ["Alejandro Villanueva", "Matute"],
    "ciudades_extra": {},
    # Palabras clave (en minúsculas, sin tildes) para leer titulares de noticias.
    "palabras_clave": {
        "tecnico_nuevo": ["new manager", "new head coach", "new coach", "appointed", "appoints", "named manager",
                          "named head coach", "takes charge", "nuevo entrenador", "nuevo tecnico", "nuevo dt",
                          "asume como", "presentado como", "interim", "interino", "sacked", "fired", "dismissed",
                          "parts ways", "destituido", "despedido", "cesado", "renuncio",
                          "novo tecnico", "novo treinador", "demitido", "nuovo allenatore", "esonerato", "neuer trainer",
                          "trainer entlassen", "freigestellt", "nouvel entraineur", "limoge"],
        "tecnico_cuerda_floja": ["under pressure", "sack race", "job in doubt", "future in doubt", "ultimatum",
                                 "on the brink", "hot seat", "cuerda floja", "en duda su continuidad",
                                 "podria ser destituido", "ultimatum", "pressionado", "ameacado", "in bilico",
                                 "trainer unter druck", "entraineur sous pression"],
        "presion_externa": ["protest", "fans confront", "confronted players", "harassed players", "death threats", "ultimatum", "mutiny", "unrest", "boycott",
                            "protesta", "increpa", "acoso", "amenazas", "agreden", "boicot"],
        "regreso_figura": ["returns from injury", "back from injury", "back in training", "available again",
                           "return from suspension", "fit again", "regresa", "vuelve a la convocatoria",
                           "recuperado", "alta medica", "de vuelta", "retorna", "volta ao time", "recuperato", "torna in gruppo",
                           "kehrt zuruck", "est de retour"],
        "baja_sensible": ["injury", "injuries", "injured", "ruled out", "out for", "sidelined", "suspended", "hamstring",
                          "lesion", "lesionado", "descartado", "suspendido", "sancionado", "se pierde", "baja",
                          "lesionado", "desfalque", "suspenso", "infortunio", "infortunato", "squalificato", "verletzt",
                          "gesperrt", "fehlt", "blesse", "suspendu", "forfait"],
        "semana_convulsionada": ["unpaid", "wages", "players strike", "club crisis", "financial crisis", "takeover",
                                 "boardroom", "indiscipline", "fan protest", "salarios", "sueldos", "impagos", "huelga", "indisciplina",
                                 "dirigencia", "administracion temporal", "crisis institucional", "crisis economica", "protesta",
                                 "salarios atrasados", "crise", "stipendi", "krise", "greve"],
        "sin_publico": ["behind closed doors", "closed doors", "stadium ban", "fan ban", "a puerta cerrada",
                        "sin publico", "estadio clausurado", "clausura del estadio", "sancion al estadio",
                        "portoes fechados", "porta chiuse", "geisterspiel", "huis clos"],
    },
}


def _fusionar(base, extra):
    """Fusión profunda: los valores de `extra` reemplazan a los de `base`."""
    resultado = copy.deepcopy(base)
    for clave, valor in (extra or {}).items():
        if isinstance(valor, dict) and isinstance(resultado.get(clave), dict):
            resultado[clave] = _fusionar(resultado[clave], valor)
        else:
            resultado[clave] = copy.deepcopy(valor)
    return resultado


def cargar_config(ruta=None):
    """Carga config.json (lo crea con valores por defecto si no existe)."""
    ruta = ruta or CONFIG_PATH
    if not os.path.exists(ruta):
        try:
            with open(ruta, "w", encoding="utf-8") as fh:
                json.dump(DEFAULT_CONFIG, fh, ensure_ascii=False, indent=2)
        except OSError:
            pass
        return copy.deepcopy(DEFAULT_CONFIG)
    try:
        with open(ruta, "r", encoding="utf-8") as fh:
            usuario = json.load(fh)
    except (OSError, ValueError) as exc:
        print(f"[ADVERTENCIA] No se pudo leer {ruta} ({exc}); se usan valores por defecto.")
        return copy.deepcopy(DEFAULT_CONFIG)
    cfg = _fusionar(DEFAULT_CONFIG, usuario)
    for nombre, datos in (cfg.get("ciudades_extra") or {}).items():
        if isinstance(datos, (list, tuple)) and len(datos) == 3:
            CIUDADES[nombre] = tuple(float(x) for x in datos)
    return cfg
