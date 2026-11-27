---
name: adk-agent-structure
description: Convención de estructura para los agentes que construimos con Google ADK (Agent Development Kit, Python, ADK 2.x) — el equivalente ADK de langchain-agent-structure (LangChain) y azure-foundry-agent-structure (Foundry). Define el contenedor adk_apps/ con un paquete autocontenido por agente (snake_case, __init__.py + agent.py, imports relativos, servidores con python -m), la separación model_config/ + prompt/ + tools/ + guardrails/ + chat_history/ + observability/ + evaluation/ + message_buffer/ + rag/, Gemini con selector GEMINI_AUTH_MODE (API Key o Vertex AI) y model.yaml con temperature 1.0 + thinking_level (Gemini 3+), ModelArmorPlugin oficial con filtro de turnos bloqueados, DatabaseSessionService en un esquema propio de Postgres, Langfuse con GoogleADKInstrumentor, tools async con ToolContext y una variante del agente por canal (Chatwoot / web). Use when scaffolding a new ADK agent, porting an agent from LangChain to ADK, adding a tool/guardrail/memory/server to an ADK agent, deciding where new code belongs, reviewing an ADK project, or when the user mentions "estructura de nuestros agentes en ADK", "thinking_level", "thinking_budget", "temperatura de Gemini", "adk_apps", "agente con Google ADK", "adk web", or types /adk-agent-structure. Apply this layout by default for ADK agents unless the user says otherwise.
---

# Estructura de un agente con Google ADK

Layout probado el 2026-11-02 al portar **TramiBot** (trámites del Municipio de Girardota) de LangChain a ADK 2.13: Gemini 3.5 Flash, RAG en Qdrant, Model Armor, sesiones en Postgres (Supabase), Langfuse + LLM-as-a-Judge, webhook de Chatwoot con buffer de Redis y API para un Frontend React. Proyecto de referencia: `Modulo-8-Sesion-1-Google-ADK/adk_apps/adk_agenteia_tramibot_seguridad_model_armor/`.

Mismas ideas que `langchain-agent-structure` (nada hardcodeado, una responsabilidad por carpeta, una tool por archivo), adaptadas a cómo ADK descubre y ejecuta agentes. **Antes de escribir código de ADK aplica `adk-docs-first`**: la API cambia rápido y la doc oficial manda sobre esta skill.

## Layout

```
<Modulo-o-Taller>/                          ← carpeta del módulo/taller: el nombre es libre (guiones OK)
├── .gitignore                              ← .env, .venv, __pycache__ (y credenciales/ por si acaso)
├── .claude/skills/                         ← symlinks a las skills globales (skill-mirror)
├── <Proyecto-de-referencia>/               ← p. ej. la versión LangChain, para comparar
├── Frontend_React/                         ← opcional: lo sirve main_frontend_react.py (dist/)
└── adk_apps/                               ← contenedor: cada subcarpeta = un agente
    ├── <agente_en_snake_case>/             ← paquete Python AUTOCONTENIDO (se despliega solo)
    │   ├── __init__.py                     ← `from . import agent`  (lo exige ADK)
    │   ├── agent.py                        ← `app = App(name="<agente_en_snake_case>", ...)` + root_agent
    │   ├── agente_sec_langfuse.py          ← núcleo: LlmAgent + App + Runner + chat_con_agente() + consola
    │   ├── main_chatwoot_ia_off.py         ← servidor FastAPI del webhook (puerto 8000)
    │   ├── main_frontend_react.py          ← servidor FastAPI para la web: /api/chat, /api/historial (8001)
    │   ├── model_config/                   ← model.yaml (modelo, temperature, thinking_level) + configurar_autenticacion_gemini()
    │   ├── prompt/system_prompt.yaml       ← formato de agent-prompt-yaml-format
    │   ├── tools/                          ← una tool por archivo (funciones async, devuelven dict)
    │   ├── guardrails/                     ← ModelArmorPlugin + quitar_turnos_bloqueados
    │   ├── chat_history/                   ← DatabaseSessionService (Postgres, esquema propio)
    │   ├── observability/                  ← Langfuse() + GoogleADKInstrumentor
    │   ├── evaluation/                     ← LLM-as-a-Judge con google-genai → scores en Langfuse
    │   ├── message_buffer/                 ← debounce con Redis (skill agent-debounce)
    │   ├── rag/pipeline/ + rag/documents/  ← ingesta a Qdrant (script independiente)
    │   ├── README.md
    │   ├── requirements.txt
    │   └── .env / .env.example
    ├── agente_basico/
    └── otro_agente/
```

