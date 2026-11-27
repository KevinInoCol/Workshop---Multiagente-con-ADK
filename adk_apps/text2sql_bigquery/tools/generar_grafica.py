"""
Tool: dibuja una gráfica (PNG) con el último resultado de BigQuery.

Lee state["ultimo_resultado"] (lo deja ejecutar_sql) y guarda la imagen como
artifact de ADK; el servidor web la entrega al frontend.
"""

import asyncio
import io
import uuid

import matplotlib

matplotlib.use("Agg")  # sin ventana: renderiza a memoria

import matplotlib.pyplot as plt
import pandas as pd
from google.adk.tools import ToolContext
from google.genai import types

TIPOS_VALIDOS = ("barras", "lineas", "torta", "dispersion", "histograma")
MAX_CATEGORIAS_BARRAS = 30
MAX_CATEGORIAS_TORTA = 8
COLOR_PRINCIPAL = "#2563eb"
PALETA = ["#2563eb", "#f59e0b", "#10b981", "#ef4444", "#8b5cf6", "#06b6d4", "#ec4899", "#6b7280"]


def _dibujar(df: pd.DataFrame, tipo, x, y, titulo, etiqueta_x, etiqueta_y) -> bytes:
    fig, ax = plt.subplots(figsize=(9, 5), dpi=130)
    if tipo == "barras":
        datos = df.head(MAX_CATEGORIAS_BARRAS)
        ax.bar(datos[x].astype(str), datos[y], color=COLOR_PRINCIPAL)
        plt.setp(ax.get_xticklabels(), rotation=45, ha="right")
    elif tipo == "lineas":
        ax.plot(df[x], df[y], color=COLOR_PRINCIPAL, marker="o", linewidth=2)
        if len(df) > 12:
            ax.xaxis.set_major_locator(plt.MaxNLocator(12))
        plt.setp(ax.get_xticklabels(), rotation=45, ha="right")
    elif tipo == "dispersion":
        ax.scatter(df[x], df[y], color=COLOR_PRINCIPAL, alpha=0.7)
    elif tipo == "histograma":
        ax.hist(df[y], bins=20, color=COLOR_PRINCIPAL, edgecolor="white")
    elif tipo == "torta":
        datos = df[[x, y]].sort_values(y, ascending=False)
        if len(datos) > MAX_CATEGORIAS_TORTA:
            otros = datos.iloc[MAX_CATEGORIAS_TORTA - 1 :][y].sum()
            datos = pd.concat(
                [datos.head(MAX_CATEGORIAS_TORTA - 1), pd.DataFrame({x: ["Otros"], y: [otros]})]
            )
        ax.pie(datos[y], labels=datos[x].astype(str), autopct="%1.1f%%", colors=PALETA)
        ax.axis("equal")
    ax.set_title(titulo, fontsize=14, fontweight="bold", pad=12)
    if tipo != "torta":
        ax.set_xlabel(etiqueta_x or (y if tipo == "histograma" else x))
        ax.set_ylabel(etiqueta_y or ("Frecuencia" if tipo == "histograma" else y))
        ax.spines[["top", "right"]].set_visible(False)
        ax.grid(axis="y", alpha=0.25)
    fig.tight_layout()
    buffer = io.BytesIO()
    fig.savefig(buffer, format="png")
    plt.close(fig)
    return buffer.getvalue()


async def generar_grafica(
    tipo: str,
    y: str,
    titulo: str,
    tool_context: ToolContext,
    x: str = "",
    etiqueta_x: str = "",
    etiqueta_y: str = "",
) -> dict:
    """Genera una gráfica PNG con el último resultado consultado en BigQuery.

    Args:
        tipo: "barras", "lineas", "torta", "dispersion" o "histograma".
        y: Columna numérica a graficar (en histograma es la única columna usada).
        titulo: Título descriptivo de la gráfica, en español.
        x: Columna de categorías o fechas (eje horizontal). Obligatoria salvo en histograma.
        etiqueta_x: Texto opcional del eje horizontal.
        etiqueta_y: Texto opcional del eje vertical.

    Returns:
        dict con status ("success" o "error"), el nombre del archivo generado
        y cuántas filas se usaron.
    """
    resultado = tool_context.state.get("ultimo_resultado")
    if not resultado or not resultado.get("filas"):
        return {"status": "error", "mensaje": "No hay resultado previo: primero se debe consultar con agente_sql."}
    if tipo not in TIPOS_VALIDOS:
        return {"status": "error", "mensaje": f"Tipo inválido {tipo!r}. Usa uno de {TIPOS_VALIDOS}."}

    df = pd.DataFrame(resultado["filas"], columns=resultado["columnas"])
    columnas_requeridas = [y] if tipo == "histograma" else [x, y]
    faltantes = [c for c in columnas_requeridas if c not in df.columns]
    if faltantes:
        return {
            "status": "error",
            "mensaje": f"Columnas inexistentes: {faltantes}. Disponibles: {list(df.columns)}.",
        }
    df[y] = pd.to_numeric(df[y], errors="coerce")
    if tipo == "dispersion":
        df[x] = pd.to_numeric(df[x], errors="coerce")
    df = df.dropna(subset=columnas_requeridas)
    if df.empty:
        return {"status": "error", "mensaje": f"La columna {y!r} no tiene valores numéricos."}

    try:
        png = await asyncio.to_thread(_dibujar, df, tipo, x, y, titulo, etiqueta_x, etiqueta_y)
    except Exception as exc:
        return {"status": "error", "mensaje": f"No se pudo dibujar: {str(exc)[:300]}"}

    archivo = f"grafica_{uuid.uuid4().hex[:8]}.png"
    await tool_context.save_artifact(
        filename=archivo, artifact=types.Part.from_bytes(data=png, mime_type="image/png")
    )
    return {"status": "success", "archivo": archivo, "filas_usadas": len(df), "tipo": tipo}
