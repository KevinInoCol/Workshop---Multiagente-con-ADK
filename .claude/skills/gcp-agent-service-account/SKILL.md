---
name: gcp-agent-service-account
description: Hace que un agente (ADK, FastAPI o cualquier app Python) corra en Google Cloud con una cuenta de servicio (SA) dedicada y SIN llaves JSON — crea la SA con permisos mínimos (Agent Platform/Vertex AI, BigQuery, Cloud SQL, Secret Manager), la usa en local por suplantación (impersonation sobre ADC), la adjunta al servicio de Cloud Run con --service-account y verifica con qué credencial está corriendo realmente el agente. Incluye tabla de errores (PERMISSION_DENIED, getAccessToken denied, BILLING_DISABLED, SERVICE_DISABLED, "default credentials were not found"). Use when the user asks to "usar una service account", "cuenta de servicio para el agente", "SA", "sin API key", "sin llave JSON", "impersonate", "permisos para Vertex/BigQuery", "default credentials were not found", "PERMISSION_DENIED aiplatform", or types /gcp-agent-service-account.
---

# Cuenta de servicio (SA) para el agente — sin llaves JSON

El agente no usa tu cuenta personal ni una API Key: corre como **una SA dedicada** con los permisos justos. Las credenciales llegan por **ADC** (Application Default Credentials), nunca por un archivo `.json` en el repo.

Relación: `gcp-gemini-agent-platform-auth` (el modelo por Agent Platform/Vertex, sin API Key) · `gcp-cloud-run-deploy` (despliegue) · `env-secrets-use-dont-read` (secretos) · `adk-agent-structure` (regla "solo ADC, nunca llave JSON").

## Principios

