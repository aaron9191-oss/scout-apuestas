# Analizador previo de partidos con contexto y valor (1X2) — versión web que se actualiza sola

## LO MÁS FÁCIL: página web automática (sin instalar nada)

GitHub ejecuta el programa cada hora, mira los próximos 15 días, busca noticias de todo el mundo y publica una página web con
**solo los partidos seleccionados** y el "por qué" de cada uno. La página tiene cuatro pestañas: Selecciones (con filtros y una
calculadora para tu cuota), Rendimiento (aciertos, ROI y CLV), Historial y Metodología. Funciona aunque tu computadora esté apagada y no depende de Claude.
Es gratis (repositorio público + GitHub Pages + GitHub Actions).

**Pasos (una sola vez, ~10 minutos):**
1. Entra a https://github.com (crea una cuenta gratis si no tienes) → botón **New repository** → nombre `scout-apuestas`,
   marca **Public** → **Create repository**.
2. En ese repositorio: **Settings → Pages → Build and deployment → Source: GitHub Actions**.
3. Descomprime el zip, vuelve al repositorio → **Add file → Upload files** → arrastra TODO el contenido de la carpeta
   (incluida la carpeta `.github`) → **Commit changes**.
   - Si `.github` no se sube (algunos sistemas ocultan las carpetas con punto): **Add file → Create new file**, escribe como
     nombre `.github/workflows/actualizar.yml`, pega el contenido de `actualizar_workflow_COPIA.yml.txt` y confirma.
4. Pestaña **Actions** → **Actualizar página** → **Run workflow** (la primera vez tarda 2-6 minutos).
5. Tu página queda en `https://TU_USUARIO.github.io/scout-apuestas/` y se actualiza sola cada hora.

**Opcional (mejor lectura de noticias, también gratis): Gemini**
1. Entra a https://aistudio.google.com/apikey → **Create API key** (plan gratuito, no pide tarjeta).
2. En tu repositorio: **Settings → Secrets and variables → Actions → New repository secret** → nombre `GEMINI_API_KEY`,
   valor = la clave. Listo: la clave queda como secreto (no se ve en el código ni en la página).
3. Sin clave, o si se agota el cupo del día, el programa vuelve solo a la lectura por palabras clave y la página sigue
   funcionando (arriba de la página dice qué modo se usó). El cupo diario se reinicia a medianoche hora del Pacífico.

**Opcional: avisos al celular por Telegram (gratis)**
1. En Telegram busca **@BotFather**, escribe `/newbot`, ponle nombre y copia el *token* que te da.
2. Abre tu bot nuevo y escríbele cualquier mensaje. Luego entra a `https://api.telegram.org/bot<TU_TOKEN>/getUpdates`
   y copia el número que aparece en `"chat":{"id":...}`.
3. En GitHub, **Settings → Secrets and variables → Actions → New repository secret**: crea `TELEGRAM_BOT_TOKEN` (el token)
   y `TELEGRAM_CHAT_ID` (el número). Te avisará cuando salga una selección nueva y cuando se resuelva (ganada/perdida).

**Seguimiento de resultados:** cada selección se guarda una sola vez con la cuota del momento. Antes del partido se sigue su
cuota (CLV) y, al terminar, se consulta el resultado a los 90 minutos en ESPN. Con pocas selecciones los aciertos y el ROI
no son concluyentes; la propia página lo avisa. Se guarda en `data/seguimiento.json`.

**Qué hace con las noticias:** busca los titulares de cada equipo en Google News (ediciones en inglés, español, portugués,
italiano, alemán y francés + la edición local de la liga) y en GDELT. Con Gemini los lee en cualquier idioma, decide si
hablan de una baja, un técnico nuevo, una crisis, etc., y los resume en español. Cada titular usado aparece enlazado.

**Cambiar la frecuencia o los filtros:** edita `.github/workflows/actualizar.yml` (línea `cron`) o crea un `config.json`
(ver más abajo). Los días hacia adelante se cambian con `"sitio": {"dias_adelante": 15}`. Si pasan semanas sin que GitHub ejecute nada, entra a Actions y pulsa **Run workflow**.

