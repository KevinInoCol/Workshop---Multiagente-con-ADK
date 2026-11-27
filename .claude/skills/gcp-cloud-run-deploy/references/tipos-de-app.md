# Tipos de aplicación y cómo se contenerizan para Cloud Run

Cloud Run corre **un contenedor que escucha un puerto HTTP**. Todo lo demás es adaptarse a eso.
Cloud Run inyecta la variable `PORT`; el contenedor debe usarla (en las plantillas el `CMD` está
en forma shell justamente para que `${PORT}` se expanda).

## Streamlit (frontend de datos / demo)

- Plantilla: `templates/Dockerfile.streamlit`. Puerto típico: 8080.
- Entrypoint: `streamlit run application/<pagina>.py --server.port=${PORT} --server.address=0.0.0.0`.
- `--server.headless=true` evita que intente abrir un navegador y pedir email.
- Streamlit mantiene la sesión sobre **websocket**: con `max_instances > 1` pon
  `session_affinity: true` en `deploy.yaml` o el usuario perderá estado al rebotar de instancia.
- `min_instances: 0` está bien para demos, pero el primer acceso paga arranque en frío
  (Streamlit tarda unos segundos). Para una clase o demo en vivo, `min_instances: 1`.
- El estado vive en memoria: si hay más de una instancia, nada de guardar datos en disco local
  (`/tmp` es efímero y por instancia).

## FastAPI / Flask (API o backend)

- Plantilla: `templates/Dockerfile.fastapi`.
- Entrypoint: `uvicorn application.main:app --host 0.0.0.0 --port ${PORT} --proxy-headers`.
  `--proxy-headers` es necesario para que la app vea el host y el esquema HTTPS reales.
- Un solo worker por contenedor: el escalado lo hace Cloud Run, no gunicorn. Si usas gunicorn,
  `--workers 1 --threads 8 -k uvicorn.workers.UvicornWorker`.
- `concurrency` en el manifiesto = peticiones simultáneas por instancia. Para I/O-bound (llamadas
  a un LLM, a una base) 80 está bien; para CPU-bound bájalo a 1–8 y sube `cpu`.
- Trabajo largo (> `timeout`, máx. 3600s): no lo hagas en el request; usa Cloud Tasks o
  un endpoint que devuelva un job id.

## Monolito (frontend + backend en el mismo contenedor)

- Plantilla: `templates/Dockerfile.monolito`: build multi-stage, Node compila el frontend y los
  estáticos se copian dentro de la imagen de Python; el backend los sirve.
- El backend monta los estáticos, por ejemplo:
  ```python
  app.mount("/", StaticFiles(directory="application/static", html=True), name="static")
  ```
  Móntalo **después** de registrar las rutas de API (`/api/...`) o se las come el catch-all.
- El frontend debe llamar a la API con rutas relativas (`/api/...`), nunca a `http://localhost:8000`.
- Ventaja: un solo servicio, una sola URL, sin CORS. Inconveniente: frontend y backend escalan
  juntos y cada cambio de CSS reconstruye toda la imagen.

## Separar en dos servicios (front y back aparte)

Cuando el frontend y el backend escalan distinto o los despliega gente distinta: dos carpetas,
**dos `deploy.yaml`** (uno por servicio, cada uno con su `service`/`image`), desplegados por
separado. El frontend recibe la URL del backend como variable en `env:`. Despliega primero el
backend para conocer su URL.

## Cosas que no van en Cloud Run

- Procesos que deben correr siempre sin recibir tráfico (workers, consumidores de colas) →
  Cloud Run **jobs** o GKE, no un servicio.
- Estado en disco local: el contenedor es efímero. Base de datos → Cloud SQL / Firestore;
  archivos → Cloud Storage.
- Conexiones persistentes salientes de larga duración (bots que escuchan un socket): la instancia
  se apaga sin tráfico entrante, a menos que uses `min_instances: 1` + CPU always allocated.
