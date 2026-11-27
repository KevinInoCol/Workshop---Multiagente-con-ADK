#!/usr/bin/env bash
# Verifica el entorno antes de desplegar a Cloud Run.
# Uso: preflight.sh [manifiesto] [cuenta-gcloud]
set -uo pipefail

MANIFEST="${1:-deploy.yaml}"
ACCOUNT="${2:-}"
SKILL_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
FALLOS=0

ok()   { echo "  OK    $*"; }
warn() { echo "  AVISO $*"; }
bad()  { echo "  FALLA $*"; FALLOS=$((FALLOS+1)); }

echo "== 1. Google Cloud CLI =="
if command -v gcloud >/dev/null 2>&1; then
  ok "gcloud $(gcloud version --format='value(\"Google Cloud SDK\")' 2>/dev/null | head -1)"
else
  bad "gcloud no esta instalado -> https://cloud.google.com/sdk/docs/install"
  echo; echo "RESULTADO: BLOQUEADO ($FALLOS)"; exit 1
fi

echo "== 2. Cuentas autenticadas =="
CUENTAS=$(gcloud auth list --format='value(account)' 2>/dev/null)
if [ -z "$CUENTAS" ]; then
  bad "no hay ninguna cuenta autenticada -> el usuario debe correr 'gcloud init' o 'gcloud auth login'"
else
  N=$(echo "$CUENTAS" | wc -l | tr -d ' ')
  echo "$CUENTAS" | sed 's/^/        - /'
  ACTIVA=$(gcloud config get-value account 2>/dev/null)
  [ "$N" -gt 1 ] && warn "hay $N cuentas: PREGUNTA al usuario cual usar (activa: ${ACTIVA:-ninguna})" || ok "cuenta unica: $CUENTAS"
fi

echo "== 3. Configuraciones de gcloud =="
gcloud config configurations list 2>/dev/null | sed 's/^/        /'

echo "== 4. Manifiesto =="
if [ -f "$MANIFEST" ]; then
  if RESUMEN=$(python3 "$SKILL_DIR/scripts/render.py" --validate "$MANIFEST" 2>&1); then
    ok "$MANIFEST valido"
    echo "$RESUMEN"
    eval "$(python3 "$SKILL_DIR/scripts/render.py" --export "$MANIFEST")"
  else
    bad "$MANIFEST invalido:"; echo "$RESUMEN" | sed 's/^/        /'
  fi
else
  bad "no existe $MANIFEST -> copialo de $SKILL_DIR/templates/deploy.yaml y ajustalo"
fi

echo "== 5. Dockerfile y contexto =="
if [ -n "${GCR_DOCKERFILE:-}" ]; then
  [ -f "$GCR_DOCKERFILE" ] && ok "$GCR_DOCKERFILE" || bad "no existe $GCR_DOCKERFILE"
  [ -d "${GCR_CONTEXT:-.}" ] && ok "contexto ${GCR_CONTEXT}" || bad "no existe el contexto ${GCR_CONTEXT}"
  if [ -f "${GCR_CONTEXT:-.}/.dockerignore" ]; then ok ".dockerignore presente"; else warn "sin .dockerignore: la imagen puede llevar .git, .venv o secretos"; fi
fi

echo "== 6. Motor de build =="
case "${GCR_BUILD:-local}" in
  local)
    if command -v docker >/dev/null 2>&1; then
      if docker info >/dev/null 2>&1; then
        ok "daemon de Docker activo ($(docker info --format '{{.ServerVersion}}' 2>/dev/null))"
        docker buildx version >/dev/null 2>&1 && ok "buildx disponible" || bad "falta 'docker buildx' (necesario para --platform linux/amd64)"
      else
        bad "el daemon de Docker NO responde -> PIDE al usuario que abra Docker Desktop (o arranque el motor) y reintenta"
      fi
    else
      bad "docker no esta instalado -> instala Docker Desktop o cambia a build: cloudbuild"
    fi
    ;;
  cloudbuild) ok "modo cloudbuild: no se necesita Docker local" ;;
esac

echo "== 7. Acceso al proyecto =="
if [ -n "${GCR_PROJECT:-}" ]; then
  ARGS=(--project "$GCR_PROJECT"); [ -n "$ACCOUNT" ] && ARGS+=(--account "$ACCOUNT")
  if gcloud projects describe "$GCR_PROJECT" ${ACCOUNT:+--account "$ACCOUNT"} --format='value(projectId)' >/dev/null 2>&1; then
    ok "proyecto $GCR_PROJECT accesible${ACCOUNT:+ con $ACCOUNT}"
    HABILITADAS=$(gcloud services list --enabled "${ARGS[@]}" --format='value(config.name)' 2>/dev/null)
    for API in artifactregistry.googleapis.com run.googleapis.com; do
      echo "$HABILITADAS" | grep -q "^$API$" && ok "API $API habilitada" || warn "API $API sin habilitar (deploy.sh la habilita)"
    done
    if [ "${GCR_BUILD:-local}" = "cloudbuild" ]; then
      echo "$HABILITADAS" | grep -q '^cloudbuild.googleapis.com$' && ok "API cloudbuild habilitada" || warn "API cloudbuild sin habilitar (deploy.sh la habilita)"
    fi
  else
    bad "no se puede acceder al proyecto $GCR_PROJECT${ACCOUNT:+ con $ACCOUNT} (no existe, sin permisos o cuenta equivocada)"
  fi
fi

echo "== 8. Secretos declarados en el manifiesto =="
if [ -z "${GCR_SECRET_NAMES:-}" ]; then
  ok "el manifiesto no usa Secret Manager"
else
  SA=$(gcloud run services describe "$GCR_SERVICE" --region "$GCR_REGION" --project "$GCR_PROJECT" \
        ${ACCOUNT:+--account "$ACCOUNT"} --format='value(spec.template.spec.serviceAccountName)' 2>/dev/null)
  [ -z "$SA" ] && SA=$(gcloud projects describe "$GCR_PROJECT" ${ACCOUNT:+--account "$ACCOUNT"} \
        --format='value(projectNumber)' 2>/dev/null)-compute@developer.gserviceaccount.com
  for SECRETO in $GCR_SECRET_NAMES; do
    if gcloud secrets describe "$SECRETO" --project "$GCR_PROJECT" ${ACCOUNT:+--account "$ACCOUNT"} \
         --format='value(name)' >/dev/null 2>&1; then
      ok "secreto '$SECRETO' existe"
      if gcloud secrets get-iam-policy "$SECRETO" --project "$GCR_PROJECT" ${ACCOUNT:+--account "$ACCOUNT"} \
           --format='value(bindings.members)' 2>/dev/null | grep -q "$SA"; then
        ok "  $SA puede leerlo"
      else
        warn "  sin binding explicito de secretAccessor para $SA (un rol basico puede bastar; si la revision falla, este es el motivo)"
      fi
    else
      bad "el secreto '$SECRETO' NO existe en $GCR_PROJECT -> la revision fallara con 'Secret was not found'"
      echo "        crealo sin exponer el valor en pantalla:"
      echo "        printf %s \"\$VALOR\" | gcloud secrets create $SECRETO --data-file=- --project $GCR_PROJECT"
    fi
  done
fi

echo
if [ "$FALLOS" -eq 0 ]; then echo "RESULTADO: LISTO PARA DESPLEGAR"; else echo "RESULTADO: BLOQUEADO ($FALLOS fallas)"; fi
exit "$FALLOS"
