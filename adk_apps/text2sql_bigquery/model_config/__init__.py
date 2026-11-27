"""
Configuración del modelo Gemini y de su autenticación (API Key o Vertex AI con ADC).

`configurar_autenticacion_gemini()` debe llamarse ANTES de crear cualquier agente.
Los parámetros de generación viven en model.yaml, nunca en el código del agente.
"""

import os
from pathlib import Path

import google.auth
import yaml
from dotenv import load_dotenv
from google.genai import types

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

GEMINI_AUTH_MODE = os.getenv("GEMINI_AUTH_MODE", "vertex").lower()
GOOGLE_CLOUD_PROJECT = os.getenv("GOOGLE_CLOUD_PROJECT")
GOOGLE_CLOUD_LOCATION = os.getenv("GOOGLE_CLOUD_LOCATION", "global")

RUTA_MODEL_YAML = Path(__file__).resolve().parent / "model.yaml"
NIVELES_THINKING = ("minimal", "low", "medium", "high")


def verificar_adc() -> None:
    """Falla con un mensaje claro si no hay Application Default Credentials."""
    try:
        google.auth.default()
    except google.auth.exceptions.DefaultCredentialsError as exc:
        raise RuntimeError(
            "No hay ADC. Ejecuta: gcloud auth application-default login && "
            "gcloud auth application-default set-quota-project <PROYECTO>"
        ) from exc


def configurar_autenticacion_gemini() -> None:
    """Fija las variables que google-genai lee y valida la configuración."""
    if GEMINI_AUTH_MODE == "vertex":
        if not GOOGLE_CLOUD_PROJECT:
            raise RuntimeError("Falta GOOGLE_CLOUD_PROJECT en el .env (modo vertex).")
        os.environ["GOOGLE_GENAI_USE_ENTERPRISE"] = "true"
        os.environ["GOOGLE_GENAI_USE_VERTEXAI"] = "true"
        os.environ["GOOGLE_CLOUD_PROJECT"] = GOOGLE_CLOUD_PROJECT
        os.environ["GOOGLE_CLOUD_LOCATION"] = GOOGLE_CLOUD_LOCATION
        verificar_adc()
    elif GEMINI_AUTH_MODE == "api_key":
        if not os.getenv("GOOGLE_API_KEY"):
            raise RuntimeError("Falta GOOGLE_API_KEY en el .env (modo api_key).")
        os.environ["GOOGLE_GENAI_USE_ENTERPRISE"] = "false"
        os.environ["GOOGLE_GENAI_USE_VERTEXAI"] = "false"
    else:
        raise RuntimeError(f"GEMINI_AUTH_MODE inválido: {GEMINI_AUTH_MODE!r} (vertex|api_key).")


def load_model_config() -> dict:
    """Lee model.yaml, aplica overrides del .env y valida thinking_level."""
    with open(RUTA_MODEL_YAML, encoding="utf-8") as f:
        cfg = yaml.safe_load(f)
    cfg["llm"]["model"] = os.getenv("GEMINI_MODEL", cfg["llm"]["model"])
    override = os.getenv("GEMINI_THINKING_LEVEL")
    for nombre, datos in cfg["agentes"].items():
        if override:
            datos["thinking_level"] = override
        if datos["thinking_level"] not in NIVELES_THINKING:
            raise ValueError(
                f"thinking_level inválido en {nombre!r}: {datos['thinking_level']!r} "
                f"(permitidos: {NIVELES_THINKING})"
            )
    return cfg


def generate_content_config(cfg: dict, agente: str) -> types.GenerateContentConfig:
    """GenerateContentConfig (temperature + thinking_level) de un agente."""
    nivel = cfg["agentes"][agente]["thinking_level"]
    return types.GenerateContentConfig(
        temperature=cfg["llm"]["temperature"],
        thinking_config=types.ThinkingConfig(thinking_level=nivel.upper()),
    )
