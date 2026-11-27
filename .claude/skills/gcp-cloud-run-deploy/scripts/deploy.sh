#!/usr/bin/env bash
# Despliega a Cloud Run a partir de un manifiesto deploy.yaml.
# Uso: deploy.sh [--manifest deploy.yaml] [--account correo] [--skip-build] [--build-only] [--no-iam]
set -euo pipefail

MANIFEST="deploy.yaml"; ACCOUNT=""; SKIP_BUILD=0; BUILD_ONLY=0; NO_IAM=0
while [ $# -gt 0 ]; do
  case "$1" in
    --manifest) MANIFEST="$2"; shift 2 ;;
    --account)  ACCOUNT="$2";  shift 2 ;;
    --skip-build) SKIP_BUILD=1; shift ;;
    --build-only) BUILD_ONLY=1; shift ;;
    --no-iam)     NO_IAM=1;     shift ;;
    *) echo "opcion desconocida: $1" >&2; exit 2 ;;
  esac
done

SKILL_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
OUTDIR=".gcr-build"
eval "$(python3 "$SKILL_DIR/scripts/render.py" --export "$MANIFEST")"

G=(gcloud --project "$GCR_PROJECT" --quiet)
[ -n "$ACCOUNT" ] && G+=(--account "$ACCOUNT")

paso() { echo; echo "===== $* ====="; }

paso "0/6 Renderizando manifiestos desde $MANIFEST"
python3 "$SKILL_DIR/scripts/render.py" --render "$MANIFEST" "$OUTDIR"

paso "1/6 Habilitando APIs necesarias"
APIS=(artifactregistry.googleapis.com run.googleapis.com)
[ "$GCR_BUILD" = "cloudbuild" ] && APIS+=(cloudbuild.googleapis.com)
"${G[@]}" services enable "${APIS[@]}"

paso "2/6 Repositorio de Artifact Registry: $GCR_REPOSITORY"
if "${G[@]}" artifacts repositories describe "$GCR_REPOSITORY" --location "$GCR_REGION" >/dev/null 2>&1; then
  echo "ya existe, se reutiliza"
else
  "${G[@]}" artifacts repositories create "$GCR_REPOSITORY" \
    --repository-format docker --location "$GCR_REGION" \
    --description "Imagenes de $GCR_SERVICE"
fi

if [ "$SKIP_BUILD" -eq 1 ]; then
  paso "3/6 Build omitido (--skip-build)"
else
  paso "3/6 Construyendo y subiendo $GCR_IMAGE_URI  [modo: $GCR_BUILD]"
  if [ "$GCR_BUILD" = "local" ]; then
    docker info >/dev/null 2>&1 || { echo "ERROR: el daemon de Docker no responde. Abre Docker Desktop y reintenta." >&2; exit 1; }
    echo "-- autenticando docker contra $GCR_REGISTRY_HOST"
    # Si ~/.docker/config.json tiene credHelpers para *-docker.pkg.dev, el helper 'gcloud'
    # gana sobre cualquier 'docker login' y usa la CUENTA ACTIVA de gcloud. CLOUDSDK_CORE_ACCOUNT
    # fuerza al helper a mintear el token de la cuenta elegida para este despliegue.
    [ -n "$ACCOUNT" ] && export CLOUDSDK_CORE_ACCOUNT="$ACCOUNT"
    gcloud auth print-access-token ${ACCOUNT:+--account "$ACCOUNT"} \
      | docker login -u oauth2accesstoken --password-stdin "https://$GCR_REGISTRY_HOST"
    docker buildx build --platform linux/amd64 \
      -f "$GCR_DOCKERFILE" -t "$GCR_IMAGE_URI" --push "$GCR_CONTEXT"
  else
    "${G[@]}" builds submit --config="$OUTDIR/cloudbuild.yaml" "$GCR_CONTEXT"
  fi
fi

if [ "$BUILD_ONLY" -eq 1 ]; then
  echo; echo "Imagen lista: $GCR_IMAGE_URI (--build-only, no se despliega)"; exit 0
fi

paso "3.5/6 Resolviendo el digest de la imagen"
GCR_DIGEST=$("${G[@]}" artifacts docker images list \
  "$GCR_REGISTRY_HOST/$GCR_PROJECT/$GCR_REPOSITORY/$GCR_IMAGE" \
  --include-tags --filter="tags:$GCR_TAG" --format='value(version)' 2>/dev/null | head -1)
if [ -z "$GCR_DIGEST" ]; then
  echo "ERROR: no se pudo resolver el digest de $GCR_IMAGE_URI" >&2; exit 1
fi
export GCR_DIGEST
echo "$GCR_DIGEST"
python3 "$SKILL_DIR/scripts/render.py" --render "$MANIFEST" "$OUTDIR" >/dev/null

paso "4/6 Desplegando el servicio $GCR_SERVICE en $GCR_REGION"
"${G[@]}" run services replace "$OUTDIR/service.yaml" --region "$GCR_REGION"

paso "5/6 Acceso IAM"
if [ "$GCR_PUBLIC" = "1" ] && [ "$NO_IAM" -eq 0 ]; then
  "${G[@]}" run services set-iam-policy "$GCR_SERVICE" "$OUTDIR/gcr-service-policy.yaml" --region "$GCR_REGION"
  echo "servicio publico (allUsers / roles/run.invoker)"
else
  echo "sin cambios de IAM (servicio privado o --no-iam)"
fi

paso "6/6 Resultado"
URL=$("${G[@]}" run services describe "$GCR_SERVICE" --region "$GCR_REGION" --format='value(status.url)')
echo "servicio : $GCR_SERVICE"
echo "region   : $GCR_REGION"
echo "imagen   : $GCR_IMAGE_URI"
echo "digest   : ${GCR_DIGEST:-(sin resolver)}"
echo "URL      : $URL"