`adk web adk_apps` (desde la carpeta del módulo) lista cada subcarpeta como un agente. Sin `adk_apps/`, `adk web .` también funciona si la raíz tiene `agent.py` (modo un solo agente), pero entonces la carpeta del proyecto debe ser snake_case.

## Reglas que ADK impone (verificadas)

1. **La carpeta del agente debe ser un identificador de Python**: minúsculas y guiones bajos. Con guiones ADK falla con `Invalid agent name ... must be valid Python identifiers`, y `python -m` tampoco funciona.
2. **`App.name` debe ser igual al nombre de la carpeta** del agente, y la variable debe llamarse `app` (o `root_agent`) en `agent.py`.
3. **Imports relativos dentro del paquete** (`from .tools import ...`, `from ..model_config import ...`). `adk web` carga todos los agentes en un solo proceso: con imports absolutos, el `tools/` del primer agente tapa el del segundo. Nada de `sys.path.insert`.
4. **Los servidores se lanzan como módulos desde `adk_apps/`**: `python -m <agente>.main_frontend_react`. Por eso los archivos de entrada no llevan guiones (`main_chatwoot_ia_off.py`, no `main_chatwoot-ia_off.py`).
5. **Un servidor por proceso.** El pool async de Postgres (asyncpg), el cliente de Model Armor (gRPC aio) y los clientes async de las tools quedan ligados al event loop del proceso. Dos servidores en el mismo proceso, o `asyncio.run()` repetido, provocan `attached to a different loop`.

## Regla para decidir dónde va el código

| Si cambio X, ¿qué toco? | Vive en |
|---|---|
| Modelo, temperatura, `thinking_level`, modelo del juez | `model_config/model.yaml` (override `GEMINI_MODEL`, `GEMINI_THINKING_LEVEL`, `JUDGE_MODEL`) |
| API Key vs Vertex AI | `.env` → `GEMINI_AUTH_MODE` (nunca en código) |
| Persona, reglas, alcance | `prompt/system_prompt.yaml` o Prompt Management de Langfuse (`PROMPT_SOURCE`) |
| Nueva integración o acción | `tools/<Nombre>.py` + lista de tools en `crear_agente()` + mención en el prompt |
| Plantilla de Model Armor, mensajes de bloqueo | `guardrails/model_armor_guardrail.py` + `.env` |
| Dónde se guardan las sesiones | `chat_history/session_store.py` |
| Cómo se ensamblan agente, App, plugins y Runner | `agente_sec_langfuse.py` |
| Canal nuevo (Telegram, WhatsApp directo…) | nuevo `main_<canal>.py` que llama a `chat_con_agente(canal=...)` |

## Piezas y cómo se hacen

**Modelo Gemini y autenticación.** `GEMINI_AUTH_MODE=api_key|vertex` en el `.env`. `configurar_autenticacion_gemini()` se llama **antes** de crear cualquier agente y fija `GOOGLE_GENAI_USE_ENTERPRISE` y `GOOGLE_GENAI_USE_VERTEXAI` (nombre anterior), además de validar `GOOGLE_API_KEY` o `GOOGLE_CLOUD_PROJECT` + `GOOGLE_CLOUD_LOCATION`. Para los Gemini nuevos usa `GOOGLE_CLOUD_LOCATION=global`. Las credenciales de Google Cloud (Vertex AI, Model Armor) son **solo ADC, nunca una llave JSON de cuenta de servicio** (se puede filtrar y no caduca): en local `gcloud auth application-default login` + `gcloud auth application-default set-quota-project <PROYECTO>`; en Cloud Run la cuenta de servicio del servicio (`--service-account`) con sus roles (`roles/aiplatform.user`, `roles/modelarmor.user`). En modo `vertex`, `configurar_autenticacion_gemini()` llama a `verificar_adc()` (`google.auth.default()`) para fallar con un mensaje claro. `crear_plugin_model_armor()` también llama a `verificar_adc()`: el plugin es fail-closed y sin ADC bloquearía todos los turnos. En ADK el modelo por defecto es **Gemini**, aunque `default-llm-model` diga GPT-4.1.

**Parámetros de generación (Gemini 3+).** Viven en `model_config/model.yaml`, nunca en el código del agente:

```yaml
llm:
  provider: gemini
  model: gemini-3.5-flash   # override: GEMINI_MODEL
  temperature: 1.0          # Gemini 3+: Google recomienda 1.0; valores menores pueden causar bucles o peor razonamiento
  # Nivel de razonamiento (reemplaza a thinking_budget): minimal | low | medium | high (por defecto del modelo: high)
  thinking_level: low       # override: GEMINI_THINKING_LEVEL
```

