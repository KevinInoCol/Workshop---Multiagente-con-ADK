"""
Tool: ejecuta UNA consulta SELECT en BigQuery y guarda el resultado en la sesión.

Seguridad (defensa en profundidad, además del prompt):
  1. dry_run primero: la sentencia debe ser de tipo SELECT.
  2. Tope de bytes facturados (BQ_MAX_BYTES_FACTURADOS) y de filas (BQ_MAX_FILAS).
El resultado completo queda en state["ultimo_resultado"] para que
agente_graficas lo use sin volver a consultar.
"""

import asyncio
from datetime import date, datetime, time
from decimal import Decimal

from google.adk.tools import ToolContext
from google.cloud import bigquery

from .bigquery_cliente import BQ_MAX_BYTES_FACTURADOS, BQ_MAX_FILAS, obtener_cliente

FILAS_VISTA_PREVIA = 30
MAX_RESULTADOS_GUARDADOS = 5


def _serializar(valor):
    """Convierte tipos de BigQuery a valores JSON-serializables."""
    if isinstance(valor, Decimal):
        return float(valor)
    if isinstance(valor, (datetime, date, time)):
        return valor.isoformat()
    if isinstance(valor, bytes):
        return valor.decode("utf-8", errors="replace")
    if isinstance(valor, (list, tuple)):
        return [_serializar(v) for v in valor]
    if isinstance(valor, dict):
        return {k: _serializar(v) for k, v in valor.items()}
    return valor


def _ejecutar(sql: str) -> dict:
    cliente = obtener_cliente()
    prueba = cliente.query(
        sql, job_config=bigquery.QueryJobConfig(dry_run=True, use_query_cache=False)
    )
    if prueba.statement_type != "SELECT":
        raise PermissionError(
            f"Solo se permiten consultas SELECT (recibido: {prueba.statement_type})."
        )
    if prueba.total_bytes_processed > BQ_MAX_BYTES_FACTURADOS:
        raise PermissionError(
            f"La consulta leería {prueba.total_bytes_processed / 1e9:.2f} GB, por encima "
            f"del tope de {BQ_MAX_BYTES_FACTURADOS / 1e9:.2f} GB. Filtra por fecha o "
            "selecciona menos columnas."
        )
    job = cliente.query(
        sql,
        job_config=bigquery.QueryJobConfig(maximum_bytes_billed=BQ_MAX_BYTES_FACTURADOS),
    )
    resultado = job.result(max_results=BQ_MAX_FILAS)
    columnas = [campo.name for campo in resultado.schema]
    filas = [[_serializar(v) for v in fila.values()] for fila in resultado]
    return {
        "columnas": columnas,
        "filas": filas,
        "total_filas_en_bigquery": resultado.total_rows,
        "bytes_procesados": prueba.total_bytes_processed,
    }


async def ejecutar_sql(sql: str, tool_context: ToolContext) -> dict:
    """Ejecuta una consulta SELECT de BigQuery (GoogleSQL) y devuelve el resultado.

    Solo lectura: cualquier otra sentencia se rechaza. El resultado completo
    queda guardado en la sesión para poder graficarlo después.

    Args:
        sql: Consulta SELECT o WITH...SELECT, con tablas calificadas entre
            acentos graves (`proyecto.dataset.tabla`) y LIMIT razonable.

    Returns:
        dict con status ("success" o "error"). En éxito: columnas, total de
        filas devueltas, una vista previa de las primeras filas y si el
        resultado fue truncado por el tope de filas.
    """
    try:
        datos = await asyncio.to_thread(_ejecutar, sql)
    except Exception as exc:  # las tools nunca lanzan: el modelo lee el error
        return {"status": "error", "mensaje": str(exc)[:600]}

    filas = datos["filas"]
    registro = {"sql": sql, "columnas": datos["columnas"], "filas": filas}
    tool_context.state["ultimo_resultado"] = registro
    # Historial del turno/sesión: el servidor lo usa para verificar las cifras de la respuesta
    historial = list(tool_context.state.get("resultados", []))
    tool_context.state["resultados"] = (historial + [registro])[-MAX_RESULTADOS_GUARDADOS:]
    if not filas:
        return {"status": "sin_resultados", "columnas": datos["columnas"]}
    return {
        "status": "success",
        "columnas": datos["columnas"],
        "total_filas": len(filas),
        "truncado": (datos["total_filas_en_bigquery"] or 0) > len(filas),
        "vista_previa": filas[:FILAS_VISTA_PREVIA],
    }