1. **Cero llaves JSON.** La guía de ADC de Google dice: "Service account keys create a security risk and are not recommended" (https://docs.cloud.google.com/docs/authentication/application-default-credentials). Se filtran y no caducan. ⚠️ La página de ADK "Connect to Google Cloud" sí sugiere un `.json` + `GOOGLE_APPLICATION_CREDENTIALS` para servidores externos: **no lo sigas** salvo que el usuario lo pida expresamente; la alternativa es Workload Identity Federation.
2. **Una SA por agente**, con nombre `adk-<agente>` (snake/kebab). Nunca la cuenta de Compute por defecto, nunca roles `Owner`/`Editor`.
3. **Permisos mínimos**, concedidos en el proyecto (o en el recurso, si se puede).
4. **El proyecto y la cuenta SIEMPRE se preguntan al usuario.** No asumas la configuración activa de `gcloud` (`gcloud config list`, `gcloud auth list` para mostrarla y confirmar).

## Cómo encuentra ADC la credencial (orden)

1. Variable `GOOGLE_APPLICATION_CREDENTIALS` (si existe, gana: **no la definas**).
2. El archivo que crea `gcloud auth application-default login` (en local; con `--impersonate-service-account` actúa como la SA).
3. La **SA adjunta** al recurso (Cloud Run, GKE, Agent Runtime) vía metadata server — "el método preferido en producción".

## Workflow

### 1. Variables (pregunta y confirma)

```bash
PROJECT_ID=<TU_PROJECT_ID>          # preguntar al usuario
AGENT=text-to-sql                   # nombre corto del agente
SA_NAME=adk-$AGENT
SA_EMAIL=$SA_NAME@$PROJECT_ID.iam.gserviceaccount.com
```

### 2. Habilitar APIs

```bash
gcloud services enable aiplatform.googleapis.com bigquery.googleapis.com \
  iam.googleapis.com iamcredentials.googleapis.com --project=$PROJECT_ID
```

`iamcredentials` es lo que permite la suplantación. Si luego usas Cloud SQL: `sqladmin.googleapis.com`.

### 3. Crear la SA

```bash
gcloud iam service-accounts create $SA_NAME \
  --display-name="Agente ADK $AGENT" --project=$PROJECT_ID
```

### 4. Roles mínimos de la SA

| Para qué | Rol | Dónde |
|---|---|---|
| Llamar a Gemini (Agent Platform / Vertex AI) | `roles/aiplatform.user` ("Agent Platform User") | proyecto — es el rol que documenta ADK |
| Ejecutar consultas en BigQuery | `roles/bigquery.jobUser` | proyecto |
| Leer tablas propias | `roles/bigquery.dataViewer` | dataset (mejor que proyecto) |
| Cloud SQL (histórico de sesiones) | `roles/cloudsql.client` | proyecto |
| Leer secretos | `roles/secretmanager.secretAccessor` | el secreto concreto |

`bigquery-public-data` (CitiBike) es legible por cualquier identidad: basta `jobUser` en tu proyecto, que es quien paga la consulta.

```bash
for ROLE in roles/aiplatform.user roles/bigquery.jobUser; do
  gcloud projects add-iam-policy-binding $PROJECT_ID \
    --member="serviceAccount:$SA_EMAIL" --role="$ROLE" --condition=None
done
```

### 5. Local: suplantar la SA (sin llave)

El **usuario** necesita poder crear tokens de la SA (rol en la SA, no en el proyecto):

```bash
gcloud iam service-accounts add-iam-policy-binding $SA_EMAIL \
  --member="user:<TU_CORREO>" --role="roles/iam.serviceAccountTokenCreator" --project=$PROJECT_ID

gcloud auth application-default login --impersonate-service-account=$SA_EMAIL
gcloud auth application-default set-quota-project $PROJECT_ID
```

- Quien suplanta y la SA suplantada **no pueden ser la misma identidad**.
- El rol puede tardar un par de minutos en propagarse.
- ⚠️ El comando combinado `application-default login --impersonate-service-account` lo nombra la guía de ADC pero no trae ejemplo completo: si falla, prueba `gcloud auth print-access-token --impersonate-service-account=$SA_EMAIL` para aislar si el problema es el permiso.
- Para volver a tu usuario: `gcloud auth application-default login` otra vez.

### 6. Cloud Run: adjuntar la SA

```bash
gcloud run deploy <servicio> --image <imagen> --region <region> \
  --service-account=$SA_EMAIL --project=$PROJECT_ID
```

En `service.yaml`/`deploy.yaml`: `spec.template.spec.serviceAccountName: <SA_EMAIL>`. No montes ningún `.json` ni definas `GOOGLE_API_KEY`. Quien despliega necesita `roles/iam.serviceAccountUser` sobre la SA.
⚠️ Con `adk deploy cloud_run`, pasar `-- --service-account=...` al gcloud subyacente es **inferido** de la regla de passthrough (`--`) de ADK, no hay ejemplo documentado: verifícalo con `gcloud run services describe <servicio> --format="value(spec.template.spec.serviceAccountName)"`. Y descarta del tutorial de ADK el paso del secreto `GOOGLE_API_KEY` (es de la era API Key).

### 7. Verificar con qué credencial corre (sin imprimir secretos)

```python
import google.auth

creds, project = google.auth.default()
print("tipo:", type(creds).__name__)                       # p. ej. Credentials / impersonated_credentials.Credentials
print("SA:", getattr(creds, "service_account_email", None))  # 'default' en Cloud Run
print("proyecto:", project)
```

- En local con suplantación debe salir un tipo `impersonated_credentials`.
- En Cloud Run, `service_account_email` aparece como `default` (resuelve a la SA adjunta).
- Si sale tu usuario y no la SA, la suplantación no está activa.

## Errores frecuentes

| Síntoma | Causa | Arreglo |
|---|---|---|
| `403 PERMISSION_DENIED … aiplatform` | A la SA le falta `roles/aiplatform.user` | Paso 4 |
| `BILLING_DISABLED` | El proyecto no tiene facturación | Activarla en la consola del proyecto (no es un problema de código ni de la SA) |
| `SERVICE_DISABLED` / "API has not been used" | API sin habilitar | Paso 2 |
| `iam.serviceAccounts.getAccessToken denied` | Falta `serviceAccountTokenCreator` para tu usuario en la SA | Paso 5 |
| `Your default credentials were not found` | Sin ADC | `gcloud auth application-default login` |
| `UserWarning … without a quota project` | ADC sin proyecto de cuota | `gcloud auth application-default set-quota-project $PROJECT_ID` |
| Usa tu usuario aunque suplantas | `GOOGLE_APPLICATION_CREDENTIALS` definida | Quitarla del entorno / `.env` |

## Anti-patrones

- Crear una llave (`gcloud iam service-accounts keys create`) "solo para probar": acaba en el repo.
- `Owner`/`Editor` para "que funcione".
- Reusar la SA de Compute por defecto o una SA compartida por varios agentes.
- Definir `GOOGLE_APPLICATION_CREDENTIALS` en el `.env` de un proyecto que se versiona.
- Desplegar sin `--service-account` (Cloud Run usa la SA de Compute por defecto, con permisos de más).