- `load_model_config()` aplica los overrides del `.env` y **valida** `thinking_level` contra `NIVELES_THINKING = ("minimal", "low", "medium", "high")`: un valor inválido hace fallar el arranque con un mensaje claro.
- En el agente se pasa por `generate_content_config` (ADK 2.13 lo acepta ahí; si además hay un `planner` con `thinking_config`, gana el del planner, así que usa solo uno):

```python
def _thinking_config() -> types.ThinkingConfig | None:
    """ThinkingConfig de Gemini 3+ a partir de model.yaml (None = valor por defecto del modelo)."""
    nivel = _model_cfg["llm"].get("thinking_level")
    return types.ThinkingConfig(thinking_level=nivel.upper()) if nivel else None

LlmAgent(
    ...,
    generate_content_config=types.GenerateContentConfig(
        temperature=_model_cfg["llm"]["temperature"],
        thinking_config=_thinking_config(),
    ),
)
```

- **Qué nivel elegir.** `low` por defecto en agentes conversacionales y de RAG (WhatsApp/Chatwoot, donde la latencia importa y el trabajo pesado lo hace la tool de búsqueda). Sube a `medium` (con `GEMINI_THINKING_LEVEL`, sin tocar código) si el juez de Langfuse baja la nota o el agente se salta el RAG, calcula mal plazos/días hábiles o falla con requisitos condicionales. `minimal` solo en agentes sin tools: con tools es donde más se nota el recorte. Sin `thinking_level`, Gemini 3 piensa en `high` (más latencia y tokens).
- **El juez** (`judge:` en el mismo YAML) se deja en `temperature: 0` a propósito, para que puntúe igual el mismo turno.
- **Varios agentes en `adk web`.** Todos se cargan en un proceso y `load_dotenv` no sobrescribe: el `.env` del primer agente cargado fija `GEMINI_MODEL`, `GEMINI_THINKING_LEVEL`, etc. para todos. Si un agente necesita un valor propio, ponlo en su `model.yaml` (no en el `.env`) o usa una variable con prefijo del agente (como `AGENTE_BASICO_DB_SCHEMA`).

**Instrucciones.** `instruction=` recibe una **función** (InstructionProvider) que devuelve el prompt + la fecha/hora del turno. Al ser una función, ADK no aplica el templating `{variable}`, así que el prompt puede tener llaves sin romperse.

**Tools.** Funciones Python con docstring (la descripción que ve el modelo) y tipos. Son **async** si hacen red (`AsyncOpenAI`, `AsyncQdrantClient`, o `asyncio.to_thread(requests...)`), porque ADK ejecuta las síncronas dentro del event loop. Devuelven un `dict` con `status` (`success`, `sin_resultados`, `error`) y nunca lanzan. Los datos por turno (IDs de Chatwoot) **no** van en closures: el servidor los pasa con `runner.run_async(state_delta={...})` y la tool los lee con un parámetro `tool_context: ToolContext`, que ADK inyecta y oculta al modelo.

**Una variante del agente por canal.** `crear_agente(con_handoff: bool)` y `crear_app(nombre, con_handoff)`. Chatwoot usa la variante con `transferir_a_humano`; web, consola, `/chat` y `adk web` usan la variante sin ella, con una nota en la instrucción para que el modelo no la llame. Si no, aparece `Tool 'transferir_a_humano' not found`.

**Model Armor.** `ModelArmorPlugin(ModelArmorConfig(prompt_template_name=..., response_template_name=..., input_blocked_message=..., output_blocked_message=..., block_on_screening_failure=True))` en `App(plugins=[...])`. Las plantillas van con ruta completa (`projects/.../locations/.../templates/...`). Hay **un** mensaje para la entrada y **otro** para la salida. Un bloqueo se detecta con `event.custom_metadata['model_armor_blocked']`. Requiere `google-adk[gcp]`.
- **Obligatorio:** agrega `before_model_callback=quitar_turnos_bloqueados` al `LlmAgent`. El Runner guarda el mensaje del usuario antes de que el plugin lo revise, y el plugin solo revisa el último mensaje. Sin el filtro, un prompt injection ya bloqueado viaja a Gemini en el historial del turno siguiente.

**Sesiones (memoria del hilo).** `DatabaseSessionService(db_engine=create_async_engine("postgresql+asyncpg://...", connect_args={"server_settings": {"search_path": DB_SCHEMA}}))`. El esquema propio (`<agente>_adk`, snake_case) se crea con `CREATE SCHEMA IF NOT EXISTS` y ADK crea dentro sus tablas (`sessions`, `events`, `app_states`, `user_states`). Usa `URL.create()` para escapar la contraseña. Con Supabase, el **Session pooler (5432)**: el de transacciones (6543) no admite las sentencias preparadas de asyncpg. Usa `Runner(app=..., session_service=..., auto_create_session=True)`. Requiere `google-adk[db]` + `asyncpg`. Ver `postgres-tenant-schema-naming`.

