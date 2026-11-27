"""
Servidor FastAPI para el frontend React: expone el agente por HTTP.

Historial EFÍMERO: sesiones y artifacts en memoria (se pierden al reiniciar).
Cuando se quiera persistir, se cambia InMemorySessionService por
DatabaseSessionService sin tocar el resto.

Ejecutar (desde adk_apps/, un servidor por proceso):
    python -m text2sql_bigquery.main_frontend_react
"""

import base64
import os
import re
import uuid
from pathlib import Path

import uvicorn
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from google.adk.artifacts import InMemoryArtifactService
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types
from pydantic import BaseModel, Field

from .agent import NOMBRE_APP, app as adk_app
from .model_config import load_model_config
from .tools.bigquery_cliente import BQ_DATASET

load_dotenv(Path(__file__).resolve().parent / ".env")

PUERTO_API = int(os.getenv("PUERTO_API", "8001"))
CORS_ORIGENES = [o.strip() for o in os.getenv("CORS_ORIGENES", "http://localhost:5173").split(",")]

USER_ID = "usuario_web"
FILAS_TABLA_RESPUESTA = 50

session_service = InMemorySessionService()
artifact_service = InMemoryArtifactService()
runner = Runner(
    app=adk_app,
    session_service=session_service,
    artifact_service=artifact_service,
    auto_create_session=True,
)

api = FastAPI(title="Text to SQL · BigQuery", version="1.0.0")
api.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGENES,
    allow_methods=["*"],
    allow_headers=["*"],
)


PATRON_NUMERO = re.compile(r"(?<![\w.])\d{1,3}(?:,\d{3})+(?:\.\d+)?|(?<![\w.])\d+(?:\.\d+)?")


def _numeros_de_resultados(resultados: list[dict]) -> set[float]:
    """Todos los valores numéricos presentes en los resultados de BigQuery."""
    valores: set[float] = set()
    for resultado in resultados:
        for fila in resultado.get("filas", []):
            for celda in fila:
                if isinstance(celda, (int, float)) and not isinstance(celda, bool):
                    valores.add(round(float(celda), 2))
    return valores


def verificar_cifras(texto: str, resultados: list[dict]) -> list[str]:
    """Cifras del texto que NO aparecen en ningún resultado (posible dato inventado).

    Se ignoran números pequeños (< 100) y años, que suelen ser ordinales o fechas.
    Los totales que el modelo calcule por su cuenta también se marcan: es lo buscado.
    """
    reales = _numeros_de_resultados(resultados)
    sospechosas = []
    for crudo in PATRON_NUMERO.findall(texto):
        valor = float(crudo.replace(",", ""))
        if valor < 100 or (1900 <= valor <= 2100 and "," not in crudo and "." not in crudo):
            continue
        if not any(abs(valor - real) <= max(0.06, abs(real) * 0.0005) for real in reales):
            sospechosas.append(crudo)
    return list(dict.fromkeys(sospechosas))


class PeticionChat(BaseModel):
    mensaje: str = Field(min_length=1, max_length=4000)
    thread_id: str | None = None


@api.get("/api/health")
async def health() -> dict:
    cfg = load_model_config()
    return {
        "status": "ok",
        "modelo": cfg["llm"]["model"],
        "temperature": cfg["llm"]["temperature"],
        "thinking": {n: a["thinking_level"] for n, a in cfg["agentes"].items()},
        "dataset": BQ_DATASET,
    }


@api.post("/api/chat")
async def chat(peticion: PeticionChat) -> dict:
    thread_id = peticion.thread_id or uuid.uuid4().hex
    mensaje = types.Content(role="user", parts=[types.Part(text=peticion.mensaje)])

    respuesta_final = ""
    consultas: list[dict] = []
    archivos: list[str] = []
    tokens = {"entrada": 0, "salida": 0}

    try:
        async for evento in runner.run_async(
            user_id=USER_ID, session_id=thread_id, new_message=mensaje
        ):
            if evento.usage_metadata:
                tokens["entrada"] += evento.usage_metadata.prompt_token_count or 0
                tokens["salida"] += evento.usage_metadata.candidates_token_count or 0
            for respuesta in evento.get_function_responses():
                if respuesta.name == "ejecutar_sql" and (respuesta.response or {}).get("status") == "success":
                    consultas.append({"vista_previa": respuesta.response})
            if evento.actions and evento.actions.artifact_delta:
                archivos.extend(evento.actions.artifact_delta.keys())
            if evento.is_final_response() and evento.author == adk_app.root_agent.name:
                if evento.content and evento.content.parts:
                    respuesta_final = "".join(p.text or "" for p in evento.content.parts)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Error del agente: {str(exc)[:300]}") from exc

    # SQL y filas completas: se leen del estado de la sesión (los guarda ejecutar_sql)
    sesion = await session_service.get_session(
        app_name=NOMBRE_APP, user_id=USER_ID, session_id=thread_id
    )
    ultimo = (sesion.state.get("ultimo_resultado") if sesion else None) or {}

    cifras_no_verificadas = (
        verificar_cifras(respuesta_final, sesion.state.get("resultados", [])) if sesion and consultas else []
    )

    graficas = []
    for nombre in dict.fromkeys(archivos):
        parte = await artifact_service.load_artifact(
            app_name=NOMBRE_APP, user_id=USER_ID, session_id=thread_id, filename=nombre
        )
        if parte and parte.inline_data:
            graficas.append(
                {
                    "archivo": nombre,
                    "mime_type": parte.inline_data.mime_type,
                    "base64": base64.b64encode(parte.inline_data.data).decode(),
                }
            )

    return {
        "respuesta": respuesta_final or "No obtuve respuesta del agente.",
        "thread_id": thread_id,
        "graficas": graficas,
        "sql": ultimo.get("sql") if consultas else None,
        "tabla": (
            {
                "columnas": ultimo.get("columnas", []),
                "filas": ultimo.get("filas", [])[:FILAS_TABLA_RESPUESTA],
                "total_filas": len(ultimo.get("filas", [])),
            }
            if consultas
            else None
        ),
        "cifras_no_verificadas": cifras_no_verificadas,
        "tokens": tokens,
    }


if __name__ == "__main__":
    uvicorn.run(api, host="0.0.0.0", port=PUERTO_API)
