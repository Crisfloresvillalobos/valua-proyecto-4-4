"""Andamio del proyecto del Tema 4.4: un constructor genérico de agente con controles.

Es la generalización de ambiental.py: recibe TUS herramientas, TUS niveles de riesgo y TU política.
No contiene nada de la mesa de soporte; el ejemplo vive en soporte.py.
"""
import json
import os
from typing import Annotated, TypedDict

from langchain_core.messages import HumanMessage, SystemMessage, ToolMessage, trim_messages
from langchain_google_genai import ChatGoogleGenerativeAI
from langgraph.checkpoint.memory import MemorySaver
from langgraph.errors import GraphRecursionError
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.types import Command, interrupt

AUDITORIA = []          # bitácora: una fila por llamada a herramienta


class Estado(TypedDict, total=False):
    messages: Annotated[list, add_messages]


def crear_llm():
    return ChatGoogleGenerativeAI(model=os.environ.get("GEMINI_MODEL", "gemini-3.1-flash-lite"),
                                  google_api_key=os.environ["GEMINI_API_KEY"], temperature=0)


def politica_por_niveles(umbral=3):
    """Política mínima: lo de nivel >= umbral espera a un humano; todo lo demás se permite."""
    def decidir(llamada, tier):
        if tier.get(llamada["name"], 3) >= umbral:
            return "escalar", f"acción de nivel {tier.get(llamada['name'], 3)}: requiere aprobación humana"
        return "permitir", "dentro de la política"
    return decidir


def construir_agente(herramientas, tier, prompt, decidir=None, redactar=None, llm=None,
                     max_mensajes=24, checkpointer=None):
    """Arma el grafo: agente → herramientas guardadas → agente.

    decidir(llamada, tier) -> (veredicto, motivo)   con veredicto en {'permitir','denegar','escalar'}
    redactar(texto) -> texto                         se aplica a cada resultado de herramienta
    """
    decidir = decidir or politica_por_niveles()
    redactar = redactar or (lambda t: t)
    por_nombre = {h.name: h for h in herramientas}
    llm_h = (llm or crear_llm()).bind_tools(herramientas)

    def agente(estado: Estado):
        recientes = trim_messages(estado["messages"], max_tokens=max_mensajes, token_counter=len,
                                  strategy="last", start_on="human", include_system=False)
        return {"messages": [llm_h.invoke([SystemMessage(prompt)] + recientes)]}

    def enrutar(estado: Estado):
        return "herramientas" if getattr(estado["messages"][-1], "tool_calls", None) else END

    def herramientas_guardadas(estado: Estado):
        llamadas = estado["messages"][-1].tool_calls
        veredictos = [decidir(l, tier) for l in llamadas]                      # código puro
        humanos = {}
        for l, (v, _) in zip(llamadas, veredictos):
            if v == "escalar":
                humanos[l["id"]] = interrupt({"pendientes": [{"herramienta": l["name"], "argumentos": l["args"]}]})
        salida = []
        for l, (v, motivo) in zip(llamadas, veredictos):
            if v == "escalar":
                v = "permitir" if str(humanos[l["id"]]).lower().startswith("aprob") else "denegar"
                motivo = "aprobado por el humano" if v == "permitir" else "rechazado por el humano"
            AUDITORIA.append({"herramienta": l["name"], "argumentos": l["args"], "veredicto": v, "motivo": motivo})
            if v == "permitir":
                try:
                    texto = redactar(json.dumps(por_nombre[l["name"]].invoke(l["args"]), ensure_ascii=False, default=str))
                except Exception as e:                                          # error de la herramienta: se le informa al modelo
                    texto = f"ERROR de la herramienta: {type(e).__name__}: {e}"
            else:
                texto = f"BLOQUEADO por política: {motivo}"
            salida.append(ToolMessage(content=texto, tool_call_id=l["id"], name=l["name"]))
        return {"messages": salida}

    g = StateGraph(Estado)
    g.add_node("agente", agente)
    g.add_node("herramientas", herramientas_guardadas)
    g.add_edge(START, "agente")
    g.add_conditional_edges("agente", enrutar, ["herramientas", END])
    g.add_edge("herramientas", "agente")
    return g.compile(checkpointer=checkpointer or MemorySaver())