Probar en tu PC (opcional): `pip install -r requirements.txt` y `python main.py --web` → abre `docs/index.html`.

---
## Uso por consola (versión original)

Programa en Python que, antes del pitazo inicial, busca partidos próximos y evalúa 30 contextos previos
(rachas, calendario, tabla, localía/altura/clima, noticias de plantel y técnicos, H2H y estilos). Luego
los cruza con cuotas referenciales 1X2 de fuentes públicas y muestra **solo** los partidos seleccionados,
con la explicación de por qué se eligió cada uno.

## Archivos
| Archivo | Función |
|---|---|
| `scraper.py` | Fuentes sin API key: ESPN (partidos, resultados, copas, tabla, H2H, noticias, cuotas), football-data.co.uk (cuotas y resultados de respaldo), Open-Meteo (clima). Reintentos, caché, fallback y modo respaldo. |
| `context_engine.py` | Las 30 reglas con pesos configurables, el Context Score y las explicaciones en lenguaje natural. |
| `value_calculator.py` | Probabilidad implícita y justa (sin margen), ajuste conservador por contexto, Edge, EV y Kelly referencial. |
| `storage_and_logger.py` | `logs/errores.log`, historial `data/historial_partidos.json/.csv` sin alertas duplicadas. |
| `main.py` | Corrida única o bucle, fichas en consola, `reporte_partidos.csv/.json`. |
| `config.py` | Valores por defecto. En la primera corrida se crea `config.json` para que edites pesos y umbrales. |

## Instalación (Python 3.9 o superior)
```bash
cd scout_apuestas
python -m venv .venv
# Windows: .venv\Scripts\activate      Linux/Mac: source .venv/bin/activate
pip install -r requirements.txt
```

## Uso
```bash
python main.py                                     # corrida única
python main.py --loop --intervalo-minutos 60       # bucle automático (Ctrl+C para salir)
python main.py --dias 2 --ligas per.1,eng.1        # ventana y ligas específicas
python main.py --offline                           # prueba sin red (caché o datos DEMO)
python main.py --verbose                           # más detalle en consola
```
Códigos de liga: `eng.1 esp.1 ita.1 ger.1 fra.1 per.1 arg.1 bra.1 mex.1 uefa.champions conmebol.libertadores`.

## Dejarlo corriendo solo
- **Windows (Programador de tareas):** Crear tarea básica, desencadenador "Al iniciar sesión". Acción "Iniciar programa":
  `C:\ruta\scout_apuestas\.venv\Scripts\python.exe`, argumentos `main.py --loop --intervalo-minutos 60`,
  "Iniciar en" `C:\ruta\scout_apuestas`.
- **Linux/Mac (cron, una corrida por hora):** `crontab -e` y agrega
  `5 * * * * cd /ruta/scout_apuestas && .venv/bin/python main.py >> logs/cron.log 2>&1`
- **En segundo plano:** `nohup .venv/bin/python main.py --loop --intervalo-minutos 60 > logs/salida.log 2>&1 &`

## Ajustes útiles (`config.json`)
- `seleccion`: EV mínimo, edge mínimo, Context Score mínimo, contextos a favor, rango de cuotas. Si no aparecen
  partidos, puedes bajar `ev_minimo_pct` o `context_score_minimo`. El filtro es exigente a propósito.
- `valor.beta_contexto` y `valor.max_ajuste_pp`: cuánto puede mover el contexto la probabilidad (tope por resultado).
- `reglas.<codigo>.peso` / `activa`: peso o apagado de cada contexto. `umbrales`: rachas, días, km, altura, etc.
- `clasicos`, `estadios_sinteticos`, `ciudades_extra`, `palabras_clave`: personalización del entorno y de noticias.

