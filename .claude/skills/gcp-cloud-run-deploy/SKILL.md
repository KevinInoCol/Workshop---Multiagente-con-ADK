---
name: gcp-cloud-run-deploy
description: Despliega cualquier aplicación contenerizable (Streamlit, FastAPI, Flask, o un monolito front+back) a Google Cloud Run, construyendo la imagen con docker buildx en local y subiéndola a Artifact Registry (o con Cloud Build si no hay permisos/Docker). Consolida cloudbuild.yaml + service.yaml + gcr-service-policy.yaml en un único deploy.yaml. Use when the user asks to "desplegar en Cloud Run", "subir la app a GCP", "publicar el Streamlit/FastAPI", "gcloud run services replace", "artifact registry", "cloudbuild.yaml", "dame una URL pública de mi app", or types /gcp-cloud-run-deploy.
---

# Despliegue a Google Cloud Run

Pipeline: **código en `application/` → imagen Docker → Artifact Registry → servicio de Cloud Run**.
Sin GitHub, sin CI. La imagen se construye en la máquina del usuario (`docker buildx`) y se
empuja al repositorio de Artifact Registry del proyecto; Cloud Run la despliega desde ahí.

## Principios

1. **Un solo manifiesto.** Todo (proyecto, región, repo, imagen, servicio, puerto, recursos,
   env, secretos) vive en `deploy.yaml` en la raíz del proyecto. Los archivos que consume
   `gcloud` se **generan** en `.gcr-build/`. Nunca se editan a mano ni se versionan.
2. **La cuenta y el proyecto SIEMPRE se preguntan al usuario.** Nunca asumas la configuración
   activa de `gcloud`: suele haber varias cuentas y proyectos y desplegar en el equivocado es caro.
3. **Build local por defecto** (`build: local`). Muchos usuarios no tienen permisos de Cloud Build.
   `build: cloudbuild` es la alternativa cuando no hay Docker o la máquina es lenta.
4. **Siempre `--platform linux/amd64`.** Cloud Run no ejecuta imágenes arm64; en un Mac Apple
   Silicon una imagen sin este flag despliega y muere al arrancar.

## Dónde están los scripts

La skill puede vivir **dentro del proyecto** (`.claude/skills/gcp-cloud-run-deploy/`, viaja con el
repo) o **global** (`~/.claude/skills/...`). Resuelve la ruta antes de invocar nada y prefiere
siempre la copia del proyecto:

```bash
for base in . .. ../.. "$HOME"; do
  [ -d "$base/.claude/skills/gcp-cloud-run-deploy" ] \
    && SKILL_DIR="$base/.claude/skills/gcp-cloud-run-deploy" && break
done
```

Busca en este orden: el proyecto, la carpeta que lo contiene (útil cuando varios proyectos
comparten la skill desde la raíz del espacio de trabajo) y, por último, la copia global.

## Workflow

### 1. Reconocer el tipo de aplicación

Mira el repo y clasifícalo antes de tocar nada. Los detalles de cada caso (puerto, entrypoint,
qué copiar) están en [references/tipos-de-app.md](references/tipos-de-app.md):

| Señal en el repo | Tipo | Plantilla |
|---|---|---|
| `streamlit` en requirements, `st.` en el código | Streamlit | `templates/Dockerfile.streamlit` |
| `fastapi`/`uvicorn`, `app = FastAPI()` | API | `templates/Dockerfile.fastapi` |
| `package.json` + backend Python en el mismo repo | Monolito | `templates/Dockerfile.monolito` |
| Ya hay un `Dockerfile*` que funciona | Cualquiera | respétalo, solo verifica puerto y `$PORT` |

### 2. Preparar la estructura

- El código desplegable va en **`application/`** en la raíz (si está en `src/`, `app/` u otro,
  propone renombrarlo y actualiza `Dockerfile` y `PYTHONPATH` en el mismo cambio).
- `requirements.txt` (o `pyproject.toml`) en la raíz, junto al Dockerfile.
- Copia `$SKILL_DIR/templates/dockerignore` a `.dockerignore` si no existe: evita meter `.git`, `.venv`
  y sobre todo `.env` dentro de la imagen.
- Añade `.gcr-build/` al `.gitignore`.

### 3. Crear o actualizar `deploy.yaml`

Copia `$SKILL_DIR/templates/deploy.yaml` a la raíz del proyecto y complétalo. Reglas:

- `port` **debe coincidir** con el puerto que escucha el contenedor. El contenedor debe leer
  `$PORT` (Cloud Run lo inyecta); las plantillas ya lo hacen en forma shell.
- `service`, `repository` e `image` son nombres en minúsculas con guiones.
- Secretos: **nunca** valores literales en `env:`. Van en `secrets:` apuntando a Secret Manager
  (`VAR: nombre-del-secreto:latest`) y el servicio necesita `roles/secretmanager.secretAccessor`.
- Streamlit con `max_instances > 1`: pon `session_affinity: true` (la sesión vive en websocket).

Si el proyecto ya traía `cloudbuild.yaml` / `service.yaml` / `gcr-service-policy.yaml` sueltos,
**consolídalos** en `deploy.yaml` y bórralos, avisando al usuario. Suelen estar desincronizados
entre sí (un proyecto en uno y otro proyecto en otro) y esa es justamente la fuente de bugs.

### 4. Preflight

```bash
bash "$SKILL_DIR/scripts/preflight.sh" deploy.yaml [cuenta]
```

Verifica gcloud, cuentas autenticadas, manifiesto, Dockerfile, daemon de Docker, acceso al
proyecto y APIs. **Si sale BLOQUEADO, detente y reporta** — no intentes desplegar igual.

Casos típicos y qué hacer:

- **No hay cuentas autenticadas** → pide al usuario que corra `gcloud init` (o `gcloud auth login`).
  Ofrécele ejecutarlo tú, avisando de que abre el navegador y es interactivo.
- **Daemon de Docker apagado** → pide explícitamente: *"abre Docker Desktop (o arranca el motor
  de Docker) y avísame"*. No cambies a `cloudbuild` por tu cuenta; ofrécelo como alternativa.

### 5. Confirmar cuenta y proyecto CON EL USUARIO

Obligatorio incluso si `preflight` muestra una sola cuenta. Presenta lo que devolvió
`gcloud auth list` y `gcloud projects list` y pregunta:

- ¿con qué **cuenta** despliega?
- ¿en qué **proyecto**? (ID, no el nombre)
- ¿el servicio queda **público** o privado?

Escribe las respuestas en `deploy.yaml` antes de continuar. Si el proyecto elegido no existe aún,
confirma antes de crearlo y recuerda que necesita cuenta de facturación vinculada.

### 6. Desplegar

```bash
bash "$SKILL_DIR/scripts/deploy.sh" --manifest deploy.yaml --account <correo>
```

El script hace, en orden: renderiza `.gcr-build/` → habilita APIs → crea el repo de Artifact
Registry si falta → construye y sube la imagen → `gcloud run services replace` → aplica la
política IAM si es público → imprime la URL.

Flags útiles: `--build-only` (solo imagen), `--skip-build` (redeploy de la misma imagen),
`--no-iam` (no tocar permisos).

El build local puede tardar varios minutos la primera vez; córrelo con timeout amplio
(600000 ms) y no lo mates por lentitud.

### 7. Verificar y reportar

```bash
curl -s -o /dev/null -w '%{http_code}\n' "$URL"
```

Un `200`/`302` es buen resultado; `403` en un servicio que debía ser público significa que faltó
la política IAM. Si el servicio no arranca, lee los logs antes de tocar nada:

```bash
gcloud run services logs read <servicio> --region <region> --project <proyecto> --limit 50
```

Reporta al usuario: URL, proyecto, región, imagen desplegada y si quedó público.

## Reglas duras

- **Nunca** elijas cuenta o proyecto de GCP sin confirmación explícita en la conversación actual.
- **Nunca** pongas claves/API keys en `deploy.yaml`, en `env:` ni en el Dockerfile. Van a Secret Manager.
- **Nunca** edites `.gcr-build/*` a mano; se regenera en cada despliegue.
- No borres servicios, repositorios ni imágenes sin pedirlo; `replace` ya actualiza en sitio.
- No hagas `git commit` ni `git push` como parte del despliegue.
- Si el build local falla, **no** cambies a Cloud Build para esquivar el error: reporta el fallo.

## Cuándo leer más contexto

- Errores de build, push, arranque, 403, websockets o permisos → [references/troubleshooting.md](references/troubleshooting.md).
- Dudas sobre puerto/entrypoint/estructura según el tipo de app → [references/tipos-de-app.md](references/tipos-de-app.md).
- Esquema completo del manifiesto → `templates/deploy.yaml` (cada clave está comentada).
