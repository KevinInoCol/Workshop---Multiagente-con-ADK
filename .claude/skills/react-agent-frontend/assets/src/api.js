// Cliente HTTP de la API del agente (FastAPI). Es la ÚNICA capa que conoce URLs y fetch.
// La URL se lee en BUILD time desde .env (VITE_API_URL). No es un secreto:
// todo lo que empieza con VITE_ queda visible en el JavaScript del navegador.

export const API_URL = (import.meta.env.VITE_API_URL || "http://localhost:8000").replace(/\/+$/, "");

const TIMEOUT_CHAT_MS = 120_000; // el LLM puede tardar
const TIMEOUT_ESTADO_MS = 8_000;

/** Error de la API con su código HTTP (404 = no existe, 502 = falló el proveedor del LLM…). */
export class ErrorApi extends Error {
  constructor(mensaje, status) {
    super(mensaje);
    this.status = status;
  }
}

async function pedir(ruta, opciones = {}, timeoutMs = TIMEOUT_ESTADO_MS) {
  const controlador = new AbortController();
  const t = setTimeout(() => controlador.abort(), timeoutMs);
  try {
    return await fetch(`${API_URL}${ruta}`, { ...opciones, signal: controlador.signal });
  } catch (e) {
    if (e.name === "AbortError") throw new ErrorApi(`La API no respondió en ${timeoutMs / 1000} s.`);
    // fetch lanza TypeError tanto si la API está caída como si el navegador bloquea por CORS
    throw new ErrorApi("No se pudo conectar con la API (¿está levantada? ¿CORS habilitado para este origen?).");
  } finally {
    clearTimeout(t);
  }
}

async function detalleDeError(respuesta) {
  try {
    const cuerpo = await respuesta.json();
    return typeof cuerpo.detail === "string" ? cuerpo.detail : JSON.stringify(cuerpo.detail ?? cuerpo);
  } catch {
    return respuesta.statusText;
  }
}

async function json(ruta, opciones, timeoutMs) {
  const r = await pedir(ruta, opciones, timeoutMs);
  if (!r.ok) throw new ErrorApi(`La API respondió ${r.status}: ${await detalleDeError(r)}`, r.status);
  return r.json();
}

// --- identidad de la conversación -------------------------------------------------

/** Mismo formato que la API (uuid4 en hex, 32 caracteres). La API acepta el ID que le mande el cliente. */
export function nuevoThreadId() {
  const b = crypto.getRandomValues(new Uint8Array(16));
  b[6] = (b[6] & 0x0f) | 0x40; // versión 4
  b[8] = (b[8] & 0x3f) | 0x80;
  return Array.from(b, (x) => x.toString(16).padStart(2, "0")).join("");
}

export const corto = (threadId) => threadId.slice(0, 8);

// --- endpoints ---------------------------------------------------------------------

/** GET / → { status, agente } */
export const estadoApi = () => json("/");

/** GET /config → parámetros del modelo */
export const configApi = () => json("/config");

/** POST /chat → { respuesta, thread_id, uso } */
export const enviarMensaje = (mensaje, threadId) =>
  json(
    "/chat",
    { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ mensaje, thread_id: threadId }) },
    TIMEOUT_CHAT_MS,
  );

/** GET /conversaciones → lista; null si la API no tiene historial (404): la interfaz oculta esas piezas. */
export async function listarConversaciones(limit = 30) {
  try {
    return await json(`/conversaciones?limit=${limit}`);
  } catch (e) {
    if (e.status === 404) return null;
    throw e;
  }
}

/** GET /conversaciones/{id} → [{ rol, contenido }]; lanza ErrorApi con status 404 si no existe. */
export async function cargarConversacion(threadId) {
  const mensajes = await json(`/conversaciones/${encodeURIComponent(threadId)}`);
  return mensajes.map((m) => ({ rol: normalizarRol(m.rol), contenido: m.contenido }));
}

/** La API puede devolver user/assistant o human/ai (LangChain): la pantalla usa solo user/assistant. */
export function normalizarRol(rol) {
  if (rol === "human" || rol === "user") return "user";
  if (rol === "ai" || rol === "assistant") return "assistant";
  return rol;
}

/** Texto bajo cada respuesta: tokens, razonamiento, tools y finish_reason. */
export function textoUso(uso) {
  if (!uso) return "";
  const partes = [];
  if (uso.tokens_entrada != null) partes.push(`🔢 ${uso.tokens_entrada} tokens de entrada → ${uso.tokens_salida} de salida`);
  if (uso.tokens_razonamiento) partes.push(`🧠 ${uso.tokens_razonamiento} de razonamiento`);
  if (uso.tools?.length) partes.push(`🛠️ tools: ${uso.tools.join(", ")}`);
  if (uso.finish_reason) partes.push(`finish_reason: ${uso.finish_reason}`);
  return partes.join(" · ");
}
