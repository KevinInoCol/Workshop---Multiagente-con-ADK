# Troubleshooting — Cloud Run + Artifact Registry

## Autenticación y permisos

**`You do not currently have an active account selected`**
No hay credenciales. El usuario corre `gcloud init` (elige cuenta, proyecto y región) o
`gcloud auth login`. Son interactivos y abren el navegador: pide permiso antes de lanzarlos tú.

**`PERMISSION_DENIED: Permission 'run.services.create' denied`**
La cuenta no tiene rol en el proyecto. Mínimos para este pipeline:
`roles/run.admin`, `roles/artifactregistry.writer`, `roles/iam.serviceAccountUser`
(y `roles/cloudbuild.builds.editor` solo en modo cloudbuild). Comprobar:
```bash
gcloud projects get-iam-policy <proyecto> --flatten='bindings[].members' \
  --filter='bindings.members:<correo>' --format='value(bindings.role)'
```

**`Permission 'iam.serviceaccounts.actAs' denied`**
Falta `roles/iam.serviceAccountUser` sobre la service account del servicio (la por defecto es
`<numero-proyecto>-compute@developer.gserviceaccount.com`).

**El despliegue va al proyecto equivocado**
Siempre pasa `--project` explícito. La configuración activa de `gcloud` no es fuente de verdad;
por eso el manifiesto lleva el proyecto escrito.

## Build y push de la imagen

**`Cannot connect to the Docker daemon`**
Docker Desktop cerrado. Pide al usuario que lo abra y espere a que el icono deje de animarse.
Alternativa si no puede: `build: cloudbuild` en el manifiesto.

**`denied: Permission "artifactregistry.repositories.uploadArtifacts" denied`**
Falta autenticar Docker contra el registro o falta el rol writer:
```bash
gcloud auth configure-docker <region>-docker.pkg.dev
# o, explícito por cuenta:
gcloud auth print-access-token --account <correo> \
  | docker login -u oauth2accesstoken --password-stdin https://<region>-docker.pkg.dev
```

**Push denegado aunque `docker login` fue correcto**
Si `~/.docker/config.json` tiene `credHelpers` con `"<region>-docker.pkg.dev": "gcloud"`, ese
helper **gana sobre el `docker login`** y pide el token de la **cuenta activa** de gcloud, no de
la que elegiste. Sintoma tipico: el repo se crea bien (gcloud usa `--account`) pero el push del
mismo script falla con `uploadArtifacts denied`. Solucion, antes del push:
```bash
export CLOUDSDK_CORE_ACCOUNT=<correo-del-despliegue>
```
`deploy.sh` ya lo hace cuando le pasas `--account`.

**`name unknown: Repository "<repo>" not found`**
El repo de Artifact Registry no existe en esa región. `deploy.sh` lo crea; si lo haces a mano:
```bash
gcloud artifacts repositories create <repo> --repository-format docker \
  --location <region> --project <proyecto>
```
Ojo: el repositorio y el servicio deben estar en la **misma región** del URI de la imagen.

**El contenedor arranca en local pero muere en Cloud Run con `exec format error`**
Imagen construida para arm64 en un Mac Apple Silicon. Reconstruye con
`docker buildx build --platform linux/amd64 ...` (el script ya lo hace).

**El build tarda muchísimo o se queda sin memoria en Cloud Build**
Sube la máquina: `cloudbuild_machine: E2_HIGHCPU_8` en el manifiesto.

## Arranque del servicio

**`The user-provided container failed to start and listen on the port defined by the PORT environment variable`**
El fallo más común. Revisa, en este orden:
1. El proceso escucha en `0.0.0.0`, no en `127.0.0.1`.
2. Usa `${PORT}`, y el `port` del manifiesto coincide con `containerPort` y con el `EXPOSE`.
3. El `CMD` está en forma shell (`CMD uvicorn ... --port ${PORT}`); en forma exec JSON
   `${PORT}` **no** se expande y llega literal.
4. La app no crashea al importar (una `KeyError` de una env var que falta se ve igual desde fuera).
Logs reales:
```bash
gcloud run services logs read <servicio> --region <region> --project <proyecto> --limit 50
```

**Se despliega bien pero devuelve 403 al abrir la URL**
Falta la política de acceso público:
```bash
gcloud run services set-iam-policy <servicio> .gcr-build/gcr-service-policy.yaml \
  --region <region> --project <proyecto>
```
Si la organización tiene la política `constraints/iam.allowedPolicyMemberDomains`, `allUsers`
queda bloqueado por política de dominio: el servicio no puede ser público y hay que acceder con
token (`curl -H "Authorization: Bearer $(gcloud auth print-identity-token)" <url>`).

**503 intermitentes bajo carga**
`concurrency` demasiado alto para lo que hace la app, o `max_instances` corto. Sube
`max_instances`, baja `concurrency` o sube `cpu`/`memory`.

**Primer acceso lentísimo**
Arranque en frío. `min_instances: 1` lo elimina (y factura la instancia siempre encendida).

## Streamlit específico

**La app carga pero se queda en "Please wait..." o se reconecta sin parar**
Websocket rebotando entre instancias: `session_affinity: true` y/o `max_instances: 1`.

**El file uploader falla con 403 / AxiosError detrás de Cloud Run**
Protección XSRF de Streamlit con el proxy delante. Añade al `CMD`:
`--server.enableXsrfProtection=false --server.enableCORS=false`.
Es un compromiso de seguridad aceptable en demos públicas; en una app con datos reales, no.

**`MediaFileStorageError` o archivos que desaparecen**
El disco es efímero y por instancia. Lo que se suba debe procesarse en memoria o ir a Cloud Storage.

## Secretos

**`Revision is not ready... Secret projects/x/secrets/y was not found`**
El secreto no existe en ese proyecto o la service account del servicio no tiene
`roles/secretmanager.secretAccessor`:
```bash
gcloud secrets add-iam-policy-binding <secreto> \
  --member serviceAccount:<sa-del-servicio> --role roles/secretmanager.secretAccessor \
  --project <proyecto>
```

**Una key acabó dentro de la imagen**
Si `.env` se copió al contenedor, la clave está comprometida: rótala, añade `.env` al
`.dockerignore` y reconstruye. Borrar la imagen no basta si ya se subió.

## Limpieza y costos

```bash
gcloud run services list --project <proyecto>                       # qué hay desplegado
gcloud artifacts docker images list <region>-docker.pkg.dev/<proyecto>/<repo>
gcloud run services delete <servicio> --region <region> --project <proyecto>
```
Las imágenes viejas en Artifact Registry cuestan almacenamiento: conviene una política de
limpieza o borrar tags antiguos a mano de vez en cuando.
