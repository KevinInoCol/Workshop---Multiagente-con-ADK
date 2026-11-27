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
        "tokens": tokens,
    }


if __name__ == "__main__":
    uvicorn.run(api, host="0.0.0.0", port=PUERTO_API)
