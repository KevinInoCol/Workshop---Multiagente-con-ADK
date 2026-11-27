---
name: react-agent-frontend
description: Frontend de chat en React + Vite (JavaScript) para probar un agente conversacional que expone una API REST (`POST /chat` con `mensaje` + `thread_id`, como el `agent/api.py` de langchain-basic-agent-structure o langchain-agent-structure). Es la versión React de streamlit-agent-frontend, con las mismas funciones: estado de la API, parámetros del modelo, ID de la conversación siempre visible y copiable, nueva conversación, tokens por respuesta, modal de historial con las conversaciones anteriores (Ver / Abrir) y abrir por ID. Vive en una carpeta `frontend-react/` junto a `agent/` y lo consume por HTTP, sin importar su código. Incluye plantillas probadas (assets/src) y el CORS que necesita la API. Use when the user asks for "un frontend en React", "chat en React para mi agente", "interfaz web en Vite para probar el agente", "UI de chat para desplegar en Vercel", or types /react-agent-frontend.
---

# Frontend en React (Vite) para un agente conversacional

Una interfaz de chat que **el navegador del usuario** ejecuta y que llama a la API del agente por HTTP. No importa `agent.py` ni sabe de prompts, modelos o LangChain: solo envía mensajes a `POST /chat`. Misma pantalla que `streamlit-agent-frontend`, pero como web estática que se puede publicar (Vercel, Netlify, S3).

```
Navegador (React) ──HTTP + CORS──▶ agent/api.py (FastAPI :8000) ──▶ LLM
```

> **Diferencia clave con Streamlit:** aquí la llamada sale **del navegador**, desde otro origen (`localhost:5173`, `mi-app.vercel.app`). El navegador la bloquea si la API no responde con headers **CORS**. Por eso el Paso 1 se hace en la API.

Skill pensada para compartir con alumnos: no contiene datos de ninguna cuenta. La URL va en `.env`, que no se sube a git.

## Layout

```
<sesión o proyecto>/
├── agent/                 el agente con su API (langchain-agent-structure)
├── frontend/              (si existe, el de Streamlit; no se toca)
└── frontend-react/
    ├── src/
    │   ├── api.js         única capa que habla con la API (URL, timeouts, errores, ID)
    │   ├── App.jsx        interfaz: barra lateral, chat y modal de historial
    │   ├── App.css        estilos (claro/oscuro, responsive)
    │   └── main.jsx       generado por Vite
    ├── .env.example       SÍ se sube
    ├── .env               tu URL real (NO se sube)
    └── package.json
```

La carpeta se llama **`frontend-react/`**, al lado de `agent/`. La plantilla probada está en `assets/src/`: **cópiala tal cual**. **No rediseñes la interfaz**: todos los alumnos deben obtener la misma pantalla. Solo cambia `NOMBRE_POR_DEFECTO` e `ICONO` al inicio de `App.jsx` si el usuario lo pide. Si ya existe `frontend-react/`, pregunta antes de sobrescribirla.

## Contrato con la API

| Método | Ruta | Uso en el frontend |
|---|---|---|
| `GET` | `/` | `{"status", "agente"}`: estado en la barra lateral y título del chat |
| `GET` | `/config` | parámetros del modelo (desplegable en la barra lateral) |
| `POST` | `/chat` | `{"mensaje", "thread_id"}` → `{"respuesta", "thread_id", "uso"}` |

**Opcionales (historial).** Si la API los tiene, aparecen el botón *📜 Historial de conversaciones* y *Abrir por ID*; si `GET /conversaciones` responde 404, esas piezas se ocultan solas y todo lo demás sigue igual:

| Método | Ruta | Respuesta |
|---|---|---|
| `GET` | `/conversaciones?limit=N` | `[{"thread_id", "titulo", "ultima_actividad" (ISO), "mensajes"}]`, la más reciente primero |
| `GET` | `/conversaciones/{thread_id}` | `[{"rol", "contenido"}]`; 404 si no existe |

`POST /chat` debe **aceptar el `thread_id` que envía el cliente** (cualquier string) y devolverlo; solo si llega vacío lo crea la API. Si la API usa otros nombres de ruta o campos, adapta solo `api.js`.

