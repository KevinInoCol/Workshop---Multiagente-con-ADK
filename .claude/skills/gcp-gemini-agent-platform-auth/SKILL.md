---
name: gcp-gemini-agent-platform-auth
description: Configura Gemini en agentes Python/ADK para usarse por Agent Platform (antes Vertex AI) con credenciales de Google Cloud (ADC / cuenta de servicio), SIN API Key — variables de entorno correctas (GOOGLE_GENAI_USE_ENTERPRISE con su alias GOOGLE_GENAI_USE_VERTEXAI, GOOGLE_CLOUD_PROJECT, GOOGLE_CLOUD_LOCATION), cuándo usar location global, función configurar_autenticacion_gemini() que valida todo antes de crear agentes, cliente google-genai explícito y prueba mínima end-to-end. Use when the user asks to "usar Gemini por Vertex", "Agent Platform", "sin API Key", "quitar GOOGLE_API_KEY", "GOOGLE_GENAI_USE_VERTEXAI", "GOOGLE_GENAI_USE_ENTERPRISE", "GOOGLE_CLOUD_LOCATION global", "modelo no disponible en la región", "GEMINI_AUTH_MODE", or types /gcp-gemini-agent-platform-auth.
---

# Gemini por Agent Platform (Vertex AI), sin API Key

El modelo se llama con **credenciales de Google Cloud** (ADC), no con una clave. Cuota, facturación e IAM salen del proyecto de GCP.

Relación: `gcp-agent-service-account` (la SA y los permisos que hacen falta) · `adk-agent-structure` (selector `GEMINI_AUTH_MODE`, `model_config/`) · `adk-docs-first` (la doc manda) · `env-secrets-use-dont-read`.

> **Nombre del producto.** Las páginas de ADK dicen "Gemini Enterprise Agent Platform" / "Agent Platform"; el README de `google-genai` dice "Gemini platform (formerly Gemini Enterprise Agent Platform and Vertex AI)". Vertex AI es el nombre anterior. Muchas URLs de Google siguen con `/vertex-ai/`. La API a habilitar sigue siendo `aiplatform.googleapis.com`.

## Variables de entorno

```bash
GOOGLE_GENAI_USE_ENTERPRISE=True       # nombre actual
GOOGLE_CLOUD_PROJECT=<TU_PROJECT_ID>
GOOGLE_CLOUD_LOCATION=global           # ver "location" abajo
# NO definir GOOGLE_API_KEY / GEMINI_API_KEY en este modo
```

- `GOOGLE_GENAI_USE_ENTERPRISE` **antes se llamaba** `GOOGLE_GENAI_USE_VERTEXAI`. La doc de ADK dice que son equivalentes ("do the same thing"); con una versión vieja de ADK/SDK solo existe la anterior. Con `google-adk>=2.8` usa la nueva. Ninguna página dice que la antigua se vaya a retirar. Si un proyecto ya tiene `GOOGLE_GENAI_USE_VERTEXAI=TRUE`, funciona; migrarla es opcional.
- Valor: `True` (ADK) / `TRUE` / `true` aparecen en la doc; úsalo como lo muestre el resto del proyecto.
- ⚠️ **No sé con certeza** qué credencial gana si coexisten `GOOGLE_API_KEY` y el modo Agent Platform: la doc no lo dice. Para no depender de eso, **quita las claves del entorno** (y del `.env`) en este modo.
- Las credenciales las resuelve ADC: ver `gcp-agent-service-account`. Rol necesario de la identidad: `roles/aiplatform.user` ("Agent Platform User") + API `aiplatform.googleapis.com` habilitada + **facturación activa** (sin ella: `403 BILLING_DISABLED`).

## `GOOGLE_CLOUD_LOCATION`

- La quickstart de Google y el SDK usan `global` como valor por defecto en los ejemplos. `adk-agent-structure` fija `global` para los Gemini nuevos (3+).
- Con un endpoint **regional** (`us-central1`…), los alias `*-latest` (p. ej. `gemini-flash-latest`) pueden no funcionar: la doc de ADK pide usar un **ID de versión concreto**. Si el modelo no aparece en tu región, prueba `global` o cambia a un ID versionado.
- No confundas esto con `--region` de Cloud Run: es otra cosa.
- ⚠️ La página oficial de ubicaciones de modelos devolvió 404 al documentar esta skill, así que "global es obligatorio" **no está confirmado**; es la recomendación práctica.