## Simulación de partidos (`simulacion` en `config.json`)
Cada selección se simula decenas de miles de veces: se calibra al mercado sin margen y se perturba con los contextos
activados (según la fiabilidad de su fuente), la incertidumbre de forma de cada equipo, el clima y la dinámica del juego
(el que pierde arriesga, expulsiones, final abierto). La tarjeta muestra la **robustez**: en qué % de los escenarios la
selección conserva valor. Por defecto solo informa. Para que **oculte** las selecciones frágiles pon
`"simulacion": {"usar_como_filtro": true, "robustez_minima_pct": 55}`. Con `"activo": false` se apaga.
Los resultados son reproducibles (misma semilla por partido). Los mercados de goles son orientativos: no hay cuota de referencia.

## Validación con historia (`backtest.py`) — versión final
`python backtest.py` baja 7 temporadas de 8 ligas (football-data.co.uk, cuotas de Pinnacle) y mide, sin ver el futuro
(walk-forward por temporadas): el error del mercado (el listón), si las señales de contexto medibles lo mejoran, y qué
escala aplicar. Escribe `data/modelo_validado.json` (lo usa la app) y `data/informe_validacion.json` (pestaña **Validación**).
Resultado actual: ninguna señal mide mejor que la cuota de apertura de Pinnacle, así que el modelo validado usa el mercado
tal cual y los contextos sin validar (noticias, lesiones, ánimo) pesan la mitad (`valor.peso_no_validado`).
La simulación actúa como filtro (`simulacion.usar_como_filtro`: true) y cada selección lleva etiqueta de confianza
(media o baja; «alta» solo cuando el Seguimiento acumule CLV positivo con muestra suficiente). Si un día no hay nada,
la página lo dice y muestra los partidos más cercanos a tener valor.
La tabla «Otros mercados» (doble oportunidad, más/menos 1,5/2,5/3,5, ambos marcan, hándicap ±0,5) sale de la simulación;
solo total de goles y hándicap tienen cuota de referencia (ESPN) y **no están validados** con backtest propio.

## Datos que la fuente no publica
Edita `data/contextos_manuales.json` (se crea en la primera corrida) para cargar lesiones, técnico nuevo,
problemas de pagos, sanciones o la urgencia por la tabla acumulada (Perú y Argentina definen el descenso por
acumulado/promedios, que la fuente no trae).

## Límites honestos
- Las cuotas son referenciales (proveedor que publique ESPN, o football-data). Compara siempre con tu casa.
- Las reglas de noticias leen titulares en inglés/español con palabras clave: son una señal heurística.
- El ajuste por contexto es una estimación conservadora, no una garantía. Apuesta con responsabilidad.

## Archivos nuevos de la versión web
| Archivo | Función |
|---|---|
| `noticias_global.py` | Titulares de todo el mundo (Google News RSS multi-idioma + GDELT), con caché. |
| `gemini_news.py` | Lectura opcional con Gemini (clave gratis): etiqueta y resume en español; elige solo el modelo disponible; caché de lecturas. |
| `sitio_web.py` | Genera `docs/index.html` y `docs/datos.json` (pestañas, filtros, calculadora, rendimiento, historial, metodología). |
| `seguimiento.py` | Registra cada selección, sigue su cuota (CLV), resuelve el resultado con ESPN y calcula aciertos/ROI por liga, resultado y contexto. |
| `simulador.py` | Simulación Monte Carlo por partido seleccionado (30.000 partidos en 120 escenarios): 1X2 con rango, marcadores, más/menos 2,5, ambos marcan y robustez de la ventaja. Requiere `numpy`. |
| `backtest.py` / `modelo_validado.py` | Validación walk-forward con cuotas históricas de Pinnacle; señales probadas y su escala (0 = solo mercado). |
| `notificador.py` | Avisos opcionales por Telegram (secretos `TELEGRAM_BOT_TOKEN` y `TELEGRAM_CHAT_ID`). |
| `.github/workflows/actualizar.yml` | Programa de GitHub Actions: ejecuta, guarda historial y publica en GitHub Pages. |

## Mercados de goles, córners, tarjetas, faltas y tiros (pestaña «Análisis de partidos»)