## Paso 1 — Habilitar CORS en la API (una sola vez)

En `agent/api.py`, justo después de `app = FastAPI(...)`:

```python
import os
from fastapi.middleware.cors import CORSMiddleware

# CORS_ORIGINS = lista separada por comas, p. ej. "http://localhost:5173,https://mi-app.vercel.app"
# Sin definir → "*" (aceptable en local; en producción pon los orígenes reales)
CORS_ORIGINS = [o.strip() for o in os.getenv("CORS_ORIGINS", "*").split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)
```

`POST /chat` con JSON dispara un *preflight* `OPTIONS`; el middleware lo contesta. Comprobar sin navegador:

```bash
curl -s -i -X OPTIONS http://localhost:8000/chat \
  -H "Origin: http://localhost:5173" -H "Access-Control-Request-Method: POST" \
  -H "Access-Control-Request-Headers: content-type" | grep -i access-control-allow
```

## Paso 2 — Crear el proyecto con Vite

Desde la raíz de la sesión (requiere Node 20 o superior):

```bash
FRONT=frontend-react
SKILL=~/.claude/skills/react-agent-frontend/assets      # o .claude/skills/react-agent-frontend/assets

npm create vite@latest "$FRONT" -- --template react --no-interactive
cd "$FRONT"
npm install

cp "$SKILL/src/api.js" "$SKILL/src/App.jsx" "$SKILL/src/App.css" src/
rm -f src/index.css && sed -i.bak '/index.css/d' src/main.jsx && rm -f src/main.jsx.bak
cp "$SKILL/env.example" .env.example && cp .env.example .env
grep -qxF '.env' .gitignore || echo '.env' >> .gitignore
```

Si `src/App.css` original de Vite choca, la copia lo reemplaza: es lo esperado.

## Paso 3 — Apuntar a la API y ejecutar

`.env`:

```bash
VITE_API_URL=http://localhost:8000      # SIN "/" final
```

Dos terminales:

```bash
cd agent && uv run uvicorn api:app --reload        # terminal 1
cd frontend-react && npm run dev                    # terminal 2 → http://localhost:5173
```

```bash
npm run build        # dist/ (archivos estáticos para publicar)
npm run preview      # sirve dist/ en http://localhost:4173
```

> Las variables `VITE_*` se **incrustan en el JavaScript al compilar**: si cambias `.env`, reinicia `npm run dev` o vuelve a hacer `build`. **Nunca** pongas secretos (API keys de OpenAI) en `VITE_*`: cualquiera los ve con "Ver código fuente". La API key vive solo en el `.env` del agente.

## Qué hacen las plantillas

| Archivo | Responsabilidad |
|---|---|
| `api.js` | Lee `VITE_API_URL`. `fetch` con timeout (8 s estado, 120 s chat) vía `AbortController`. Genera el `thread_id` (`nuevoThreadId`, mismo formato uuid4-hex que la API). `ErrorApi` lleva el `status` HTTP. `listarConversaciones` devuelve `null` si la API no tiene historial. Normaliza roles `human/ai` → `user/assistant`. Traduce red caída, timeout y `detail` de FastAPI a mensajes legibles |
| `App.jsx` | Barra lateral (estado de la API con *Reintentar*, parámetros, ➕ Nueva conversación, **ID copiable con su estado**, 📜 Historial, 🔎 Abrir por ID), chat (Enter envía, Shift+Enter salto de línea, "Pensando…", tokens/tools por respuesta, error y mensaje fallido devuelto al cuadro de texto) y `ModalHistorial` sobre `<dialog>` nativo |
| `App.css` | Variables CSS, tema claro/oscuro (`prefers-color-scheme`), responsive (barra lateral apilada en móvil) |

