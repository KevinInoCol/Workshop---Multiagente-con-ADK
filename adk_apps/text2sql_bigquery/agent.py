"""
Agente Text to SQL multiagente sobre BigQuery (Google ADK).

Arquitectura:
    orquestador (root_agent)
    ├── agente_sql        → tools: obtener_esquema, ejecutar_sql
    └── agente_graficas   → tool:  generar_grafica

`adk web adk_apps` carga `app` desde este archivo. La carpeta, `App.name` y el
paquete se llaman igual (text2sql_bigquery), como exige ADK.
"""

from datetime import datetime
from zoneinfo import ZoneInfo

from google.adk.agents import LlmAgent
from google.adk.agents.readonly_context import ReadonlyContext
from google.adk.apps import App

from .model_config import (
    configurar_autenticacion_gemini,
    generate_content_config,
    load_model_config,
)
from .prompt import cargar_prompt
from .tools import ejecutar_sql, generar_grafica, obtener_esquema
from .tools.bigquery_cliente import BQ_DATASET

configurar_autenticacion_gemini()
_cfg = load_model_config()
_modelo = _cfg["llm"]["model"]

NOMBRE_APP = "text2sql_bigquery"
ZONA_HORARIA = ZoneInfo("America/Lima")


def _instruccion(nombre_prompt: str):
    """InstructionProvider: al ser función, ADK no aplica templating {variable}."""

    def proveedor(_ctx: ReadonlyContext) -> str:
        hoy = datetime.now(ZONA_HORARIA)
        contexto_temporal = (
            "\n\n<Contexto_Temporal>\n"
            f"Hoy es {hoy:%Y-%m-%d} ({ZONA_HORARIA.key}). Interpreta 'este año', "
            "'el año pasado', 'este mes' y similares a partir de esta fecha.\n"
            "</Contexto_Temporal>"
        )
        return cargar_prompt(nombre_prompt, dataset=BQ_DATASET) + contexto_temporal

    return proveedor


agente_sql = LlmAgent(
    name="agente_sql",
    model=_modelo,
    mode="single_turn",
    description=(
        "Traduce una pregunta de negocio a SQL de BigQuery, la ejecuta sobre el "
        "dataset configurado y devuelve el resumen del resultado y la consulta usada."
    ),
    instruction=_instruccion("agente_sql"),
    tools=[obtener_esquema, ejecutar_sql],
    generate_content_config=generate_content_config(_cfg, "agente_sql"),
)

agente_graficas = LlmAgent(
    name="agente_graficas",
    model=_modelo,
    mode="single_turn",
    description=(
        "Genera una gráfica (barras, líneas, torta, dispersión o histograma) a partir "
        "del último resultado consultado por agente_sql."
    ),
    instruction=_instruccion("agente_graficas"),
    tools=[generar_grafica],
    generate_content_config=generate_content_config(_cfg, "agente_graficas"),
)

root_agent = LlmAgent(
    name="orquestador",
    model=_modelo,
    description="Orquestador de analítica: delega datos en agente_sql y gráficas en agente_graficas.",
    instruction=_instruccion("orquestador"),
    sub_agents=[agente_sql, agente_graficas],
    generate_content_config=generate_content_config(_cfg, "orquestador"),
)

app = App(name=NOMBRE_APP, root_agent=root_agent)
