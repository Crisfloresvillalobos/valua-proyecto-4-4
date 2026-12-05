"""Servidor MCP de VALÚA (stdio). Expone la base de comparables inventados de Querétaro.

Se ejecuta solo: el agente lo lanza como subproceso cada vez que llama a consultar_comparables.
Prueba manual:  python mcp_server_valua.py   (queda esperando mensajes MCP por stdin)
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mcp.server.fastmcp import FastMCP  # noqa: E402

import valua  # noqa: E402

mcp = FastMCP("valua-comparables")


@mcp.tool()
def comparables(colonia: str, max_resultados: int = 5) -> dict:
    """Devuelve casas comparables en venta en una colonia de Querétaro (datos inventados)."""
    datos = valua.cargar_comparables(os.environ.get("VALUA_CSV", valua.CSV_PATH))
    filas = [p for p in datos if valua.norm(p["colonia"]) == valua.norm(colonia)]
    if not filas:
        return {"error": f"No hay comparables para «{colonia}».",
                "colonias_disponibles": sorted({p["colonia"] for p in datos})}
    n = max(1, min(int(max_resultados), 10))
    return {"colonia": filas[0]["colonia"], "total": len(filas), "comparables": filas[:n],
            "fuente": "servidor MCP valua-comparables"}


@mcp.tool()
def colonias_disponibles() -> dict:
    """Lista las colonias que tienen comparables."""
    datos = valua.cargar_comparables(os.environ.get("VALUA_CSV", valua.CSV_PATH))
    return {"colonias": sorted({p["colonia"] for p in datos})}


if __name__ == "__main__":
    mcp.run()
