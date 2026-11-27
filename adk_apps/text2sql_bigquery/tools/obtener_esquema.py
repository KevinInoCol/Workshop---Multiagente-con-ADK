"""
Tool: lista las tablas del dataset con sus columnas y tipos (INFORMATION_SCHEMA).

El agente SQL la usa ANTES de escribir SQL para no inventar nombres.
"""

import asyncio
from typing import Optional

from google.cloud import bigquery

from .bigquery_cliente import BQ_DATASET, obtener_cliente


def _consultar_esquema(tablas: Optional[list[str]]) -> list[dict]:
    consulta = (
        "SELECT table_name, column_name, data_type "
        f"FROM `{BQ_DATASET}.INFORMATION_SCHEMA.COLUMNS` "
    )
    params = []
    if tablas:
        consulta += "WHERE table_name IN UNNEST(@tablas) "
        params.append(bigquery.ArrayQueryParameter("tablas", "STRING", tablas))
    consulta += "ORDER BY table_name, ordinal_position"
    job = obtener_cliente().query(
        consulta, job_config=bigquery.QueryJobConfig(query_parameters=params)
    )
    return [dict(fila) for fila in job.result()]


async def obtener_esquema(tablas: Optional[list[str]] = None) -> dict:
    """Devuelve las tablas del dataset con sus columnas y tipos de dato.

    Úsala siempre antes de escribir SQL. Sin argumentos lista todas las tablas;
    con `tablas` detalla solo las indicadas (nombres sin proyecto ni dataset).

    Args:
        tablas: Nombres de tablas a detallar, por ejemplo ["orders", "users"].
            Si se omite, se listan todas las tablas del dataset.

    Returns:
        dict con status ("success", "sin_resultados" o "error"), el dataset
        completo (`proyecto.dataset`) y, por tabla, la lista de columnas.
    """
    try:
        filas = await asyncio.to_thread(_consultar_esquema, tablas)
    except Exception as exc:  # las tools nunca lanzan: el modelo lee el error
        return {"status": "error", "mensaje": str(exc)[:500]}
    if not filas:
        return {"status": "sin_resultados", "dataset": BQ_DATASET, "tablas": {}}
    esquema: dict[str, list[str]] = {}
    for fila in filas:
        esquema.setdefault(fila["table_name"], []).append(
            f"{fila['column_name']} ({fila['data_type']})"
        )
    return {"status": "success", "dataset": BQ_DATASET, "tablas": esquema}
