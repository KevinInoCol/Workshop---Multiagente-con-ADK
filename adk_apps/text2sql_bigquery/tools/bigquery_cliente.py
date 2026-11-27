"""
Cliente de BigQuery compartido por las tools (autenticación por ADC, sin llaves JSON).

Se crea una sola vez por proceso y se reutiliza.
"""

import os
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv
from google.cloud import bigquery

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

BQ_DATASET = os.getenv("BQ_DATASET", "bigquery-public-data.thelook_ecommerce")
BQ_BILLING_PROJECT = os.getenv("BQ_BILLING_PROJECT") or os.getenv("GOOGLE_CLOUD_PROJECT")
BQ_MAX_FILAS = int(os.getenv("BQ_MAX_FILAS", "500"))
BQ_MAX_BYTES_FACTURADOS = int(os.getenv("BQ_MAX_BYTES_FACTURADOS", "5000000000"))


@lru_cache(maxsize=1)
def obtener_cliente() -> bigquery.Client:
    """Cliente BigQuery facturado al proyecto BQ_BILLING_PROJECT."""
    return bigquery.Client(project=BQ_BILLING_PROJECT)