**Observabilidad.** `Langfuse()` + `GoogleADKInstrumentor().instrument()` (paquete `openinference-instrumentation-google-adk`) en `observability/`. `chat_con_agente` es `async`, va decorada con `@observe()` y envuelve `runner.run_async` en `propagate_attributes(trace_name, session_id, user_id, tags, metadata)`. Usa `run_async`, no `run`: con el `run` síncrono los atributos no llegan a los spans. `langfuse>=4,<5` si usas `set_current_trace_io`.

**Juez.** `google.genai.Client().aio.models.generate_content(..., config=GenerateContentConfig(response_mime_type="application/json"))`. Respeta el mismo `GEMINI_AUTH_MODE`. No se evalúan los turnos bloqueados en la entrada.

**Historial para la web.** Se lee con `session_service.get_session(...)`: los eventos con `author == "user"` y texto, y los `is_final_response()` con texto. Se omiten las llamadas y respuestas de tools.

## Probar barato antes de desplegar

1. Que ADK cargue el agente: `AgentLoader("adk_apps").list_agents()` / `load_agent("<agente>")`, o directamente `adk web adk_apps`.
2. `python -m <agente>.agente_sec_langfuse` (consola).
3. `TestClient` de FastAPI contra cada servidor, **un servidor por proceso**. Prueba: pregunta normal (¿llama al RAG?), seguimiento (memoria), prompt injection (`bloqueado: true`), historial y etiqueta `ia-off`.
4. Simula Chatwoot en las pruebas (reemplaza `send_chatwoot_message` y `_agregar_label`) para no escribir en el CRM real.

`adk web` usa su propio SessionService en memoria y llama al agente directamente: ahí no corre `chat_con_agente`, así que el juez no evalúa. Langfuse sí recibe las trazas.

## Despliegue

Lo que corre en producción son los servidores FastAPI, no `adk web`. Se despliega la carpeta del agente (por ejemplo en Cloud Run con la skill `gcp-cloud-run-deploy`) con un comando como `uvicorn <agente>.main_chatwoot_ia_off:app`, ejecutado desde `adk_apps/`. Los secretos entran como variables de entorno o desde Secret Manager. No hay credenciales en archivo: en Cloud Run se usa la cuenta de servicio del servicio con sus roles. `adk deploy` / Agent Runtime publica **solo** el agente, no el webhook ni la API web.

## Anti-patrones vistos

- Carpeta del agente con guiones o con un nombre distinto de `App.name`.
- `agent.py` suelto en `adk_apps/<x>/` que importa el código real desde otra carpeta con `sys.path`. El agente debe ser autocontenido.
- Imports absolutos (`from tools...`) dentro del paquete del agente.
- Llamar a `agente.query()` / `.send()` o a `google.generativeai` directamente en vez de usar `Runner.run_async()`. Las tools nunca se ejecutan y el modelo configurado se ignora.
- Tools síncronas con `requests` o clientes HTTP bloqueantes dentro del loop.
- Llaves JSON de cuentas de servicio, aunque estén en el `.gitignore`: usa ADC.
- `temperature` < 1.0 con Gemini 3+ (sobre todo 0): Google advierte de bucles y razonamiento degradado. Excepción deliberada: el juez.
- `thinking_budget` con Gemini 3+: usa `thinking_level`. Y no pongas `thinking_config` a la vez en `generate_content_config` y en un `planner`.
- `thinking_level`, temperatura o modelo escritos a mano en `LlmAgent(...)` en vez de leerse de `model_config/model.yaml`.
- Instrucción como string con llaves `{...}` sin querer usar templating de estado.
- Plugin de Model Armor sin el filtro de turnos bloqueados.
- Tablas de sesiones de ADK en `public` de un Postgres compartido.
- En Qdrant, la clave del texto del payload: `rag/pipeline` escribe `text`, y una colección cargada con LangChain usa `page_content`. La tool debe aceptar las dos o la búsqueda devuelve vacío sin dar error.

## Relación con otras skills

`adk-docs-first` (cómo se escribe el código de ADK) · `agent-prompt-yaml-format` (prompt) · `python-module-structure` (cabeceras de cada `.py`) · `env-secrets-use-dont-read` (secretos) · `debounce` (buffer) · `rag-tenant-collection-naming` / `postgres-tenant-schema-naming` (nombres) · `gcp-cloud-run-deploy` (despliegue) · `skill-mirror` (espejar las skills en `.claude/skills/` del proyecto).
