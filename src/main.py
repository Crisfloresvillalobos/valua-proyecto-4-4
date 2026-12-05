"""VALÚA en la terminal: python src/main.py

Lee la configuración de .env (ver env_example). La memoria de la conversación se guarda en valua.db
(SqliteSaver), así que sobrevive a reinicios. Las acciones de nivel 3 piden tu aprobación.
"""
import os
import sqlite3
import sys
from pathlib import Path

from dotenv import load_dotenv

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
load_dotenv(AQUI.parent / ".env")

from langchain_core.messages import HumanMessage  # noqa: E402
from langgraph.checkpoint.sqlite import SqliteSaver  # noqa: E402
from langgraph.types import Command  # noqa: E402

import valua  # noqa: E402
from andamio import _pendiente, construir_agente, texto_de  # noqa: E402


def conectar_sheets():
    """Opcional: Google Sheets con una cuenta de servicio (GOOGLE_SERVICE_ACCOUNT_JSON y VALUA_SHEET_URL)."""
    cred, url = os.environ.get("GOOGLE_SERVICE_ACCOUNT_JSON"), os.environ.get("VALUA_SHEET_URL")
    if cred and url:
        import gspread
        valua.configurar_sheets(gspread.service_account(filename=cred).open_by_url(url).sheet1)
        print("Google Sheets conectado.")


def main():
    if not os.environ.get("GEMINI_API_KEY"):
        sys.exit("Falta GEMINI_API_KEY: copia env_example a .env y pega tu llave.")
    conectar_sheets()
    memoria = SqliteSaver(sqlite3.connect(str(AQUI.parent / "valua.db"), check_same_thread=False))
    agente = construir_agente(valua.HERRAMIENTAS, valua.TIER, valua.PROMPT,
                              decidir=valua.decidir_proyecto, redactar=valua.redactar_proyecto,
                              checkpointer=memoria)
    config = {"configurable": {"thread_id": os.environ.get("VALUA_HILO", "asesor")}, "recursion_limit": 12}
    print("VALÚA listo. Escribe tu solicitud (o 'salir').")
    while True:
        texto = input("\nTú: ").strip()
        if texto.lower() in ("salir", "exit", "quit"):
            break
        if not texto:
            print("VALÚA: escribe la colonia, m2 de construcción y de terreno, recámaras y baños.")
            continue
        res = agente.invoke({"messages": [HumanMessage(content=texto)]}, config)
        while (pend := _pendiente(agente, config)):
            print("⚠ Aprobación requerida:", pend)
            decision = input("¿aprobar o rechazar? ").strip().lower() or "rechazar"
            res = agente.invoke(Command(resume=decision), config)
        print("VALÚA:", texto_de(res["messages"][-1]))


if __name__ == "__main__":
    main()
