"""
Carga de los system prompts YAML (formato agent-prompt-yaml-format).

El prompt vive en prompt/<agente>.yaml, nunca en el código. Los placeholders
{variable} se inyectan con .replace(), así que las llaves literales no rompen.
"""

from pathlib import Path

import yaml

DIRECTORIO_PROMPTS = Path(__file__).resolve().parent


def cargar_prompt(nombre: str, **variables: str) -> str:
    """Devuelve el system_prompt de prompt/<nombre>.yaml con las variables inyectadas."""
    with open(DIRECTORIO_PROMPTS / f"{nombre}.yaml", encoding="utf-8") as f:
        cfg = yaml.safe_load(f)
    texto = cfg["system_prompt"]
    for clave, valor in variables.items():
        texto = texto.replace("{" + clave + "}", valor)
    return texto
