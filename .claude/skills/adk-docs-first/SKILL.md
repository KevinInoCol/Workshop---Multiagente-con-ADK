---
name: adk-docs-first
description: Obliga a consultar la documentación oficial de Google ADK (Agent Development Kit) a través de la MCP `adk-docs` (mcp__adk-docs__list_doc_sources + mcp__adk-docs__fetch_docs) ANTES de escribir, modificar, revisar o depurar cualquier código de ADK, para usar la sintaxis moderna y las buenas prácticas vigentes en vez de lo que se recuerda de memoria. Use whenever the task involves Google ADK — `google-adk`, `from google.adk`, `Agent`/`LlmAgent`, `SequentialAgent`/`ParallelAgent`/`LoopAgent`, workflows/graphs de ADK 2.0, `FunctionTool`, `McpToolset`, `LiteLlm`, `Runner`, `InMemorySessionService`, `session.state`, `ToolContext`, callbacks, plugins, `adk web`/`adk run`/`adk api_server`/`adk deploy`, Agent Runtime, A2A — o cuando el usuario diga "agente con ADK", "Google ADK", "Agent Development Kit", "hazlo en ADK". Apply automatically without asking.
---

# Google ADK → primero la documentación, después el código

ADK cambia rápido (hubo un salto mayor a **ADK 2.0**, con workflows/graphs, cambios de
imports y de API). Lo que "sabes" de ADK puede estar desactualizado. Este entorno tiene
la MCP **`adk-docs`** conectada a la documentación oficial (`https://adk.dev/llms.txt`).
Es la fuente de verdad para sintaxis, imports, nombres de clases y patrones.

## La regla

> Antes de escribir o cambiar código de ADK, lee en la MCP la página de la doc que cubre
> exactamente lo que vas a usar. Si la doc y tu memoria no coinciden, gana la doc.

No basta con haberla consultado "al inicio del proyecto": cada vez que toques una pieza
nueva (tools, MCP, sesiones, memoria, callbacks, modelo no-Gemini, deploy...), consulta
su página.

## Flujo obligatorio

1. **Carga las tools** si están diferidas:
   `ToolSearch("select:mcp__adk-docs__list_doc_sources,mcp__adk-docs__fetch_docs")`.
2. **Índice:** `mcp__adk-docs__list_doc_sources` → `mcp__adk-docs__fetch_docs` sobre el
   `llms.txt` que devuelva. No adivines URLs: elígelas del índice (las rutas cambian).
3. **Lee las páginas relevantes** para la tarea (ver mapa abajo). Si una página enlaza a
   otra más específica, síguela.
4. **Verifica la versión:**
   - Consulta *Release Notes* y *Welcome to ADK 2.0* para saber qué cambió.
   - Comprueba la versión instalada en el proyecto (`uv pip show google-adk` o
     `uv run python -c "import google.adk; print(google.adk.__version__)"`) y la última
     publicada (`uv pip index versions google-adk` / PyPI). Si el proyecto fija una
     versión, escribe código para **esa** versión y avisa si hay una más nueva relevante.
5. **Escribe el código** usando los imports, clases y firmas tal como aparecen en la doc.
6. **Valida en local** cuando sea posible: importar el módulo, `adk run` / `adk web`, o
   el test que corresponda. Si algo falla por API, vuelve a la doc, no improvises.
7. **Al reportar**, menciona brevemente qué páginas de la doc seguiste (con su URL) cuando
   la decisión no sea obvia o difiera de lo "clásico".

## Mapa rápido: qué página leer según la tarea

Las URLs vienen del `llms.txt`; confírmalas ahí si alguna da 404.

| Tarea | Página(s) |
|---|---|
| Arrancar proyecto, instalación, estructura `agent.py` / `__init__.py` | Get started → Python, Installation |
| Agente LLM simple (instrucciones, `output_key`, `generate_content_config`) | Agents → Simple agents (llm-agents), Agent Config |
| Multi-agente, sub-agentes, delegación, routing | Agent team (tutorial), Agent routing, Template agent workflows (Sequential/Parallel/Loop) |
| Workflows/graphs de ADK 2.0, human-in-the-loop | Workflows, Graph-based agent workflows, Human input, Welcome to ADK 2.0 |
| Modelo no-Gemini (GPT-4.1, Claude, Ollama, vLLM) | AI Models → LiteLLM / OpenAI / Claude / vLLM / Ollama |
| Function tools propias, `ToolContext`, confirmaciones | Custom Tools → Overview (function-tools), Action confirmations, Tool performance, Tool limitations |
| Consumir un servidor MCP / exponer agente como MCP | Model Context Protocol tools (+ Advanced, Agent as MCP server) |
| APIs REST externas (p. ej. Kommo) | OpenAPI tools, Authentication |
| Estado, sesiones, memoria a largo plazo | Conversational context, Session, State, Memory, Database Memory Service, Firestore session service |
| Contexto largo, caching, compresión | Agent context, Model context caching, Context compression |
| Callbacks / guardrails / plugins | Callbacks (types + patterns), Plugins, Safety and Security |
| Servir el agente (API para webhooks) | API Server, Runtime Config, Event Loop |
| Deploy | Deploying Your Agent → Cloud Run / GKE / Agent Runtime |
| Observabilidad | Observability (Logging/Traces), Langfuse observability for ADK |
| Evaluación | Why evaluate agents, Criteria, User Simulation |

## Qué NO hacer

- No escribir imports o clases de ADK "de memoria" sin haberlos visto en la doc en esta
  sesión (p. ej. rutas de `google.adk.tools...`, `google.adk.models.lite_llm`,
  `McpToolset` vs nombres antiguos, servicios de sesión).
- No copiar ejemplos de blogs, Medium o repos viejos cuando la doc oficial cubre el caso.
- No mezclar patrones de ADK 1.x y 2.x en el mismo proyecto sin decidirlo explícitamente.
- No buscar en la web genérica primero: la MCP va antes; WebSearch solo si la doc oficial
  no cubre el tema (y dilo).

## Si la MCP no está disponible

Si `mcp__adk-docs__*` no aparece o falla al conectar, **avísale al usuario** de que la MCP
de ADK no respondió (para que la reinicie) y, mientras tanto, usa `WebFetch` sobre
`https://adk.dev/llms.txt` y las páginas `https://adk.dev/<ruta>/index.md`. No sigas en
silencio con conocimiento de memoria.

## Relación con otras skills

Esta skill dice **cómo se escribe** el código de ADK. Se aplica junto con las de
convención del usuario: `langchain-agent-structure` (carpetas), `agent-prompt-yaml-format`
(prompt en YAML), `python-module-structure` (orden de cabeceras), `default-llm-model`
(modelo por defecto, vía LiteLLM en ADK), `env-secrets-use-dont-read` (secretos) y
`gcp-cloud-run-deploy` (deploy). Si una convención choca con lo que exige ADK (p. ej. la
estructura que espera `adk web`), manda ADK y se adapta la convención; dilo al usuario.
