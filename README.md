# VALÚA · Agente de valuación de casas en Querétaro

Proyecto 4.4 del curso *Introducción a la IA agéntica* (INFOTEC). Agente en **LangGraph** que estima un precio de referencia de casas en venta en Querétaro a partir de comparables, con aprobación humana, política de seguridad en código y memoria persistente.

## Qué hace
- Estima el precio de referencia con su explicación (`estimar_precio`, herramienta propia).
- Muestra comparables de una colonia a través de un **servidor MCP** propio (`mcp_server_valua.py`).
- Ubica una colonia con **OpenStreetMap Nominatim** (servicio externo 1).
- Registra valuaciones en **Google Sheets** (servicio externo 2).
- Envía el reporte por correo **solo al asesor** y **con aprobación humana** (nivel 3).

## Qué NO hace
- No da precios que no salgan de `estimar_precio` ni rangos.
- No borra ni modifica registros.
- No escribe a correos distintos del asesor autorizado.

## Instalación
1. `python -m venv .venv && source .venv/bin/activate`
2. `pip install -r requirements.txt`
3. Copia `env_example` a `.env` y pega tu `GEMINI_API_KEY` (el `.env` está en `.gitignore`).
4. Arranque: `python src/main.py`

Google Sheets fuera de Colab es opcional: requiere una cuenta de servicio (`GOOGLE_SERVICE_ACCOUNT_JSON`) y `VALUA_SHEET_URL`. Sin eso, el agente funciona y avisa que Sheets no está configurado.

## Estructura
```
src/andamio.py            grafo LangGraph: agente → herramientas guardadas (política, aprobación, bitácora)
src/valua.py              herramientas, niveles de riesgo, prompt y política
src/mcp_server_valua.py   servidor MCP (stdio) con la base de comparables
src/main.py               interfaz de terminal con memoria SqliteSaver
src/comparables_queretaro.csv   datos INVENTADOS
```

## Modelo
Gemini (`gemini-3.1-flash-lite`), nivel gratuito. Trazas en LangSmith (proyecto `valua-4.4`).