## Código: validar antes de crear agentes

Siguiendo `adk-agent-structure` (`model_config/`), `GEMINI_AUTH_MODE=api_key|vertex` en el `.env`; para esta skill el valor es `vertex`. Se llama **antes** de crear cualquier agente:

```python
# model_config/auth.py

"""Autenticación de Gemini por Agent Platform (Vertex AI) con ADC; sin API Key."""

import os

import google.auth

REQUERIDAS = ("GOOGLE_CLOUD_PROJECT", "GOOGLE_CLOUD_LOCATION")


def configurar_autenticacion_gemini() -> None:
    """Fija el modo Agent Platform y falla con un mensaje claro si falta algo."""
    faltan = [v for v in REQUERIDAS if not os.getenv(v)]
    if faltan:
        raise RuntimeError(f"Faltan variables de entorno: {', '.join(faltan)}")
    for clave in ("GOOGLE_API_KEY", "GEMINI_API_KEY"):
        if os.getenv(clave):
            raise RuntimeError(f"{clave} está definida: en modo Agent Platform no se usan API Keys")

    os.environ["GOOGLE_GENAI_USE_ENTERPRISE"] = "True"
    os.environ["GOOGLE_GENAI_USE_VERTEXAI"] = "True"  # alias anterior, por compatibilidad con versiones viejas

    try:
        google.auth.default()
    except google.auth.exceptions.DefaultCredentialsError as exc:
        raise RuntimeError(
            "Sin credenciales ADC. Local: `gcloud auth application-default login` "
            "(o con --impersonate-service-account). Cloud Run: adjunta una SA con --service-account."
        ) from exc
```

Esa función no imprime ni devuelve ningún valor secreto.

## Cliente `google-genai` explícito (juez, scripts, fuera de ADK)

```python
from google import genai

client = genai.Client()  # lee GOOGLE_GENAI_USE_ENTERPRISE / GOOGLE_CLOUD_PROJECT / GOOGLE_CLOUD_LOCATION
# o explícito:
client = genai.Client(enterprise=True, project="<TU_PROJECT_ID>", location="global")
```

## Prueba mínima end-to-end (centavos)

```python
from google import genai

client = genai.Client()
r = client.models.generate_content(model="<MODELO>", contents="Responde solo: OK")
print(r.text)
```

- Si falla con `BILLING_DISABLED`, `PERMISSION_DENIED` o `SERVICE_DISABLED`, el arreglo está en `gcp-agent-service-account` (tabla de errores).
- Si dice que el modelo no existe en esa ubicación: ver la sección de `location`.

## En ADK

`Agent(model="<id-de-gemini>")` usa el modo que digan las variables de entorno; no hay que pasar clave. Para `adk web`, `adk api_server` y los servidores FastAPI, las variables van en el `.env` del agente (`load_dotenv` no sobrescribe: con varios agentes en un proceso gana el primero cargado; ver `adk-agent-structure`).

### Despliegue en Cloud Run

Variables: `--set-env-vars="GOOGLE_CLOUD_PROJECT=...,GOOGLE_CLOUD_LOCATION=...,GOOGLE_GENAI_USE_ENTERPRISE=True"` y la SA adjunta con `--service-account`. **Omite** el secreto `GOOGLE_API_KEY` que aparece en los prerrequisitos del tutorial de ADK: es de la era API Key.

## Anti-patrones

- Dejar `GOOGLE_API_KEY` en el `.env` "por si acaso".
- Modelo `*-latest` con `GOOGLE_CLOUD_LOCATION` regional sin probarlo.
- Un `.json` de cuenta de servicio en `GOOGLE_APPLICATION_CREDENTIALS` (ver `gcp-agent-service-account`).
- Copiar el modo "express" (`GOOGLE_GENAI_API_KEY` + `ENTERPRISE`): sigue usando una clave.
- Fijar el modelo, la ubicación o el modo de autenticación en el código del agente en vez del `.env`/`model.yaml`.

## Fuentes (leídas al crear la skill)

- ADK: https://adk.dev/agents/models/google-gemini/index.md · https://adk.dev/get-started/google-cloud/index.md · https://adk.dev/deploy/cloud-run/index.md
- SDK: https://googleapis.github.io/python-genai/ · https://github.com/googleapis/python-genai
- Google: quickstart de Agent Platform y guía de ADC (https://docs.cloud.google.com/docs/authentication/application-default-credentials)
