import { useCallback, useEffect, useRef, useState } from "react";
import * as api from "./api";
import "./App.css";

const NOMBRE_POR_DEFECTO = "Mi agente"; // cambia el nombre/icono aquí si el usuario lo pide
const ICONO = "🤖";

const hora = (iso) =>
  new Date(iso).toLocaleString("es", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });

// ---------------------------------------------------------------------------------
// Modal con las conversaciones anteriores: Ver (previsualizar) o Abrir (retomar)
// ---------------------------------------------------------------------------------
function ModalHistorial({ abierto, onCerrar, threadId, guardada, mensajesPantalla, onAbrir }) {
  const dialogo = useRef(null);
  const [conversaciones, setConversaciones] = useState(null);
  const [previa, setPrevia] = useState(null); // thread_id que se está previsualizando
  const [guardados, setGuardados] = useState(null); // mensajes guardados de esa conversación
  const [error, setError] = useState("");

  // abrir / cerrar el <dialog> nativo
  useEffect(() => {
    const d = dialogo.current;
    if (abierto && !d.open) d.showModal();
    if (!abierto && d.open) d.close();
  }, [abierto]);

  // al abrir: cargar la lista y mostrar ya la conversación actual si tiene mensajes guardados
  useEffect(() => {
    if (!abierto) return;
    setError("");
    setPrevia(guardada ? threadId : null);
    api.listarConversaciones().then(setConversaciones).catch((e) => setError(e.message));
  }, [abierto]); // eslint-disable-line react-hooks/exhaustive-deps

  // al elegir "Ver": traer los mensajes guardados por la API
  useEffect(() => {
    if (!previa) return setGuardados(null);
    setGuardados(null);
    api.cargarConversacion(previa).then(setGuardados).catch((e) => setGuardados(e.status === 404 ? [] : { error: e.message }));
  }, [previa]);

  async function abrir(id) {
    try {
      onAbrir(id, await api.cargarConversacion(id));
    } catch (e) {
      setError(e.message);
    }
  }

  const esLaActual = previa === threadId;

  return (
    <dialog ref={dialogo} className="modal" onClose={onCerrar} onClick={(e) => e.target === dialogo.current && onCerrar()}>
      <div className="modal-contenido">
        <header className="modal-cabecera">
          <h2>📜 Historial de conversaciones</h2>
          <button className="secundario" onClick={onCerrar} aria-label="Cerrar">✕</button>
        </header>
        <p className="nota">Conversación actual: <code>{threadId}</code></p>
        {error && <p className="alerta">{error}</p>}

        {conversaciones === null && !error && <p className="nota">Cargando…</p>}
        {conversaciones?.length === 0 && <p className="nota">Aún no hay conversaciones guardadas.</p>}
        <ul className="lista-conv">
          {conversaciones?.map((c) => {
            const actual = c.thread_id === threadId;
            return (
              <li key={c.thread_id} className={c.thread_id === previa ? "sel" : ""}>
                <div>
                  <b>{actual ? "▶ " : ""}{c.titulo}</b>
                  <span className="nota">{hora(c.ultima_actividad)} · {c.mensajes} mensajes · 🆔 <code>{api.corto(c.thread_id)}</code></span>
                </div>
                <button className="secundario" onClick={() => setPrevia(c.thread_id)}>👁 Ver</button>
                <button className="primario" disabled={actual} onClick={() => abrir(c.thread_id)}>Abrir</button>
              </li>
            );
          })}
        </ul>

        {previa && (
          <section className="previa">
            <p><b>Mensajes guardados:</b> {Array.isArray(guardados) ? guardados.length : "…"} · 🆔 <code>{previa}</code></p>
            {esLaActual && Array.isArray(guardados) && (
              <>
                <p><b>En pantalla:</b> {mensajesPantalla.length}</p>
                {guardados.length !== mensajesPantalla.length && (
                  <p className="alerta">Lo guardado y lo que ves no coinciden: la pantalla y la memoria del agente son cosas distintas.</p>
                )}
              </>
            )}
            {guardados?.error && <p className="alerta">{guardados.error}</p>}
            {Array.isArray(guardados) && guardados.length === 0 && (
              <p className="nota">Esta conversación aún no tiene historial guardado. Envía un mensaje primero.</p>
            )}
            <div className="mensajes-previa">
              {Array.isArray(guardados) && guardados.map((m, i) => (
                <div key={i} className={`burbuja ${m.rol}`}>{m.contenido}</div>
              ))}
            </div>
            {Array.isArray(guardados) && guardados.length > 0 && (
              <details><summary>Ver como JSON</summary><pre>{JSON.stringify(guardados, null, 2)}</pre></details>
            )}
          </section>
        )}
      </div>
    </dialog>
  );
}