Comportamiento clave (idéntico a la versión Streamlit):
- **El frontend genera el `thread_id`** al abrir la pantalla y en cada *Nueva conversación*, así el ID se ve **antes** del primer mensaje. Se muestra en la barra lateral (con botón *Copiar*) y bajo el título. Debajo: 🆕 nueva o 💬 en curso con el número de mensajes.
- **📜 Historial de conversaciones** abre un modal con la lista (título, fecha, nº de mensajes, ID corto). **👁 Ver** muestra los mensajes tal como los guardó la API; **Abrir** retoma esa conversación y cierra el modal. Al abrirlo muestra ya la conversación actual, comparando *guardados vs. en pantalla* (si no coinciden avisa: pantalla y memoria del agente son cosas distintas).
- **Cada pestaña del navegador es una sesión distinta**, con su propio ID; las conversaciones no se mezclan.
- **Lo que se ve en pantalla y lo que recuerda el agente son dos cosas distintas**: si la API se reinicia con memoria en RAM, el chat sigue en pantalla pero el agente lo olvidó.

## Reglas

- **Nada de lógica del agente en el frontend**: ni prompts, ni API keys, ni imports de LangChain. Solo conoce `VITE_API_URL`.
- **Una sola capa de red (`api.js`)**: los componentes no conocen URLs ni `fetch`.
- **El ID de la conversación siempre visible y copiable**; no lo escondas en un tooltip ni lo muestres solo tras el primer mensaje.
- **Sin dependencias extra**: React y Vite bastan (el modal es `<dialog>`; el copiado, `navigator.clipboard`).
- **Timeout en todas las llamadas HTTP**; sin él, una API colgada congela la interfaz.
- Textos y comentarios en español.

## Flujo

1. Comprueba que exista el agente con su API (`agent/api.py`). Si no, créalo primero (skill `langchain-agent-structure` o `langchain-basic-agent-structure`).
2. Paso 1 (CORS) en `agent/api.py`.
3. Paso 2 (crear el proyecto) y Paso 3 (`.env` y correr).
4. Verifica **en un navegador real**, no solo con `npm run build`: el modal, el copiado y CORS no se ven en el build. Con Playwright (Chromium headless) y, si no hay API/clave disponible, una API falsa que implemente el contrato **y devuelva headers CORS**: comprueba que el ID aparece antes de escribir, que el primer `POST /chat` lleva ese mismo `thread_id`, que *Nueva conversación* cambia el ID, que *Ver* deja el modal abierto con los mensajes y que *Abrir* carga la conversación y lo cierra.
5. Para publicar: skill `/vercel-frontend-deploy` (Root Directory `frontend-react`, Framework Vite, Output `dist`, variable `VITE_API_URL` **antes** del build), y añade el dominio a `CORS_ORIGINS` de la API.

## Solución de problemas

| Síntoma | Causa | Arreglo |
|---|---|---|
| Consola: `blocked by CORS policy` / "No se pudo conectar con la API" con la API viva | La API no tiene CORS o no incluye tu origen | Paso 1 y reiniciar la API |
| `POST /chat` falla pero `GET /` funciona | Falta `allow_headers` (preflight de `Content-Type: application/json`) | `allow_headers=["*"]` |
| Sigue llamando a la URL vieja | `VITE_*` se incrusta al compilar | Reinicia `npm run dev` o rehaz el build |
| No veo *Historial* ni *Abrir por ID* | La API no tiene `GET /conversaciones` (404) | Es lo esperado con la API básica; añade esos endpoints si quieres historial |
| El agente olvida lo que se dijo | Se reinició la API (memoria en RAM) | Es lo esperado con `InMemorySaver`; *Nueva conversación* para empezar limpio |
| El botón *Copiar* no hace nada | Página en `http://` que no es localhost (portapapeles bloqueado) | Usa https o selecciona el ID a mano |
| Mixed content (`https` → `http`) | Frontend publicado en https llamando a una API `http` | En producción la API debe ser https |
| `502: API key …` al enviar | `OPENAI_API_KEY` inválida o vacía en el `.env` del agente | Corregirla en `agent/.env` y reiniciar la API |

## Skills relacionadas

- `streamlit-agent-frontend`: la misma pantalla en Streamlit (más simple para empezar).
- `react-ml-api-frontend`: otro tipo de frontend React (API de predicción con CSV); comparte el patrón de CORS.
- `vercel-frontend-deploy`: publicar el `dist/`.
- `langchain-agent-structure` / `langchain-basic-agent-structure`: el agente y su API.