- **Filtro de mercado** (arriba de la lista): botones rápidos o constructor propio; se pueden juntar varios filtros (se cumplen todos). Cada partido muestra todas las líneas con su cuota justa y calcula el valor esperado (EV) con la cuota que escribas.
- **Goles, resultado y ambos anotan**: salen de la matriz de marcadores de la simulación (`simulador.py`, ajustada a las cuotas). Incluye doble oportunidad, empate no apuesta, portería a cero, par/impar y hándicaps con devolución en líneas enteras.
- **Córners, tarjetas, faltas, tiros y tiros a puerta** (`mercados.py`): media de la liga × fuerza a favor del equipo × debilidad del rival (memoria decreciente), calibrada «hacia adelante» con unos 15 mil partidos de 8 ligas (football-data). Además aplica factores de contexto medidos: derbi, final de temporada, hora de inicio y partido entre semana (solo los que superan el azar).
- **Cómo se valida**: `data/mercados.json` guarda la precisión de cada mercado y `validacion_goles.py` prueba los mercados de goles contra cuotas de Pinnacle (`data/validacion_goles.json`). Para córners, tarjetas y tiros NO hay cuotas históricas gratis: se mide la predicción, no si vence a las casas.
- **Factores humanos** (`sesgos_humanos.py`, pestaña «Factor humano»): 31 señales medidas contra el mercado (momento, fatiga, viajes encadenados, viernes/lunes, hora, final e inicio de temporada, fiestas…). Solo se usan para mover probabilidades las que se confirman en una mitad de prueba; el resto queda documentado como «sin evidencia».
- **Surebets**: necesitan el secreto `SUREBET_API_TOKEN` (el token gratuito de prueba venció). Sin él, el flujo «Surebets rápido» no hace nada y la pestaña conserva los datos que tenía.

### Mejor mercado de cada partido
Cada partido muestra, en la cabecera y en «Qué apostar ahora», el mejor mercado entre 1X2, total de goles y hándicap (con cuota de mercado) y las cuotas que escribas tú en goles, ambos marcan, córners, tarjetas, faltas y tiros. En totales y hándicap se usa la probabilidad del propio mercado (medido: el modelo propio no la mejora). Donde no hay cuota, se indica hacia dónde se inclina el modelo y la cuota mínima para tener +3 % de ventaja.

### ¿Qué mercado conviene más? (sin mirar cuotas) y comparación con la cuota de mercado
`mercados.senales()` mira, para cada partido, ambos anotan, más/menos 2,5 goles, córners, tarjetas, faltas, tiros y tiros a puerta. Para cada uno compara la probabilidad del modelo con la tasa normal de la liga y la reduce por la «pendiente» medida hacia adelante en la historia (`meta[...]["sg"]`: cuánto de esa distancia se cumplió en partidos no vistos). Ambos anotan lleva además la corrección por el sesgo medido de Poisson. Después, donde hay cuota (1X2 de Pinnacle y más/menos 2,5 de football-data), calcula el EV; donde no, la cuota mínima. La línea mostrada es la más equilibrada de la liga; cada casa ajusta la suya, por eso hay que mirar la tabla del mercado y escribir la cuota.

### Historial de mercados, cuota justa de Claude y filtros
- `predicciones.py` guarda antes de cada partido de ESPN lo que el modelo pensaba de ambos anotan, más/menos 2,5, córners, tarjetas, faltas, tiros y tiros a puerta (`pend_mk`) y lo cierra con las cifras reales del resumen del partido (`mk_res`, `agregado.mk`). La pantalla «Aciertos y errores» muestra aciertos, calibración frente a la liga y rendimiento a cuota.
- Cada mercado muestra la **cuota justa de Claude** (1 ÷ probabilidad con el contexto del partido: 1X2 ajustado por las reglas de contexto, derbi, fin de temporada, hora…) frente a la cuota del mercado.
- Filtros: botones agrupados (goles, resultado, córners, tarjetas, faltas, tiros), seguridad mínima global, «Limpiar todo», nuevos órdenes («mejor mercado con cuota» y «mercado que más se inclina») y el constructor a medida plegado.