// ---------------------------------------------------------------------------------
// Aplicación
// ---------------------------------------------------------------------------------
export default function App() {
  const [estado, setEstado] = useState({ cargando: true, ok: false, agente: null, mensaje: "" });
  const [config, setConfig] = useState(null);
  const [hayHistorial, setHayHistorial] = useState(false); // la API tiene GET /conversaciones

  const [threadId, setThreadId] = useState(api.nuevoThreadId); // el ID se genera aquí y se ve desde el inicio
  const [mensajes, setMensajes] = useState([]); // [{ rol, contenido, uso? }]
  const [guardada, setGuardada] = useState(false); // ¿ya tiene mensajes en la API?
  const [texto, setTexto] = useState("");
  const [enviando, setEnviando] = useState(false);
  const [error, setError] = useState("");

  const [modal, setModal] = useState(false);
  const [idBuscado, setIdBuscado] = useState("");
  const [errorId, setErrorId] = useState("");
  const [copiado, setCopiado] = useState(false);
  const fin = useRef(null);

  const conectar = useCallback(async () => {
    setEstado({ cargando: true, ok: false, agente: null, mensaje: "" });
    try {
      const e = await api.estadoApi();
      setEstado({ cargando: false, ok: true, agente: e.agente ?? "Agente", mensaje: "" });
      api.configApi().then(setConfig).catch(() => setConfig(null));
      api.listarConversaciones(1).then((l) => setHayHistorial(l !== null)).catch(() => setHayHistorial(false));
    } catch (e) {
      setEstado({ cargando: false, ok: false, agente: null, mensaje: e.message });
    }
  }, []);

  useEffect(() => { conectar(); }, [conectar]);
  useEffect(() => { fin.current?.scrollIntoView({ behavior: "smooth" }); }, [mensajes, enviando]);

  function nuevaConversacion() {
    setMensajes([]);
    setThreadId(api.nuevoThreadId());
    setGuardada(false);
    setError("");
  }

  async function enviar(e) {
    e?.preventDefault();
    const pregunta = texto.trim();
    if (!pregunta || enviando || !estado.ok) return;
    setError("");
    setTexto("");
    setMensajes((m) => [...m, { rol: "user", contenido: pregunta }]);
    setEnviando(true);
    try {
      const d = await api.enviarMensaje(pregunta, threadId);
      setMensajes((m) => [...m, { rol: "assistant", contenido: d.respuesta, uso: d.uso }]);
      setThreadId(d.thread_id);
      setGuardada(true);
    } catch (err) {
      setMensajes((m) => m.slice(0, -1)); // la API tampoco lo guardó
      setTexto(pregunta);
      setError(err.message);
    } finally {
      setEnviando(false);
    }
  }

  function abrirConversacion(id, msgs) {
    setMensajes(msgs);
    setThreadId(id);
    setGuardada(true);
    setError("");
    setModal(false);
  }

  async function abrirPorId() {
    const id = idBuscado.trim();
    setErrorId("");
    try {
      abrirConversacion(id, await api.cargarConversacion(id));
      setIdBuscado("");
    } catch (e) {
      setErrorId(e.status === 404 ? "No hay historial con ese ID." : e.message);
    }
  }

  async function copiarId() {
    try {
      await navigator.clipboard.writeText(threadId);
      setCopiado(true);
      setTimeout(() => setCopiado(false), 1500);
    } catch {
      /* sin portapapeles (http no seguro): el ID se puede seleccionar a mano */
    }
  }

  const turnos = mensajes.filter((m) => m.rol === "user").length;
  const nombre = estado.agente || NOMBRE_POR_DEFECTO;

  return (
    <div className="app">
      <aside className="lateral">
        <h1>{ICONO} {NOMBRE_POR_DEFECTO}</h1>

        <div className={`estado ${estado.cargando ? "" : estado.ok ? "ok" : "caido"}`}>
          <span className="punto" />
          {estado.cargando ? "Conectando…" : estado.ok ? `API conectada · ${estado.agente}` : "API sin conexión"}
        </div>
        {!estado.cargando && !estado.ok && (
          <div className="alerta">
            <p>No encuentro la API en <code>{api.API_URL}</code>. {estado.mensaje}</p>
            <p>Levántala en otra terminal, dentro de la carpeta <code>agent/</code>: <code>uv run uvicorn api:app --reload</code></p>
            <button className="secundario" onClick={conectar}>Reintentar</button>
          </div>
        )}
        {config && (
          <details>
            <summary>Parámetros en uso</summary>
            <pre>{JSON.stringify(config, null, 2)}</pre>
          </details>
        )}

        <button className="secundario ancho" onClick={nuevaConversacion}>➕ Nueva conversación</button>

        <div className="id-caja">
          <b>🆔 ID de la conversación</b>
          <div className="id-valor">
            <code data-testid="thread-id">{threadId}</code>
            <button className="enlace" onClick={copiarId}>{copiado ? "¡Copiado!" : "Copiar"}</button>
          </div>
          <span className="nota">
            {guardada ? `💬 En curso · ${mensajes.length} mensajes (${turnos} tuyos)` : "🆕 Nueva: el agente la recuerda desde tu primer mensaje."}
          </span>
        </div>

        {hayHistorial && (
          <>
            <button className="secundario ancho" onClick={() => setModal(true)}>📜 Historial de conversaciones</button>
            <details>
              <summary>🔎 Abrir una conversación por ID</summary>
              <div className="abrir-id">
                <input value={idBuscado} onChange={(e) => setIdBuscado(e.target.value)} placeholder="pega aquí el ID" aria-label="thread_id" />
                <button className="secundario" disabled={!idBuscado.trim()} onClick={abrirPorId}>Abrir</button>
              </div>
              {errorId && <p className="alerta">{errorId}</p>}
            </details>
          </>
        )}
      </aside>

      <main className="chat">
        <h2>💬 {nombre}</h2>
        <p className="nota">🆔 Conversación <code>{threadId}</code>{guardada ? "" : " · nueva"}</p>

        <div className="mensajes" aria-live="polite">
          {mensajes.map((m, i) => (
            <div key={i} className={`burbuja ${m.rol}`}>
              {m.contenido}
              {m.uso && <small>{api.textoUso(m.uso)}</small>}
            </div>
          ))}
          {enviando && <div className="burbuja assistant pensando">Pensando…</div>}
          <div ref={fin} />
        </div>

        {error && <p className="alerta">{error}</p>}
        <form className="entrada" onSubmit={enviar}>
          <textarea
            value={texto}
            onChange={(e) => setTexto(e.target.value)}
            onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) enviar(e); }}
            placeholder="Escribe tu mensaje…  (Enter envía · Shift+Enter salto de línea)"
            rows={2}
            disabled={!estado.ok}
          />
          <button className="primario" disabled={!estado.ok || enviando || !texto.trim()}>Enviar</button>
        </form>
      </main>

      {hayHistorial && (
        <ModalHistorial
          abierto={modal}
          onCerrar={() => setModal(false)}
          threadId={threadId}
          guardada={guardada}
          mensajesPantalla={mensajes}
          onAbrir={abrirConversacion}
        />
      )}
    </div>
  );
}