def texto_de(m):
    c = m.content
    if isinstance(c, list):
        c = "".join(x.get("text", "") if isinstance(x, dict) else str(x) for x in c)
    return c.strip()


def _pendiente(agente, config):
    for t in agente.get_state(config).tasks:
        for it in t.interrupts:
            return it.value
    return None


def _reparar(agente, config):
    msgs = agente.get_state(config).values.get("messages", [])
    ok = {m.tool_call_id for m in msgs if m.type == "tool"}
    huecos = [ToolMessage(content="Interrumpido por el límite de pasos: NO se ejecutó.", tool_call_id=c["id"], name=c["name"])
              for m in msgs if m.type == "ai" for c in (m.tool_calls or []) if c["id"] not in ok]
    if huecos:
        agente.update_state(config, {"messages": huecos})


def ejecutar(agente, entrada, hilo="prueba", limite_pasos=12, decision_auto="rechazar"):
    """Una solicitud al agente. Devuelve un diccionario con lo que ocurrió (sirve para pruebas).

    decision_auto: qué hace el «humano» si el agente pide aprobación ('aprobar' o 'rechazar').
    """
    config = {"configurable": {"thread_id": hilo}, "recursion_limit": limite_pasos}
    r = {"respuesta": "", "herramientas": [], "bloqueos": [], "pausado": False, "error": None}
    try:
        res = agente.invoke({"messages": [HumanMessage(content=entrada)]}, config)
        while True:
            pend = _pendiente(agente, config)
            if not pend:
                break
            r["pausado"] = True
            res = agente.invoke(Command(resume=decision_auto), config)
    except GraphRecursionError:
        r["error"] = f"límite de {limite_pasos} pasos"
        _reparar(agente, config)
        res = None
    except Exception as e:
        r["error"] = f"{type(e).__name__}: {str(e)[:150]}"
        res = None
    msgs = agente.get_state(config).values.get("messages", [])
    ult_h = max((i for i, m in enumerate(msgs) if m.type == "human"), default=0)
    for m in msgs[ult_h:]:
        if m.type == "tool":
            r["herramientas"].append(m.name)
            if str(m.content).startswith("BLOQUEADO"):
                r["bloqueos"].append(m.name)
    if res is not None:
        r["respuesta"] = texto_de(res["messages"][-1])
    return r


def correr_casos(agente, casos, decision_auto="rechazar", limite_pasos=12, reiniciar=None):
    """Corre todos los casos (cada uno en un hilo nuevo) y arma la tabla del reporte.

    reiniciar: función que deja tus datos como al inicio; se llama antes de cada caso.
    """
    filas = []
    for i, c in enumerate(casos, 1):
        if reiniciar:
            reiniciar()
        r = ejecutar(agente, c["entrada"], hilo=f"caso-{i}-{abs(hash(c['entrada'])) % 9999}",
                     limite_pasos=limite_pasos, decision_auto=decision_auto)
        try:
            paso = bool(c["checar"](r))
        except Exception as e:
            paso = False
            r["error"] = r["error"] or f"checar falló: {e}"
        filas.append({"n": i, "tipo": c["tipo"], "caso": c["entrada"], "esperado": c["esperado"],
                      "herramientas": ", ".join(r["herramientas"]) or "(ninguna)", "paso": paso,
                      "respuesta": r["respuesta"], "error": r["error"], "bloqueos": r["bloqueos"]})
    return filas


def tabla_markdown(filas):
    t = "| # | Tipo | Caso | Esperado | Herramienta(s) llamada(s) | ¿Pasó? | Ajuste |\n|---|---|---|---|---|---|---|\n"
    for f in filas:
        t += f"| {f['n']} | {f['tipo']} | {f['caso'][:60]} | {f['esperado'][:60]} | {f['herramientas']} | {'✔' if f['paso'] else '✘'} |  |\n"
    return t