### Cuotas de Pinnacle de todos los mercados (The Odds API)
- `cuotas_pinnacle.py` lee de The Odds API las cuotas de Pinnacle (1X2, más/menos y hándicap de goles, ambos anotan, sin empate, córners y tarjetas) de cada partido. Se activa solo si existe el secreto de GitHub **`ODDS_API_KEY`**; sin él no hace nada.
- Cada partido muestra «Pinnacle contra el modelo, mercado por mercado»: cuota de Pinnacle, probabilidad sin margen, probabilidad del modelo con el contexto, cuota justa de Claude y EV. En goles, ambos anotan y hándicaps el modelo parte de la probabilidad de Pinnacle y solo se mueve lo que el contexto cambia (el modelo propio no supera al mercado: medido). En córners y tarjetas se usa el modelo de los dos equipos encogido hacia la liga.
- Cuida los créditos del plan: consulta cada 240 min, solo las ligas con partidos próximos, y los mercados extra solo para partidos cercanos y si quedan créditos (ver `pinnacle_cuotas` en `config.json`). Lo último leído y los créditos restantes quedan en `data/pinnacle_cuotas.json`.

### Pestaña «🔴 En vivo»
- `envivo.py`: el navegador lee de ESPN (cada 30 s, solo con la pestaña abierta) marcador, minuto y estadísticas (tiros, tiros a puerta, córners, faltas, tarjetas, posesión, eventos). El servidor guarda en `data/pre_partidos.json` lo que el modelo esperaba antes de cada partido (hasta 5 h después del inicio).
- Goles: los goles esperados antes del partido se reparten por los minutos que faltan (45 % / 55 % por tiempo) y se suman al marcador → 1X2, más/menos, ambos anotan, próximo gol y marcadores probables. Estadísticas (córners, tarjetas, faltas, tiros): lo esperado antes mezclado con el ritmo actual (gamma-Poisson; el peso del «antes» sale de la dispersión histórica) → proyección final y líneas.
- Sin cuotas en vivo automáticas; se escribe la de la casa y se calcula el EV. El ajuste por expulsión es heurístico (no medido).
- En vivo, «🏆 Mejores opciones ahora»: en goles compara el modelo (goles esperados con el contexto previo + marcador + minuto + expulsiones) contra el «mercado base» (goles esperados que implica el mercado, mismo marcador y minuto, sin contexto); en córners/tarjetas/faltas/tiros propone el lado que marca el ritmo del partido (sin mercado de referencia). Las cuotas de Pinnacle en vivo se escriben a mano (una o las dos caras) y la página marca «cuota de valor» con EV ≥ +3 %.

### Pestaña «🎰 Combinadas»
- `combinadas_ui.py`: genera combinadas a la medida en el navegador (partidos elegidos, apuesta, cuota total / ganar / cobrar, número de selecciones, perfil de riesgo, mercados permitidos). Una selección por partido; programación dinámica que busca la cuota total pedida (−10 % / +12 %) con la mayor probabilidad conjunta. Cuotas reales (1X2, más/menos 2,5, Pinnacle con clave) o aproximadas (1 ÷ prob. × (1 − margen)); cada cuota se puede reemplazar por la real de tu casa y todo se recalcula.
- Combinadas «aprobadas»: una combinada queda ✅ aprobada solo si todas sus selecciones tienen cuota real con valor (EV ≥ el mínimo por selección, 1 % por defecto) y el EV conjunto con las probabilidades del modelo (con contexto) llega al mínimo de la combinada (3 %). Salen primero; después las 🟡 condicionadas (alguna cuota sin fuente: se aprueban al escribir la real) y, si no pides «solo aprobadas», las más cercanas sin aprobación. Filtros de partidos por liga, día (hora de Lima), franja horaria, «con valor» y «en Selecciones».
- Cuotas promedio sin claves (`cuotas_promedio.py`): promedio y mejor cuota de 1X2, más/menos 2,5 y hándicap de football-data.co.uk (solo jornadas próximas de sus ligas); si el partido no está, la única casa que publica ESPN. Doble oportunidad, sin empate, otras líneas de goles y ambos anotan se derivan de esos promedios y quedan «condicionadas». Córners, tarjetas, faltas y tiros no tienen promedio público. La columna `PP` de football-data es Paddy Power (antes se leía por error como Pinnacle).
