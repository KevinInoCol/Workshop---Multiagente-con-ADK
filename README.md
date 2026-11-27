# Workshop · Agente Text to SQL multiagente con Google ADK

Agente conversacional que responde preguntas de negocio en lenguaje natural consultando **BigQuery**
(dataset público **CitiBike de Nueva York**, `bigquery-public-data.new_york_citibike`) y, cuando
conviene, devuelve una gráfica. Está construido con **Google ADK (Python)** y una arquitectura
**multiagente**:

```
orquestador (root_agent)
├── agente_sql        → tools: obtener_esquema, ejecutar_sql
└── agente_graficas   → tool:  generar_grafica
```

- **orquestador:** entiende la pregunta y delega; no escribe SQL ni dibuja.
- **agente_sql:** genera la consulta GoogleSQL con el esquema de `citibike_trips` / `citibike_stations`
  y la ejecuta en modo solo lectura (`dry_run` + tope de bytes y de filas).
- **agente_graficas:** dibuja la gráfica (barras, líneas, torta, dispersión, histograma) con el último
  resultado y la guarda como artifact de ADK.
- **Historial efímero:** sesiones en memoria (`InMemorySessionService`), sin Postgres por ahora.
- **Frontend React:** pendiente (consumirá `/api/chat`).

## Estructura

```
adk_apps/
└── text2sql_bigquery/
    ├── __init__.py                 # from . import agent (lo exige ADK)
    ├── agent.py                    # orquestador + subagentes + App
    ├── main_frontend_react.py      # servidor FastAPI: /api/health, /api/chat
    ├── model_config/               # model.yaml (modelo, temperature, thinking_level) + autenticación Gemini
    ├── prompt/                     # orquestador.yaml, agente_sql.yaml, agente_graficas.yaml
    ├── tools/                      # obtener_esquema, ejecutar_sql, generar_grafica, bigquery_cliente
    ├── requirements.txt
    └── .env.example                # copiar a .env (el .env real no se sube)
.claude/skills/                     # skills del proyecto (convenciones de estructura, prompts, GCP...)
```

## Cómo correrlo

```bash
# 1) Entorno
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -r adk_apps/text2sql_bigquery/requirements.txt

# 2) Credenciales de Google Cloud: ADC con la cuenta que tiene acceso al proyecto (sin API Key ni llaves JSON)
gcloud auth application-default login
gcloud auth application-default set-quota-project <TU_PROYECTO>

# 3) Configuración
cp adk_apps/text2sql_bigquery/.env.example adk_apps/text2sql_bigquery/.env
#    edita GOOGLE_CLOUD_PROJECT (y BQ_DATASET si usas otro dataset)

# 4) Servidor (desde adk_apps/, un servidor por proceso)
cd adk_apps
../.venv/bin/python -m text2sql_bigquery.main_frontend_react     # http://localhost:8001
```

También se puede probar con la interfaz de ADK: `adk web adk_apps` (desde la raíz).

### API

- `GET /api/health` → estado, modelo, temperatura, `thinking_level` por agente y dataset.
- `POST /api/chat` con `{"mensaje": "...", "thread_id": "opcional"}` → `respuesta`, `thread_id`,
  `sql`, `tabla`, `graficas` (PNG en base64) y `tokens`.

## Prompts utilizados

Mensajes con los que se fue construyendo el agente, en orden cronológico y tal como se escribieron.

### 1. Prompt de construcción

> Vamos a construir un agente Text to SQL con el framework ADK de Google. Entonces puedes apoyarte de las skills del proyecto. La arquitectura va a ser multiagente, puntualmente va a tener 2 subagentes. El primer subagente va a generar la SQL y golpear la BD y el segundo subagente va a generar graficas. En este caso posiblemente hablaríamos de 2 tools, la primera que seguramente será la API de conexión a BigQuery y la segunda tool sería la que realiza las gráficas correspondientes. Este agente va a estar escrito en ADK Python, y posteriormente debemos generar un frontend en React para pode probar el agente. En la arquitectura del multiagente va a ver un orquestador. El histórico de conversación será efimero por lo tanto no merece la pena pensar en un postgres de momento, por lo menos hasta yo realizar las primeras pruebas.

### 2. Instalación de la MCP de documentación de ADK

> Este es el comando para instalar la MCP, pero cheka bien yo lo había instalado aunque puede ser que en la corrida de la construccion lo haya instalado por proyecto y no global: "claude mcp add adk-docs --transport stdio -- uvx --from mcpdoc --with "mcp<2" mcpdoc --urls AgentDevelopmentKit:https://adk.dev/llms.txt --transport stdio"

### 3. Respuestas sobre dataset y autenticación

Preguntas de configuración que se respondieron eligiendo estas opciones:

> Dataset público de prueba

> Vertex AI con ADC (Recomendado)

### 4. Login de Google Cloud

> Ya me loguié

### 5. Dataset CitiBike y reescritura de prompts

> El dataset que voy a usar es el famoso CitiBike, que tiene aproximadamente 58 o 59 millones de datos. Entonces si vas a realizar pruebas, puedes hacer con él directamente. Aprovecha para modificar los prompts de mi orquestados y de mis subagentes. No olvides especificar en el prompt del SQL Agent la estructura de los campos y valores de la tabla citibike trips.

### 6. Documentar los prompts en el README y subir `adk_apps`

> Lanza un subagente que vaya colocando los prompt que te fui dando en el README del github. Aprovechando sube el adk_apps también .
